# NexoVAI // Clinical Voice Dispatch System

A production-grade, real-time Multilingual Voice AI Triage & Doctor Appointment Dispatch System built with **Pipecat**, **Google Gemini 3.8 Flash** (with `gemini-3.5-flash-lite` / `gemini-3.5-flash` fallback), **ElevenLabs STT & TTS**, **Silero VAD**, **FastAPI**, **SQLite**, and a **Swiss-inspired tactile React dispatch console**.

---

## Architecture Overview

```
nexovai-clinical-voice-dispatch/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── database.py       # SQLite schema, doctors, slots, atomic booking/cancellation logic
│   │   ├── tools.py          # Gemini function calling schemas & tool execution
│   │   ├── events.py         # Real-time WebSocket event broadcaster (/ws/events)
│   │   ├── bot.py            # Multilingual triage & dispatch pipeline (Gemini 3.8 Flash + fallback)
│   │   └── server.py         # FastAPI application with REST, CORS & WebSockets (/ws/voice, /ws/events)
│   ├── Procfile              # Render/Heroku process command (uvicorn server:app)
│   ├── requirements.txt
│   ├── run.py                # Server launcher script
│   ├── server.py             # Production ASGI entrypoint (uvicorn server:app)
│   └── test_dispatch.py      # Automated verification test suite
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── TopTelemetryBar.jsx     # Telemetry bar with live connection, Scripts toggle, and Try Call
│   │   │   ├── QuickTestScriptsBar.jsx # Collapsible reviewer sample calls (Tenglish + High-Urgency)
│   │   │   ├── DoctorSlotMatrix.jsx    # Doctor grid with tactile live-updating time-slot pills
│   │   │   ├── AppointmentLedger.jsx   # Priority-sorted ledger with urgency badges & doctor briefs
│   │   │   ├── PhoneDrawer.jsx         # Swiss hardware-inspired phone drawer (Braun / Teenage Eng.)
│   │   │   ├── AudioVisualizer.jsx     # Real-time reactive <canvas> frequency waveform
│   │   │   └── ReceiptCard.jsx         # Tactile confirmation receipt cards with triage & language tags
│   │   ├── hooks/
│   │   │   ├── useVoiceCall.js         # Web Audio API ring tones, mic capture, WebSocket streaming
│   │   │   └── useDispatchEvents.js    # State sync and live ledger mutations over /ws/events
│   │   ├── utils/
│   │   │   ├── api.js                  # VITE_API_URL + Vite proxy HTTP/WS URL resolution
│   │   │   └── triage.js               # Shared urgency badge & language tag helpers
│   │   ├── App.jsx
│   │   ├── index.css                   # Swiss design tokens (Alabaster, carbon ink, burnt orange)
│   │   └── main.jsx
│   ├── .env.example
│   ├── package.json
│   ├── tailwind.config.js
│   ├── vercel.json
│   └── vite.config.js
├── render.yaml               # Render Blueprint for backend deployment
├── .env.example
├── .gitignore
└── README.md
```

---

## Key Technologies & AI Stack

