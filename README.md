# CourtMate

CourtMate is a Python command-line conversational prototype for **fictional university badminton and tennis court bookings**, built for COMP3074 Human–AI Interaction practice.

It uses custom TF-IDF intent matching, dataset-based question answering, name memory, rule-based booking entity extraction, and a multi-turn booking dialogue. It validates dates, times and durations, asks for clarification instead of guessing, provides alternatives when courts are occupied, and only creates an in-memory reservation after explicit confirmation. After a confirmed booking, "same again" or "book another one" recalls the previous sport and duration, but still asks for a new date, time and confirmation.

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

Other useful commands include `help`, `discard draft`, `start over`, and `exit`. Optional development logging: `python main.py --log` (records raw dialogue in `logs/conversation.jsonl`; use synthetic inputs unless consent and data-minimisation requirements have been addressed).

## Tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

The tests cover entity recognition, booking validation, dialogue recovery, confirmation and in-memory conflicts. GitHub Actions also runs the suite on pull requests.

## Known limitations

- **Single process, in-memory bookings:** reservations disappear when the process closes. There is no persistent database or multi-user concurrency protection.
- **No authentication:** a stated name is not verified and is not suitable for a real booking system.
- Viewing, modifying and cancelling existing bookings are not implemented. CourtMate explains these limits and suggests supported actions.
- Sports, times, durations and the advance booking window follow the prototype's fictional booking policy; this is **not a live university booking service**.
