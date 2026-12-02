# Smart Attendance System — API Documentation

## Base URL

```
http://localhost:8000
```

## Authentication

All protected endpoints require a Firebase ID token in the `Authorization` header:

```
Authorization: Bearer <firebase_id_token>
```

---

## Endpoints

### 1. Authentication

#### POST `/api/auth/login`

Verify a Firebase ID token and get user profile with role.

**Request Body:**
```json
{
  "id_token": "eyJhbGciOiJSUzI1NiIs..."
}
```

**Response:**
```json
{
  "uid": "abc123",
  "email": "teacher@school.com",
  "name": "Prof. Sharma",
  "role": "teacher",
  "token": "eyJhbGciOiJSUzI1NiIs..."
}
```

---

### 2. Attendance

#### POST `/api/attendance/start`

Start a new attendance session. **Teacher only.**

**Request Body:**
```json
{
  "subjectId": "CS301"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Attendance session started",
  "session": {
    "sessionId": "session_20260908_143500_a1b2c3",
    "subjectId": "CS301",
    "teacherId": "uid123",
    "startTime": "2026-09-08T14:35:00",
    "endTime": "2026-09-08T14:40:00",
    "status": "active",
    "timeRemaining": 300,
    "markedCount": 0
  }
}
```

#### POST `/api/attendance/stop`

Stop the current attendance session. **Teacher only.**

**Response:**
```json
{
  "success": true,
  "message": "Attendance session stopped",
  "data": {
    "sessionInfo": { ... },
    "results": [
      {
        "registrationNumber": "23CE001",
        "name": "Aman Kumar",
        "confidence": 0.8542,
        "recognizedAt": "2026-09-08T14:36:12",
        "frameNumber": 150
      }
    ]
  }
}
```

#### GET `/api/attendance/status`

Get the current session status.

#### GET `/api/attendance/history`

Get attendance history. Supports query parameters:

| Parameter | Type | Description |
|-----------|------|-------------|
| `subjectId` | string | Filter by subject |
| `studentId` | string | Filter by student |
| `date` | string | Filter by date (YYYY-MM-DD) |
| `sessionId` | string | Filter by session |

**Response:**
```json
{
  "success": true,
  "records": [
    {
      "studentId": "23CE001",
      "studentName": "Aman Kumar",
      "subjectId": "CS301",
      "date": "2026-09-08",
      "time": "14:36:12",
      "status": "present",
      "confidence": 0.8542,
      "sessionId": "session_20260908_143500_a1b2c3"
    }
  ],
  "total": 1
}
```

#### GET `/api/attendance/stats/{student_id}`

Get attendance statistics for a student.

#### GET `/api/attendance/export`

Export attendance as CSV file. Supports same filters as `/history`.

---

### 3. Students

#### GET `/api/students/`

Get all students.

#### GET `/api/students/{registration_number}`

Get a single student.

#### POST `/api/students/`

Create a new student. **Teacher only.**

**Request Body:**
```json
{
  "registrationNumber": "23CE003",
  "name": "New Student",
  "branch": "Computer Engineering",
  "semester": "5",
  "email": "student@school.com"
}
```

#### PUT `/api/students/{registration_number}`

Update a student. **Teacher only.**

#### DELETE `/api/students/{registration_number}`

Delete a student. **Teacher only.**

---

### 4. Subjects

#### GET `/api/subjects/`

Get all subjects. Supports `?teacherId=` filter.

#### POST `/api/subjects/`

Create a new subject. **Teacher only.**

**Request Body:**
```json
{
  "subjectId": "CS301",
  "subjectName": "Data Structures",
  "teacherId": "uid123"
}
```

---

### 5. WebSocket

#### WS `/ws/attendance`

Real-time attendance streaming. Sends JSON messages:

**Frame update:**
```json
{
  "type": "frame",
  "data": {
    "frame": "<base64_jpeg>",
    "faces": [
      {
        "bbox": [100, 50, 300, 350],
        "name": "Aman Kumar",
        "registrationNumber": "23CE001",
        "confidence": 0.85,
        "is_known": true
      }
    ],
    "sessionInfo": { ... }
  }
}
```

**Student recognized:**
```json
{
  "type": "student_recognized",
  "data": {
    "registrationNumber": "23CE001",
    "name": "Aman Kumar",
    "confidence": 0.8542,
    "time": "14:36:12",
    "isNew": true
  }
}
```

**Session ended:**
```json
{
  "type": "session_end",
  "data": [ ... ]
}
```

---

### 6. Health Check

#### GET `/api/health`

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "face_engine_ready": true,
  "embeddings_loaded": 25,
  "session_active": false
}
```
