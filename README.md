# 🎯 Smart Attendance System

An AI-powered attendance management system that uses face recognition to automatically mark student attendance. Built with FastAPI, React, InsightFace, and Firebase.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react)
![Firebase](https://img.shields.io/badge/Firebase-Firestore-FFCA28?logo=firebase)
![AI](https://img.shields.io/badge/AI-InsightFace-green)

---

## 📋 Features

### Teacher Dashboard
- 🎬 **Start/Stop Attendance** with one click
- 📸 **Live webcam preview** with face detection bounding boxes
- ⏱️ **5-minute countdown timer** with auto-stop
- 🟢 **Real-time recognition** — green box for known, red for unknown
- 📊 **Attendance history** with filters and CSV export
- 📈 **Session logs** and statistics

### Student Dashboard
- 📊 **Overall attendance percentage** with circular gauge
- 📈 **Subject-wise breakdown** with bar charts
- 📅 **Attendance calendar** heatmap
- 📋 **Recent attendance history**
- 👤 **Profile page**

### AI Pipeline
- 🔍 **Face detection** using RetinaFace
- 🧠 **Face recognition** using ArcFace (InsightFace `buffalo_l` model)
- ⚡ **Duplicate prevention** — each student marked only once per session
- 🚫 **Unknown faces** are never stored or marked
- 🔄 **Automatic embedding generation** from dataset on startup

---

## 🏗️ Architecture

```
┌──────────────┐     HTTP/WS      ┌──────────────┐
│   React +    │◄────────────────►│   FastAPI     │
│   Material   │                  │   Backend     │
│   UI (Vite)  │                  │               │
└──────────────┘                  └──────┬───────┘
                                         │
                    ┌────────────────────┼────────────────────┐
                    │                    │                    │
              ┌─────▼─────┐      ┌──────▼──────┐     ┌──────▼──────┐
              │  Firebase  │      │ Recognition │     │   Camera    │
              │  Firestore │      │   Engine    │     │   Module    │
              │  Auth      │      │ InsightFace │     │  Webcam/    │
              │  Storage   │      │             │     │  ESP32-CAM  │
              └────────────┘      └─────────────┘     └─────────────┘
```

---

## 📁 Project Structure

```
IoT/
├── backend/                    # FastAPI backend
│   ├── main.py                 # App entry point + WebSocket
│   ├── config.py               # Settings (from .env)
│   ├── requirements.txt        # Python dependencies
│   ├── .env.example            # Environment template
│   ├── routes/                 # API route handlers
│   │   ├── auth.py             # POST /api/auth/login
│   │   ├── attendance.py       # Attendance session APIs
│   │   ├── students.py         # Student CRUD
│   │   └── subjects.py         # Subject CRUD
│   ├── services/               # Business logic layer
│   │   ├── auth_service.py     # Firebase token verification
│   │   ├── attendance_service.py  # Session + recognition loop
│   │   ├── student_service.py  # Student CRUD logic
│   │   └── subject_service.py  # Subject CRUD logic
│   ├── models/
│   │   └── schemas.py          # Pydantic request/response models
│   ├── firebase/
│   │   └── firebase_init.py    # Firebase Admin SDK initialization
│   └── utils/
│       └── helpers.py          # CSV export, date formatting
│
├── recognition/                # AI face recognition engine
│   ├── camera.py               # USB webcam interface (local server mode)
│   ├── face_engine.py          # InsightFace wrapper
│   ├── embedding_generator.py  # Dataset → .npy embeddings
│   ├── recognizer.py           # Embedding comparison
│   └── session_manager.py      # 5-min session + duplicates
│
├── frontend/                   # React + Vite frontend
│   ├── package.json
│   ├── vite.config.js
│   ├── index.html
│   └── src/
│       ├── App.jsx             # Route definitions
│       ├── theme.js            # MUI dark theme
│       ├── firebase.js         # Firebase client config
│       ├── components/         # Reusable UI components
│       ├── pages/              # Page-level components
│       ├── layouts/            # Dashboard layouts
│       ├── services/           # API service layer
│       └── hooks/              # Custom React hooks
│
├── dataset/                    # Student face images
│   ├── 23CE001/                # Folder per student
│   │   ├── 1.jpg
│   │   └── 2.jpg
│   └── 23CE002/
│       └── 1.jpg
│
├── embeddings/                 # Generated .npy embedding files
├── uploads/                    # Temporary uploads
├── logs/                       # Application logs
├── docs/                       # Documentation
│   └── API.md                  # API reference
└── README.md
```

---

## 🚀 Installation

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+
- **Firebase** project with Firestore, Auth, and Storage enabled
- **Webcam** connected to your laptop

### 1. Clone & Navigate

```bash
cd C:\Users\aman1\Desktop\IoT
```

### 2. Firebase Setup

1. Go to [Firebase Console](https://console.firebase.google.com/)
2. Open project: `smart-attendance-system-fd24c`
3. **Authentication** → Enable Email/Password sign-in
4. **Firestore Database** → Create database
5. **Service Account Key**:
   - Project Settings → Service Accounts → Generate New Private Key
   - Save as `serviceAccountKey.json` in the project root

### 3. Create Users in Firebase

In Firebase Console → Authentication → Add User:
- **Teacher**: `teacher@school.com` / `password123`
- **Student**: `student@school.com` / `password123`

Then in Firestore → `users` collection, add documents:

**Teacher document** (doc ID = Firebase UID):
```json
{
  "name": "Prof. Sharma",
  "email": "teacher@school.com",
  "role": "teacher"
}
```

**Student document** (doc ID = Firebase UID):
```json
{
  "name": "Aman Kumar",
  "email": "student@school.com",
  "role": "student",
  "registrationNumber": "23CE001"
}
```

### 4. Create Subjects in Firestore

In `subjects` collection:
```json
{
  "subjectName": "Data Structures",
  "teacherId": "<teacher-firebase-uid>"
}
```

### 5. Prepare Dataset

Place student photos in `dataset/` folder:
```
dataset/
  23CE001/
    1.jpg
    2.jpg
    3.jpg
  23CE002/
    1.jpg
```

### 6. Backend Setup

```bash
cd backend
copy .env.example .env
pip install -r requirements.txt
```

Edit `.env` and set your Firebase credentials path.

### 7. Frontend Setup

```bash
cd frontend
npm install
```

Edit `src/firebase.js` and replace `YOUR_API_KEY` with your actual Firebase API key.

---

## ▶️ Running

### Start Backend

```bash
cd backend
uvicorn main:app --reload
```

The backend runs at `http://localhost:8000`. On first start, it will:
1. Initialize Firebase
2. Download InsightFace model (~300MB, first time only)
3. Scan dataset and generate embeddings
4. Load embeddings into memory

### Start Frontend

```bash
cd frontend
npm run dev
```

The frontend runs at `http://localhost:5173`.

---

## 📡 API Reference

See [docs/API.md](docs/API.md) for complete API documentation.

### Quick Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/login` | Login with Firebase token |
| POST | `/api/attendance/start` | Start attendance session |
| POST | `/api/attendance/stop` | Stop attendance session |
| GET | `/api/attendance/status` | Get session status |
| GET | `/api/attendance/history` | Get attendance records |
| GET | `/api/attendance/export` | Export CSV |
| GET | `/api/students/` | List all students |
| POST | `/api/students/` | Create student |
| PUT | `/api/students/{id}` | Update student |
| DELETE | `/api/students/{id}` | Delete student |
| GET | `/api/subjects/` | List subjects |
| POST | `/api/subjects/` | Create subject |
| WS | `/ws/attendance` | Live recognition stream |

---

## 📷 Camera Architecture

The system uses **browser-based webcam streaming** for cloud compatibility:

```
Teacher's Browser (USB webcam)      Cloud Backend
┌──────────────────────────┐        ┌──────────────────────────────┐
│  getUserMedia() → canvas │─JPEG──>│  WebSocket receives frame    │
│  10fps frame streaming   │        │  InsightFace face detection  │
│  ← annotated result back │<───────│  → returns annotated JPEG    │
└──────────────────────────┘        └──────────────────────────────┘
```

To use a physical webcam attached to the server (local only):
```
# backend/.env
CAMERA_MODE=server
CAMERA_SOURCE=0    # webcam device index
```

---

## 🐳 Docker Deployment

### Build and run locally:
```bash
docker compose up --build
# Open: http://localhost:8000
```

### Deploy to Render / Railway:
1. Push to GitHub
2. Create a Web Service → select **Docker** build method
3. Set environment variables:
   ```
   CAMERA_MODE=browser
   CORS_ORIGINS=https://your-app.onrender.com
   ```
4. Mount `serviceAccountKey.json` as a secret file

> Single-container deployment: backend serves the built React frontend at `/`.

## 🔧 Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, Vite, Material UI 6, Recharts |
| Backend | FastAPI, Uvicorn, Python 3.10+ |
| AI | InsightFace, ONNX Runtime, OpenCV |
| Database | Firebase Firestore |
| Auth | Firebase Authentication |
| Storage | Firebase Storage |
| Real-time | WebSocket |

---

## 📊 Database Schema

### Firestore Collections

**`students`** (doc ID = registration number)
- `name`, `branch`, `semester`, `email`, `photoURL`

**`users`** (doc ID = Firebase UID)
- `name`, `email`, `role`, `registrationNumber` (students only)

**`subjects`** (doc ID = subject code)
- `subjectName`, `teacherId`

**`attendanceSessions`**
- `sessionId`, `subjectId`, `teacherId`, `startTime`, `endTime`, `status`

**`attendance`**
- `studentId`, `studentName`, `subjectId`, `sessionId`, `date`, `time`, `status`, `confidence`

---

## 📄 License

This project is built for educational purposes.
