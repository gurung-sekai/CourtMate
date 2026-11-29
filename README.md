# CourtMate

Python 3.10+; runtime uses the standard library. Run from the repository root.

```bash
python main.py
python -m unittest discover -s tests
python evaluation/run_scenarios.py
python evaluation/retest_routing.py
python evaluation/evaluate_entities_qa.py
```

Logging is opt-in with `python main.py --log`. Bookings are fictional and held in memory. The evaluation scripts above use automated development cases, not participant responses. AI assistance was used across implementation, tests, evaluation scripts and all audit-driven refinements, including the scenario runner. Inline AI attribution comments identify particular changes, not the full scope of assistance; see the report's AI statement.

Classifier comparison (evaluation only):

```bash
python -m pip install -r requirements-evaluation.txt
python evaluation/evaluate_intents.py --out evaluation/results/intent_new_run
```

Choose a new `--out` directory for subsequent runs to preserve previous results. Historical CI metric summaries are stored separately in `evaluation/evidence/` with revision and workflow provenance. These summaries are automated development evidence, not participant data.
