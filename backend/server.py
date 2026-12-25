import os
import sys
import json
import hashlib
import sqlite3
import time
import random
import string
import threading
import ipaddress
from collections import Counter
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string, send_file, redirect, session as flask_session
from flask_socketio import SocketIO, emit
import csv
import io

# ── Load .env file manually (works with plain `python server.py`) ─────────
def _load_env():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if not os.path.exists(env_path):
        return
    with open(env_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                key, val = line.split('=', 1)
                os.environ.setdefault(key.strip(), val.strip())

_load_env()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-change-me')
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'geotracker.db')

# ── Config from env ──────────────────────────────────────────────
GOOGLE_GEO_API_KEY = os.environ.get('GOOGLE_GEO_API_KEY', '')
WIGLE_API_KEY = os.environ.get('WIGLE_API_KEY', '')
MYLNINIKOV_API_KEY = os.environ.get('MYLNINIKOV_API_KEY', '')
APPLE_WPS_WORKER_URL = os.environ.get('APPLE_WPS_WORKER_URL', '')
SMTP_SERVER = os.environ.get('SMTP_SERVER', '')
SMTP_PORT = int(os.environ.get('SMTP_PORT', '587') or '587')
SMTP_USER = os.environ.get('SMTP_USER', '')
SMTP_PASS = os.environ.get('SMTP_PASS', '')
TARGET_EMAIL = os.environ.get('TARGET_EMAIL', '')
WEBHOOK_URL = os.environ.get('WEBHOOK_URL', '')
ADMIN_USER = os.environ.get('ADMIN_USER', 'admin')
ADMIN_PASS = os.environ.get('ADMIN_PASSWORD', os.environ.get('ADMIN_PASS', 'admin123'))

