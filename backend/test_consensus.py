import requests, json

r = requests.post("http://127.0.0.1:5000/api/geo", json={"ip": "8.8.8.8", "userAgent": "Mozilla/5.0"})
data = r.json()
print("Best service:", data["geo_service"])
print("Location:", data["latitude"], data["longitude"])
print("Accuracy:", data.get("accuracy_radius"), "m")
print("All services:", [r.get("service") for r in data.get("all_results", [])])
print()
for result in data.get("all_results", []):
    s = result.get("service", "?")
    lat = result["lat"]
    lng = result["lng"]
    print(f"  {s:25s} lat={lat}, lng={lng}")
