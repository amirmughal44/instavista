from collections import OrderedDict
from http.server import BaseHTTPRequestHandler
import base64
import html
import json
import os
import random
import re
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import http_client

# Bounded Thread-Safe LRU Cache + Tmp Disk + Distributed Upstash Redis / Vercel KV Cache
_CACHE_LOCK = threading.Lock()
CACHE = OrderedDict()
CACHE_TTL = 900  # 15 minutes default
CACHE_TTL_MAP = {
    'profile_': 900,
    'story_': 600,
    'hl_tray_': 1800,
    'hl_': 1800,
    'dp_': 3600,
}
CACHE_MAX_SIZE = 512
_CACHE_DISK_PATH = os.path.join(tempfile.gettempdir(), 'instavista_extract_cache_v1.json')
_CACHE_LOADED = False
SSR_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

# Per-Key Request Coalescing & Unproxied Upstream Circuit Breaker
_INFLIGHT_LOCK = threading.Lock()
_INFLIGHT_EVENTS = {}
_INDOWN_CB_LOCK = threading.Lock()
_INDOWN_COOLDOWN_UNTIL = 0.0

# Rotating Instagram Session Pool (when IG_SESSION_COOKIES or IG_SESSION_COOKIE is set)
_COOKIE_LOCK = threading.Lock()
_COOKIE_BAD_UNTIL = {}
_COOKIE_IDX = 0


def _ttl_for_key(key):
    for prefix, ttl in CACHE_TTL_MAP.items():
        if key.startswith(prefix):
            return ttl
    return 7200  # Shortcode Reels/Posts are immutable CDN assets; cache 2h across bursts


def _kv_config():
    url = (os.environ.get('UPSTASH_REDIS_REST_URL') or os.environ.get('KV_REST_API_URL') or '').strip().rstrip('/')
    tok = (os.environ.get('UPSTASH_REDIS_REST_TOKEN') or os.environ.get('KV_REST_API_TOKEN') or '').strip()
    return (url, tok) if (url and tok) else (None, None)


def _kv_get(key):
    url, tok = _kv_config()
    if not url:
        return None
    try:
        r = http_client.get_http_session().get(
            f"{url}/get/{urllib.parse.quote('iv1:' + key, safe='')}",
            headers={'Authorization': f'Bearer {tok}'},
            timeout=1.5,
        )
        if r.status_code == 200:
            raw = (r.json() or {}).get('result')
            if isinstance(raw, str) and raw:
                return json.loads(raw)
    except Exception:
        pass
    return None


def _kv_set(key, payload, ttl):
    url, tok = _kv_config()
    if not url:
        return
    try:
        http_client.get_http_session().post(
            f"{url}/setex/{urllib.parse.quote('iv1:' + key, safe='')}/{int(ttl)}",
            headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'},
            data=json.dumps(payload).encode('utf-8'),
            timeout=1.5,
        )
    except Exception:
        pass


def _load_disk_cache_locked(now):
    global _CACHE_LOADED
    if _CACHE_LOADED:
        return
    _CACHE_LOADED = True
    try:
        if not os.path.isfile(_CACHE_DISK_PATH):
            return
        with open(_CACHE_DISK_PATH, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            for k, v in raw.items():
                ttl = _ttl_for_key(k)
                if isinstance(v, dict) and now - float(v.get('timestamp', 0)) < ttl:
                    CACHE[k] = v
            while len(CACHE) > CACHE_MAX_SIZE:
                CACHE.popitem(last=False)
    except Exception:
        pass


def _save_disk_cache_locked():
    try:
        tmp = _CACHE_DISK_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(dict(CACHE), f)
        os.replace(tmp, _CACHE_DISK_PATH)
    except Exception:
        pass


def _cache_get(key, now=None):
    now = now or time.time()
    ttl = _ttl_for_key(key)
    with _CACHE_LOCK:
        _load_disk_cache_locked(now)
        item = CACHE.get(key)
        if item:
            if now - item["timestamp"] < ttl:
                CACHE.move_to_end(key)
                return item
            CACHE.pop(key, None)
            _save_disk_cache_locked()
    kv_item = _kv_get(key)
    if kv_item and now - float(kv_item.get("timestamp", 0)) < ttl:
        with _CACHE_LOCK:
            CACHE[key] = kv_item
            CACHE.move_to_end(key)
            while len(CACHE) > CACHE_MAX_SIZE:
                CACHE.popitem(last=False)
        return kv_item
    return None


def _cache_set(key, payload):
    now = payload.get("timestamp") or time.time()
    ttl = _ttl_for_key(key)
    with _CACHE_LOCK:
        _load_disk_cache_locked(now)
        CACHE[key] = payload
        CACHE.move_to_end(key)
        while len(CACHE) > CACHE_MAX_SIZE:
            CACHE.popitem(last=False)
        _save_disk_cache_locked()
    _kv_set(key, payload, ttl)


def _get_ig_cookies():
    raw = (os.environ.get('IG_SESSION_COOKIES') or os.environ.get('IG_SESSION_COOKIE') or '').strip()
    if not raw:
        return []
    parts = [p.strip() for p in re.split(r'[\n,]|;;', raw) if 'sessionid=' in p]
    return parts or ([raw] if raw else [])


def _acquire_ig_cookie():
    """Round-robin healthy Instagram session cookie from pool, skipping cooled-down sessions."""
    global _COOKIE_IDX
    cookies = _get_ig_cookies()
    if not cookies:
        return None
    now = time.time()
    with _COOKIE_LOCK:
        for _ in range(len(cookies)):
            ck = cookies[_COOKIE_IDX % len(cookies)]
            _COOKIE_IDX += 1
            if _COOKIE_BAD_UNTIL.get(ck, 0) <= now:
                return ck
        return min(cookies, key=lambda c: _COOKIE_BAD_UNTIL.get(c, 0))


def _cooldown_ig_cookie(cookie, seconds=900):
    if not cookie:
        return
    with _COOKIE_LOCK:
        _COOKIE_BAD_UNTIL[cookie] = time.time() + seconds


def _with_coalesce(key, fn):
    """Ensure only one concurrent worker executes an upstream fetch per key."""
    with _INFLIGHT_LOCK:
        ev = _INFLIGHT_EVENTS.get(key)
        is_leader = ev is None
        if is_leader:
            ev = threading.Event()
            _INFLIGHT_EVENTS[key] = ev
    if not is_leader:
        ev.wait(timeout=18)
        return None  # Caller checks populated cache or runs fallback cleanly
    try:
        return fn()
    finally:
        with _INFLIGHT_LOCK:
            _INFLIGHT_EVENTS.pop(key, None)
            ev.set()

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/126.0.6478.109 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.6478.122 Mobile Safari/537.36"
]

