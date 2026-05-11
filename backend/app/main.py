from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .api.routes import router

# Load environment variables from .env files at startup.
# Prefer backend/.env, then fall back to repo-root .env.
backend_root = Path(__file__).resolve().parent.parent
dotenv_paths = [backend_root / ".env", backend_root.parent / ".env"]
for dotenv_path in dotenv_paths:
    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path, override=False)
        break

app = FastAPI(
    title="BrailleBridge Backend",
    description="Accessibility middleware for braille display workflows",
    version="1.0.0"
)

# CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify allowed origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(router, prefix="/api")

@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "BrailleBridge backend"}