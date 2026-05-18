# BrailleBridge

BrailleBridge is an assistive communication demo for refreshable braille workflows. It turns incoming speech into concise braille-ready text, then expands a deafblind user's shorthand typed reply into natural spoken conversation.

The project is intended to be run locally from source for demos and judging. No packaged executable is required.

## Problem

Fast spoken conversations can be difficult to follow through a tactile display because raw transcripts are long, noisy, and time-sensitive. BrailleBridge keeps the interaction lightweight:

- Incoming audio is transcribed and summarized for tactile reading.
- Important entities such as names, dates, times, room numbers, phone numbers, and locations are preserved.
- Shorthand outgoing replies are expanded into first-person spoken responses.
- A temporary rolling context helps reply expansion understand the most recent incoming message.
- Optional conversation logging saves generated text only when logging is active.

## Main Features

- Audio upload or microphone recording for incoming speech.
- Braille Reader output with summarized or full incoming text.
- Typed shorthand reply expansion for voice output.
- Rolling context for better reply expansion without requiring conversation logging.
- Optional saved conversation log and replay mode.
- Local FastAPI backend with API docs at `/docs`.
- Vite React frontend for the demo UI.

## Architecture
Gemini 2.5 Flash is currently used for speech transcription, while Gemma 4 31B Instruct is used for accessibility-oriented summarization and contextual reply expansion.

- `frontend/`: React and Vite app used by the judge or demo operator.
- `backend/`: FastAPI app with routes for uploaded audio processing and reply expansion.
- `backend/app/services/`: transcription, summarization, tone, reply, and Gemini/Gemma service integration.
- `backend/app/models/`: request and response schemas.
- `start-demo.bat`: Windows demo launcher that starts both servers in separate terminals.

At a high level:

1. The frontend sends uploaded or recorded audio to the backend.
2. The backend transcribes and summarizes the audio.
3. The frontend displays the braille-ready result and stores a small rolling context in memory.
4. The user types a shorthand reply.
5. The backend expands that reply using the optional rolling context.
6. The frontend displays and speaks the expanded response.

## Screenshots and Figures

Image assets currently in the repo:

- `frontend/src/assets/hero.png`
- `frontend/public/icons.svg`
- `frontend/public/favicon.svg`

Suggested submission screenshots:

- Braille Reader after the first incoming message.
- Voice Output after expanding the first shorthand reply.
- Saved conversation replay view after logging a short demo.

## Local Setup

Prerequisites:

- Windows with Command Prompt or PowerShell.
- Python 3.10 or newer (required by several project dependencies)
- Node.js and npm.
- A Gemini API key for model-backed transcription, summarization, and reply expansion.

### Backend

From the repo root:

```bat
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### Frontend

From the repo root:

```bat
cd frontend
npm install
```

### Environment Variables

Create `backend/.env`:

```env
GEMMA_API_KEY=your_key_here

# Primary models
GEMMA_TRANSCRIPTION_MODEL=gemini-2.5-flash
GEMMA_SUMMARY_MODEL=gemma-4-31b-it

# Optional fallback models
GEMMA_TRANSCRIPTION_FALLBACK_MODEL=gemini-1.5-flash
GEMMA_SUMMARY_FALLBACK_MODEL=gemini-2.5-flash
```

The backend also checks a repo-root `.env` as a fallback, but `backend/.env` is the recommended demo setup.

## Run Locally

### One-command demo launcher

From the repo root:

```bat
.\start-demo.bat
```

This opens two terminal windows:

- Backend: `http://127.0.0.1:8000`
- Backend docs: `http://127.0.0.1:8000/docs`
- Frontend: usually `http://localhost:5173/`

If Vite chooses a different frontend port, use the URL printed in the frontend terminal.

### Manual backend run

```bat
cd backend
.\.venv\Scripts\activate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Manual frontend run

In a second terminal:

```bat
cd frontend
npm run dev
```

Open the frontend URL printed by Vite.

## Troubleshooting

### Backend not connected

- Confirm the backend terminal is running.
- Open `http://127.0.0.1:8000/health`.
- If the health check fails, restart the backend terminal and check the error output.

### Port 8000 already in use

- Stop the process currently using port 8000, then rerun `start-backend.bat`.
- If you choose another backend port, update `API_BASE` in `frontend/src/api.js`.

### Frontend port changes from 5173

Vite automatically chooses another port if `5173` is busy. Use the URL printed in the frontend terminal.

### Missing `google-genai` package

Run:

```bat
cd backend
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### Missing `GEMMA_API_KEY`

Create `backend/.env` and set `GEMMA_API_KEY=your_key_here`. Without a key, some backend paths may use deterministic fallback behavior instead of model-backed output.

### Gemini rate limit reached

- Wait a few minutes and retry.
- Keep demo prompts short.
- Avoid repeatedly uploading long audio files during judging.

## Validation Commands

Backend compile check:

```bat
cd backend
.\.venv\Scripts\activate
python -m compileall app
```

Frontend checks:

```bat
cd frontend
npm run lint
npm run build
```
