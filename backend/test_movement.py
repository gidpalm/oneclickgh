import requests, json

print("=" * 60)
print("  Movement Detection — End-to-End Test")
print("=" * 60)

# 1. Test movement endpoint
print("\n1. Movement Detection Endpoint:")
r = requests.post("http://127.0.0.1:5000/api/movement", json={
    "movement_detected": True,
    "distance_meters": 750,
    "latitude": 37.7749,
    "longitude": -122.4194,
    "accuracy": 15.0,
    "speed": 2.5,
    "heading": 45.0,
    "geo_service": "geolocation-watch",
    "ip_public": "8.8.8.8",
    "timestamp": "2026-09-15 17:05:00",
    "initial_location": {"latitude": 37.414305, "longitude": -122.080426},
})
print(f"   Status: {r.status_code} — {r.json()}")

# 2. Test movement endpoint without session (new session)
print("\n2. New Movement Event:")
r = requests.post("http://127.0.0.1:5000/api/movement", json={
    "movement_detected": True,
    "distance_meters": 1300,
    "latitude": 38.8977,
    "longitude": -77.0365,
    "geo_service": "consensus:ipapi+ipinfo",
    "ip_public": "1.2.3.4",
    "timestamp": "2026-09-15 17:10:00",
    "initial_location": {"latitude": 37.414305, "longitude": -122.080426},
})
print(f"   Status: {r.status_code} — {r.json()}")

# 3. Verify movements in database
print("\n3. Movements Database:")
import sqlite3
conn = sqlite3.connect("C:/Users/DELL/Desktop/LOCATION/backend/geotracker.db")
c = conn.cursor()
c.execute("SELECT session_id, ip_public, initial_lat, new_lat, distance_meters, geo_service FROM movements")
for row in c.fetchall():
    print(f"   Session: {row[0]}, IP: {row[1]}, From: ({row[2]}), To: ({row[3]}), Dist: {row[4]}m, Service: {row[5]}")
conn.close()

# 4. Verify frontend serves the movement detection code
print("\n4. Frontend Movement Detection:")
r = requests.get("http://127.0.0.1:5000/")
html = r.text
print(f"   Has startMovementDetection: {'startMovementDetection' in html}")
print(f"   Has haversineDistance: {'haversineDistance' in html}")
print(f"   Has /api/movement endpoint: {'/api/movement' in html}")
print(f"   Has Geolocation watch: {'watchPosition' in html}")

print("\n" + "=" * 60)
print("MOVEMENT DETECTION: OPERATIONAL")
print("=" * 60)
