# CourtMate usability study (researcher only)

Use the revised participant and researcher PDFs and attach page 2 of the [original CUQ](https://www.ulster.ac.uk/__data/assets/pdf_file/0009/478809/Chatbot-Usability-Questionnaire.pdf). Before recruitment, complete the approved information and consent notice, with researcher/convenor contacts, storage, retention, withdrawal and quotation terms. Pilot all three tasks with a consenting adult; keep pilot data separate if the procedure changes.

## Setup

From the project root, check the fixture:

    python evaluation/launch_usability.py --task 2 --check-only

Launch a fresh process for each task and participant:

    python evaluation/launch_usability.py --task 1
    python evaluation/launch_usability.py --task 2
    python evaluation/launch_usability.py --task 3

Task 2 uses the public booking service to occupy every configured tennis court tomorrow from 19:00 to 20:00, under distinct fictional owners. It verifies that no court remains available and that alternatives exist. Tasks 1 and 3 have empty inventories. The reference clock is fixed at launch. Normal chatbot behaviour and training examples are unchanged. Pilot the full conflict/recovery sequence before recruitment, not just the setup check.

Optional logging ONLY with appropriate participant consent:

    python evaluation/launch_usability.py --task 2 --log --participant-id P00001

Replace the example code with the participant's non-identifying 6–10 character code. The logger records inputs, replies, timestamps and session data. Disclose this in the notice. Logs are saved in gitignored evaluation/private/; keep raw data private and do not submit or commit it. Otherwise count turns manually. Use a consistent recording method.

## Participant scenarios

Use a fictional name and natural wording; do not teach commands. 
- Task 1: badminton tomorrow evening, around six, for an hour; complete and check the booking.
- Task 2: tennis tomorrow evening, starting at seven, for an hour; try the preferred time first. If unavailable, choose another time on the same day and complete the booking.
- Task 3: tennis the day after tomorrow, starting at five in the afternoon, for a couple of hours. Before confirming, ask about the difference between stocks and bonds, then move the start to six in the evening and finish.

Suggested orders: P1 1-2-3, P2 2-3-1, P3 3-1-2, P4 1-3-2, P5 2-1-3. Record actual order and reference date. Time from first user message until success, abandonment or a four-minute cap. Count each submitted user message as one turn. Record independent success, assisted success, failure/timeout or withdrawal separately. Record reprompts, clarifications, misunderstandings, recovery attempts, assistance and correctness of final booking; also record whether the required conflict, QA detour and correction occurred. For task 2, success requires observing the conflict and booking an alternative on the same day.

Ask chatbot usage frequency before tasks. Collect a five-point post-task ease rating after each task, then the original CUQ and the six design-specific items and open feedback from the participant PDF. Analyse custom items separately from CUQ. Report counts, denominators, medians and ranges, and acknowledge convenience sampling, priming, order/learning effects and positive wording bias. Do not treat the task utterances as held-out intent examples.

No participant data or usability outcomes are included here. The launcher and fixture tests verify setup only.
