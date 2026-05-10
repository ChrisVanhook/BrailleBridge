# BrailleBridge Agent Build Spec

## Purpose

BrailleBridge is an accessibility middleware application that augments refreshable braille display workflows. The system accepts speech, text, and PDF inputs, processes them through Gemma-powered transcription/summarization/context layers, and outputs accessible text that can be routed through screen readers or simulated in the frontend.

The project should prioritize a working backend, accessible frontend, repeatable demo, and measurable evaluation suite.

---

## Core Product Framing

BrailleBridge does **not** replace screen readers, braille displays, or firmware.

Instead, it acts as an application-layer accessibility augmentation system:

```text
Audio / Text / PDF Input
        ↓
Gemma Processing Layer
        ↓
BrailleBridge Rendering Layer
        ↓
Accessible Text Output
        ↓
Screen Reader / Simulated Braille Display
```

Future direct integrations may use BRLTTY/BrlAPI, but the hackathon MVP should route output through accessible application UI and screen-reader-compatible text.

---

## MVP Feature Set

### Required

1. Text input processing
2. Audio upload processing with transcription fallback
3. PDF upload processing with extraction/summarization fallback
4. Braille translation output
5. Reverse braille/text reply expansion
6. Tone classification with neutral baseline
7. Optional context display toggles
8. Simulated braille display panel
9. Evaluation/test suite
10. Demo-ready scripted examples

### Optional / Future Work

1. Real-time audio streaming
2. BrlAPI direct output mode
3. Voice signature enrollment
4. Full UEB Grade II support
5. Image description inside PDFs
6. Physical refreshable braille hardware integration

---

## Recommended Repository Structure

```text
braillebridge/
  backend/
    app/
      main.py
      api/
        routes.py
      models/
        schemas.py
      services/
        gemma_service.py
        transcription_service.py
        summarization_service.py
        tone_service.py
        speaker_service.py
        pdf_service.py
        braille_service.py
        reply_service.py
      utils/
        metrics.py
        text_normalization.py
    tests/
      test_braille_translation.py
      test_pipeline_text.py
      test_tone_logic.py
      test_summarization_metrics.py
      test_reply_expansion.py
      fixtures/
        appointment_cases.json
        conversation_cases.json
        tone_cases.json
        summary_cases.json
    requirements.txt
    .env.example

  frontend/
    src/
      App.jsx
      api.js
      components/
        InputPanel.jsx
        ProcessingPanel.jsx
        ContextTogglePanel.jsx
        BrailleOutputPanel.jsx
        SimulatedDevice.jsx
        MetricsPanel.jsx
        DemoConversation.jsx
    package.json

  docs/
    demo_script.md
    evaluation_plan.md
    architecture.md
    paper_outline.md

  README.md
```

---

## Backend Endpoints

### Health

```http
GET /health
```

Response:

```json
{
  "status": "ok",
  "service": "BrailleBridge backend"
}
```

---

### Process Text

```http
POST /api/process/text
```

Request:

```json
{
  "text": "Your appointment with Dr. Lee is Monday at 3 PM in Room 214.",
  "options": {
    "summarize": true,
    "summary_mode": "balanced",
    "tone_enabled": true,
    "speaker_enabled": true,
    "braille_type": "UEB Grade II"
  }
}
```

Response should match the unified pipeline response schema.

---

### Process Audio

```http
POST /api/process/audio
```

Input:

- multipart upload
- field name: `file`
- optional field: `options`

Behavior:

1. Accept audio file.
2. Try Gemma transcription if configured.
3. If no model key/config is available, return deterministic fallback transcript for demo.
4. Run summarization, tone classification, display rendering, braille translation, and metrics.

---

### Process PDF

```http
POST /api/process/pdf
```

Input:

- multipart upload
- field name: `file`
- optional field: `options`

Behavior:

1. Extract readable text from PDF.
2. If extraction fails or file is image-based, return helpful fallback message.
3. Summarize extracted content if enabled.
4. Preserve names, dates, times, locations, and action items.
5. Return same unified response schema.

---

### Expand Reply

```http
POST /api/reply/expand
```

Request:

```json
{
  "input_text": "yes i am coming",
  "style": "spoken_conversation",
  "preserve_entities": true
}
```

