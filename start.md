# 🚀 How to Start the App

## Option A — Docker (Recommended for deployment)

```powershell
# From the project root folder
docker compose up --build

# Open browser at:
# http://localhost:8000
```

> Press `Ctrl+C` to stop. Data (dataset, embeddings, logs) persists via mounted volumes.

---

## Option B — Local Development (two terminals)

### First-Time Setup (Virtual Environment & Dependencies)

Run these commands once from the **project root folder**:

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd frontend
npm install
cd ..
```
> If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, or use Command Prompt with `.venv\Scripts\activate.bat`.

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

cd frontend
npm install
cd ..
```

### Terminal 1 — Backend

```powershell
# Activate .venv first if opening a new terminal:
# Windows: .venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
cd backend
python -m uvicorn main:app --reload
```

### Terminal 2 — Frontend

```powershell
cd frontend
npm run dev
```

---

## URLs

| Service  | Local Dev                 | Docker / Deployed        |
|----------|---------------------------|--------------------------|
| Frontend | http://localhost:5173     | http://localhost:8000    |
| Backend  | http://localhost:8000     | http://localhost:8000    |
| API Docs | http://localhost:8000/docs| http://localhost:8000/docs|

## Login Credentials

| Role    | ID         | Password      |
|---------|------------|---------------|
| Admin   | admin      | admin         |
| Teacher | 12345      | Ritesh@1234   |
| Student | 12407347   | Aman@1234     |
| Student | 12401883   | Chandni@1234  |
| Student | 12406752   | Suhaan@1234   |

---

## 📷 USB Webcam Setup

The system uses the **browser's webcam** (USB camera plugged into the teacher's machine).

- Camera permission is requested automatically when you click **Start Session**
- No additional configuration needed
- Works on Render, Railway, and any cloud deployment

To use a different camera index in local server mode, edit `backend/.env`:

```
CAMERA_MODE=server
CAMERA_SOURCE=1   # 0 = first webcam, 1 = second, etc.
```

---

## ☁️ Cloud Deployment (Render / Railway)

1. Push this repo to GitHub
2. Create a new **Web Service** on [Render](https://render.com) or [Railway](https://railway.app)
3. Set **Docker** as the build method
4. Add these environment variables in the dashboard:

```
CAMERA_MODE=browser
CORS_ORIGINS=https://your-app.onrender.com
FIREBASE_CREDENTIALS_PATH=/app/serviceAccountKey.json
```

5. Upload `serviceAccountKey.json` as a secret file (Render: "Secret Files"; Railway: mount via volume)

> The browser's USB webcam is used directly — cloud servers need no physical camera.

---

## 📱 Mobile Access (Same WiFi)

Your PC's current IP: **192.168.0.101**

1. Connect your phone to the **same WiFi** as your PC
2. Open your phone's browser and go to:

| Service  | Mobile URL                              |
|----------|-----------------------------------------|
| Frontend | http://192.168.0.101:5173               |
| Backend  | http://192.168.0.101:8000               |

> **Note:** If your PC's IP changes, update `CORS_ORIGINS` in `backend/.env` with the new IP.
