# CourtMate

CourtMate is a Python command-line conversational prototype for **fictional university badminton and tennis court bookings**, built for COMP3074 Human–AI Interaction practice.

It uses custom TF-IDF intent matching, dataset-based question answering, name memory, rule-based booking entity extraction, and a multi-turn booking dialogue. For relative weekday phrases, "next Friday" means Friday of the following Monday–Sunday calendar week; a bare "Friday" means the nearest occurrence. It validates dates, times and durations, asks for clarification instead of guessing, provides alternatives when courts are occupied, and only creates an in-memory reservation after explicit confirmation. It can also check availability without reserving a court and display bookings confirmed in the current conversation. After a confirmed booking, "same again" or "book another one" recalls the previous sport and duration, but still asks for a new date, time and confirmation.

## Requirements

- Python 3.12 or later
- Install dependencies from the repository root:

```bash
python -m pip install -r requirements.txt
```

## Run

```bash
python main.py
```

Example conversation:

```text
my name is Alex
book tennis tomorrow at 6pm for an hour
yes
book another one
```

Other useful commands include `help`, `discard draft`, `start over`, and `exit`. Optional development logging: `python main.py --log` (records raw dialogue in `logs/conversation.jsonl` with a random session ID). For approved study sessions, optionally add `--participant-id AB1234` using a non-identifying code. Use synthetic inputs unless consent and data-minimisation requirements have been addressed.

## Tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

The tests cover entity recognition, booking validation, dialogue recovery, confirmation and in-memory conflicts. GitHub Actions also runs the suite and stress check on Linux and Windows, including a regression test for redirected output with a legacy Windows encoding.

## Usability evaluation (researcher only)

See [evaluation/usability_protocol.md](evaluation/usability_protocol.md). Check the Task 2 conflict fixture with:

```bash
python evaluation/launch_usability.py --task 2 --check-only
```

Run each task with `python evaluation/launch_usability.py --task 1` (replace 1 with 2 or 3). Each run starts fresh. Task 2 occupies every tennis court at the target time without changing the normal chatbot logic. Optional logging requires approved consent and a non-identifying participant code; raw logs must remain in the ignored private directory. Collect the separate performance questionnaire before usability interactions and keep held-out responses sealed until refinement ends.

## Known limitations

- **Single process, in-memory bookings:** reservations disappear when the process closes. There is no persistent database or multi-user concurrency protection.
- **No authentication:** a stated name is not verified and is not suitable for a real booking system.
- Modifying and cancelling existing bookings are not implemented. Viewing is limited to records confirmed in the current conversation. CourtMate explains these limits and suggests supported actions.
- Sports, times, durations and the advance booking window follow the prototype's fictional booking policy; this is **not a live university booking service**.

- One court per booking transaction. The regex extractor and small intent-training corpus have limited language coverage; unfamiliar phrasings may require clarification. Independent evaluation will determine which language improvements to prioritise.

## Scripted development scenario retest

Run `python evaluation/run_scenarios.py` from the root for the 36 automated task attempts. Use `--out evaluation/results/scenarios.json` to save synthetic traces (choose a fresh path). Use `--root /path/to/baseline` to evaluate another checkout with the same runner. The script uses 12 fixed wording variants per task and a fixed clock, with scripted repairs based on internal slots. It measures correct reservations, full scenario success, dialogue turns and repairs; processing latency is not human completion time. These are not participant sessions. The QA/conflict flags are response-text heuristics, so inspect traces before interpreting full scenario success.

Run `python evaluation/retest_routing.py` to check the same 76 development utterances (ten intents plus QA and out-of-scope). It reports isolated matcher and deployed routing separately. The development comparison workflow runs both evaluation scripts against the fixed pre-refinement revision and current source, and saves synthetic traces and routing predictions as artifacts. This is not held-out validation.

Run `python evaluation/evaluate_entities_qa.py` for the six annotated booking requests across seven fixed reference dates (168 slot checks) and eight QA paraphrases. QA compares retrieved question text to the source question, not world truth or all semantically equivalent answers. This diagnostic also runs on baseline and revised revisions in the development comparison workflow.
