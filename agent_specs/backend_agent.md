# Backend Agent Assignment

You may ONLY modify:
- backend/

You may NOT modify:
- frontend/
- docs/
- package files outside backend/

Primary goal:
Build a working FastAPI backend for BrailleBridge.

Prioritize:
1. Deterministic pipeline behavior
2. Test coverage
3. Mock fallbacks if model APIs are unavailable
4. Clear Pydantic schemas
5. Working endpoints over advanced abstractions

Read:
../docs/master_build_spec.md

Implement:
- endpoints
- schemas
- services
- metrics
- fixtures
- pytest suite

Do NOT implement:
- BrlAPI
- direct hardware integration
- production authentication
- databases

Model fallback policy:

Primary transcription model:

Gemma 4 E2B

If Gemma 4 E2B is unavailable or unsupported for audio transcription:

fall back to a Gemini audio-capable transcription model

Primary summarization/context model:

Gemma 4

If Gemma 4 is unavailable:

fall back to Gemini Flash or another lightweight Gemini model

The backend should expose model selection through configuration variables in .env.

Do not hardcode provider assumptions into endpoint logic.
Keep all provider calls behind service wrappers.