# GeoTracker — Web-Based Geolocation Recon System

A cybersecurity education project demonstrating how precise location and device intelligence can be extracted from a web browser **without requiring Geolocation API permission**.

## Architecture

```
┌─────────────────┐         ┌─────────────────────────────┐
│  index.html     │  POST   │  backend/server.py (Flask)   │
│  (Browser)      │───────→ │  Port 5000                  │
│                 │         │                             │
│  Auto-collects: │         │  Multi-source geolocation:  │
│  • Public IP    │         │  • ipapi.co, ipwho.is       │
│  • Local IP     │         │  • ipinfo, bigdatacloud     │
│  • Device FP    │         │  • Google Geolocation API   │
│  • Canvas/WebGL │         │                             │
│  • Audio FP     │         │  Data storage:              │
│  • Network data │         │  • SQLite database           │
│  • STUN RTT     │         │                             │
│                 │         │  Exfiltration:               │
│                 │         │  • SMTP email (server-side)  │
│                 │         │  • Webhook (Slack/Discord)   │
│                 │         │                             │
│  Fallback:      │         │  IP history tracking          │
│  • Beacon API   │         │  Trend analysis               │
│  • Pixel exfil  │         └─────────────────────────────┘
└─────────────────┘
```

## How It Works

### No Permission, Full Location

The Geolocation API (`navigator.geolocation`) requires explicit user permission. This system **never asks for permission** — instead it uses:

1. **Public IP resolution** → `ipapi.org`, `ipify.org` (no permission needed)
2. **IP-to-location mapping** → 5 parallel services queried simultaneously
3. **Result selection** → Best accuracy radius wins
4. **Google Geolocation API** → WiFi/cell tower triangulation (requires `GOOGLE_GEO_API_KEY`)
5. **STUN latency triangulation** → RTT to geographically distributed STUN servers
6. **Local network probing** → Router SSID discovery for WiFi database lookup

### Data Collection Layers

| Layer | Source | Precision |
|-------|--------|-----------|
| IP geolocation | ipapi, ipwho.is, ipinfo | ~2-5 km |
| Google Geolocation API | WiFi BSSID + cell towers | ~5-50 m |
| STUN RTT | 4 distributed STUN servers | Regional (~100-500 km) |
| Browser fingerprint | Canvas/WebGL/audio/fonts | Unique ID |
| Network info | Connection API + WebRTC | RTT, downlink |
| Local probe | Router admin pages | WiFi SSID |

### Exfiltration Channels

1. **Primary**: HTTPS POST to Flask backend (`/api/collect`)
2. **Secondary**: EmailJS client-side (legacy fallback)
3. **Stealth**: Tracking pixel URLs (simulates analytics traffic)
4. **Exit**: Beacon API (`/api/collect-beacon`) — fires even if user closes tab

## Setup

### Backend
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials
python server.py  # runs on port 5000
```

### Frontend
Open `index.html` directly in a browser. Update the backend URL in `sendToBackend()` if deploying to production.

### Environment Variables
- `GOOGLE_GEO_API_KEY` — Google Geolocation API key
- `SMTP_SERVER` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` — Email config
- `TARGET_EMAIL` — Recipient address
- `WEBHOOK_URL` — Optional Slack/Discord webhook

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/api/geo` | Geolocation lookup (parallel services) |
| POST | `/api/collect` | Full data collection + storage + exfiltration |
| POST | `/api/collect-beacon` | Lightweight beacon endpoint |
| GET | `/api/history/<ip>` | IP geolocation history |

## Database Schema

- **reports** — Complete collected data per session
- **ip_history** — Historical geolocation per IP with hit counts

## Defensive Countermeasures

To protect against this technique:
1. **Use a VPN** — Masks real IP address
2. **Use Tor Browser** — Blocks WebRTC, Canvas, WebGL APIs
3. **Content-Security-Policy** — Block outbound requests to geo-APIs and analytics domains
4. **Browser extensions** — uBlock Origin blocks Canvas, WebGL, and WebRTC APIs
5. **Disable JavaScript** — Ultimate defense (site won't work)
6. **Block third-party cookies** — Limits tracking persistence

## Educational Warning

This project is for academic cybersecurity research and education only. Use only on systems you own or have explicit written permission to test.