| Component | Technology | Description |
| :--- | :--- | :--- |
| **Orchestration** | [Pipecat AI](https://github.com/pipecat-ai/pipecat) (`pipecat-ai>=1.17.0`) | Pipeline coordination, audio frame transport, and barge-in management |
| **LLM** | **Google Gemini 3.8 Flash** (`gemini-3.8-flash`) | Low-latency clinical triage & multilingual intelligence (fallback to `gemini-3.5-flash-lite` / `gemini-3.5-flash`) |
| **Speech-to-Text (STT)** | **ElevenLabs STT** (`ElevenLabsSTTService`) | Streaming real-time transcription |
| **Text-to-Speech (TTS)** | **ElevenLabs TTS** (`ElevenLabsTTSService`) | Natural, expressive medical dispatch voice generation |
| **Voice Activity Detection (VAD)** | **Silero VAD** (`SileroVADAnalyzer`) | Millisecond-accurate voice activity detection & natural barge-in interruption |
| **Backend Framework** | **FastAPI** + **Uvicorn** + **SQLite** (`aiosqlite`) | High-concurrency async REST API & bidirectional WebSockets |
| **Frontend** | **React** + **Vite** + **Tailwind CSS** | Swiss tactile design (Braun & Teenage Engineering aesthetic) |
| **Synthesized Audio** | **Browser Web Audio API** | Zero-dependency dual-tone (`440Hz + 480Hz`) ringback tone & soft hang-up tone |

---

## Conversational Dispatch & Triage Rules

1. **Voice-Only Identification**: Callers are identified **strictly by the phone number they speak aloud** (no login, no passwords, no OTPs).
2. **Mandatory Read-Back Rule**: Whenever a caller provides their phone number (for booking or canceling), the dispatch AI **must always repeat the digits back clearly** (e.g., *"Let me confirm your number: 9 8 7 6 5 4 3 2 1 0. Is that correct?"*) and wait for affirmative confirmation before calling `book_appointment` or `cancel_appointment`.
3. **Automated Symptom Urgency Triage**:
   - **`HIGH` (`PRIORITY // HIGH`)**: Chest pain/tightness, breathing difficulty, severe fever (>103°F), dizziness/fainting, severe bleeding — pinned to the top of the Doctor Triage Dashboard.
   - **`MODERATE` (`SAME-DAY // MODERATE`)**: Persistent cough, stomach pain, earache, moderate fever, vomiting.
   - **`LOW` (`ROUTINE // LOW`)**: Routine checkup, follow-up, mild cold, skin rash, or no acute symptoms mentioned.
4. **Multilingual Code-Switched Voice Support**:
   - Understands and replies concisely (under 2 sentences) in **English**, **Telugu-English ("Tenglish")**, and **Hindi-English ("Hinglish")**, while always saving a clean 1-sentence English `clinical_summary` and `detected_language` tag for the doctor.
5. **Four Clinical Specialists**:
   - **Dr. Sarah Lin** – *Cardiology* (Room 302 - Heart Center)
   - **Dr. Marcus Vance** – *Dermatology* (Room 118 - Skin Clinic)
   - **Dr. Elena Rostova** – *Neurology* (Room 405 - Neuro Wing)
   - **Dr. James Chen** – *General Medicine* (Room 201 - Primary Care)
6. **Standard Slots**: `09:30 AM`, `11:00 AM`, `02:30 PM`, `04:00 PM` available for **Today** and **Tomorrow**.

---

## Getting Started

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** and **npm**

### 1. Environment Setup

Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Edit `.env` with your API keys:
```ini
# Google Gemini API Key
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.8-flash

# ElevenLabs API Key & Voice ID
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM

HOST=0.0.0.0
PORT=8000
```

> [!NOTE]
> If run without API keys, the system automatically runs in **high-fidelity simulation fallback mode**, permitting complete testing of the Web Audio ringing, live reactive canvas waveform, interactive phone drawer, tools, and ledger synchronization without requiring immediate third-party credits.

---

### 2. Backend Setup & Startup

Install backend dependencies:
```bash
pip install -r backend/requirements.txt
```

Run the backend automated verification tests:
```bash
python backend/test_dispatch.py
```

Start the FastAPI backend server:
```bash
python backend/run.py
```
*The backend API will run on `http://localhost:8000` with interactive docs at `http://localhost:8000/docs`.*

---

### 3. Frontend Setup & Startup

In a separate terminal:
```bash
cd frontend
npm install
npm run dev
```
*The dispatch console will be live on `http://localhost:3000`.*

---

## Testing the Voice Dispatch System

1. Open `http://localhost:3000` in your browser.
2. Click the burnt-orange **`TRY CALL`** button in the top telemetry bar:
   - The Swiss hardware phone drawer slides open.
   - Listen to the browser-synthesized **dual-tone ringback (`440Hz + 480Hz`)**.
   - After connection, the live **monospace call timer** begins ticking and the **reactive audio waveform** activates.
   - The AI coordinator greets you: *"Thank you for calling NexoVAI Clinical Dispatch..."*
3. **Voice Booking Walkthrough**:
   - Speak or type: *"I want to book an appointment with Dr. Sarah Lin today at 02:30 PM. My phone number is 555-0199."*
   - Notice the AI triggers the **Mandatory Read-Back Rule**: *"Let me confirm your number: 5 5 5 0 1 9 9. Is that correct?"*
   - Confirm by speaking or typing: *"Yes, that's correct."*
   - Watch the inline **Booking Confirmation Receipt Card** pop into the drawer, while the **02:30 PM slot pill** in the doctor card flips to **BOOKED** and the **Appointment Ledger** flashes emerald as a new row is logged.
4. **Voice Cancellation Walkthrough**:
   - Speak or type: *"Can you cancel my appointment? My number is 555-0199."*
   - Notice the AI confirms the digits again, cancels the booking, pops a **Cancellation Receipt**, and releases the slot back to **OPEN** in real time!
5. **Reset Demo**:
   - Click the tactile **`RESET DEMO`** button in the header at any time to restore the pristine seed state.
6. **Reviewer Quick Test Scripts**:
   - Use the collapsible **"Quick Test Scripts (For Reviewers)"** bar at the top of the console (or the **`SCRIPTS`** toggle next to **`TRY CALL`**) to copy or test both a **Tenglish Routine** call and a **High-Urgency Symptom** call immediately.

---

## Cloud Deployment (Render + Vercel)

### 1. Deploy Backend on Render
1. Push this repository to GitHub.
2. In Render, create a **Blueprint** from the repo (using [`render.yaml`](render.yaml)) or create a **Web Service** manually with:
   - **Root Directory**: `backend`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn server:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`
3. Set environment variables in Render:
   - `GEMINI_API_KEY`
   - `ELEVENLABS_API_KEY` (optional)
   - `ELEVENLABS_VOICE_ID` (optional, default `21m00Tcm4TlvDq8ikWAM`)
   - `GEMINI_MODEL` (`gemini-3.8-flash`)
4. Copy your live Render URL (e.g. `https://nexovai-clinical-voice-dispatch-api.onrender.com`).

### 2. Deploy Frontend on Vercel
1. In Vercel, import the same GitHub repository and set **Root Directory** to `frontend`.
2. Framework Preset: **Vite** (`npm run build`, output directory `dist`).
3. Add environment variable:
   - `VITE_API_URL` = `https://nexovai-clinical-voice-dispatch-api.onrender.com` (no trailing slash)
4. Deploy! All REST (`/api/*`) and WebSocket (`wss://.../ws/events`, `wss://.../ws/voice`) traffic will connect directly to your Render backend with CORS enabled.
