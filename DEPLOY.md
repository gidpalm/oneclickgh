# Deployment Guide — GeoTracker to Render / Railway

## Prerequisites
- GitHub account
- Render.com or Railway.app account
- This project pushed to a GitHub repository

## 1. Initialize Git & Push to GitHub

```bash
cd C:\Users\7\Desktop\LOCATION
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

> **Do NOT commit `backend/.env`** — it contains your admin password and API keys.  
> `backend/.env` is in `.gitignore`. Use `backend/.env.example` as a template.

## 2. Render Deployment

1. Go to [Render Dashboard](https://dashboard.render.com/)
2. Click **New +** → **Blueprint** (or **Web Service**)
3. Connect your GitHub repo
4. Render will auto-detect `render.yaml`
5. Add environment variables in the Render dashboard (or via `render.yaml`):
   - `ADMIN_PASSWORD` — your admin password (required)
   - `SECRET_KEY` — random string (auto-generated if omitted)
   - `GOOGLE_GEO_API_KEY`, `WIGLE_API_KEY`, `MYLNINIKOV_API_KEY` — optional
   - `SMTP_*`, `TARGET_EMAIL`, `WEBHOOK_URL` — optional email/webhook
6. Click **Deploy**

### Render Free Tier Notes
- Service spins down after 15 min of inactivity (first request has a cold start)
- SQLite database is **ephemeral** — all collected data is lost on every redeploy
- See the **SQLite Warning** below

## 3. Railway Deployment

1. Go to [Railway Dashboard](https://railway.app/dashboard/)
2. Click **New Project** → **Deploy from GitHub repo**
3. Select your repo
4. Railway detects `railway.toml` and `Procfile`
5. Add environment variables in the Railway dashboard:
   - `ADMIN_PASSWORD`, `SECRET_KEY`, etc.
6. Click **Deploy**

## 4. Access the App

| Path | Description |
|------|-------------|
| `https://your-app.onrender.com/` | Telco Rewards spin-and-win frontend |
| `https://your-app.onrender.com/health` | Health check |
| `https://your-app.onrender.com/api/links` | Create/list tracking links (POST/GET) |
| `https://your-app.onrender.com/t/<code>` | Grabify-style redirect + click tracking |
| `https://your-app.onrender.com/admin` | Admin dashboard (Basic Auth) |
| `https://your-app.onrender.com/map` | Live SocketIO map |
| `https://your-app.onrender.com/admin/data` | JSON export of all data |

### Admin Credentials
- **Username:** `admin`
- **Password:** whatever you set as `ADMIN_PASSWORD` (default from `.env` is `oloboyeGEO123@`)

## ⚠️ SQLite Warning — Critical

The app uses **SQLite** (`geotracker.db`) stored on the local filesystem. On Render/Railway:

- The filesystem is **ephemeral** (reset on every redeploy)
- All collected reports, clicks, movements, and links will be **lost** on redeploy
- Free tier services also sleep/spin down

### Options for Persistent Data

**Option A: Render Persistent Disk (paid)**
- Add a persistent disk in Render dashboard mounted at `/opt/render/project/backend/`
- Update `DB_PATH` in `server.py` to point to the disk

**Option B: External PostgreSQL**
- Replace SQLite with SQLAlchemy + PostgreSQL (requires modifying `server.py`)
- Render/Railway offer managed PostgreSQL add-ons

**Option C: Accept data loss (free tier, testing only)**
- Fine for demos/testing; data resets on each deploy

## 5. Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PORT` | No | `5000` | Server port (auto-set by platform) |
| `ADMIN_USER` | No | `admin` | Admin dashboard username |
| `ADMIN_PASSWORD` | **Yes** | `oloboyeGEO123@` | Admin dashboard password |
| `SECRET_KEY` | No | `dev-secret-change-me` | Flask session secret |
| `GOOGLE_GEO_API_KEY` | No | `` | Google Geolocation API key |
| `WIGLE_API_KEY` | No | `` | WiGLE BSSID database key |
| `MYLNINIKOV_API_KEY` | No | `` | Mylnikov.org WiFi/cell key |
| `APPLE_WPS_WORKER_URL` | No | `` | Apple WPS proxy URL |
| `SMTP_SERVER` | No | `` | Outgoing mail server |
| `SMTP_PORT` | No | `587` | SMTP port |
| `SMTP_USER` | No | `` | SMTP username |
| `SMTP_PASS` | No | `` | SMTP password |
| `TARGET_EMAIL` | No | `` | Email recipient for reports |
| `WEBHOOK_URL` | No | `` | Slack/Discord webhook URL |

## 6. Troubleshooting

**App fails to start:**
- Check `gunicorn` and `eventlet` are in `requirements.txt`
- Verify `async_mode='eventlet'` in `server.py` (already set)
- Check Render/Railway build logs for missing dependencies

**SocketIO not working on live map:**
- Ensure `eventlet` worker class is used in Procfile/startCommand
- Check browser console for WebSocket connection errors

**401 on /admin:**
- Confirm `ADMIN_PASSWORD` env var is set in platform dashboard
- Use `Authorization: Basic base64(admin:yourpassword)` header