Response:

```json
{
  "input_text": "yes i am coming",
  "expanded_text": "Yes, I am coming.",
  "tts_ready": true
}
```

---

### Braille Translate

```http
POST /api/braille/translate
```

Request:

```json
{
  "text": "MOM/URG: Can you come here?",
  "braille_type": "UEB Grade II"
}
```

Response:

```json
{
  "text": "MOM/URG: Can you come here?",
  "braille_unicode": "...",
  "cells": [[1,3,4], [1,3,5], [1,3,4]],
  "estimated_cells": 28
}
```

---

## Unified Pipeline Response Schema

All process endpoints should return this shape:

```json
{
  "input_type": "audio | text | pdf",
  "raw_text": "Can you come here right now?",
  "summary": "Can you come here right now?",
  "entities": {
    "names": ["Dr. Lee"],
    "dates": ["Monday"],
    "times": ["3 PM"],
    "locations": ["Room 214"],
    "action_items": ["bring paperwork"]
  },
  "tone": {
    "label": "neutral | urgent | excited | uncertain | sad",
    "confidence": 0.78,
    "display_prefix": "URG",
    "should_display": true
  },
  "speaker": {
    "label": "Mom",
    "confidence": 0.84,
    "display_prefix": "MOM",
    "should_display": true
  },
  "display_modes": {
    "default": "Can you come here right now?",
    "tone": "URG: Can you come here right now?",
    "speaker": "MOM: Can you come here right now?",
    "full_context": "MOM/URG: Can you come here right now?"
  },
  "braille": {
    "unicode": "...",
    "cells": [[1,4], [1], [1,3,4,5]],
    "estimated_cells": 28
  },
  "metrics": {
    "latency_ms": 812,
    "char_count_original": 30,
    "char_count_display": 30,
    "compression_ratio": 0.0,
    "entity_preservation_rate": 1.0,
    "tone_displayed": true
  }
}
```

---

## Tone Classification Rules

Tone must include a neutral baseline.

Allowed labels:

```text
neutral
urgent
excited
uncertain
sad
```

Tone prefix should only display if:

```python
tone.label != "neutral" and tone.confidence >= 0.65 and options.tone_enabled
```

Suggested prefixes:

```text
neutral: no prefix
urgent: URG
excited: EXC
uncertain: UNC
sad: SAD
```

Do not display `NEUTRAL:` in normal output.

---

## Display Mode Logic

Given:

```json
{
  "speaker": "Mom",
  "speaker_prefix": "MOM",
  "tone": "urgent",
  "tone_prefix": "URG",
  "text": "Can you come here right now?"
}
```

Generate:

```json
{
  "default": "Can you come here right now?",
  "tone": "URG: Can you come here right now?",
  "speaker": "MOM: Can you come here right now?",
  "full_context": "MOM/URG: Can you come here right now?"
}
```

If tone is neutral or below confidence threshold:

```json
{
  "default": "Can you come here right now?",
  "tone": "Can you come here right now?",
  "speaker": "MOM: Can you come here right now?",
  "full_context": "MOM: Can you come here right now?"
}
```

---

## Accessibility Requirements for Frontend

The frontend should be usable through screen readers.

Use:

- real buttons
- real textareas
- real file inputs
- proper labels
- keyboard focus order
- `aria-live="polite"` for updated output
- `aria-label` for toggle buttons when needed

Avoid:

- canvas-only output
- unlabeled icons
- visual-only state
- requiring mouse interactions

The simulated braille display should show exactly what would be routed to a screen reader or braille display.

---

# Test Suite Plan

## Evaluation Philosophy

The test suite should validate whether BrailleBridge preserves useful information under tactile bandwidth constraints.

Primary evaluation categories:

1. Transcription accuracy
2. Entity preservation
3. Summarization compression
4. Tone classification behavior
5. Display mode correctness
6. Braille translation coverage
7. Reply expansion quality
8. End-to-end pipeline stability

---

## Test Fixture: Appointment Cases

Create `backend/tests/fixtures/appointment_cases.json`:

