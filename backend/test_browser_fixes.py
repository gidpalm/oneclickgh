import requests

r = requests.get('http://127.0.0.1:5000/', timeout=3)
html = r.text
print("Frontend:", r.status_code, len(html), "bytes")
print("cellTowerData fixed:", "cell_towers: cellData" in html)
print("No ip-api.io CORS:", "ip-api.io/ip-geolocation" not in html)
print("No geoapi.info CORS:", "geoapi.info" not in html)
print("No bigdatacloud frontend:", "bigdatacloud.net/data/ip?ip" not in html)
print("Favicon:", "link rel" in html and "icon" in html)
print("Permission fallback:", "requestGeolocationPermission" in html)

r = requests.post('http://127.0.0.1:5000/api/geo', json={'ip_public': '8.8.8.8'}, timeout=25)
d = r.json()
print(f"Backend geo: {d['geo_service']} - {d['latitude']:.4f}, {d['longitude']:.4f}")

r = requests.post('http://127.0.0.1:5000/api/geo', json={
    'ip_public': '8.8.8.8',
    'wifi_access_points': [{'bssid': '00:11:22:33:44:55', 'signal': -65}],
}, timeout=15)
d = r.json()
print(f"WiFi geo: {d['geo_service']} - {d['latitude']:.4f}, {d['longitude']:.4f} - {d['accuracy_radius']}m")
