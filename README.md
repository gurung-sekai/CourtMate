# CourtMate

CourtMate is a Python command-line prototype for a **fictional university sports court booking assistant**, developed as practice for COMP3074 Human–AI Interaction at the University of Nottingham.

## Current status (Phase 4.4D: availability alternatives and recovery)

Implemented:
- A custom unigram/bigram TF-IDF vectoriser, cosine similarity search, and similarity-based intent recognition.
- Ten conversational intents and example-directed small-talk responses.
- Name recognition, session memory, and guarded exit commands.
- QA retrieval from the supplied COMP3074 coursework dataset.
- A modular dialogue manager, structured interpretations, and optional local JSONL logs.
- A booking entity extractor for supported sports, relative and numeric UK dates, clock times, and durations. Extracted values include source spans and ambiguity statuses.
- Contextual draft booking conversations: missing slot questions, corrections, clarification, QA detours, help, resetting, and safe acknowledgement of unfinished reservations.
- Safe clarification of cancellation versus draft abandonment, preservation of interrupted booking questions, and information-seeking cancellation detours.
- Confirmation-stage ambiguous corrections clear stale draft values; duration-only replies such as "2" are interpreted only while answering the duration question.
- Recognition of short name introductions such as "Hello I'm Laura", with guarded rejection of common descriptive "I'm ..." phrases.
- Standard-library-only UK clock handling and reproducible boundary tests (including BST changes).
- Sport, date, start-time and duration validation; date/time/duration rules run during draft collection. The fictional centre permits 60- or 120-minute bookings **starting on the hour**, from 08:00, finishing by 22:00.
- Common spoken dates (weekdays, full/abbreviated named months and ordinals) and safe handling of ambiguous or incomplete time/duration ranges and end-time expressions.
- Contextual time disambiguation: an unclear hour is only chosen automatically when exactly one clock interpretation satisfies the booking policy.
- Complete server-side booking-frame validation using the existing sport, date, time and duration rules.
- A **standalone in-memory booking service** that assigns B1/B2 or T1/T2, rechecks validity and availability, prevents overlapping courts and owner bookings, and returns actionable error messages.
- Deterministic booking references and immutable record snapshots (data lasts for one service instance only).
- Explicit confirmation: a draft is only committed by the exact answer `yes`, after the user has supplied a name.
- Conditional confirmations such as `yes but 8pm` revise the draft, never create a booking; `no` discards it.
- Court availability and policy are checked again when confirming, with context-preserving recovery prompts.
- When a requested slot is occupied, the chatbot suggests up to three valid times on the same date.
- Choosing 'first', 'second', or 'option 2' updates only the draft; an explicit 'yes' is still required.
- Unit tests and scenario-based regression tests.

**Current limitation:** The CLI can create an **in-memory reservation** after an explicit `yes` and a session name, but the reservation disappears when CourtMate closes. Database persistence, view/modify/cancel transactions and usability evaluation are not implemented yet. Names are not authenticated; this educational prototype is not a secure real-world booking service.

### In-memory service (developer/testing interface)

```python
from engine.booking_service import BookingService
from engine.session import BookingFrame

service = BookingService()
frame = BookingFrame(slots={
    "sport": "badminton",
    "date": "2026-11-24",  # Must be within the current 14-day booking window
    "start_time": "18:00",
    "duration": 60,
})
result = service.create_booking("Alex", frame)
print(result.status, result.message)
```

The service accepts only valid booking slots at the time of the call. It uses a simple Python list and deterministic first-free allocation. The CLI now calls the service only after an explicit confirmation; this code snippet demonstrates the service directly.


## Phase 4.5B conversational design

Natural-language booking summaries and implicit confirmation use standard
Python templates from Lab 3. The current dialogue includes contextual help, safe repair after "no",
whole-message confirmation and progressive recovery prompts. The design follows the
Conversational Design Lab and Lecture 17.

## Dialogue routing

Phase 4.5A shares name, QA and off-task routing across conversation states.
Cancellation phrases are recognised by engine/cancellation.py. This refactor
keeps existing user-facing behaviour unchanged; conversational improvements
are planned for the next phase.

## Independent evaluation preparation

A draft participant questionnaire, frozen routing-label guide and reproducible
participant-level development/test split tools are in evaluation/.
Do not distribute the form until the module's consent and ethics requirements
are confirmed. No participant data is stored in this repository.

## Requirements

- Python 3.12 or newer (Windows, macOS, or Linux).
- Install project dependencies:

```bash
python -m pip install -r requirements.txt
```

CourtMate uses only the Python standard library for UK civil time and BST transitions; no third-party time-zone database is required.

## Run the chatbot

```bash
python main.py
```

Try `hello`, `my name is Alex`, `book badminton tomorrow at 6pm for an hour`, `yes`, `help`, and `exit`. If both courts are occupied, CourtMate offers up to three times on the same day. Choose a numbered option and confirm the updated draft with `yes`.

Optional development-only conversation logging:

```bash
python main.py --log
```

Logging records raw input and response text in `logs/conversation.jsonl` (excluded from Git). Use synthetic messages; do not record real participant data without appropriate consent and data minimisation.

## Test

```bash
python -m unittest discover -s tests -v
```

The scenario suite tests explicit confirmation and successful in-memory booking. Passing tests do not imply persistent storage, authentication or complete user evaluation.

Run the extractor tests alone:

```bash
python -m unittest discover -s tests -p "test_entity_extractor.py" -v
```

Automated checks also run on pushes and pull requests via GitHub Actions.

## Entity extractor (standalone)

```python
from datetime import datetime
from datetime import timezone
from engine.entity_extractor import extract_entities

now = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)
result = extract_entities(
    "Book badminton tomorrow at 6pm for 2 hours 30 minutes",
    now=now,
)
print(result.values)
# {'sport': 'badminton', 'date': '2026-11-17',
#  'start_time': '18:00', 'duration': 150}
```

Date strings use ISO `YYYY-MM-DD`, time strings use 24-hour `HH:MM`, and durations use integer minutes. Extraction is separate from business rules: supported sports, the 14-day booking window, and start-time opening hours are checked during draft collection. Duration and closing-time rules are live during draft collection. Conflict handling and in-memory reservation transactions are implemented; persistent storage is not. The ambiguous expression `from 6 to 8pm` is deliberately not silently interpreted as a start time; users must clarify.

## Structure

- `engine/vectoriser.py`: custom TF-IDF and cosine similarity.
- `engine/intent_matcher.py` / `engine/matcher_factory.py`: intent matching and production/test configuration.
- `engine/qa_retriever.py`: general dataset retrieval.
- `engine/entity_extractor.py`: slot extraction without transaction side effects.
- `engine/booking_validator.py`: sport, date, on-the-hour start-time, duration and closing-time rules; complete pre-reservation validation.
- `engine/booking_service.py`: in-memory court allocation, conflict detection and read-only owner listing.
- `engine/uk_clock.py`: standard-library UK civil time and BST conversion.
- `engine/session.py`, `engine/interpretation.py`, `engine/dialogue_manager.py`: dialogue models and routing.
- `engine/identity.py`, `engine/nlg.py`: identity and response templates.
- `engine/conversation_logger.py`: optional JSONL logging.
- `tests/`: regression, architecture, and scenario tests.

This is an educational prototype, **not** a live university court booking service.