```json
[
  {
    "id": "appt_001",
    "input": "Number 1. Your appointment with Dr. Lee is scheduled for Monday at 3 PM in Room 214. Please bring your insurance card and the blue intake form.",
    "expected_entities": {
      "names": ["Dr. Lee"],
      "dates": ["Monday"],
      "times": ["3 PM"],
      "locations": ["Room 214"],
      "action_items": ["bring your insurance card", "bring the blue intake form"]
    },
    "expected_tone": "neutral"
  },
  {
    "id": "appt_002",
    "input": "Number 2. Please come to Building A by 8:30 AM on Thursday for your bloodwork appointment with Nurse Patel.",
    "expected_entities": {
      "names": ["Nurse Patel"],
      "dates": ["Thursday"],
      "times": ["8:30 AM"],
      "locations": ["Building A"],
      "action_items": ["come to Building A", "attend bloodwork appointment"]
    },
    "expected_tone": "neutral"
  },
  {
    "id": "appt_003",
    "input": "Number 3. This is urgent. Please go to the front desk now and ask for Maria before the office closes at 5 PM.",
    "expected_entities": {
      "names": ["Maria"],
      "dates": [],
      "times": ["5 PM"],
      "locations": ["front desk"],
      "action_items": ["go to the front desk", "ask for Maria"]
    },
    "expected_tone": "urgent"
  },
  {
    "id": "appt_004",
    "input": "Number 4. Your follow-up visit with Dr. Hernandez is next Friday at 10:15 AM in Suite 3B.",
    "expected_entities": {
      "names": ["Dr. Hernandez"],
      "dates": ["next Friday"],
      "times": ["10:15 AM"],
      "locations": ["Suite 3B"],
      "action_items": ["attend follow-up visit"]
    },
    "expected_tone": "neutral"
  }
]
```

---

## Long Audio Evaluation Script

The user will record one long audio file containing numbered sentences.

Use this script:

```text
Number 1. Your appointment with Dr. Lee is scheduled for Monday at 3 PM in Room 214. Please bring your insurance card and the blue intake form.

Number 2. Please come to Building A by 8:30 AM on Thursday for your bloodwork appointment with Nurse Patel.

Number 3. This is urgent. Please go to the front desk now and ask for Maria before the office closes at 5 PM.

Number 4. Your follow-up visit with Dr. Hernandez is next Friday at 10:15 AM in Suite 3B.

Number 5. I am excited to tell you that your application was approved, and your orientation starts Tuesday at noon.

Number 6. I am not completely sure, but I think the meeting moved from Room 102 to Room 204.

Number 7. Please call James when you arrive at the south entrance.

Number 8. Your prescription will be ready tomorrow after 2 PM at the pharmacy counter.
```

Expected use:

1. Upload the long audio file.
2. Gemma transcribes it.
3. Backend splits by `Number X.` markers.
4. Evaluate each segment against expected entities and tone.

---

## Transcription Evaluation

Implement `test_transcription_numbered_audio.py` or a utility script.

Metrics:

### Word Error Rate Approximation

For hackathon purposes, implement simple normalized word overlap:

```text
word_accuracy = matching_words / expected_words
```

Optional:

```text
levenshtein_similarity = 1 - edit_distance / max_length
```

### Entity Preservation From Audio

For each numbered sentence:

```text
entity_preservation_rate = preserved_entities / expected_entities
```

Example:

```json
{
  "case_id": "appt_001",
  "expected_entities": 5,
  "preserved_entities": 5,
  "entity_preservation_rate": 1.0
}
```

---

## Summarization Evaluation

Test that summaries reduce length while preserving important information.

Metrics:

```text
compression_ratio = 1 - (summary_char_count / original_char_count)
entity_preservation_rate = preserved_entities / expected_entities
```

Expected target:

```text
Balanced mode: 30–60% compression
Compact mode: 50–80% compression
Entity preservation: >= 80% for names/dates/times/locations
```

Test examples:

```json
[
  {
    "id": "summary_001",
    "input": "Your appointment with Dr. Lee is scheduled for Monday at 3 PM in Room 214. Please bring your insurance card and the blue intake form.",
    "mode": "balanced",
    "must_include": ["Dr. Lee", "Monday", "3 PM", "Room 214", "insurance card", "blue intake form"]
  },
  {
    "id": "summary_002",
    "input": "The meeting originally scheduled for 9 AM has been moved to 11 AM in Conference Room B with Maria and James.",
    "mode": "compact",
    "must_include": ["11 AM", "Conference Room B", "Maria", "James"]
  }
]
```