HASHTAG_CATEGORIES = {
    "reels": {
        "top": ["reels", "reelsinstagram", "reelsvideo", "trendingreels", "viralreels", "reelitfeelit", "explorepage", "explorereels", "foryou", "instareels"],
        "trending": ["reelsviral", "reelslovers", "trendingnow", "viralvideo", "fyp", "firstreel", "reelstrending", "reelsvideoinstagram", "contentcreator", "dailyreels"],
        "niche": ["reelsgrowth", "creators", "reelsforyou", "reelsofinstagram", "reelsedit", "shortvideo", "instavideo", "reelkarofeelkaro", "virals", "trendingposts"]
    },
    "fitness": {
        "top": ["fitness", "gym", "workout", "fitnessmotivation", "fit", "motivation", "bodybuilding", "training", "health", "lifestyle"],
        "trending": ["fitfam", "gymlife", "muscle", "personaltrainer", "exercise", "crossfit", "healthylifestyle", "fitnessjourney", "gymmotivation", "sport"],
        "niche": ["homeworkout", "fitnessgoals", "gains", "legday", "cleanbulk", "shredded", "fitlife", "strengthtraining", "physique", "dailyworkout"]
    },
    "photography": {
        "top": ["photography", "photooftheday", "naturephotography", "travelphotography", "streetphotography", "portraitphotography", "canon", "nikon", "sony", "art"],
        "trending": ["photographer", "photoshoot", "landscape", "picoftheday", "portrait", "visualsoflife", "moodygrams", "artofvisuals", "agameoftones", "lensculture"],
        "niche": ["goldenhour", "streetclassics", "visualambassadors", "citykillerz", "portraitpage", "lensbible", "depthobsessed", "composition", "frame", "gramslayers"]
    },
    "travel": {
        "top": ["travel", "travelphotography", "travelgram", "nature", "wanderlust", "travelblogger", "instatravel", "adventure", "landscape", "trip"],
        "trending": ["explore", "vacation", "holiday", "beautifuldestinations", "travelling", "traveling", "traveler", "tourism", "passionpassport", "traveltheworld"],
        "niche": ["roamtheplanet", "traveladdict", "solotravel", "bucketlist", "earthfocus", "wildernessculture", "hiddenplaces", "travelvibes", "worldtraveler", "voyage"]
    },
    "business": {
        "top": ["business", "entrepreneur", "marketing", "success", "motivation", "money", "mindset", "digitalmarketing", "smallbusiness", "finance"],
        "trending": ["entrepreneurship", "businessowner", "startup", "hustle", "investment", "leadership", "branding", "wealth", "inspiration", "goals"],
        "niche": ["passiveincome", "ecommerce", "financialfreedom", "onlinebusiness", "businessgrowth", "scaleup", "growthmindset", "solopreneur", "b2b", "agency"]
    },
    "food": {
        "top": ["food", "foodporn", "foodie", "instafood", "foodphotography", "delicious", "yummy", "foodstagram", "dinner", "lunch"],
        "trending": ["chef", "foodblogger", "foodlover", "homemade", "tasty", "cooking", "eat", "restaurant", "dessert", "healthyfood"],
        "niche": ["streetfood", "comfortfood", "foodgasm", "recipe", "foodiesofinstagram", "baking", "foodart", "culinary", "mealprep", "homecooking"]
    },
    "fashion": {
        "top": ["fashion", "style", "ootd", "love", "fashionblogger", "fashionista", "streetstyle", "instafashion", "model", "stylish"],
        "trending": ["fashionstyle", "outfitoftheday", "beauty", "dress", "outfit", "mensfashion", "womensfashion", "lookbook", "trendy", "shopping"],
        "niche": ["vintagefashion", "sustainablefashion", "streetwear", "casualstyle", "minimalstyle", "aestheticoutfit", "outfitideas", "chic", "capsulewardrobe", "highfashion"]
    },
    "motivation": {
        "top": ["motivation", "inspiration", "quotes", "mindset", "motivationalquotes", "success", "life", "positivevibes", "goals", "lifestyle"],
        "trending": ["inspirationalquotes", "dailyquotes", "selfcare", "positivity", "selflove", "quoteoftheday", "quote", "believe", "wisdom", "discipline"],
        "niche": ["grindneverstops", "hardworkpaysoff", "growthmindset", "deepquotes", "mentalstrength", "focus", "dreambig", "dailywisdom", "vision", "habits"]
    },
    "tech": {
        "top": ["tech", "technology", "coding", "programmer", "developer", "python", "webdevelopment", "javascript", "softwaredeveloper", "coder"],
        "trending": ["datascience", "artificialintelligence", "machinelearning", "cybersecurity", "computerscience", "techtrends", "innovation", "programminglife", "fullstack", "code"],
        "niche": ["buildinpublic", "learnprogramming", "frontenddeveloper", "devcommunity", "backenddeveloper", "coderslife", "softwareengineering", "techstartup", "webdesign", "developerlife"]
    },
    "beauty": {
        "top": ["beauty", "skincare", "makeup", "skincareroutine", "glowingskin", "selfcare", "naturalbeauty", "cosmetics", "makeuptutorial", "skin"],
        "trending": ["beautycare", "haircare", "beautytips", "antiaging", "cleanbeauty", "mua", "instabeauty", "flawlessskin", "skincareproducts", "esthetician"],
        "niche": ["kbeauty", "glowup", "skincarecommunity", "makeupartist", "beautytrends", "glassskin", "organicskincare", "lipgloss", "hairgoals", "crueltyfreebeauty"]
    }
}

def clean_username(input_str):
    s = input_str.strip()
    s = re.sub(r'https?://(?:www\.)?instagram\.com/(?:stories/)?', '', s)
    s = s.strip('/').split('/')[0].split('?')[0].lstrip('@')
    return s


def extract_profile_url_username(input_str):
    m = re.match(r'^https?://(?:www\.)?instagram\.com/([A-Za-z0-9._]+)/?(?:\?.*)?$', (input_str or '').strip(), re.I)
    if not m:
        return None
    cand = m.group(1).strip('.')
    if cand.lower() in ('p', 'reel', 'reels', 'tv', 'stories', 'share', 'explore', 'accounts', 'direct', 'about', 'legal'):
        return None
    return cand

