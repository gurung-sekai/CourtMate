# CourtMate

CourtMate is a chatbot for booking tennis and badminton courts. It can also answer general knowledge questions and remember your name.

## 1. Run the chatbot

Use Python 3.10 or later. No extra Python libraries are needed to run the chatbot.

Open a terminal in the project folder (where `main.py` is located) and run:

```bash
python main.py
```

Type `help` to see what CourtMate can do, or `exit` to end the chat.

## 2. Run the tests

```bash
python -m unittest discover -s tests
python scripts/stress_dialogue.py
```

The first command runs the unit tests. The second checks whether the chatbot crashes during repeated inputs.

## 3. Run the performance evaluation

```bash
python evaluation/run_scenarios.py
python evaluation/retest_routing.py
python evaluation/evaluate_entities_qa.py
```

These scripts test booking scenarios, intent routing, entity extraction and question answering.

To compare the intent classifiers, install the evaluation library and run:

```bash
python -m pip install -r requirements-evaluation.txt
python evaluation/evaluate_intents.py --out evaluation/results/intent_new_run
```

Use a different output folder each time to avoid overwriting existing results. Saved automated test results are in `evaluation/evidence/`. These are not participant responses.

## 4. Booking and logging

- All bookings are fictional and are cleared when the chatbot closes.
- Conversation logging is off by default. To enable it, run `python main.py --log`.
