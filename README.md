# CourtMate

Python 3.10+; runtime uses the standard library. Run from the repository root.

```bash
python main.py
python -m unittest discover -s tests
python evaluation/run_scenarios.py
python evaluation/retest_routing.py
python evaluation/evaluate_entities_qa.py
```

Logging is opt-in with `python main.py --log`. Bookings are fictional and held in memory. The evaluation scripts above use automated development cases, not participant responses. AI assistance was used for code development, including the scenario runner and robustness refinements; see the report's AI statement.

Classifier comparison (evaluation only):

```bash
python -m pip install -r requirements-evaluation.txt
python evaluation/evaluate_intents.py
```