def generate_hashtag_set(query):
    query_clean = query.lower().strip().lstrip('#')
    match_cat = None
    for k in HASHTAG_CATEGORIES:
        if k in query_clean or query_clean in k:
            match_cat = k
            break

    if match_cat:
        cat_data = HASHTAG_CATEGORIES[match_cat]
        top = [f"#{t}" for t in cat_data["top"]]
        trending = [f"#{t}" for t in cat_data["trending"]]
        niche = [f"#{t}" for t in cat_data["niche"]]
        return {
            "query": query_clean,
            "category": match_cat.title(),
            "top": top,
            "trending": trending,
            "niche": niche,
            "all_30": (top + trending + niche)[:30],
            "count": 30
        }

    # Dynamic algorithmic generation for custom niches
    clean = re.sub(r'[^a-z0-9]', '', query_clean)
    if not clean:
        clean = "viral"

    top = [
        f"#{clean}", f"#{clean}life", f"#{clean}love", f"#{clean}daily", f"#{clean}gram",
        f"#insta{clean}", f"#{clean}oftheday", f"#{clean}addict", f"#{clean}lovers", f"#bestof{clean}"
    ]
    trending = [
        f"#{clean}trend", f"#{clean}viral", f"#{clean}world", f"#{clean}community", f"#{clean}style",
        f"#{clean}inspiration", f"#{clean}goals", f"#{clean}tips", f"#{clean}creator", f"#{clean}challenge"
    ]
    niche = [
        f"#{clean}growth", f"#{clean}hub", f"#{clean}club", f"#{clean}guide", f"#{clean}feed",
        f"#{clean}focus", f"#{clean}page", f"#{clean}corner", f"#{clean}vibes", f"#{clean}experience"
    ]
    return {
        "query": query_clean,
        "category": "Custom Niche",
        "top": top,
        "trending": trending,
        "niche": niche,
        "all_30": (top + trending + niche)[:30],
        "count": 30
    }

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if 'health' in qs:
            kv_url, _ = _kv_config()
            self.send_json(200, {
                'success': True,
                'scaling': {
                    'upstash_redis': bool(kv_url),
                    'ig_session_pool_count': len(_get_ig_cookies()),
                    'rapidapi_configured': bool((os.environ.get('RAPIDAPI_KEY') or '').strip()),
                    'rotating_proxy_count': len(http_client.get_proxy_pool()),
                    'ssr_embed_enabled': True,
                    'indown_fallback_enabled': True,
                }
            })
            return
        self.send_json(405, {'success': False, 'message': 'Use POST /api/extract with JSON body {url, type}.'})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Requested-With')
        self.end_headers()

    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length)

        try:
            payload = json.loads(post_data.decode('utf-8'))
        except Exception:
            payload = {}

        target_url = payload.get('url', '').strip()
        requested_mode = payload.get('type', 'auto').strip().lower()
        force_refresh = bool(payload.get('refresh'))

        if not target_url:
            self.send_json(400, {'success': False, 'message': 'Please provide an Instagram URL, username, or keyword.'})
            return

        now = time.time()
        ua = random.choice(USER_AGENTS)

        # ------------------------------------------------------------------
        # MODE 1: HASHTAG GENERATOR
        # ------------------------------------------------------------------
        if requested_mode == 'hashtag':
            tags = generate_hashtag_set(target_url)
            self.send_json(200, {
                'success': True,
                'mode': 'hashtag',
                'data': tags
            })
            return

        # ------------------------------------------------------------------
        # MODE 2: FULL PROFILE VIEWER / INSPECTOR
        # ------------------------------------------------------------------
        if requested_mode == 'profile':
            self._serve_profile(clean_username(target_url), now, ua)
            return

        # ------------------------------------------------------------------
        # MODE 3: PROFILE PICTURE (HD DP) EXTRACTION
        # ------------------------------------------------------------------
        if requested_mode == 'dp':
            username = clean_username(target_url)
            cache_key = f"dp_{username}"
            cached_dp = _cache_get(cache_key, now)
            if cached_dp:
                self.send_json(200, {'success': True, 'mode': 'dp', 'data': cached_dp['data']})
                return
            cached_prof = _cache_get(f"profile_{username}", now)
            if cached_prof and cached_prof.get('data', {}).get('direct_dp_url'):
                pd = cached_prof['data']
                dp_payload = {'username': f'@{username}', 'title': f"{pd.get('full_name') or username} - Full HD Profile Picture", 'dp_url': pd['direct_dp_url'], 'thumbnail': pd.get('thumbnail'), 'download_url': pd.get('dp_url'), 'type': 'dp'}
                _cache_set(cache_key, {'data': dp_payload, 'timestamp': now})
                self.send_json(200, {'success': True, 'mode': 'dp', 'data': dp_payload})
                return

            dp_data = self.extract_dp(username, ua)
            if dp_data:
                _cache_set(cache_key, {'data': dp_data, 'timestamp': now})
                self.send_json(200, {'success': True, 'mode': 'dp', 'data': dp_data})
            else:
                self.send_json(422, {
                    'success': False,
                    'message': f'Could not find profile for @{username}. Please verify the username.'
                })
            return

        # ------------------------------------------------------------------
        # MODE 4: ANONYMOUS STORY & HIGHLIGHTS VIEWER EXTRACTION
        # ------------------------------------------------------------------
        if 'instagram.com/stories/highlights/' in target_url:
            hl_m = re.search(r'instagram\.com/stories/highlights/([0-9]+)', target_url)
            hl_id = hl_m.group(1) if hl_m else target_url
            cache_key = f"hl_{hl_id}"
            cached_hl = _cache_get(cache_key, now)
            if cached_hl:
                self.send_json(200, {'success': True, 'mode': 'stories', 'data': cached_hl['data']})
                return
            hl_data = self.extract_highlights(target_url, hl_id, ua)
            if hl_data and hl_data.get('stories'):
                _cache_set(cache_key, {'data': hl_data, 'timestamp': now})
                self.send_json(200, {'success': True, 'mode': 'stories', 'data': hl_data})
            else:
                self.send_json(422, {'success': False, 'message': 'Could not load highlight items. Ensure the Highlight link is public.'})
            return

        if requested_mode == 'story' or 'instagram.com/stories/' in target_url:
            username = clean_username(target_url)
            cache_key = f"story_{username}"
            cached_st = None if force_refresh else _cache_get(cache_key, now)
            if cached_st:
                self.send_json(200, {'success': True, 'mode': 'stories', 'data': cached_st['data']})
                return
            if not force_refresh:
                cached_prof = _cache_get(f"profile_{username}", now)
                if cached_prof and cached_prof.get('data', {}).get('stories'):
                    st_list = cached_prof['data']['stories']
                    st_payload = {'username': f'@{username}', 'count': len(st_list), 'stories': st_list, 'type': 'stories'}
                    _cache_set(cache_key, {'data': st_payload, 'timestamp': now})
                    self.send_json(200, {'success': True, 'mode': 'stories', 'data': st_payload})
                    return

            def _fetch_st():
                sd = self.extract_stories(username, ua)
                if sd and sd.get('type') == 'stories' and sd.get('stories'):
                    _cache_set(cache_key, {'data': sd, 'timestamp': now})
                return sd

            story_data = _with_coalesce(cache_key, _fetch_st)
            if story_data is None:
                cached_st = _cache_get(cache_key, now)
                story_data = cached_st['data'] if cached_st else self.extract_stories(username, ua)
            if story_data:
                if story_data.get('_rate_limited'):
                    self.send_json(429, {
                        'success': False,
                        'message': 'Upstream story extractor reached its hourly request quota (20 req/hr per server IP). Please wait briefly for cooldown and retry.'
                    })
                elif story_data.get('type') == 'stories_private':
                    self.send_json(200, {'success': True, 'mode': 'stories_private', 'data': story_data})
                elif story_data.get('type') == 'stories_empty':
                    self.send_json(200, {'success': True, 'mode': 'stories_empty', 'data': story_data})
                else:
                    _cache_set(cache_key, {'data': story_data, 'timestamp': now})
                    self.send_json(200, {'success': True, 'mode': 'stories', 'data': story_data})
            else:
                self.send_json(422, {
                    'success': False,
                    'message': f'Could not retrieve stories for @{username}. Post or profile might be restricted.'
                })
            return

        # ------------------------------------------------------------------
        # MODE 5: POSTS / PHOTOS EXTRACTION
        # ------------------------------------------------------------------
        if requested_mode in ['post', 'posts']:
            # If user provided a username on the Posts tab, load profile with posts focus
            if not target_url.startswith('http') or re.match(r'^@?[a-zA-Z0-9._]+$', target_url):
                self._serve_profile(clean_username(target_url), now, ua, active_tab='posts')
                return

        # ------------------------------------------------------------------
        # MODE 6: VIDEO / REEL / POST LINK EXTRACTION (DEFAULT)
        # ------------------------------------------------------------------
        match = re.search(r'instagram\.com/(?:p|reel|reels|tv|share/(?:p|reel))/([A-Za-z0-9_-]+)', target_url)
        if not match:
            prof_u = extract_profile_url_username(target_url)
            if prof_u:
                self._serve_profile(prof_u, now, ua)
                return
            # If the user typed a username without choosing DP or Story tab, auto-detect as Profile Inspector
            if not target_url.startswith('http') or re.match(r'^@?[a-zA-Z0-9._]+$', target_url):
                self._serve_profile(clean_username(target_url), now, ua)
                return

            self.send_json(422, {'success': False, 'message': 'Invalid Instagram post, reel, or photo link.'})
            return

        shortcode = match.group(1)

        # Check bounded LRU cache
        cached_item = _cache_get(shortcode, now)
        if cached_item:
            self.send_json(200, {
                'success': True,
                'mode': cached_item.get('mode', 'video'),
                'data': cached_item['data'],
                'driver': 'InstaVista Turbo Cache (Edge Optimized)'
            })
            return

        extracted = _with_coalesce(f"sc:{shortcode}", lambda: self.extract_instagram(target_url, shortcode, ua))
        if extracted is None:
            cached_item = _cache_get(shortcode, now)
            if cached_item:
                self.send_json(200, {
                    'success': True,
                    'mode': cached_item.get('mode', 'video'),
                    'data': cached_item['data'],
                    'driver': 'InstaVista Turbo Cache (Edge Optimized)'
                })
                return
            extracted = self.extract_instagram(target_url, shortcode, ua)

        if extracted and extracted.get('_video_unavailable'):
            msg = (
                'Upstream video extractor reached its hourly request quota (20 req/hr per server IP). Please retry after the hourly cooldown.'
                if extracted.get('_rate_limited')
                else 'Could not extract video stream for this Reel. Ensure the Reel is public and try again shortly.'
            )
            self.send_json(422, {'success': False, 'message': msg})
            return

        if not extracted or (not extracted.get('video_url') and not extracted.get('photo_url')):
            self.send_json(422, {
                'success': False,
                'message': 'Could not extract post. Post might be private or temporarily restricted by Instagram.'
            })
            return

        media_mode = extracted.get('media_mode', 'video')

        if media_mode == 'video' and extracted.get('video_url'):
            direct_video_url = extracted['video_url']
            encoded_cdn = base64.b64encode(direct_video_url.encode('utf-8')).decode('utf-8')
            proxy_download = f"api/download.php?v={urllib.parse.quote(encoded_cdn)}&title=instagram_video"

            raw_thumbnail = extracted.get('thumbnail')
            if raw_thumbnail and raw_thumbnail.startswith('http'):
                extracted['thumbnail_raw'] = raw_thumbnail
                extracted['thumbnail_proxy'] = f"api/image_proxy.php?url={urllib.parse.quote(raw_thumbnail)}"
                extracted['thumbnail'] = extracted['thumbnail_proxy']

            extracted['download_stream_url'] = proxy_download
            extracted['direct_download_url'] = direct_video_url
            for fmt in extracted.get('formats', []):
                fmt['download_url'] = f"{proxy_download}&type={fmt['type']}"
                fmt['direct_url'] = direct_video_url
        else:
            # Photo / Post Mode
            direct_photo_url = extracted.get('photo_url') or extracted.get('thumbnail')
            if direct_photo_url and direct_photo_url.startswith('http'):
                encoded_pic = base64.b64encode(direct_photo_url.encode('utf-8')).decode('utf-8')
                proxy_photo_dl = f"api/download.php?v={urllib.parse.quote(encoded_pic)}&type=photo&title=instagram_photo"
                extracted['thumbnail_raw'] = direct_photo_url
                extracted['thumbnail_proxy'] = f"api/image_proxy.php?url={urllib.parse.quote(direct_photo_url)}"
                extracted['thumbnail'] = extracted['thumbnail_proxy']
                extracted['photo_url'] = direct_photo_url
                extracted['download_stream_url'] = proxy_photo_dl
                extracted['direct_download_url'] = direct_photo_url

        # Store in bounded Cache
        _cache_set(shortcode, {
            'data': extracted,
            'mode': media_mode,
            'timestamp': now
        })

        self.send_json(200, {
            'success': True,
            'mode': media_mode,
            'data': extracted,
            'driver': 'InstaVista High-Speed Multi-Engine'
        })

    @staticmethod
    def _should_cache_profile(pd):
        if not pd or not pd.get('direct_dp_url') or pd.get('stories_rate_limited'):
            return False
        if pd.get('has_public_story') is True and not pd.get('stories'):
            return False
        return True

    def _serve_profile(self, username, now, ua, active_tab=None):
        cache_key = f"profile_{username}"
        cached_p = _cache_get(cache_key, now)
        if cached_p:
            resp = {'success': True, 'mode': 'profile', 'data': cached_p['data']}
            if active_tab:
                resp['active_tab'] = active_tab
            self.send_json(200, resp)
            return

        def _fetch():
            pd = self.extract_profile(username, ua)
            if self._should_cache_profile(pd):
                _cache_set(cache_key, {'data': pd, 'timestamp': now})
            return pd

        profile_data = _with_coalesce(cache_key, _fetch)
        if profile_data is None:
            cached_p = _cache_get(cache_key, now)
            profile_data = cached_p['data'] if cached_p else self.extract_profile(username, ua)
            if self._should_cache_profile(profile_data):
                _cache_set(cache_key, {'data': profile_data, 'timestamp': now})

        if profile_data:
            resp = {'success': True, 'mode': 'profile', 'data': profile_data}
            if active_tab:
                resp['active_tab'] = active_tab
            self.send_json(200, resp)
        else:
            self.send_json(422, {
                'success': False,
                'message': f'Could not find profile for @{username}. Please verify the username.'
            })

    def send_json(self, status_code, data):
        body = json.dumps(data).encode('utf-8')
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Requested-With')
        self.end_headers()
        self.wfile.write(body)

    # ----------------------------------------------------------------------
    # HELPERS: FORMAT COUNTS & DEDUPLICATE STORY/HIGHLIGHT LINKS
    # ----------------------------------------------------------------------
    @staticmethod
    def _parse_human_count(val):
        s = str(val or '').replace(',', '').strip().upper()
        if not s:
            return None
        mult = 1
        if s.endswith('B'):
            mult = 1_000_000_000
            s = s[:-1]
        elif s.endswith('M'):
            mult = 1_000_000
            s = s[:-1]
        elif s.endswith('K'):
            mult = 1_000
            s = s[:-1]
        try:
            return int(float(s) * mult)
        except Exception:
            return None

    @staticmethod
    def _format_count(val):
        if val is None or val == '':
            return None
        try:
            n = int(str(val).replace(',', '').strip())
        except Exception:
            return None
        if n < 0:
            return None
        if n == 0:
            return "0"
        if n >= 1_000_000:
            return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
        if n >= 10_000:
            return f"{n / 1_000:.1f}K".replace(".0K", "K")
        return f"{n:,}"

    @staticmethod
    def _fetch_ig_public_meta(username, sess):
        """Fetch real public Followers/Following/Posts counts, display name, and avatar fallback from Instagram OpenGraph."""
        try:
            r = sess.get(
                f"https://www.instagram.com/{urllib.parse.quote(username)}/",
                headers={
                    'User-Agent': 'facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)',
                    'Accept-Language': 'en-US,en;q=0.9',
                },
                timeout=6,
            )
            if r.status_code != 200 or 'og:description' not in r.text:
                return None
            out = {}
            metas = {}
            for k, v in re.findall(r'<meta[^>]+(?:property|name)="([^"]+)"[^>]+content="([^"]*)"', r.text):
                if k in ('og:title', 'og:description', 'og:image'):
                    metas[k] = html.unescape(v).strip()
            og_img = metas.get('og:image') or ''
            if og_img.startswith('https://'):
                out['dp_url'] = og_img
            og_title = metas.get('og:title') or ''
            m_name = re.match(r'^(.*?)\s*\(@[^)]+\)', og_title)
            if m_name and m_name.group(1).strip():
                out['full_name'] = m_name.group(1).strip()
            og_desc = metas.get('og:description') or ''
            m_counts = re.search(
                r'([0-9.,KMBkmb]+)\s+Followers,\s+([0-9.,KMBkmb]+)\s+Following,\s+([0-9.,KMBkmb]+)\s+Posts',
                og_desc,
                re.I,
            )
            if m_counts:
                out['followers_count'] = handler._parse_human_count(m_counts.group(1))
                out['following_count'] = handler._parse_human_count(m_counts.group(2))
                out['posts_count'] = handler._parse_human_count(m_counts.group(3))
            return out
        except Exception:
            return None

    @staticmethod
    def _extract_context_json(html_text):
        """Decode Instagram SSR embed contextJSON blob cleanly via json.JSONDecoder.raw_decode."""
        idx = (html_text or '').find('"contextJSON":')
        if idx == -1:
            return None
        try:
            raw_str, _ = json.JSONDecoder().raw_decode(html_text, idx + len('"contextJSON":'))
            return json.loads(raw_str)
        except Exception:
            return None

    @staticmethod
    def _fetch_ig_profile_ssr(username, sess):
        """Fetch real public profile stats, avatar, story presence, posts & reels from /<username>/embed/."""
        try:
            proxies = http_client.get_rotating_proxies()
            r = sess.get(
                f"https://www.instagram.com/{urllib.parse.quote(username)}/embed/",
                headers={'User-Agent': SSR_UA},
                proxies=proxies,
                timeout=9,
            )
            if r.status_code != 200:
                return None
            blob = handler._extract_context_json(r.text)
            ctx = (blob or {}).get('context') if isinstance(blob, dict) else None
            if not isinstance(ctx, dict):
                return None
            posts = []
            reels = []
            for entry in (ctx.get('graphql_media') or [])[:12]:
                sd = (entry.get('shortcode_media') if isinstance(entry, dict) else None) or entry
                if not isinstance(sd, dict) or not sd.get('shortcode'):
                    continue
                sc = sd['shortcode']
                is_vid = bool(sd.get('is_video'))
                thumb = sd.get('display_url') or sd.get('thumbnail_src') or ''
                cap_edges = (sd.get('edge_media_to_caption') or {}).get('edges') or []
                cap = ((cap_edges[0].get('node') or {}).get('text') or '') if cap_edges else ''
                likes_val = ((sd.get('edge_liked_by') or sd.get('edge_media_preview_like') or {})).get('count')
                comm_val = (sd.get('edge_media_to_comment') or {}).get('count')
                views_val = sd.get('video_view_count')
                proxy_thumb = f"api/image_proxy.php?url={urllib.parse.quote(thumb)}" if thumb else ''
                dl_photo = ''
                if not is_vid and thumb.startswith('https://'):
                    b64_p = base64.b64encode(thumb.encode('utf-8')).decode('utf-8')
                    dl_photo = f"api/download.php?v={urllib.parse.quote(b64_p)}&type=photo&title={urllib.parse.quote(username)}_{sc}"
                item = {
                    'id': sc,
                    'shortcode': sc,
                    'is_video': is_vid,
                    'needs_extract': is_vid,
                    'thumbnail': proxy_thumb,
                    'thumbnail_raw': thumb,
                    'video_url': '',
                    'download_url': dl_photo or '#',
                    'caption': cap[:140],
                    'likes': handler._format_count(likes_val) or '0',
                    'comments': handler._format_count(comm_val) or '0',
                    'views': handler._format_count(views_val) or '-',
                    'permalink': f"https://www.instagram.com/{'reel' if is_vid else 'p'}/{sc}/",
                }
                if is_vid:
                    reels.append(item)
                else:
                    posts.append(item)
            dp_cand = ctx.get('profile_pic_url') or ''
            return {
                'owner_id': str(ctx.get('owner_id') or ''),
                'full_name': (ctx.get('full_name') or '').strip(),
                'is_verified': bool(ctx.get('is_verified') or ctx.get('verified')),
                'followers_count': ctx.get('followers_count'),
                'posts_count': ctx.get('posts_count'),
                'has_public_story': ctx.get('has_public_story'),
                'dp_url': dp_cand if dp_cand.startswith('https://') else None,
                'posts': posts,
                'reels': reels,
            }
        except Exception:
            return None

    @staticmethod
    def _fetch_ig_post_ssr(shortcode, sess):
        """Fetch public post/reel metadata & full-res photo via /p/<shortcode>/embed/captioned/."""
        try:
            proxies = http_client.get_rotating_proxies()
            r = sess.get(
                f"https://www.instagram.com/p/{urllib.parse.quote(shortcode)}/embed/captioned/",
                headers={'User-Agent': SSR_UA},
                proxies=proxies,
                timeout=8,
            )
            if r.status_code != 200:
                return None
            blob = handler._extract_context_json(r.text)
            sm = ((blob or {}).get('gql_data') or {}).get('shortcode_media') if isinstance(blob, dict) else None
            if not isinstance(sm, dict):
                return None
            owner = sm.get('owner') or {}
            cap_edges = (sm.get('edge_media_to_caption') or {}).get('edges') or []
            cap = ((cap_edges[0].get('node') or {}).get('text') or '') if cap_edges else ''
            return {
                'media_id': str(sm.get('id') or ''),
                'author': ('@' + owner['username'].lstrip('@')) if owner.get('username') else '',
                'title': cap or '',
                'thumbnail': sm.get('display_url') or sm.get('thumbnail_src') or '',
                'is_video': bool(sm.get('is_video')),
                'video_url': sm.get('video_url') or '',
            }
        except Exception:
            return None

    @staticmethod
    def _rapidapi_get(path, params=None):
        """Optional commercial RapidAPI relay for 200k+/mo Vercel production workloads."""
        key = (os.environ.get('RAPIDAPI_KEY') or '').strip()
        if not key:
            return None
        host = (os.environ.get('RAPIDAPI_HOST') or 'instagram-scraper-api2.p.rapidapi.com').strip()
        sess = http_client.get_http_session()
        try:
            r = sess.get(
                f"https://{host}{path}",
                params=params or {},
                headers={'x-rapidapi-key': key, 'x-rapidapi-host': host},
                timeout=12,
            )
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        return None

    @staticmethod
    def _extract_ig_session_stories(reel_id, username_label, sess, ua):
        """Fetch live 24h stories or Highlight slides via healthy IG session cookie."""
        cookie = _acquire_ig_cookie()
        if not cookie:
            return None
        try:
            r = sess.get(
                f"https://www.instagram.com/api/v1/feed/reels_media/?reel_ids={urllib.parse.quote(str(reel_id))}",
                headers={'User-Agent': ua, 'X-IG-App-ID': '936619743392459', 'Cookie': cookie},
                proxies=http_client.get_rotating_proxies(),
                timeout=10,
            )
            if r.status_code in (401, 403, 429) or 'challenge_required' in (r.text or ''):
                _cooldown_ig_cookie(cookie)
                return None
            if r.status_code != 200:
                return None
            reels_map = (r.json() or {}).get('reels') or {}
            reel_obj = reels_map.get(str(reel_id)) or (next(iter(reels_map.values()), None) if reels_map else None)
            raw_items = (reel_obj or {}).get('items') or []
            links = []
            for it in raw_items:
                vids = it.get('video_versions') or []
                imgs = ((it.get('image_versions2') or {}).get('candidates') or [])
                if vids and vids[0].get('url'):
                    links.append(vids[0]['url'])
                elif imgs and imgs[0].get('url'):
                    links.append(imgs[0]['url'])
            if links:
                items = handler._normalize_media_items(links, username_label)
                return {'username': f'@{username_label}', 'count': len(items), 'stories': items, 'type': 'stories'}
            return {'username': f'@{username_label}', 'count': 0, 'message': f'No active items found.', 'type': 'stories_empty'}
        except Exception:
            return None

    @staticmethod
    def _indown_post(sess, page_url, link_val, ua, timeout=14):
        """Fetch hidden CSRF/referer/locale form inputs from Indown and submit cleanly with unproxied circuit breaker."""
        global _INDOWN_COOLDOWN_UNTIL
        proxies = http_client.get_rotating_proxies()
        if not proxies:
            with _INDOWN_CB_LOCK:
                if time.time() < _INDOWN_COOLDOWN_UNTIL:
                    return None, True
        try:
            r = sess.get(page_url, headers={'User-Agent': ua}, proxies=proxies, timeout=8)
            m_form = re.search(r'<form[^>]*id="downloadForm"[\s\S]*?</form>', r.text, re.I)
            data = {'x': 'x', 'link': link_val}
            if m_form:
                for inp in re.findall(r'<input[^>]+>', m_form.group(0)):
                    nm = re.search(r'name="([^"]+)"', inp)
                    vl = re.search(r'value="([^"]*)"', inp)
                    if nm and nm.group(1) != 'link':
                        data[nm.group(1)] = vl.group(1) if vl else ''
            else:
                m_tok = re.search(r'name="_token"\s*value="([^"]+)"', r.text)
                if not m_tok:
                    return None, False
                data['_token'] = m_tok.group(1)
                data['referer'] = r.url
                data['locale'] = 'en'
            if '_token' not in data:
                return None, False
            res = sess.post(
                'https://indown.io/download',
                data=data,
                cookies=r.cookies,
                headers={'User-Agent': ua, 'Referer': r.url, 'Origin': 'https://indown.io'},
                proxies=proxies,
                timeout=timeout,
            )
            txt = res.text or ''
            is_throttled = ('Too many requests' in txt)
            if is_throttled and not proxies:
                with _INDOWN_CB_LOCK:
                    _INDOWN_COOLDOWN_UNTIL = time.time() + 120
            return txt, is_throttled
        except Exception:
            return None, False

    @staticmethod
    def _unwrap_cdn_url(url):
        clean = (url or '').replace('&amp;', '&').strip()
        if 'indown.io/fetch' in clean:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(clean).query)
            inner = (qs.get('url') or [''])[0]
            if inner:
                return inner
        return clean

    @staticmethod
    def _normalize_media_items(raw_links, username_label, prefix_dl=True):
        items = []
        seen_keys = set()
        for raw in raw_links or []:
            cdn_url = handler._unwrap_cdn_url(raw)
            if not cdn_url.startswith('https://'):
                continue
            parsed = urllib.parse.urlparse(cdn_url)
            asset_key = parsed.path.rstrip('/').rsplit('/', 1)[-1] or cdn_url
            if asset_key in seen_keys:
                continue
            seen_keys.add(asset_key)
            is_vid = '.mp4' in parsed.path.lower() or 'video_dash' in cdn_url.lower()
            idx = len(items) + 1
            b64 = base64.b64encode(cdn_url.encode('utf-8')).decode('utf-8')
            media_type = 'video' if is_vid else 'photo'
            dl_proxy = f"api/download.php?v={urllib.parse.quote(b64)}&type={media_type}&title={urllib.parse.quote(username_label)}_story_{idx}"
            items.append({
                'type': 'video' if is_vid else 'image',
                'url': cdn_url,
                'direct_url': cdn_url,
                'download_url': dl_proxy if prefix_dl else cdn_url,
                'preview_proxy': f"{dl_proxy}&inline=1" if is_vid else f"api/image_proxy.php?url={urllib.parse.quote(cdn_url, safe='')}",
            })
        return items

    # ----------------------------------------------------------------------
    # EXTRACTOR: FULL PROFILE INSPECTOR
    # ----------------------------------------------------------------------
    @staticmethod
    def _build_session_item(media_node, username, prefer_reel=False):
        sc = media_node.get('code') or media_node.get('shortcode') or ''
        if not sc:
            return None
        vids = media_node.get('video_versions') or []
        vid = vids[0].get('url', '') if vids else (media_node.get('video_url') or '')
        cands = ((media_node.get('image_versions2') or {}).get('candidates') or [])
        thumb = (cands[0].get('url', '') if cands else '') or media_node.get('display_url') or media_node.get('thumbnail_src') or ''
        cap_obj = media_node.get('caption')
        cap = (cap_obj.get('text') if isinstance(cap_obj, dict) else '') or ''
        if not cap:
            cap_edges = (media_node.get('edge_media_to_caption') or {}).get('edges') or []
            cap = ((cap_edges[0].get('node') or {}).get('text') or '') if cap_edges else ''
        is_vid = bool(vid or media_node.get('is_video') or media_node.get('media_type') == 2 or prefer_reel)
        b64_dl = base64.b64encode((vid or thumb).encode('utf-8')).decode('utf-8') if (vid or thumb) else ''
        return {
            'id': sc,
            'shortcode': sc,
            'is_video': is_vid,
            'needs_extract': bool(is_vid and not vid),
            'thumbnail': f"api/image_proxy.php?url={urllib.parse.quote(thumb)}" if thumb else '',
            'thumbnail_raw': thumb,
            'video_url': vid,
            'download_url': f"api/download.php?v={urllib.parse.quote(b64_dl)}&type={'video' if vid else 'photo'}&title={urllib.parse.quote(username)}_{sc}" if b64_dl else '#',
            'caption': cap[:140],
            'likes': handler._format_count(media_node.get('like_count') if 'like_count' in media_node else (media_node.get('edge_liked_by') or {}).get('count')) or '0',
            'comments': handler._format_count(media_node.get('comment_count') if 'comment_count' in media_node else (media_node.get('edge_media_to_comment') or {}).get('count')) or '0',
            'views': handler._format_count(media_node.get('play_count') or media_node.get('view_count') or media_node.get('video_view_count')) or '-',
            'permalink': f"https://www.instagram.com/{'reel' if is_vid else 'p'}/{sc}/",
        }

    def _rapidapi_extract_profile(self, username):
        info = self._rapidapi_get('/v1/info', {'username_or_id_or_url': username})
        u = (info or {}).get('data') if isinstance(info, dict) else None
        if not isinstance(u, dict) or not (u.get('username') or u.get('id')):
            return None
        uid = str(u.get('id') or '')
        posts, reels, highlights, stories = [], [], [], []
        posts_raw = self._rapidapi_get('/v1/posts', {'username_or_id_or_url': username})
        for it in (((posts_raw or {}).get('data') or {}).get('items') or [])[:12]:
            built = self._build_session_item(it, username)
            if built:
                (reels if built['is_video'] else posts).append(built)
        reels_raw = self._rapidapi_get('/v1/reels', {'username_or_id_or_url': username})
        seen_r = {r['shortcode'] for r in reels}
        for it in (((reels_raw or {}).get('data') or {}).get('items') or [])[:12]:
            built = self._build_session_item(it, username, prefer_reel=True)
            if built and built['shortcode'] not in seen_r:
                reels.append(built)
                seen_r.add(built['shortcode'])
        hl_raw = self._rapidapi_get('/v1/highlights', {'username_or_id_or_url': username})
        for tr in (((hl_raw or {}).get('data') or {}).get('items') or [])[:12]:
            hid = str(tr.get('id') or '').replace('highlight:', '')
            cov = ((tr.get('cover_media') or {}).get('cropped_image_version') or {}).get('url') or ''
            if hid:
                highlights.append({
                    'id': hid,
                    'title': tr.get('title') or 'Highlight',
                    'cover': f"api/image_proxy.php?url={urllib.parse.quote(cov, safe='')}" if cov else 'assets/images/favicon.svg',
                    'count': tr.get('media_count') or '',
                    'url': f"https://www.instagram.com/stories/highlights/{hid}/",
                })
        st_res = self._rapidapi_extract_stories(username)
        if st_res and st_res.get('stories'):
            stories = st_res['stories']
        dp = u.get('hd_profile_pic_url_info', {}).get('url') or u.get('profile_pic_url_hd') or u.get('profile_pic_url') or ''
        return {
            'owner_id': uid,
            'full_name': u.get('full_name') or '',
            'biography': u.get('biography') or '',
            'is_private': bool(u.get('is_private')),
            'is_verified': bool(u.get('is_verified')),
            'dp_url': dp,
            'followers_count': u.get('follower_count'),
            'following_count': u.get('following_count'),
            'posts_count': u.get('media_count'),
            'posts': posts,
            'reels': reels,
            'highlights': highlights,
            'stories': stories,
        }

    def _rapidapi_extract_stories(self, username):
        raw = self._rapidapi_get('/v1/stories', {'username_or_id_or_url': username})
        items_raw = ((raw or {}).get('data') or {}).get('items') if isinstance(raw, dict) else None
        if items_raw is None:
            return None
        links = []
        for it in items_raw:
            vids = it.get('video_versions') or []
            cands = ((it.get('image_versions2') or {}).get('candidates') or [])
            if vids and vids[0].get('url'):
                links.append(vids[0]['url'])
            elif cands and cands[0].get('url'):
                links.append(cands[0]['url'])
        if links:
            items = self._normalize_media_items(links, username)
            return {'username': f'@{username}', 'count': len(items), 'stories': items, 'type': 'stories'}
        return {'username': f'@{username}', 'count': 0, 'message': f'No active stories found for @{username}.', 'type': 'stories_empty'}

    def _rapidapi_extract_highlights(self, highlight_url_or_id, hl_id):
        raw = self._rapidapi_get('/v1/highlight_info', {'highlight_id': f'highlight:{hl_id}' if not str(hl_id).startswith('highlight:') else hl_id})
        items_raw = ((raw or {}).get('data') or {}).get('items') if isinstance(raw, dict) else None
        if not items_raw:
            return None
        links = []
        for it in items_raw:
            vids = it.get('video_versions') or []
            cands = ((it.get('image_versions2') or {}).get('candidates') or [])
            if vids and vids[0].get('url'):
                links.append(vids[0]['url'])
            elif cands and cands[0].get('url'):
                links.append(cands[0]['url'])
        items = self._normalize_media_items(links, f"highlight_{hl_id}")
        return {'username': f'Highlight #{hl_id}', 'count': len(items), 'stories': items, 'type': 'stories'} if items else None

    def extract_profile(self, username, ua):
        sess = http_client.get_http_session()
        dp_url = None
        full_name = ''
        biography = ''
        is_private = False
        is_verified = False
        followers_count = None
        following_count = None
        posts_count = None
        owner_id = ''
        has_public_story = None
        posts = []
        reels = []
        highlights = []
        active_stories = []
        feed_requires_login = True

        # Tier 1: Native Instagram SSR Embed FIRST (Zero Auth, Zero Cookie/Indown Quota -> saves 2x-4x cookie budget!)
        ssr = self._fetch_ig_profile_ssr(username, sess)
        if ssr:
            owner_id = ssr.get('owner_id', '')
            full_name = ssr.get('full_name', '')
            is_verified = bool(ssr.get('is_verified'))
            if ssr.get('followers_count') is not None:
                followers_count = ssr['followers_count']
            if ssr.get('posts_count') is not None:
                posts_count = ssr['posts_count']
            if ssr.get('has_public_story') is not None:
                has_public_story = bool(ssr['has_public_story'])
            if ssr.get('dp_url'):
                dp_url = ssr['dp_url']
            posts = ssr.get('posts') or []
            reels = ssr.get('reels') or []
            if posts or reels:
                feed_requires_login = False

        # Tier 2: Optional Instagram Session Pool (ONLY fetches heavy endpoints if SSR lacked timeline, plus Highlights & Stories)
        ig_cookie = _acquire_ig_cookie()
        if ig_cookie:
            try:
                proxies = http_client.get_rotating_proxies()
                need_web_info = not owner_id or (not posts and not reels)
                if need_web_info:
                    api_url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={urllib.parse.quote(username)}"
                    ig_res = sess.get(api_url, headers={
                        'User-Agent': ua,
                        'X-IG-App-ID': '936619743392459',
                        'Cookie': ig_cookie,
                    }, proxies=proxies, timeout=10)
                    if ig_res.status_code in (401, 403, 429) or 'challenge_required' in (ig_res.text or ''):
                        _cooldown_ig_cookie(ig_cookie)
                    elif ig_res.status_code == 200 and '"user"' in ig_res.text:
                        user = ig_res.json().get('data', {}).get('user') or {}
                        if user:
                            feed_requires_login = False
                            owner_id = owner_id or str(user.get('id') or '')
                            full_name = user.get('full_name') or full_name
                            biography = user.get('biography') or ''
                            is_private = bool(user.get('is_private'))
                            is_verified = is_verified or bool(user.get('is_verified'))
                            dp_url = user.get('profile_pic_url_hd') or user.get('profile_pic_url') or dp_url
                            followers_count = (user.get('edge_followed_by') or {}).get('count') if followers_count is None else followers_count
                            following_count = (user.get('edge_follow') or {}).get('count')
                            tl = user.get('edge_owner_to_timeline_media') or {}
                            posts_count = tl.get('count') if posts_count is None else posts_count
                            for edge in (tl.get('edges') or [])[:12]:
                                built = self._build_session_item(edge.get('node') or {}, username)
                                if built:
                                    (reels if built['is_video'] else posts).append(built)
                if owner_id and not is_private:
                    # Only fetch Highlights Tray (cached 30m!) and Stories (ONLY when has_public_story != False)
                    cached_tr = _cache_get(f"hl_tray_{owner_id}")
                    if cached_tr and cached_tr.get('tray') is not None:
                        highlights = cached_tr['tray']
                    else:
                        try:
                            hl_res = sess.get(f"https://www.instagram.com/api/v1/highlights/{owner_id}/highlights_tray/", headers={
                                'User-Agent': ua, 'X-IG-App-ID': '936619743392459', 'Cookie': ig_cookie,
                            }, proxies=proxies, timeout=8)
                            if hl_res.status_code in (401, 403, 429):
                                _cooldown_ig_cookie(ig_cookie)
                            elif hl_res.status_code == 200:
                                for tray in (hl_res.json().get('tray') or [])[:12]:
                                    cov = ((tray.get('cover_media') or {}).get('cropped_image_version') or {}).get('url') or ''
                                    hid = str(tray.get('id') or '').replace('highlight:', '')
                                    if hid:
                                        highlights.append({
                                            'id': hid,
                                            'title': tray.get('title') or 'Highlight',
                                            'cover': f"api/image_proxy.php?url={urllib.parse.quote(cov, safe='')}" if cov else 'assets/images/favicon.svg',
                                            'count': tray.get('media_count') or '',
                                            'url': f"https://www.instagram.com/stories/highlights/{hid}/",
                                        })
                                _cache_set(f"hl_tray_{owner_id}", {'tray': highlights, 'timestamp': time.time()})
                        except Exception:
                            pass
                    if has_public_story is not False and not _cache_get(f"story_{username}"):
                        st_direct = self._extract_ig_session_stories(owner_id, username, sess, ua)
                        if st_direct and st_direct.get('stories'):
                            active_stories = st_direct['stories']
                            _cache_set(f"story_{username}", {'data': st_direct, 'timestamp': time.time()})
            except Exception:
                pass

        # Tier 3: Optional Commercial RapidAPI Provider (200k+/mo Vercel production tier)
        if not highlights and (os.environ.get('RAPIDAPI_KEY') or '').strip():
            r_prof = self._rapidapi_extract_profile(username)
            if r_prof:
                feed_requires_login = False
                owner_id = owner_id or r_prof.get('owner_id', '')
                full_name = full_name or r_prof.get('full_name', '')
                biography = biography or r_prof.get('biography', '')
                is_private = r_prof.get('is_private', is_private)
                is_verified = r_prof.get('is_verified', is_verified)
                dp_url = dp_url or r_prof.get('dp_url')
                followers_count = followers_count if followers_count is not None else r_prof.get('followers_count')
                following_count = following_count if following_count is not None else r_prof.get('following_count')
                posts_count = posts_count if posts_count is not None else r_prof.get('posts_count')
                posts = posts or r_prof.get('posts', [])
                reels = reels or r_prof.get('reels', [])
                highlights = highlights or r_prof.get('highlights', [])
                if r_prof.get('stories') and not active_stories:
                    active_stories = r_prof['stories']
                    _cache_set(f"story_{username}", {'data': {'username': f'@{username}', 'count': len(active_stories), 'stories': active_stories, 'type': 'stories'}, 'timestamp': time.time()})

        # Tier 4: Reuse cached DP or fill missing Following/Posts/Avatar via public OpenGraph
        if not dp_url:
            cached_dp = _cache_get(f"dp_{username}")
            if cached_dp and cached_dp.get('data', {}).get('dp_url'):
                dp_url = cached_dp['data']['dp_url']

        og_meta = self._fetch_ig_public_meta(username, sess) if (following_count is None or not dp_url or followers_count is None) else None
        if og_meta:
            if not full_name and og_meta.get('full_name'):
                full_name = og_meta['full_name']
            if followers_count is None and og_meta.get('followers_count') is not None:
                followers_count = og_meta['followers_count']
            if following_count is None and og_meta.get('following_count') is not None:
                following_count = og_meta['following_count']
            if posts_count is None and og_meta.get('posts_count') is not None:
                posts_count = og_meta['posts_count']
            if not dp_url and og_meta.get('dp_url'):
                dp_url = og_meta['dp_url']

        # Tier 5: Public Indown DP Fallback ONLY if native SSR + OpenGraph returned no avatar URL
        indown_throttled = False
        if not dp_url:
            res_html, indown_throttled = self._indown_post(
                sess, 'https://indown.io/insta-dp-viewer', f'https://www.instagram.com/{username}/', ua, timeout=12
            )
            if res_html and not indown_throttled:
                dp_links = re.findall(r'href="(https://[^"]*(?:cdninstagram\.com|fbcdn\.net|indown\.io/fetch)[^"]*)"', res_html)
                if dp_links:
                    dp_url = self._unwrap_cdn_url(dp_links[0])
                m_h3 = re.search(r'<div[^>]*mt-3[^>]*>\s*<h3>(.*?)</h3>', res_html, re.I | re.S)
                if m_h3:
                    cand_name = re.sub(r'<[^>]+>', '', m_h3.group(1)).strip()
                    if cand_name and not full_name:
                        full_name = cand_name
                m_foll = re.search(r'Followers</th>\s*<td[^>]*>\s*([^<]+?)\s*</td>', res_html, re.I | re.S)
                if m_foll and followers_count is None:
                    try:
                        parsed_f = int(re.sub(r'[^0-9]', '', m_foll.group(1)) or '0')
                        if parsed_f > 0:
                            followers_count = parsed_f
                    except Exception:
                        pass
                if re.search(r'Private</th>\s*<td[^>]*>\s*Yes\s*</td>', res_html, re.I | re.S):
                    is_private = True
                elif re.search(r'\b(this account is private|account is private)\b', res_html, re.I):
                    is_private = True
                if re.search(r'Verified\s+Account</th>\s*<td[^>]*>\s*Yes\s*</td>', res_html, re.I | re.S):
                    is_verified = True

        proxy_dp = f"api/image_proxy.php?url={urllib.parse.quote(dp_url)}" if dp_url else 'assets/images/favicon.svg'
        dl_dp = proxy_dp
        if dp_url and dp_url.startswith('https://'):
            b64_dp = base64.b64encode(dp_url.encode('utf-8')).decode('utf-8')
            dl_dp = f"api/download.php?v={urllib.parse.quote(b64_dp)}&type=photo&title={urllib.parse.quote(username)}_dp"
            if not _cache_get(f"dp_{username}"):
                _cache_set(f"dp_{username}", {'data': {'username': f'@{username}', 'title': f'{full_name or username} - Full HD Profile Picture', 'dp_url': dp_url, 'thumbnail': proxy_dp, 'download_url': dl_dp, 'type': 'dp'}, 'timestamp': time.time()})

        # Active Stories Resolution (skip upstream Indown call cleanly when SSR confirms no active story!)
        stories_rate_limited = indown_throttled
        if not is_private and not active_stories:
            cached_st = _cache_get(f"story_{username}")
            if cached_st and cached_st.get('data', {}).get('stories'):
                active_stories = cached_st['data']['stories']
                stories_rate_limited = False
            elif has_public_story is False and not ig_cookie and not (os.environ.get('RAPIDAPI_KEY') or '').strip():
                stories_rate_limited = False
            elif not indown_throttled:
                try:
                    story_res = self.extract_stories(username, ua, owner_id=owner_id)
                    if story_res and story_res.get('_rate_limited'):
                        stories_rate_limited = True
                    elif story_res and story_res.get('type') == 'stories':
                        active_stories = story_res.get('stories', [])
                        if active_stories:
                            _cache_set(f"story_{username}", {'data': story_res, 'timestamp': time.time()})
                except Exception:
                    pass

        return {
            'username': f'@{username}',
            'owner_id': owner_id,
            'full_name': full_name or username,
            'biography': biography,
            'dp_url': dl_dp,
            'direct_dp_url': dp_url or '',
            'thumbnail': proxy_dp,
            'is_private': is_private,
            'is_verified': is_verified,
            'followers_count': followers_count,
            'followers_display': self._format_count(followers_count) or ('Private' if is_private else 'Public'),
            'following_display': self._format_count(following_count) or '—',
            'posts_display': self._format_count(posts_count) or '—',
            'profile_link': f'https://www.instagram.com/{username}/',
            'has_public_story': has_public_story,
            'stories': active_stories,
            'stories_rate_limited': bool(stories_rate_limited and not active_stories),
            'posts': posts,
            'reels': reels,
            'highlights': highlights,
            'feed_requires_login': feed_requires_login,
            'type': 'profile'
        }

    # ----------------------------------------------------------------------
    # EXTRACTOR: PROFILE DP
    # ----------------------------------------------------------------------
    def extract_dp(self, username, ua):
        sess = http_client.get_http_session()
        res_html, throttled = self._indown_post(
            sess, 'https://indown.io/insta-dp-viewer', f'https://www.instagram.com/{username}/', ua, timeout=12
        )
        if res_html and not throttled:
            links = re.findall(r'href="(https://[^"]*(?:cdninstagram\.com|fbcdn\.net|indown\.io/fetch)[^"]*)"', res_html)
            if links:
                raw_dp = self._unwrap_cdn_url(links[0])
                proxy_dp = f"api/image_proxy.php?url={urllib.parse.quote(raw_dp)}"
                b64 = base64.b64encode(raw_dp.encode('utf-8')).decode('utf-8')
                dl_dp = f"api/download.php?v={urllib.parse.quote(b64)}&type=photo&title={urllib.parse.quote(username)}_dp"
                return {
                    'username': f'@{username}',
                    'title': f'{username} - Full HD Profile Picture',
                    'dp_url': raw_dp,
                    'thumbnail': proxy_dp,
                    'download_url': dl_dp,
                    'type': 'dp'
                }

        # Fallback via Instagram native SSR Embed / OpenGraph metadata (zero Indown quota)
        ssr = self._fetch_ig_profile_ssr(username, sess)
        thumb = (ssr or {}).get('dp_url')
        disp_name = (ssr or {}).get('full_name') or username
        if not thumb:
            og_meta = self._fetch_ig_public_meta(username, sess)
            if og_meta:
                thumb = og_meta.get('dp_url')
                disp_name = og_meta.get('full_name') or disp_name
        if thumb:
            proxy_dp = f"api/image_proxy.php?url={urllib.parse.quote(thumb)}"
            b64 = base64.b64encode(thumb.encode('utf-8')).decode('utf-8')
            dl_dp = f"api/download.php?v={urllib.parse.quote(b64)}&type=photo&title={urllib.parse.quote(username)}_dp"
            return {
                'username': f'@{username}',
                'title': f"{disp_name} - Profile Picture",
                'dp_url': thumb,
                'thumbnail': proxy_dp,
                'download_url': dl_dp,
                'type': 'dp'
            }

        return None

    # ----------------------------------------------------------------------
    # EXTRACTOR: STORIES & HIGHLIGHTS (MULTI-TIER + DEDUPLICATED PROXIES)
    # ----------------------------------------------------------------------
    def extract_stories(self, username, ua, owner_id=None):
        sess = http_client.get_http_session()

        # Tier 1: Direct IG session cookie pool (if configured)
        if _get_ig_cookies():
            uid = owner_id
            if not uid:
                ssr = self._fetch_ig_profile_ssr(username, sess)
                uid = (ssr or {}).get('owner_id')
            if uid:
                st = self._extract_ig_session_stories(uid, username, sess, ua)
                if st:
                    return st

        # Tier 2: Optional RapidAPI commercial provider (200k+/mo Vercel production)
        if (os.environ.get('RAPIDAPI_KEY') or '').strip():
            r_st = self._rapidapi_extract_stories(username)
            if r_st:
                return r_st

        # Tier 3: Indown Gateway (routes via PROXY_URLS pool if configured)
        res_html, throttled = self._indown_post(
            sess, 'https://indown.io/insta-stories-download', f'https://www.instagram.com/stories/{username}/', ua, timeout=14
        )
        if throttled:
            return {'_rate_limited': True, 'username': f'@{username}', 'stories': []}
        if not res_html:
            return None

        if bool(re.search(r'\b(this account is private|account is private)\b', res_html, re.IGNORECASE)) and not re.search(r'href="(https://[^"]*(?:cdninstagram\.com|fbcdn\.net|indown\.io/fetch)[^"]*)"', res_html):
            return {
                'username': f'@{username}',
                'is_private': True,
                'message': f'@{username} is a Private Account. Instagram protects their 24h stories and requires an accepted follow request. However, you can view and download their Full HD Profile Picture!',
                'type': 'stories_private'
            }

        raw_links = re.findall(r'href="(https://[^"]*(?:cdninstagram\.com|fbcdn\.net|indown\.io/fetch)[^"]*)"', res_html)
        stories = self._normalize_media_items(raw_links, username)

        if stories:
            return {
                'username': f'@{username}',
                'count': len(stories),
                'stories': stories,
                'type': 'stories'
            }
        return {
            'username': f'@{username}',
            'count': 0,
            'message': f'No active stories found in the last 24 hours for @{username}.',
            'type': 'stories_empty'
        }

    def extract_highlights(self, highlight_url, hl_id, ua):
        sess = http_client.get_http_session()
        if _get_ig_cookies():
            st = self._extract_ig_session_stories(f"highlight:{hl_id}", f"highlight_{hl_id}", sess, ua)
            if st and st.get('stories'):
                return {**st, 'username': f'Highlight #{hl_id}'}
        if (os.environ.get('RAPIDAPI_KEY') or '').strip():
            r_hl = self._rapidapi_extract_highlights(highlight_url, hl_id)
            if r_hl and r_hl.get('stories'):
                return r_hl
        res_html, throttled = self._indown_post(
            sess, 'https://indown.io/instagram-highlights-download/en3', highlight_url, ua, timeout=14
        )
        if not res_html or throttled:
            return None
        raw_links = re.findall(r'href="(https://[^"]*(?:cdninstagram\.com|fbcdn\.net|indown\.io/fetch)[^"]*)"', res_html)
        items = self._normalize_media_items(raw_links, f"highlight_{hl_id}")
        if items:
            return {
                'username': f'Highlight #{hl_id}',
                'count': len(items),
                'stories': items,
                'type': 'stories',
            }
        return None

    # ----------------------------------------------------------------------
    # EXTRACTOR: VIDEO / REEL
    # ----------------------------------------------------------------------
    def extract_instagram(self, target_url, shortcode, ua):
        clean_url = f"https://www.instagram.com/reel/{shortcode}/"
        meta = {
            'title': f'Instagram Video ({shortcode})',
            'author': '@instagram_creator',
            'thumbnail': None
        }
        sess = http_client.get_http_session()
        video_url = None
        photo_url = None
        indown_rate_limited = False

        # Step 1: Zero-Quota SSR Embed + OEmbed metadata (solves photo posts & author/thumbnail without Indown!)
        ssr_post = self._fetch_ig_post_ssr(shortcode, sess)
        if ssr_post:
            if ssr_post.get('author'):
                meta['author'] = ssr_post['author']
            if ssr_post.get('title'):
                meta['title'] = ssr_post['title']
            if ssr_post.get('thumbnail'):
                meta['thumbnail'] = ssr_post['thumbnail']
                if not ssr_post.get('is_video'):
                    photo_url = ssr_post['thumbnail']
            if ssr_post.get('video_url'):
                video_url = ssr_post['video_url']
        if not meta.get('thumbnail') or meta['author'] == '@instagram_creator':
            try:
                api_url = f"https://www.instagram.com/api/v1/oembed/?url={clean_url}"
                r = sess.get(api_url, headers={'User-Agent': ua, 'X-IG-App-ID': '936619743392459'}, timeout=5)
                if r.status_code == 200:
                    oembed = r.json()
                    if oembed.get('title') and meta['title'].startswith('Instagram Video'):
                        meta['title'] = oembed['title']
                    if oembed.get('author_name'):
                        meta['author'] = '@' + oembed['author_name'].lstrip('@')
                    if oembed.get('thumbnail_url') and not meta.get('thumbnail'):
                        meta['thumbnail'] = oembed['thumbnail_url']
            except Exception:
                pass

        # If photo post already resolved natively via SSR Embed, skip Indown completely!
        is_explicit_reel = '/reel/' in target_url.lower() or '/reels/' in target_url.lower() or '/tv/' in target_url.lower()
        if photo_url and not (ssr_post or {}).get('is_video') and not is_explicit_reel:
            return {
                'id': shortcode,
                'media_mode': 'photo',
                'title': meta['title'] or f'Instagram Photo ({shortcode})',
                'caption': meta['title'] or f'Instagram Photo ({shortcode})',
                'author': meta['author'],
                'thumbnail': photo_url,
                'photo_url': photo_url,
                'quality': '1080p High Resolution',
                'formats': [
                    {'label': '1080p Full HD Photo (JPG)', 'quality': '1080p', 'type': 'photo', 'url': photo_url, 'badge': 'HD'}
                ]
            }

        # Tier 0.5: Direct IG session media endpoint (when IG_SESSION_COOKIES configured)
        ig_cookie = _acquire_ig_cookie()
        if not video_url and ig_cookie and (ssr_post or {}).get('media_id'):
            try:
                m_res = sess.get(
                    f"https://www.instagram.com/api/v1/media/{ssr_post['media_id']}/info/",
                    headers={'User-Agent': ua, 'X-IG-App-ID': '936619743392459', 'Cookie': ig_cookie},
                    proxies=http_client.get_rotating_proxies(),
                    timeout=9,
                )
                if m_res.status_code in (401, 403, 429):
                    _cooldown_ig_cookie(ig_cookie)
                elif m_res.status_code == 200:
                    m_items = (m_res.json() or {}).get('items') or []
                    if m_items:
                        v_list = m_items[0].get('video_versions') or []
                        if v_list and v_list[0].get('url'):
                            video_url = v_list[0]['url']
                        if not photo_url:
                            i_cands = ((m_items[0].get('image_versions2') or {}).get('candidates') or [])
                            if i_cands and i_cands[0].get('url'):
                                photo_url = i_cands[0]['url']
            except Exception:
                pass

        # Tier 1: Optional RapidAPI Commercial Engine (200k+/mo Vercel production)
        if not video_url and (os.environ.get('RAPIDAPI_KEY') or '').strip():
            rp = self._rapidapi_get('/v1/post_info', {'code_or_id_or_url': target_url})
            rd = (rp or {}).get('data') if isinstance(rp, dict) else None
            if isinstance(rd, dict):
                v_list = rd.get('video_versions') or []
                video_url = rd.get('video_url') or (v_list[0].get('url') if v_list else None)
                if not photo_url:
                    i_cands = ((rd.get('image_versions2') or {}).get('candidates') or [])
                    photo_url = rd.get('thumbnail_url') or (i_cands[0].get('url') if i_cands else None)

        # Tier 2: Indown High-Speed Gateway (routes via rotating PROXY_URLS pool if configured)
        if not video_url:
            raw_html, indown_rate_limited = self._indown_post(sess, 'https://indown.io/', clean_url, ua, timeout=12)
            if raw_html and not indown_rate_limited:
                cdn_links = re.findall(r'href="(https://[^"]*(?:cdninstagram\.com|fbcdn\.net|indown\.io/fetch)[^"]*)"', raw_html)
                for cdn in cdn_links:
                    cdn_clean = self._unwrap_cdn_url(cdn)
                    if '.mp4' in cdn_clean.lower() or 'video_dash' in cdn_clean.lower():
                        video_url = cdn_clean
                        break
                    elif any(ext in cdn_clean.lower() for ext in ['.jpg', '.jpeg', '.webp', '.png']):
                        if not photo_url:
                            photo_url = cdn_clean

        # Engine 2: Instagram Direct Embed Scraper
        if not video_url:
            try:
                embed_url = f"https://www.instagram.com/p/{shortcode}/embed/captioned/"
                headers = {
                    'User-Agent': ua,
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Sec-Fetch-Dest': 'iframe'
                }
                res_emb = sess.get(embed_url, headers=headers, timeout=7)
                if res_emb.status_code == 200:
                    emb_html = res_emb.text
                    m_vid = re.search(r'class="EmbeddedMediaVideo"[^>]*src="([^"]+)"', emb_html)
                    m_img = re.search(r'class="EmbeddedMediaImage"[^>]*src="([^"]+)"', emb_html)
                    if m_vid:
                        video_url = m_vid.group(1).replace('&amp;', '&')
                    if m_img and not photo_url:
                        photo_url = m_img.group(1).replace('&amp;', '&')
                    if not video_url:
                        m_json = re.search(r'"video_url"\s*:\s*"([^"]+)"', emb_html)
                        if m_json:
                            video_url = json.loads(f'"{m_json.group(1)}"')
            except Exception:
                pass

        final_photo = photo_url or meta.get('thumbnail')

        if not video_url and ('/reel/' in target_url.lower() or '/reels/' in target_url.lower() or '/tv/' in target_url.lower()):
            return {'_video_unavailable': True, '_rate_limited': indown_rate_limited}

        if not video_url and not final_photo:
            return None

        # Return Photo Post
        if not video_url and final_photo:
            return {
                'id': shortcode,
                'media_mode': 'photo',
                'title': meta['title'] or f'Instagram Photo ({shortcode})',
                'caption': meta['title'] or f'Instagram Photo ({shortcode})',
                'author': meta['author'],
                'thumbnail': final_photo,
                'photo_url': final_photo,
                'quality': '1080p High Resolution',
                'formats': [
                    {
                        'label': '1080p Full HD Photo (JPG)',
                        'quality': '1080p',
                        'type': 'photo',
                        'url': final_photo,
                        'badge': 'HD'
                    }
                ]
            }

        # Ensure direct download trigger parameter on CDN link
        if 'cdninstagram.com' in video_url or 'fbcdn.net' in video_url:
            if 'dl=1' not in video_url:
                video_url += ('&dl=1' if '?' in video_url else '?dl=1')

        return {
            'id': shortcode,
            'media_mode': 'video',
            'title': meta['title'],
            'caption': meta['title'],
            'author': meta['author'],
            'thumbnail': meta['thumbnail'] or 'assets/images/favicon.svg',
            'video_url': video_url,
            'quality': '1080p Full HD',
            'formats': [
                {
                    'label': '1080p Full HD (MP4)',
                    'quality': '1080p',
                    'type': 'video',
                    'url': video_url,
                    'badge': 'HD'
                },
                {
                    'label': 'Audio Only (MP3)',
                    'quality': 'High Quality',
                    'type': 'audio',
                    'url': video_url,
                    'badge': 'Audio'
                }
            ]
        }