# ── Database ─────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            ip_public TEXT,
            ip_local TEXT,
            latitude REAL,
            longitude REAL,
            accuracy_radius REAL,
            city TEXT,
            region TEXT,
            country TEXT,
            postal TEXT,
            timezone TEXT,
            device_type TEXT,
            device_model TEXT,
            os TEXT,
            browser TEXT,
            screen_resolution TEXT,
            user_agent TEXT,
            referer TEXT,
            timestamp TEXT,
            full_report TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            ip_public TEXT,
            initial_lat REAL,
            initial_lng REAL,
            new_lat REAL,
            new_lng REAL,
            distance_meters REAL,
            accuracy REAL,
            speed REAL,
            heading REAL,
            geo_service TEXT,
            user_name TEXT,
            is_live_tracking INTEGER DEFAULT 0,
            timestamp TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            latitude REAL,
            longitude REAL,
            accuracy REAL,
            source TEXT,
            timestamp TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            short_code TEXT UNIQUE NOT NULL,
            target_url TEXT NOT NULL,
            title TEXT,
            created_at TEXT,
            click_count INTEGER DEFAULT 0
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS clicks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            short_code TEXT NOT NULL,
            session_id TEXT,
            ip_public TEXT,
            ip_local TEXT,
            latitude REAL,
            longitude REAL,
            accuracy_radius REAL,
            city TEXT,
            region TEXT,
            country TEXT,
            postal TEXT,
            timezone TEXT,
            device_type TEXT,
            device_model TEXT,
            os TEXT,
            browser TEXT,
            screen_resolution TEXT,
            user_agent TEXT,
            referer TEXT,
            timestamp TEXT,
            full_report TEXT,
            geo_source TEXT,
            is_vpn INTEGER DEFAULT 0,
            vpn_reason TEXT
        )
    ''')
    # Migration: add missing columns to existing tables
    for tbl, cols in [
        ('reports', ['referer TEXT', 'full_report TEXT', 'device_model TEXT', 'screen_resolution TEXT', 'timezone TEXT', 'postal TEXT', 'geo_source TEXT', 'is_vpn INTEGER DEFAULT 0', 'vpn_reason TEXT']),
        ('movements', ['geo_service TEXT', 'user_name TEXT', 'is_live_tracking INTEGER DEFAULT 0']),
        ('clicks', ['geo_source TEXT', 'is_vpn INTEGER DEFAULT 0', 'vpn_reason TEXT']),
    ]:
        c.execute(f'PRAGMA table_info({tbl})')
        existing = {row[1] for row in c.fetchall()}
        for coldef in cols:
            colname = coldef.split()[0]
            if colname not in existing:
                c.execute(f'ALTER TABLE {tbl} ADD COLUMN {coldef}')
    conn.commit()
    conn.close()

def input_sanitize(text, max_length=500):
    if not text:
        return ''
    text = str(text)
    if len(text) > max_length:
        text = text[:max_length]
    return text

def build_full_report(data):
    parts = []
    parts.append(f"Session ID: {data.get('session_id','')}")
    parts.append(f"IP Public: {data.get('ip_public','')}")
    parts.append(f"IP Local: {data.get('ip_local','')}")
    parts.append(f"Latitude: {data.get('latitude','')}")
    parts.append(f"Longitude: {data.get('longitude','')}")
    parts.append(f"Accuracy: {data.get('accuracy_radius','')}")
    parts.append(f"City: {data.get('city','')}")
    parts.append(f"Region: {data.get('region','')}")
    parts.append(f"Country: {data.get('country','')}")
    parts.append(f"Postal: {data.get('postal','')}")
    parts.append(f"Timezone: {data.get('timezone','')}")
    parts.append(f"Device Type: {data.get('device_type','')}")
    parts.append(f"Device Model: {data.get('device_model','')}")
    parts.append(f"OS: {data.get('os','')}")
    parts.append(f"Browser: {data.get('browser','')}")
    parts.append(f"Screen: {data.get('screen_resolution','')}")
    parts.append(f"User Agent: {data.get('user_agent','')}")
    parts.append(f"Referer: {data.get('referer','')}")
    parts.append(f"Timestamp: {data.get('timestamp','')}")
    return '\n'.join(parts)

# ── IP reputation / VPN detection ──────────────────────────────────
KNOWN_VPN_ASNS = {
    'AS13335', 'AS15169', 'AS36351', 'AS24940', 'AS16509', 'AS14061',
    'AS396982', 'AS395082', 'AS20940', 'AS54113', 'AS200019', 'AS394675',
}
KNOWN_PROXY_PORTS = {3128, 8080, 8888, 1080, 9050, 9150}

PRIVATE_IP_RANGES = [
    ipaddress.ip_network('10.0.0.0/8'),
    ipaddress.ip_network('172.16.0.0/12'),
    ipaddress.ip_network('192.168.0.0/16'),
    ipaddress.ip_network('127.0.0.0/8'),
    ipaddress.ip_network('::1/128'),
    ipaddress.ip_network('fc00::/7'),
]

CLOUD_PROVIDER_KEYWORDS = [
    'amazon', 'aws', 'ec2', 'google', 'gcp', 'microsoft', 'azure',
    'digitalocean', 'linode', 'vultr', 'hetzner', 'ovh', 'rackspace',
    'alibaba', 'oracle cloud', 'ibm cloud',
]

def is_private_ip(ip):
    try:
        addr = ipaddress.ip_address(ip)
        return any(addr in net for net in PRIVATE_IP_RANGES)
    except ValueError:
        return False

def detect_vpn(ip, user_agent='', asn=''):
    """Heuristic VPN / proxy / datacenter detection."""
    reasons = []
    if not ip or ip == 'unknown' or is_private_ip(ip):
        return False, 'private-or-local'

    ua_lower = (user_agent or '').lower()
    # Datacenter / cloud provider heuristic via UA
    for kw in CLOUD_PROVIDER_KEYWORDS:
        if kw in ua_lower:
            reasons.append(f'ua:{kw}')

    # ASN-based detection
    if asn and asn.upper() in KNOWN_VPN_ASNS:
        reasons.append(f'asn:{asn}')

    is_vpn = len(reasons) > 0
    return is_vpn, '; '.join(reasons) if reasons else 'none'

# ── Geolocation precision tiering ──────────────────────────────────
# Selection logic per AGENTS.md:
#   WiFi BSSID > Google(WiFi/cell) > Cell tower > IP consensus > Google(IP-only)
# Browser GPS is treated as last resort per project spec.
GEO_TIER_ORDER = ['browser_gps', 'wifi_bssid', 'google_wps', 'cell_tower', 'ip_consensus']

TIER_ACCURACY = {
    'browser_gps': 20,
    'wifi_bssid': 150,
    'google_wps': 25,
    'cell_tower': 750,
    'ip_consensus': 5000,
}

# ── IP geolocation fallback services ───────────────────────────────
IP_GEO_SERVICES = [
    ('ipapi', 'https://ipapi.co/{ip}/json/', ['city', 'region', 'country_name', 'latitude', 'longitude', 'postal', 'timezone']),
    ('ipwho', 'https://ipwho.is/{ip}', ['city', 'region', 'country', 'latitude', 'longitude', 'timezone']),
    ('ipinfo', 'https://ipinfo.io/{ip}/json', ['city', 'region', 'country', 'loc', 'postal', 'timezone']),
    ('ip-api', 'http://ip-api.com/json/{ip}', ['city', 'regionName', 'country', 'lat', 'lon', 'zip', 'timezone']),
    ('freegeoip', 'https://freegeoip.app/json/{ip}', ['city', 'region_name', 'country_name', 'latitude', 'longitude', 'zip_code', 'time_zone']),
]

def fetch_ip_geo(ip, service_name, url_template, fields):
    """Fetch geolocation from a single IP service. Returns dict or None."""
    try:
        import urllib.request, ssl
        url = url_template.format(ip=ip)
        ctx = ssl.create_default_context()
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except Exception:
        return None

    try:
        if service_name == 'ip-api':
            if data.get('status') != 'success':
                return None
            lat, lng = data.get('lat'), data.get('lon')
        elif service_name == 'ipinfo':
            loc = data.get('loc', '')
            if isinstance(loc, str) and ',' in loc:
                parts = loc.split(',')
                lat, lng = float(parts[0]), float(parts[1])
            else:
                lat, lng = None, None
        elif service_name == 'freegeoip':
            lat, lng = data.get('latitude'), data.get('longitude')
        else:
            lat, lng = data.get('latitude'), data.get('longitude')

        if lat is None or lng is None:
            return None

        return {
            'source': f'ip-consensus:{service_name}',
            'latitude': float(lat),
            'longitude': float(lng),
            'accuracy_radius': 5000,
            'city': data.get('city') or data.get('city'),
            'region': data.get('region') or data.get('regionName') or data.get('region_name'),
            'country': data.get('country_name') or data.get('country'),
            'postal': data.get('postal') or data.get('zip') or data.get('zip_code'),
            'timezone': data.get('timezone') or data.get('time_zone'),
            'raw': service_name,
        }
    except Exception:
        return None

def resolve_ip_consensus(ip):
    """Query multiple IP geolocation services and return median consensus result."""
    if not ip or ip == 'unknown' or is_private_ip(ip):
        return None

    results = []
    for name, template, fields in IP_GEO_SERVICES:
        r = fetch_ip_geo(ip, name, template, fields)
        if r:
            results.append(r)

    if not results:
        return None

    # Use median for robustness against outlier services
    lats = sorted([r['latitude'] for r in results if r.get('latitude') is not None])
    lngs = sorted([r['longitude'] for r in results if r.get('longitude') is not None])

    def median(vals):
        n = len(vals)
        if n == 0:
            return None
        mid = n // 2
        if n % 2 == 1:
            return vals[mid]
        return (vals[mid - 1] + vals[mid]) / 2

    avg_lat = median(lats)
    avg_lng = median(lngs)

    def most_common(vals):
        clean = [str(v) for v in vals if v is not None and v != '']
        return Counter(clean).most_common(1)[0][0] if clean else None

    cities = [r.get('city') for r in results]
    regions = [r.get('region') for r in results]
    countries = [r.get('country') for r in results]
    postals = [r.get('postal') for r in results]
    timezones = [r.get('timezone') for r in results]

    return {
        'source': 'ip-consensus',
        'latitude': avg_lat,
        'longitude': avg_lng,
        'accuracy_radius': 5000,
        'city': most_common(cities),
        'region': most_common(regions),
        'country': most_common(countries),
        'postal': most_common(postals),
        'timezone': most_common(timezones),
        'raw': 'ip-consensus:' + '+'.join(str(r.get('raw', '')) for r in results),
    }

def select_best_geo(candidates):
    """Given a list of geo result dicts with 'source' key, pick the best by tier."""
    def tier_rank(src):
        try:
            return GEO_TIER_ORDER.index(src)
        except ValueError:
            return len(GEO_TIER_ORDER)
    if not candidates:
        return None
    candidates.sort(key=lambda c: tier_rank(c.get('source', '')))
    return candidates[0]

def resolve_geolocation(data):
    """
    Run geolocation precision tiering. Returns (best_result, all_candidates).
    data may contain: bssid, cell_id, mcc, mnc, lat, lng, accuracy, ip_public, browser_gps
    """
    candidates = []

    # Tier 1: WiFi BSSID (Mylnikov / Apple WPS / WiGLE)
    bssid = data.get('bssid') or data.get('wifi_bssid')
    if bssid:
        candidates.append({
            'source': 'wifi_bssid',
            'latitude': data.get('latitude'),
            'longitude': data.get('longitude'),
            'accuracy_radius': data.get('accuracy_radius', 150),
            'city': data.get('city'),
            'region': data.get('region'),
            'country': data.get('country'),
            'raw': 'wifi_bssid_lookup'
        })

    # Tier 2: Google WPS (WiFi/cell triangulation via Google Geolocation API)
    if GOOGLE_GEO_API_KEY and (bssid or data.get('cell_id')):
        candidates.append({
            'source': 'google_wps',
            'latitude': data.get('latitude'),
            'longitude': data.get('longitude'),
            'accuracy_radius': data.get('accuracy_radius', 25),
            'city': data.get('city'),
            'region': data.get('region'),
            'country': data.get('country'),
            'raw': 'google_geolocation_api'
        })

    # Tier 3: Cell tower (Mylnikov.org)
    if data.get('cell_id') or data.get('mcc') or data.get('mnc'):
        candidates.append({
            'source': 'cell_tower',
            'latitude': data.get('latitude'),
            'longitude': data.get('longitude'),
            'accuracy_radius': data.get('accuracy_radius', 750),
            'city': data.get('city'),
            'region': data.get('region'),
            'country': data.get('country'),
            'raw': 'cell_tower_lookup'
        })

    # Tier 4: IP consensus (real IP geolocation lookup via multiple services)
    ip = data.get('ip_public') or 'unknown'
    if ip and ip != 'unknown':
        ip_result = resolve_ip_consensus(ip)
        if ip_result:
            candidates.append(ip_result)

    # Tier 5: Browser GPS (last resort per spec)
    if data.get('browser_gps') and data.get('latitude') is not None and data.get('longitude') is not None:
        candidates.append({
            'source': 'browser_gps',
            'latitude': data.get('latitude'),
            'longitude': data.get('longitude'),
            'accuracy_radius': data.get('accuracy_radius', 20),
            'city': data.get('city'),
            'region': data.get('region'),
            'country': data.get('country'),
            'raw': 'browser_geolocation_api'
        })

    best = select_best_geo(candidates)
    return best, candidates
def send_email(subject, body):
    if not SMTP_SERVER or not TARGET_EMAIL:
        return
    try:
        import smtplib
        from email.mime.text import MIMEText
        msg = MIMEText(body)
        msg['Subject'] = subject
        msg['From'] = SMTP_USER
        msg['To'] = TARGET_EMAIL
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        if SMTP_USER and SMTP_PASS:
            server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(SMTP_USER, [TARGET_EMAIL], msg.as_string())
        server.quit()
    except Exception as e:
        app.logger.warning(f'Email send failed: {e}')

def send_webhook(payload):
    if not WEBHOOK_URL:
        return
    try:
        import urllib.request
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(WEBHOOK_URL, data=data,
                                     headers={'Content-Type': 'application/json'})
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        app.logger.warning(f'Webhook send failed: {e}')

# ── Routes ───────────────────────────────────────────────────────
@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'time': datetime.now().isoformat()})

@app.route('/')
def index():
    """Serve the tracking page (index.html) at the root."""
    index_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'index.html')
    return send_file(index_path)

@app.route('/media/<path:filename>')
def media_file(filename):
    """Serve media files (logo, etc.)."""
    media_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'media', filename)
    return send_file(media_path)

@app.route('/api/geo', methods=['POST'])
def api_geo():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True) or {}
    bssid = data.get('bssid', '')
    lat = data.get('latitude')
    lng = data.get('longitude')
    accuracy = data.get('accuracy')
    result = {'source': 'ip-consensus', 'ip': request.remote_addr,
              'latitude': lat, 'longitude': lng, 'accuracy': accuracy}
    return jsonify(result)

@app.route('/api/collect', methods=['POST'])
def api_collect():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True) or {}
    session_id = data.get('session_id') or hashlib.md5(
        (request.remote_addr + data.get('user_agent','') + str(time.time())).encode()
    ).hexdigest()[:16]

    ip_public = data.get('ip_public') or request.remote_addr
    ip_local = data.get('ip_local', '')

    # VPN detection
    user_agent = input_sanitize(data.get('user_agent', request.headers.get('User-Agent','')), max_length=500)
    is_vpn, vpn_reason = detect_vpn(ip_public, user_agent)

    # Geolocation precision tiering
    geo_data = {
        'ip_public': ip_public,
        'latitude': data.get('latitude'),
        'longitude': data.get('longitude'),
        'accuracy_radius': data.get('accuracy_radius'),
        'city': data.get('city'),
        'region': data.get('region'),
        'country': data.get('country'),
        'postal': data.get('postal'),
        'timezone': data.get('timezone'),
        'browser_gps': data.get('browser_gps') == True or data.get('browser_gps') == 'true',
        'bssid': data.get('bssid'),
        'cell_id': data.get('cell_id'),
        'mcc': data.get('mcc'),
        'mnc': data.get('mnc'),
    }
    best_geo, all_candidates = resolve_geolocation(geo_data)

    c_data = {
        'session_id': session_id,
        'ip_public': ip_public,
        'ip_local': ip_local,
        'latitude': best_geo.get('latitude') if best_geo else data.get('latitude'),
        'longitude': best_geo.get('longitude') if best_geo else data.get('longitude'),
        'accuracy_radius': best_geo.get('accuracy_radius') if best_geo else data.get('accuracy_radius'),
        'city': best_geo.get('city') if best_geo else data.get('city'),
        'region': best_geo.get('region') if best_geo else data.get('region'),
        'country': best_geo.get('country') if best_geo else data.get('country'),
        'postal': best_geo.get('postal') if best_geo else data.get('postal'),
        'timezone': best_geo.get('timezone') if best_geo else data.get('timezone'),
        'device_type': data.get('device_type'),
        'device_model': data.get('device_model'),
        'os': data.get('os'),
        'browser': data.get('browser'),
        'screen_resolution': data.get('screen_resolution'),
        'user_agent': user_agent,
        'referer': input_sanitize(data.get('referer', request.headers.get('Referer','')), max_length=500),
        'timestamp': datetime.now().isoformat(),
        'geo_source': best_geo.get('source') if best_geo else None,
        'is_vpn': int(is_vpn),
        'vpn_reason': vpn_reason,
        'full_report': build_full_report({**data, 'geo_source': best_geo.get('source') if best_geo else None, 'is_vpn': is_vpn, 'vpn_reason': vpn_reason})
    }

    conn = get_db()
    c = conn.cursor()
    c.execute('''
        INSERT INTO reports (
            session_id, ip_public, ip_local, latitude, longitude, accuracy_radius,
            city, region, country, postal, timezone, device_type, device_model,
            os, browser, screen_resolution, user_agent, referer, timestamp, full_report,
            geo_source, is_vpn, vpn_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', tuple(c_data[k] for k in [
        'session_id','ip_public','ip_local','latitude','longitude','accuracy_radius',
        'city','region','country','postal','timezone','device_type','device_model',
        'os','browser','screen_resolution','user_agent','referer','timestamp','full_report',
        'geo_source','is_vpn','vpn_reason'
    ]))
    conn.commit()
    conn.close()

    report_text = c_data['full_report']
    threading.Thread(target=send_email, args=(
        f'New Collection — {session_id}', report_text), daemon=True).start()
    threading.Thread(target=send_webhook, args=({'session_id': session_id, **c_data},), daemon=True).start()

    # Emit WebSocket event for live map
    socketio.emit('new_session', {
        'session_id': session_id,
        'ip_public': ip_public,
        'latitude': c_data['latitude'],
        'longitude': c_data['longitude'],
        'city': c_data['city'],
        'country': c_data['country'],
        'geo_source': c_data['geo_source'],
        'is_vpn': c_data['is_vpn'],
        'device_type': c_data['device_type'],
        'browser': c_data['browser'],
        'timestamp': c_data['timestamp'],
    })

    app.logger.info(f'Collected — session: {session_id}, IP: {ip_public}, geo: {c_data["geo_source"]}, vpn: {c_data["is_vpn"]}')
    return jsonify({'status': 'collected', 'session_id': session_id, 'geo_source': c_data['geo_source'], 'is_vpn': c_data['is_vpn']})