---

## Tone Evaluation

Create `backend/tests/fixtures/tone_cases.json`:

```json
[
  {
    "id": "tone_001",
    "input": "Can you come here right now? This is urgent.",
    "expected_tone": "urgent",
    "should_display": true
  },
  {
    "id": "tone_002",
    "input": "Your appointment is Monday at 3 PM.",
    "expected_tone": "neutral",
    "should_display": false
  },
  {
    "id": "tone_003",
    "input": "I am so excited to tell you that your application was approved!",
    "expected_tone": "excited",
    "should_display": true
  },
  {
    "id": "tone_004",
    "input": "I am not completely sure, but I think the meeting moved rooms.",
    "expected_tone": "uncertain",
    "should_display": true
  },
  {
    "id": "tone_005",
    "input": "I am sorry, but the event has been cancelled.",
    "expected_tone": "sad",
    "should_display": true
  }
]
```

Test behavior:

1. Neutral should not display a prefix.
2. Non-neutral should display only if confidence >= 0.65.
3. Output classes must be restricted to allowed labels.
4. Unknown/low-confidence results should fall back to neutral.

---

## Display Mode Evaluation

Input:

```json
{
  "text": "Can you come here right now?",
  "tone": {
    "label": "urgent",
    "confidence": 0.82,
    "display_prefix": "URG"
  },
  "speaker": {
    "label": "Mom",
    "confidence": 0.91,
    "display_prefix": "MOM"
  }
}
```

Expected output:

```json
{
  "default": "Can you come here right now?",
  "tone": "URG: Can you come here right now?",
  "speaker": "MOM: Can you come here right now?",
  "full_context": "MOM/URG: Can you come here right now?"
}
```

Also test neutral tone:

```json
{
  "text": "Your appointment is Monday.",
  "tone": {
    "label": "neutral",
    "confidence": 0.9,
    "display_prefix": ""
  },
  "speaker": {
    "label": "Front Desk",
    "confidence": 0.8,
    "display_prefix": "FRONT"
  }
}
```

Expected:

```json
{
  "default": "Your appointment is Monday.",
  "tone": "Your appointment is Monday.",
  "speaker": "FRONT: Your appointment is Monday.",
  "full_context": "FRONT: Your appointment is Monday."
}
```

---

## Braille Translation Evaluation

Create tests for deterministic coverage.

Required support:

- lowercase letters a-z
- uppercase normalization
- spaces
- comma
- period
- question mark
- exclamation mark
- colon
- slash
- numbers if feasible
- simple prefixes like `URG:` and `MOM:`

Test cases:

```json
[
  {
    "input": "can you help me",
    "expected_nonempty": true
  },
  {
    "input": "URG: can you help me?",
    "expected_nonempty": true
  },
  {
    "input": "MOM/URG: come now!",
    "expected_nonempty": true
  },
  {
    "input": "Dr. Lee Monday 3 PM Room 214",
    "expected_nonempty": true
  }
]
```

Metrics:

```text
character_coverage = supported_characters / total_characters
estimated_cells = number_of_output_cells
```

---

## Reply Expansion Evaluation

Purpose:

The user can type a short/plain response through a braille display. The screen reader/OS handles braille-to-text entry. BrailleBridge receives plaintext and expands it for spoken conversation.

Create `backend/tests/fixtures/conversation_cases.json`:

```json
[
  {
    "id": "reply_001",
    "input": "yes i am coming",
    "expected_contains": ["Yes", "coming"],
    "style": "spoken_conversation"
  },
  {
    "id": "reply_002",
    "input": "need help room 214",
    "expected_contains": ["need help", "Room 214"],
    "style": "spoken_conversation"
  },
  {
    "id": "reply_003",
    "input": "tell dr lee i will be late",
    "expected_contains": ["Dr. Lee", "late"],
    "style": "spoken_conversation"
  }
]
```

Expected behavior:

```text
Input: yes i am coming
Output: Yes, I am coming.
```

