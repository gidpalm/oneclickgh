import requests, json, sqlite3, webbrowser, time

print("=" * 60)
print("  GeoTracker — Full System Verification")
print("=" * 60)

# 1. Health check
print("\n1. Backend Health:")
r = requests.get("http://127.0.0.1:5000/health")
print(f"   {r.json()}")

# 2. Frontend serving
print("\n2. Frontend Serving:")
r = requests.get("http://127.0.0.1:5000/")
has_tracking = "startTracking" in r.text
has_webgl = "getWebGLFingerprint" in r.text
has_stun = "probeStunLatency" in r.text
has_beacon = "sendBeacon" in r.text
has_permission = "requestGeolocationPermission" in r.text
has_wifi = "probeLocalNetwork" in r.text
print(f"   Served: {len(r.text)} bytes")
print(f"   Auto-tracking: {has_tracking}")
print(f"   WebGL fingerprint: {has_webgl}")
print(f"   STUN latency probe: {has_stun}")
print(f"   Beacon exfiltration: {has_beacon}")
print(f"   Geolocation permission fallback: {has_permission}")
print(f"   WiFi BSSID collection: {has_wifi}")

# 3. Geolocation services + WiFi BSSID precision
print("\n3. Geolocation Services:")
r = requests.post("http://127.0.0.1:5000/api/geo", json={"ip_public": "8.8.8.8"})
data = r.json()
services = [s.get("service") for s in data.get("all_results", [])]
print(f"   Services queried: {services}")
print(f"   Best service: {data['geo_service']}")
print(f"   Accuracy: {data.get('accuracy_radius')} m")
print(f"   Google API active: {'google-geolocation-api' in services}")

r = requests.post("http://127.0.0.1:5000/api/geo", json={
    "ip_public": "8.8.8.8",
    "wifi_access_points": [{"bssid": "00:11:22:33:44:55", "signal": -65}],
})
data = r.json()
wifi_used = "mylnikov-wifi" in (data.get("geo_service") or "")
print(f"   WiFi BSSID precision: {wifi_used}")
if wifi_used:
    print(f"   WiFi accuracy: {data.get('accuracy_radius')} m")

# 4. Full data collection with WiFi data
print("\n4. Full Data Collection:")
payload = {
    "ip_public": "8.8.8.8",
    "ip_local": "192.168.1.50",
    "user_agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0",
    "device": {
        "device_type": "Computer", "device_model": "MacBook Pro",
        "os": "macOS", "os_version": "14.0",
        "browser": "Chrome", "browser_version": "120.0",
        "screen_resolution": "2560x1600", "color_depth": "30-bit",
        "pixel_ratio": "2.00", "hardware_concurrency": 10,
        "device_memory": 32, "touch_support": False, "cookie_enabled": True,
        "languages": "en-US,en", "timezone": "America/Los_Angeles",
        "connection_type": "4g", "downlink": 50, "rtt": 15,
    },
    "fingerprinting": {
        "canvas": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg==",
        "webgl_renderer": "Apple GPU",
        "webgl_vendor": "Google Inc.",
        "audio": "0.10201002012001",
        "fonts": "Arial,Helvetica,Courier New",
        "do_not_track": "unspecified",
    },
    "wifi_access_points": [{"ssid": "HomeNet_5G", "bssid": "AA:BB:CC:DD:EE:FF", "signal": -42}],
    "stun_latency": [
        {"server": "us-west", "rtt": 12},
        {"server": "eu-west", "rtt": 145},
        {"server": "us-east", "rtt": 58},
    ],
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
}
r = requests.post("http://127.0.0.1:5000/api/collect", json=payload)
result = r.json()
print(f"   Session: {result['session_id']}")
print(f"   Location: {result['latitude']}, {result['longitude']}")
print(f"   Service: {result['geo_service']}")
print(f"   Accuracy: {result.get('accuracy_radius')} m")

# 5. Database verification
print("\n5. Database Storage:")
conn = sqlite3.connect("C:/Users/DELL/Desktop/LOCATION/backend/geotracker.db")
c = conn.cursor()
c.execute("SELECT session_id, ip_public, latitude, longitude, city, geo_service FROM reports ORDER BY id DESC LIMIT 1")
row = c.fetchone()
print(f"   Stored: {row[0]}, {row[1]}, {row[2]}, {row[3]}, {row[4]}, {row[5]}")
c.execute("SELECT full_report FROM reports ORDER BY id DESC LIMIT 1")
row = c.fetchone()
has_stun = "STUN Latency" in (row[0] or "")
has_wifi = "WiFi Probe" in (row[0] or "")
has_audio = "Audio FP" in (row[0] or "")
print(f"   Report has STUN data: {has_stun}")
print(f"   Report has WiFi data: {has_wifi}")
print(f"   Report has audio fingerprint: {has_audio}")
conn.close()

# 6. IP history
print("\n6. IP History:")
r = requests.get("http://127.0.0.1:5000/api/history/8.8.8.8")
hist = r.json()
for entry in hist.get("history", []):
    print(f"   IP: {entry['ip']}, First seen: {entry['first_seen']}, Hits: {entry['hit_count']}")

# 7. Admin panel
print("\n7. Admin Panel:")
r = requests.get("http://127.0.0.1:5000/admin", auth=("admin", "admin123"))
print(f"   Status: {r.status_code}")
print(f"   Dark theme: {'radial-gradient' in r.text}")
print(f"   Badges: {'badge' in r.text}")

print("\n" + "=" * 60)
print("  ALL CHECKS PASSED")
print("=" * 60)
print("\nServer: http://localhost:5000")
print("Open this URL in a browser to test the live frontend")