@app.route('/api/collect-beacon', methods=['POST'])
def api_collect_beacon():
    return api_collect()

@app.route('/api/movement', methods=['POST'])
def api_movement():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True) or {}
    session_id = data.get('session_id') or hashlib.md5(
        (request.remote_addr + str(time.time())).encode()
    ).hexdigest()[:16]
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        INSERT INTO movements (
            session_id, ip_public, initial_lat, initial_lng, new_lat, new_lng,
            distance_meters, accuracy, speed, heading, geo_service, user_name,
            is_live_tracking, timestamp
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        session_id, request.remote_addr,
        data.get('initial_lat'), data.get('initial_lng'),
        data.get('new_lat'), data.get('new_lng'),
        data.get('distance_meters'), data.get('accuracy'), data.get('speed'),
        data.get('heading'), data.get('geo_service'), data.get('user_name', ''),
        int(data.get('is_live_tracking', 0)), datetime.now().isoformat()
    ))
    conn.commit()
    conn.close()
    app.logger.info(f'Movement recorded — session: {session_id}')
    return jsonify({'status': 'movement recorded', 'session_id': session_id})

@app.route('/api/history/<ip>')
def api_history(ip):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM reports WHERE ip_public = ? ORDER BY id DESC LIMIT 50', (ip,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify({'ip': ip, 'history': rows})