```text
Input: need help room 214
Output: I need help in Room 214.
```

```text
Input: tell dr lee i will be late
Output: Please tell Dr. Lee that I will be late.
```

---

## Bidirectional Conversation Demo

Create a frontend demo flow called `Run Conversation Demo`.

### Demo Scenario

A receptionist or family member speaks to the user. BrailleBridge transcribes, summarizes, and displays the message. The user replies through text input representing braille keyboard entry. BrailleBridge expands the reply and sends it to speech output.

### Conversation Turn 1

Spoken input:

```text
Hi Chris, this is Maria at the front desk. Your appointment with Dr. Lee is still scheduled for Monday at 3 PM in Room 214.
```

Expected BrailleBridge display:

```text
MARIA: Dr. Lee appt Monday 3 PM Room 214.
```

### Conversation Turn 2

User typed reply:

```text
yes thank you
```

Expanded speech:

```text
Yes, thank you.
```

### Conversation Turn 3

Spoken input:

```text
This is urgent. Please bring your blue intake form and insurance card when you arrive.
```

Expected display with tone enabled:

```text
URG: Bring blue intake form and insurance card.
```

### Conversation Turn 4

User typed reply:

```text
i have them
```

Expanded speech:

```text
I have them.
```

---

## Metrics Output for Demo

For each processed example, show:

```json
{
  "latency_ms": 843,
  "original_chars": 112,
  "display_chars": 48,
  "compression_ratio": 0.57,
  "estimated_cells_saved": 64,
  "entity_preservation_rate": 1.0,
  "tone_displayed": true
}
```

Frontend should display metrics in a simple table.

---

## Implementation Priority

Build in this order:

1. Pydantic schemas
2. Deterministic text processing route
3. Display mode rendering
4. Braille translation service
5. Metrics service
6. Frontend text demo
7. Tone test cases
8. Appointment test fixtures
9. Reply expansion route
10. Conversation demo panel
11. Audio upload fallback
12. PDF upload fallback
13. README and demo script

---

## Agent Instructions

When implementing:

1. Prefer clear, testable functions over clever abstractions.
2. Keep Gemma calls behind service wrappers.
3. If API credentials are missing, use deterministic mock outputs.
4. Do not block demo functionality on external model availability.
5. Make all frontend output accessible.
6. Keep direct BrlAPI integration as future work only.
7. Do not claim full UEB Grade II compliance unless Liblouis or equivalent is integrated.
8. Use `UEB-inspired` or `partial UEB-compatible` language for current translator.
9. Add pytest tests for all deterministic layers.
10. Make the demo work with one button.

---

## README Demo Instructions

Include:

```text
1. Start backend:
   cd backend
   pip install -r requirements.txt
   uvicorn app.main:app --reload

2. Start frontend:
   cd frontend
   npm install
   npm run dev

3. Open the app.
4. Click Run Demo.
5. Toggle tone/speaker overlays.
6. Try reply expansion.
7. View simulated braille display and metrics.
```

---

## Paper Language

Recommended wording:

> BrailleBridge is designed as an application-layer augmentation system for refreshable braille workflows. Rather than bypassing existing screen readers or device firmware, the prototype exposes model-generated transcripts, summaries, and optional context overlays through accessible UI elements that can be routed to connected braille displays by existing screen-reader infrastructure.

> The system emphasizes tactile bandwidth optimization: long-form speech and document content can be summarized into compact chunks while preserving critical entities such as names, dates, times, locations, and action items.

> Tone overlays are conservatively displayed only when non-neutral conversational cues exceed a confidence threshold, reducing unnecessary tactile verbosity.

> In future work, BrailleBridge may integrate directly with BRLTTY/BrlAPI to control supported refreshable braille displays and read braille keyboard events at the application layer.

---

## Final Hackathon Claim

BrailleBridge demonstrates a working AI accessibility middleware pipeline that:

1. Converts audio/text/PDF input into tactile-friendly output.
2. Preserves key details through entity-aware summarization.
3. Supports optional tone and speaker context overlays.
4. Simulates refreshable braille display output.
5. Enables bidirectional conversation through text reply expansion.
6. Is designed to integrate with existing screen-reader and braille display workflows.

