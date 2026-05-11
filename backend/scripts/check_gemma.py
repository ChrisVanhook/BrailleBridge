#!/usr/bin/env python3
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

backend_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_root))

from app.services.gemma_service import GemmaService


def load_environment():
    backend_root = Path(__file__).resolve().parent.parent
    fallback_root = backend_root.parent
    for path in [backend_root / '.env', fallback_root / '.env']:
        if path.exists():
            load_dotenv(dotenv_path=path, override=False)
            print(f"Loaded .env from: {path}")
            return
    print("No .env file found in backend or repo root; continuing with environment variables only.")


async def main():
    load_environment()
    service = GemmaService()

    print(f"GEMMA_API_KEY detected: {bool(service.gemma_api_key)}")

    transcript = (
        "Your appointment with Dr. Lee is scheduled for Monday at 3 PM in Room 214. "
        "Please bring your insurance card."
    )

    try:
        summary, summary_source = await service.summarize_text(transcript, mode='balanced')
        print(f"summary: {summary}")
        print(f"summary_source: {summary_source}")
    except Exception as exc:
        print(f"check_gemma: request failed ({type(exc).__name__})")
        print(f"summary_source: failure")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('check_gemma: interrupted by user')
        raise SystemExit(1)
