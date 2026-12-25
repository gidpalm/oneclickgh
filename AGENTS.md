# Project Commands

## Frontend (index.html)
Static HTML file — open directly in browser. Auto-starts tracking on load.

## Backend (backend/)
Flask Python server.

```bash
cd backend
pip install -r requirements.txt
python server.py          # runs on port 5000
```

### Environment variables
- `GOOGLE_GEO_API_KEY` — Google Geolocation API key (for WiFi/cell precision)
- `WIGLE_API_KEY` — WiGLE WiFi BSSID database (optional, for sub-30m precision)
- `MYLNINIKOV_API_KEY` — Mylnikov.org WiFi/cell geolocation (optional)
- `APPLE_WPS_WORKER_URL` — Cloudflare Worker URL for Apple WPS proxy (optional)
- `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` — email config
- `TARGET_EMAIL` — recipient email
- `WEBHOOK_URL` — optional Slack/Discord webhook
- `PORT` — server port (default: 5000)

### Endpoints
- `GET /health` — health check
- `POST /api/geo` — geolocation lookup (WiFi BSSID → Google WPS → cell tower → IP consensus)
- `POST /api/collect` — full data collection (geolocation + fingerprint + DB store + email)
- `POST /api/collect-beacon` — lightweight beacon endpoint
- `POST /api/movement` — movement detection events
- `GET /api/history/<ip>` — IP geolocation history
- `GET /admin` — protected admin dashboard (user: admin, pass: from .env)
- `GET /admin/data` — JSON API for all collected data
- `GET /admin/export/reports` — CSV export of all reports
- `GET /admin/export/movements` — CSV export of all movements
- `POST /api/shared-location` — phone-side GPS submission (phone-to-laptop sharing)
- `GET /api/shared-location/<session_id>` — laptop-side GPS retrieval (poll for shared location)

### Phone-to-Laptop GPS Sharing
When on a mobile hotspot without GPS permission, the laptop generates a session ID and displays a link/QR. The user opens the link on their phone, grants GPS permission on the phone, and the phone's GPS coordinates are shared back to the laptop session.

### Geolocation Precision Layers
1. **WiFi BSSID geolocation** (when data available: ~150m accuracy via Mylnikov.org/Apple WPS/WiGLE)
2. **Cell tower geolocation** (when data available: ~500m-1km via Mylnikov.org)
3. **Google Geolocation API** (WiFi/cell triangulation: ~5-50m with data, ~180km IP-only)
4. **IP consensus** (4+ services: ipapi, ipwho, ipinfo, ip-api + maxmind — ~2-20km accuracy)
5. **Geolocation API** (browser permission-based: ~5-50m GPS/WiFi accuracy — last resort)

Selection logic: WiFi > Google(WiFi/cell) > Cell tower > IP consensus > Google(IP-only)

## Testing
```bash
python -c "import requests; print(requests.get('http://localhost:5000/health').json())"
```