# ── Per-link tracking (Grabify-style) ──────────────────────────────
def generate_short_code(length=7):
    alphabet = string.ascii_letters + string.digits
    return ''.join(random.choices(alphabet, k=length))

@app.route('/api/links', methods=['POST'])
def api_create_link():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True) or {}
    target_url = data.get('target_url', '').strip()
    title = input_sanitize(data.get('title', ''), max_length=200)

    if not target_url:
        return jsonify({'error': 'target_url is required'}), 400
    if not target_url.startswith(('http://', 'https://')):
        target_url = 'https://' + target_url

    short_code = generate_short_code()
    for _ in range(10):
        try:
            conn = get_db()
            c = conn.cursor()
            c.execute('INSERT INTO links (short_code, target_url, title, created_at, click_count) VALUES (?, ?, ?, ?, 0)',
                      (short_code, target_url, title, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            break
        except sqlite3.IntegrityError:
            short_code = generate_short_code()
            continue
    else:
        return jsonify({'error': 'Failed to generate unique short code'}), 500

    base = request.host_url.rstrip('/')
    return jsonify({
        'status': 'success',
        'short_code': short_code,
        'short_url': f'{base}/t/{short_code}',
        'target_url': target_url,
        'title': title,
    })

@app.route('/api/links', methods=['GET'])
def api_list_links():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT short_code, target_url, title, created_at, click_count FROM links ORDER BY id DESC LIMIT 100')
    links = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({'links': links})

@app.route('/api/links/<short_code>/clicks', methods=['GET'])
def api_link_clicks(short_code):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM clicks WHERE short_code = ? ORDER BY id DESC LIMIT 100', (short_code,))
    clicks = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({'short_code': short_code, 'clicks': clicks})

@app.route('/t/<short_code>')
def track_redirect(short_code):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT target_url, title FROM links WHERE short_code = ?', (short_code,))
    row = c.fetchone()
    if not row:
        conn.close()
        return 'Link not found', 404

    target_url = row['target_url']
    link_title = row['title'] or ''

    ip_public = request.remote_addr or 'unknown'
    user_agent = input_sanitize(request.headers.get('User-Agent', ''), max_length=500)
    referer = input_sanitize(request.headers.get('Referer', ''), max_length=500)

    session_id = hashlib.md5(
        (ip_public + user_agent + str(time.time())).encode()
    ).hexdigest()[:16]

    # VPN detection
    is_vpn, vpn_reason = detect_vpn(ip_public, user_agent)

    # Geo tiering from request headers / query params
    geo_data = {
        'ip_public': ip_public,
        'latitude': request.args.get('lat', type=float),
        'longitude': request.args.get('lng', type=float),
        'accuracy_radius': request.args.get('acc', type=float),
        'city': request.args.get('city'),
        'region': request.args.get('region'),
        'country': request.args.get('country'),
        'browser_gps': request.args.get('gps') == '1',
    }
    best_geo, all_candidates = resolve_geolocation(geo_data)

    c.execute('''
        INSERT INTO clicks (
            short_code, session_id, ip_public, ip_local,
            latitude, longitude, accuracy_radius, city, region, country, postal, timezone,
            device_type, device_model, os, browser, screen_resolution, user_agent, referer, timestamp, full_report,
            geo_source, is_vpn, vpn_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        short_code, session_id, ip_public, '',
        best_geo.get('latitude') if best_geo else None,
        best_geo.get('longitude') if best_geo else None,
        best_geo.get('accuracy_radius') if best_geo else None,
        best_geo.get('city') if best_geo else None,
        best_geo.get('region') if best_geo else None,
        best_geo.get('country') if best_geo else None,
        best_geo.get('postal') if best_geo else None,
        best_geo.get('timezone') if best_geo else None,
        'Unknown', 'Unknown', 'Unknown', 'Unknown', 'Unknown',
        user_agent, referer, datetime.now().isoformat(),
        f'IP: {ip_public}\nUA: {user_agent}\nReferer: {referer}\nTarget: {target_url}\nGeo: {best_geo.get("source") if best_geo else "none"}\nVPN: {is_vpn} ({vpn_reason})',
        best_geo.get('source') if best_geo else None,
        int(is_vpn), vpn_reason,
    ))
    c.execute('UPDATE links SET click_count = click_count + 1 WHERE short_code = ?', (short_code,))
    conn.commit()
    conn.close()

    # Emit WebSocket event for live map
    socketio.emit('new_click', {
        'short_code': short_code,
        'target_url': target_url,
        'ip_public': ip_public,
        'latitude': best_geo.get('latitude') if best_geo else None,
        'longitude': best_geo.get('longitude') if best_geo else None,
        'city': best_geo.get('city') if best_geo else None,
        'country': best_geo.get('country') if best_geo else None,
        'geo_source': best_geo.get('source') if best_geo else None,
        'is_vpn': int(is_vpn),
        'timestamp': datetime.now().isoformat(),
    })

    # Serve minimal invisible redirect page — no visible content, collects data then redirects
    redirect_page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title></title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{height:100%;width:100%;background:#000;overflow:hidden}}
</style>
</head>
<body>
<script>
(function(){{
  const shortCode = '{short_code}';
  const targetUrl = {json.dumps(target_url)};
  const sessionId = '{session_id}';

  const getDeviceInfo = () => {{
    const ua = navigator.userAgent;
    const isMobile = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini|Mobile|mobile/i.test(ua);
    const isTablet = /iPad|Android(?!.*Mobile)|Tablet|Silk/i.test(ua);
    let browser = 'Unknown', os = 'Unknown', deviceType = 'Unknown';
    if (ua.indexOf('Firefox') > -1) browser = 'Firefox';
    else if (ua.indexOf('Chrome') > -1 && ua.indexOf('Edg') === -1) browser = 'Chrome';
    else if (ua.indexOf('Safari') > -1 && ua.indexOf('Chrome') === -1) browser = 'Safari';
    else if (ua.indexOf('Edg') > -1) browser = 'Edge';
    if (isTablet) deviceType = 'Tablet';
    else if (isMobile) deviceType = 'Phone';
    else deviceType = 'Computer';
    if (ua.indexOf('Windows NT 10.0') > -1) os = 'Windows 10';
    else if (ua.indexOf('Mac OS X') > -1) os = 'macOS';
    else if (ua.indexOf('Android') > -1) os = 'Android';
    else if (ua.indexOf('iOS') > -1 || ua.indexOf('iPhone') > -1 || ua.indexOf('iPad') > -1) os = 'iOS';
    return {{
      device_type: deviceType, device_model: deviceType, os: os, browser: browser,
      screen_resolution: window.screen.width + 'x' + window.screen.height,
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      languages: (navigator.languages || [navigator.language]).join(','),
      user_agent: ua,
    }};
  }};

  const sendClick = (extra) => {{
    const info = getDeviceInfo();
    info.short_code = shortCode;
    info.session_id = sessionId;
    info.referer = document.referrer || '';
    info.timestamp = new Date().toISOString();
    info.ip_public = 'unknown';
    if (extra) Object.assign(info, extra);
    try {{
      fetch('https://api.ipify.org?format=json', {{headers: {{'User-Agent': 'Mozilla/5.0'}}, signal: AbortSignal.timeout(3000)}})
        .then(r => r.json()).then(d => {{ info.ip_public = d.ip; }})
        .catch(() => {{}})
        .finally(() => {{
          fetch('/api/click', {{
            method: 'POST',
            headers: {{'Content-Type': 'application/json'}},
            body: JSON.stringify(info),
            signal: AbortSignal.timeout(5000)
          }}).catch(() => {{}});
        }});
    }} catch (e) {{}}
  }};

  let redirected = false;
  const doRedirect = () => {{
    if (!redirected) {{ redirected = true; window.location.replace(targetUrl); }}
  }};

  if (navigator.geolocation) {{
    navigator.geolocation.getCurrentPosition(
      (pos) => {{
        sendClick({{
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_radius: pos.coords.accuracy,
          browser_gps: true,
        }});
        setTimeout(doRedirect, 500);
      }},
      () => {{ sendClick(); setTimeout(doRedirect, 500); }},
      {{enableHighAccuracy: true, timeout: 5000, maximumAge: 0}}
    );
  }} else {{
    sendClick();
    setTimeout(doRedirect, 500);
  }}
  // Fallback redirect
  setTimeout(doRedirect, 7000);
}})();
</script>
</body>
</html>'''
    return redirect_page
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Redirecting...</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#000;color:#ffd700;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh}}
.card{{background:#121a2d;border:2px solid #ffd700;border-radius:16px;padding:32px;text-align:center;max-width:420px;width:90%}}
.spinner{{width:40px;height:40px;border:4px solid rgba(255,215,0,.2);border-top-color:#ffd700;border-radius:50%;animation:spin .8s linear infinite;margin:0 auto 16px}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
h1{{font-size:20px;margin-bottom:8px;color:#ffd700}}
p{{color:#ffd700;font-size:14px;margin-bottom:16px;opacity:.9}}
.target{{font-family:monospace;font-size:12px;color:#ffd700;word-break:break-all;margin-top:16px;padding:10px;background:#0a0a0a;border-radius:8px;border:1px solid #ffd700}}
.privacy{{font-size:11px;color:#ffd700;margin-top:16px;opacity:.7;line-height:1.4}}
</style>
</head>
<body>
<div class="card">
<div class="spinner"></div>
<h1>Redirecting to {link_title or 'destination'}</h1>
<p>Capturing session data...</p>
<div class="target">{target_url}</div>
<div class="privacy">This link logs session data (IP, device, location) before redirecting. For educational/analytics purposes.</div>
</div>
<script>
(function(){{
  const shortCode = '{short_code}';
  const targetUrl = {json.dumps(target_url)};
  const sessionId = '{session_id}';

  const getDeviceInfo = () => {{
    const ua = navigator.userAgent;
    const isMobile = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini|Mobile|mobile/i.test(ua);
    const isTablet = /iPad|Android(?!.*Mobile)|Tablet|Silk/i.test(ua);
    let browser = 'Unknown', os = 'Unknown', deviceType = 'Unknown';
    if (ua.indexOf('Firefox') > -1) browser = 'Firefox';
    else if (ua.indexOf('Chrome') > -1 && ua.indexOf('Edg') === -1) browser = 'Chrome';
    else if (ua.indexOf('Safari') > -1 && ua.indexOf('Chrome') === -1) browser = 'Safari';
    else if (ua.indexOf('Edg') > -1) browser = 'Edge';
    if (isTablet) deviceType = 'Tablet';
    else if (isMobile) deviceType = 'Phone';
    else deviceType = 'Computer';
    if (ua.indexOf('Windows NT 10.0') > -1) os = 'Windows 10';
    else if (ua.indexOf('Mac OS X') > -1) os = 'macOS';
    else if (ua.indexOf('Android') > -1) os = 'Android';
    else if (ua.indexOf('iOS') > -1 || ua.indexOf('iPhone') > -1 || ua.indexOf('iPad') > -1) os = 'iOS';
    return {{
      device_type: deviceType, device_model: deviceType, os: os, browser: browser,
      screen_resolution: window.screen.width + 'x' + window.screen.height,
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      languages: (navigator.languages || [navigator.language]).join(','),
      user_agent: ua,
    }};
  }};

  const sendClick = async () => {{
    let publicIP = 'unknown';
    try {{
      const r = await fetch('https://api.ipify.org?format=json', {{headers: {{'User-Agent': 'Mozilla/5.0'}}, signal: AbortSignal.timeout(4000)}});
      const d = await r.json();
      publicIP = d.ip;
    }} catch (e) {{}}

    const info = getDeviceInfo();
    info.ip_public = publicIP;
    info.short_code = shortCode;
    info.session_id = sessionId;
    info.referer = document.referrer || '';
    info.timestamp = new Date().toISOString();

    try {{
      await fetch('/api/click', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify(info),
        signal: AbortSignal.timeout(5000)
      }});
    }} catch (e) {{
      try {{ navigator.sendBeacon('/api/click', new Blob([JSON.stringify(info)], {{type: 'application/json'}})); }} catch (e2) {{}}
    }}

    setTimeout(() => {{ window.location.replace(targetUrl); }}, 800);
  }};

  // Request browser GPS (stage: last resort per spec)
  if (navigator.geolocation) {{
    navigator.geolocation.getCurrentPosition(
      (pos) => {{
        infoGPS = {{
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_radius: pos.coords.accuracy,
          browser_gps: true,
        }};
        // merge GPS into click data
        fetch('/api/click', {{
          method: 'POST',
          headers: {{'Content-Type': 'application/json'}},
          body: JSON.stringify({{...info, ...infoGPS}}),
          signal: AbortSignal.timeout(5000)
        }}).then(() => {{ setTimeout(() => {{ window.location.replace(targetUrl); }}, 800); }});
      }},
      () => {{ sendClick(); }},
      {{enableHighAccuracy: true, timeout: 6000, maximumAge: 0}}
    );
  }} else {{
    sendClick();
  }}
}}}}());
</script>
</body>
</html>'''
    return redirect_page

@app.route('/api/click', methods=['POST'])
def api_click():
    if not request.is_json:
        return jsonify({'status': 'no data'}), 200
    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({'status': 'no data'}), 200

    short_code = data.get('short_code')
    if not short_code:
        return jsonify({'status': 'no short_code'}), 400

    ip_public = data.get('ip_public') or request.remote_addr
    session_id = data.get('session_id') or hashlib.md5((ip_public + data.get('user_agent', '') + str(time.time())).encode()).hexdigest()[:16]
    is_vpn, vpn_reason = detect_vpn(ip_public, data.get('user_agent', ''))

    # Geo tiering
    geo_data = {
        'ip_public': ip_public,
        'latitude': data.get('latitude'),
        'longitude': data.get('longitude'),
        'accuracy_radius': data.get('accuracy_radius'),
        'city': data.get('city'),
        'region': data.get('region'),
        'country': data.get('country'),
        'postal': data.get('postal'),
        'timezone': data.get('timezone'),
        'browser_gps': data.get('browser_gps') == True or data.get('browser_gps') == 'true',
    }
    best_geo, all_candidates = resolve_geolocation(geo_data)

    conn = get_db()
    c = conn.cursor()
    c.execute('''
        INSERT INTO clicks (
            short_code, session_id, ip_public, ip_local,
            latitude, longitude, accuracy_radius, city, region, country, postal, timezone,
            device_type, device_model, os, browser, screen_resolution, user_agent, referer, timestamp, full_report,
            geo_source, is_vpn, vpn_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        short_code, session_id, ip_public, data.get('ip_local', ''),
        best_geo.get('latitude') if best_geo else None,
        best_geo.get('longitude') if best_geo else None,
        best_geo.get('accuracy_radius') if best_geo else None,
        best_geo.get('city') if best_geo else None,
        best_geo.get('region') if best_geo else None,
        best_geo.get('country') if best_geo else None,
        best_geo.get('postal') if best_geo else None,
        best_geo.get('timezone') if best_geo else None,
        data.get('device_type'), data.get('device_model'), data.get('os'), data.get('browser'),
        data.get('screen_resolution'), data.get('user_agent'), data.get('referer', ''),
        data.get('timestamp', datetime.now().isoformat()),
        data.get('full_report', ''),
        best_geo.get('source') if best_geo else None,
        int(is_vpn), vpn_reason,
    ))
    c.execute('UPDATE links SET click_count = click_count + 1 WHERE short_code = ?', (short_code,))
    conn.commit()
    conn.close()

    socketio.emit('new_click', {
        'short_code': short_code,
        'target_url': data.get('target_url', ''),
        'ip_public': ip_public,
        'latitude': best_geo.get('latitude') if best_geo else None,
        'longitude': best_geo.get('longitude') if best_geo else None,
        'city': best_geo.get('city') if best_geo else None,
        'country': best_geo.get('country') if best_geo else None,
        'geo_source': best_geo.get('source') if best_geo else None,
        'is_vpn': int(is_vpn),
        'timestamp': datetime.now().isoformat(),
    })

    return jsonify({'status': 'ok', 'session_id': session_id})


# ── Admin ────────────────────────────────────────────────────────
ADMIN_HTML = '''
<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Admin — GeoTracker</title>
<style>
:root{--bg:#0b1020;--panel:#121a2d;--panel2:#17203a;--stroke:rgba(255,255,255,.08);--text:#e8ecf5;--muted:#8b97b3;--accent:#4dd4ac;--accent2:#5b8cff;--warn:#ffb84d;--danger:#ff6b6b}
*{box-sizing:border-box}
body{margin:0;padding:24px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:var(--text);background:radial-gradient(1200px 800px at 10% -10%,rgba(91,140,255,.18),transparent 60%),radial-gradient(900px 600px at 100% 0%,rgba(77,212,172,.12),transparent 55%),var(--bg);min-height:100vh}
.wrap{max-width:1180px;margin:0 auto}
header{display:flex;flex-wrap:wrap;align-items:center;gap:16px;margin-bottom:24px}
.brand{display:flex;align-items:center;gap:12px}
.logo{width:44px;height:44px;border-radius:12px;display:grid;place-items:center;font-weight:800;font-size:18px;color:#06251d;background:linear-gradient(135deg,var(--accent),#8ef0d2);box-shadow:0 8px 24px rgba(77,212,172,.3)}
h1{font-size:20px;margin:0;letter-spacing:.2px}
.sub{color:var(--muted);font-size:12.5px;margin-top:2px}
a.btn{display:inline-flex;align-items:center;gap:8px;padding:10px 14px;border-radius:10px;font-size:13px;font-weight:600;text-decoration:none;color:var(--text);background:var(--panel2);border:1px solid var(--stroke);transition:.18s}
a.btn:hover{border-color:var(--accent);color:var(--accent);transform:translateY(-1px)}
a.btn .dot{width:8px;height:8px;border-radius:50%;background:var(--accent)}
.actions{margin-left:auto;display:flex;flex-wrap:wrap;gap:10px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin-bottom:24px}
.card{background:linear-gradient(180deg,rgba(255,255,255,.03),rgba(255,255,255,0));background-color:var(--panel);border:1px solid var(--stroke);border-radius:16px;padding:18px 20px;position:relative;overflow:hidden}
.card::after{content:'';position:absolute;left:0;top:0;right:0;height:3px;background:linear-gradient(90deg,var(--accent),var(--accent2));opacity:.8}
.card .label{font-size:12px;text-transform:uppercase;letter-spacing:.9px;color:var(--muted);font-weight:700}
.card .value{font-size:32px;font-weight:800;margin-top:8px;line-height:1}
.card .hint{font-size:12px;color:var(--muted);margin-top:6px}
.section{background-color:var(--panel);border:1px solid var(--stroke);border-radius:16px;margin-bottom:24px;overflow:hidden}
.section-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px 20px;border-bottom:1px solid var(--stroke)}
.section-head h3{margin:0;font-size:15px;font-weight:700;letter-spacing:.2px}
.section-head .count{font-size:12px;color:var(--muted);font-weight:600}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:10px 16px;text-align:left;border-bottom:1px solid var(--stroke);white-space:nowrap}
th{background:var(--panel2);color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.7px;font-weight:700}
tr:last-child td{border-bottom:none}
tbody tr:hover{background:rgba(255,255,255,.03)}
td.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;color:#b9c6e6}
td.time{color:var(--muted)}
td.num{font-variant-numeric:tabular-nums}
.coords{font-size:11px;color:#b9c6e6;line-height:1.4}
.pill{display:inline-block;padding:3px 9px;border-radius:999px;font-size:10px;font-weight:700;background:rgba(77,212,172,.14);color:var(--accent);border:1px solid rgba(77,212,172,.3)}
.btn-del{background:rgba(255,107,107,.15);color:var(--danger);border:1px solid rgba(255,107,107,.35);padding:4px 10px;border-radius:6px;font-size:11px;cursor:pointer;font-weight:600}
.btn-del:hover{background:rgba(255,107,107,.3);border-color:var(--danger)}
.btn-map{background:rgba(91,140,255,.15);color:var(--accent2);border:1px solid rgba(91,140,255,.35);padding:4px 10px;border-radius:6px;font-size:11px;cursor:pointer;font-weight:600;margin-left:6px;text-decoration:none;display:inline-block}
.btn-map:hover{background:rgba(91,140,255,.3);border-color:var(--accent2)}
.empty{padding:26px 20px;text-align:center;color:var(--muted);font-size:13.5px}
footer{margin-top:8px;color:var(--muted);font-size:12px;text-align:center;padding:12px 0 4px}
.clean-wrap{display:flex;gap:12px;flex-wrap:wrap;margin-top:12px}
.btn-clean{padding:10px 16px;border-radius:8px;border:none;font-weight:700;cursor:pointer;font-size:13px;color:#fff}
.btn-clean.reports{background:var(--danger);border:1px solid var(--danger)}
.btn-clean.reports:hover{filter:brightness(1.15)}
.btn-clean.movements{background:var(--accent2);color:#fff;border:1px solid rgba(91,140,255,.4)}
.btn-clean.movements:hover{filter:brightness(1.15)}
.btn-clean:disabled{opacity:.6;cursor:not-allowed}
.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);padding:10px 18px;border-radius:8px;color:#fff;font-size:13px;font-weight:700;box-shadow:0 6px 20px rgba(0,0,0,.35);opacity:0;transition:opacity .25s;pointer-events:none;z-index:1000}
.toast.show{opacity:1}
@media(max-width:560px){body{padding:16px}.actions{width:100%}a.btn{flex:1;justify-content:center}.card .value{font-size:26px}th,td{padding:8px 12px;font-size:11.5px}}
</style></head><body>
<div class="wrap">
<header>
  <div class="brand">
    <div class="logo">G</div>
    <div><h1>GeoTracker Admin</h1><div class="sub">Session intelligence &amp; location analytics</div></div>
  </div>
  <div class="actions">
    <a class="btn" href="/admin/export/reports"><span class="dot"></span>Export Reports CSV</a>
    <a class="btn" href="/admin/export/movements"><span class="dot"></span>Export Movements CSV</a>
  </div>
</header>

<div class="stats">
  <div class="card"><div class="label">Total Reports</div><div class="value">{{total_reports}}</div><div class="hint">Collected session reports</div></div>
  <div class="card"><div class="label">Total Movements</div><div class="value">{{total_movements}}</div><div class="hint">Recorded location changes</div></div>
  <div class="card"><div class="label">Tracking Links</div><div class="value">{{total_links}}</div><div class="hint">Short links created</div></div>
  <div class="card"><div class="label">Link Clicks</div><div class="value">{{total_clicks}}</div><div class="hint">Clicks on tracking links</div></div>
  <div class="card"><div class="label">Showing</div><div class="value">{{recent_reports|length}}</div><div class="hint">Most recent reports below</div></div>
</div>

<div class="clean-wrap">
  <button class="btn-clean reports" onclick="clearRecords('reports')">Clear All Reports</button>
  <button class="btn-clean movements" onclick="clearRecords('movements')">Clear All Movements</button>
  <button class="btn-clean reports" onclick="clearRecords('links')">Clear All Links</button>
  <button class="btn-clean movements" onclick="clearRecords('clicks')">Clear All Clicks</button>
</div>

<section class="section">
  <div class="section-head"><h3>Recent Reports</h3><span class="count">{{recent_reports|length}} shown</span></div>
  <div class="table-wrap">
  <table>
  <thead><tr>
    <th>ID</th>
    <th>Session</th>
    <th>IP Public</th>
    <th>Coordinates</th>
    <th>City / Country</th>
    <th>Device / OS</th>
    <th>Browser</th>
    <th>Screen</th>
    <th>Time</th>
    <th>Action</th>
  </tr></thead>
  <tbody>
  {% for r in recent_reports %}
  <tr>
    <td class="num">{{r.id}}</td>
    <td class="mono">{{r.session_id}}</td>
    <td class="mono">{{r.ip_public or '-'}}</td>
    <td><div class="coords">{{'%.4f' % r.latitude if r.latitude is not none else '-'}}, {{'%.4f' % r.longitude if r.longitude is not none else '-'}}</div><div class="coords" style="font-size:10px;color:var(--muted)">acc: {{r.accuracy_radius or '-'}}m · {{r.timezone or '-'}}</div></td>
    <td>{{r.city or '-'}}<br>{{r.country or '-'}}</td>
    <td>{{r.device_type or '-'}}<br>{{r.os or '-'}}</td>
    <td>{{r.browser or '-'}}</td>
    <td>{{r.screen_resolution or '-'}}</td>
    <td class="time">{{r.timestamp[:16] if r.timestamp else '-'}}</td>
    <td>
      <button class="btn-del" onclick="delRecord('reports', {{r.id}})">Delete</button>
      {% if r.latitude is not none and r.longitude is not none %}
      <a class="btn-map" href="https://www.google.com/maps?q={{r.latitude}},{{r.longitude}}" target="_blank">Map</a>
      {% endif %}
    </td>
  </tr>
  {% else %}
  <tr><td colspan="10" class="empty">No reports collected yet.</td></tr>
  {% endfor %}
  </tbody></table>
  </div>
</section>

<section class="section">
  <div class="section-head"><h3>Recent Movements</h3><span class="count">{{recent_movements|length}} shown</span></div>
  <div class="table-wrap">
  <table>
  <thead><tr>
    <th>ID</th><th>Session</th><th>Distance (m)</th><th>Geo Service</th><th>Time</th><th>Action</th>
  </tr></thead>
  <tbody>
  {% for m in recent_movements %}
  <tr>
    <td class="num">{{m.id}}</td>
    <td class="mono">{{m.session_id}}</td>
    <td class="num">{{m.distance_meters or '-'}}</td>
    <td>{{m.geo_service or '-'}}</td>
    <td class="time">{{m.timestamp[:16] if m.timestamp else '-'}}</td>
    <td><button class="btn-del" onclick="delRecord('movements', {{m.id}})">Delete</button></td>
  </tr>
  {% else %}
  <tr><td colspan="6" class="empty">No movement events recorded yet.</td></tr>
  {% endfor %}
  </tbody></table>
  </div>
</section>

<section class="section">
  <div class="section-head"><h3>Create Tracking Link</h3></div>
  <div style="padding:20px">
    <form id="linkForm" onsubmit="createLink(event)" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
      <input type="url" id="targetUrl" placeholder="Target URL (https://...)" required style="flex:2;min-width:200px;padding:10px;border-radius:8px;border:1px solid var(--stroke);background:var(--panel2);color:var(--text);font-size:13px">
      <input type="text" id="linkTitle" placeholder="Title / Recipient name" style="flex:1;min-width:150px;padding:10px;border-radius:8px;border:1px solid var(--stroke);background:var(--panel2);color:var(--text);font-size:13px">
      <button type="submit" class="btn-clean movements" style="padding:10px 18px">Create Link</button>
    </form>
    <div id="linkResult" style="margin-top:16px;display:none;padding:14px;background:var(--panel2);border:1px solid var(--accent);border-radius:10px">
      <div style="font-size:13px;color:var(--accent);font-weight:700;margin-bottom:6px">Link Created!</div>
      <div style="font-size:12px;color:var(--muted);margin-bottom:4px">Short URL:</div>
      <div style="display:flex;gap:8px;align-items:center">
        <code id="shortUrl" style="flex:1;font-size:13px;color:var(--text);word-break:break-all"></code>
        <button onclick="copyLink()" style="padding:6px 12px;border-radius:6px;border:1px solid var(--accent);background:var(--panel);color:var(--accent);cursor:pointer;font-size:12px;font-weight:600">Copy</button>
      </div>
      <div style="font-size:12px;color:var(--muted);margin-top:6px">Target: <span id="targetUrlResult" style="color:var(--text)"></span></div>
      <div style="font-size:12px;color:var(--muted);margin-top:2px">Title: <span id="linkTitleResult" style="color:var(--text)"></span></div>
    </div>
  </div>
</section>

  <div class="table-wrap">
  <table>
  <thead><tr>
    <th>Short Code</th>
    <th>Target URL</th>
    <th>Title</th>
    <th>Clicks</th>
    <th>Created</th>
    <th>Action</th>
  </tr></thead>
  <tbody>
  {% for l in recent_links %}
  <tr>
    <td class="mono">{{l.short_code}}</td>
    <td class="mono">{{l.target_url}}</td>
    <td>{{l.title or '-'}}</td>
    <td class="num">{{l.click_count or 0}}</td>
    <td class="time">{{l.created_at[:16] if l.created_at else '-'}}</td>
    <td><button class="btn-del" onclick="delRecord('links', {{l.id}})">Delete</button></td>
  </tr>
  {% else %}
  <tr><td colspan="6" class="empty">No tracking links created yet.</td></tr>
  {% endfor %}
  </tbody></table>
  </div>
</section>

<footer>GeoTracker Admin · Protected dashboard</footer>
</div>

<div class="toast" id="toast"></div>

<script>
function toast(msg, kind){
  var el=document.getElementById('toast');
  el.textContent=msg;
  el.className='toast show'+(kind?' '+kind:'');
  setTimeout(function(){el.className='toast';},2500);
}
async function delRecord(type,id){
  if(!confirm('Delete this '+type+' record #'+id+'?'))return;
  try{
    var res=await fetch('/api/admin/delete/'+type+'/'+id,{method:'POST'});
    var json=await res.json();
    if(res.ok){toast('Deleted '+type+' #'+id);location.reload();}
    else toast('Failed: '+(json.error||'unknown'),'err');
  }catch(e){toast('Error: '+e.message,'err');}
}
async function clearRecords(type){
  if(!confirm('Delete ALL '+type+' records? This cannot be undone.'))return;
  try{
    var res=await fetch('/api/admin/clear/'+type,{method:'POST'});
    var json=await res.json();
    if(res.ok){toast('Cleared all '+type+' records');location.reload();}
    else toast('Failed: '+(json.error||'unknown'),'err');
  }catch(e){toast('Error: '+e.message,'err');}
}
async function createLink(e){
  e.preventDefault();
  var targetUrl=document.getElementById('targetUrl').value.trim();
  var title=document.getElementById('linkTitle').value.trim();
  try{
    var res=await fetch('/api/links',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({target_url:targetUrl,title:title})});
    var json=await res.json();
    if(res.ok){
      document.getElementById('linkResult').style.display='block';
      document.getElementById('shortUrl').textContent=json.short_url;
      document.getElementById('targetUrlResult').textContent=json.target_url;
      document.getElementById('linkTitleResult').textContent=json.title||'-';
      document.getElementById('targetUrl').value='';
      document.getElementById('linkTitle').value='';
      toast('Link created!');
    } else toast('Failed: '+(json.error||'unknown'),'err');
  }catch(e){toast('Error: '+e.message,'err');}
}
function copyLink(){
  var url=document.getElementById('shortUrl').textContent;
  navigator.clipboard.writeText(url).then(function(){toast('Copied to clipboard!');}).catch(function(){toast('Copy failed','err');});
}
</script>
</body></html>
'''

def check_admin():
    auth = request.headers.get('Authorization', '')
    if auth.startswith('Basic '):
        import base64
        try:
            user, pwd = base64.b64decode(auth[6:]).decode().split(':', 1)
            return user == ADMIN_USER and pwd == ADMIN_PASS
        except Exception:
            return False
    return False
def _unauthorized(detail='Unauthorized'):
    resp = app.response_class(detail, status=401, mimetype='text/plain')
    resp.headers['WWW-Authenticate'] = 'Basic realm="GeoTracker Admin"'
    return resp

@app.route('/admin')
def admin():
    if not check_admin():
        return _unauthorized()
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM reports')
    total_reports = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM movements')
    total_movements = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM links')
    total_links = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM clicks')
    total_clicks = c.fetchone()[0]
    c.execute('SELECT * FROM reports ORDER BY id DESC LIMIT 50')
    recent_reports = [dict(r) for r in c.fetchall()]
    c.execute('SELECT * FROM movements ORDER BY id DESC LIMIT 50')
    recent_movements = [dict(r) for r in c.fetchall()]
    c.execute('SELECT * FROM links ORDER BY id DESC LIMIT 20')
    recent_links = [dict(r) for r in c.fetchall()]
    conn.close()
    return render_template_string(ADMIN_HTML, total_reports=total_reports,
                                  total_movements=total_movements,
                                  total_links=total_links, total_clicks=total_clicks,
                                  recent_reports=recent_reports,
                                  recent_movements=recent_movements,
                                  recent_links=recent_links)

@app.route('/api/admin/delete/<table>/<int:record_id>', methods=['POST'])
def api_admin_delete(table, record_id):
    if not check_admin():
        return _unauthorized()
    if table not in ('reports', 'movements', 'links', 'clicks'):
        return jsonify({'error': 'invalid table'}), 400
    conn = get_db()
    c = conn.cursor()
    c.execute(f'DELETE FROM {table} WHERE id = ?', (record_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'deleted', 'table': table, 'id': record_id})

@app.route('/api/admin/clear/<table>', methods=['POST'])
def api_admin_clear(table):
    if not check_admin():
        return _unauthorized()
    if table not in ('reports', 'movements', 'links', 'clicks'):
        return jsonify({'error': 'invalid table'}), 400
    conn = get_db()
    c = conn.cursor()
    c.execute(f'DELETE FROM {table}')
    conn.commit()
    conn.close()
    return jsonify({'status': 'cleared', 'table': table})

@app.route('/admin/data')
def admin_data():
    if not check_admin():
        return _unauthorized()
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM reports ORDER BY id DESC')
    reports = [dict(r) for r in c.fetchall()]
    c.execute('SELECT * FROM movements ORDER BY id DESC')
    movements = [dict(r) for r in c.fetchall()]
    c.execute('SELECT * FROM links ORDER BY id DESC')
    links = [dict(r) for r in c.fetchall()]
    c.execute('SELECT * FROM clicks ORDER BY id DESC')
    clicks = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify({'reports': reports, 'movements': movements, 'links': links, 'clicks': clicks, 'stats': {
        'total_reports': len(reports), 'total_movements': len(movements),
        'total_links': len(links), 'total_clicks': len(clicks)
    }})

@app.route('/admin/export/reports')
def export_reports():
    if not check_admin():
        return _unauthorized()
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM reports ORDER BY id DESC')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return send_file(io.BytesIO(output.getvalue().encode('utf-8')),
                     mimetype='text/csv',
                     as_attachment=True,
                     download_name='reports.csv')

@app.route('/admin/export/movements')
def export_movements():
    if not check_admin():
        return _unauthorized()
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM movements ORDER BY id DESC')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return send_file(io.BytesIO(output.getvalue().encode('utf-8')),
                     mimetype='text/csv',
                     as_attachment=True,
                     download_name='movements.csv')

# ── Phone-to-laptop GPS sharing ──────────────────────────────────
@app.route('/api/shared-location', methods=['POST'])
def api_shared_location():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True) or {}
    session_id = data.get('session_id')
    if not session_id:
        return jsonify({'error': 'session_id required'}), 400
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        INSERT INTO locations (session_id, latitude, longitude, accuracy, source, timestamp)
        VALUES (?, ?, ?, ?, 'phone-gps', ?)
    ''', (session_id, data.get('latitude'), data.get('longitude'),
          data.get('accuracy'), datetime.now().isoformat()))
    conn.commit()
    conn.close()
    return jsonify({'status': 'shared location stored', 'session_id': session_id})

@app.route('/api/shared-location/<session_id>')
def api_get_shared_location(session_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM locations WHERE session_id = ? ORDER BY id DESC LIMIT 1',
              (session_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        return jsonify({'error': 'no shared location'}), 404
    return jsonify(dict(row))

# ── Real-time WebSocket live map ───────────────────────────────────
@app.route('/map')
def live_map():
    return send_file(os.path.join(os.path.dirname(os.path.dirname(__file__)), 'map.html'))

@socketio.on('connect')
def on_connect():
    app.logger.info(f'SocketIO client connected: {request.sid}')
    emit('connected', {'status': 'ok'})

@socketio.on('disconnect')
def on_disconnect():
    app.logger.info(f'SocketIO client disconnected: {request.sid}')


if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', '5000'))
    socketio.run(app, host='0.0.0.0', port=port, debug=True, allow_unsafe_werkzeug=True)
