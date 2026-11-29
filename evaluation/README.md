# CourtMate evaluation

This directory contains reproducible development-set evaluation scripts and usability-study tools. Scripted scenarios and unit tests are not participant evidence; no participant responses are included here.

## Performance evaluation

Run from the repository root:

```bash
python evaluation/run_scenarios.py
python evaluation/retest_routing.py
python evaluation/evaluate_entities_qa.py
```

- `run_scenarios.py`: scripted booking scenarios, completion, turns and repairs.
- `retest_routing.py`: intent matching and deployed routing on the development set (`routing_dev_v1.tsv`).
- `evaluate_entities_qa.py`: annotated entity extraction and exact-source QA retrieval.
- [Routing labels](routing_labels.md): definitions and annotation guidance.

The development-comparison GitHub Actions workflow evaluates the fixed baseline and current revision. These results do not establish held-out generalisation.

## Usability and data preparation

- [Usability protocol](usability_protocol.md): task setup, instructions and planned scoring procedures.
- `launch_usability.py`: fresh booking inventory and deterministic conflict fixture.
- `prompt_key.csv`, `sample_qa_questions.py`, `prepare_responses.py` and `split_participants.py`: tools for preparing future independent performance evaluation data.

Check the conflict fixture:

```bash
python evaluation/launch_usability.py --task 2 --check-only
```

Keep real participant responses and identifiable information outside the public repository. Planned procedures are not evidence that those procedures were carried out.

## Teaching references

COMP3074 Lab 4 (evaluation), Lecture 15 (user testing), Lecture 17 and Conversational Design Lab (discoverability, recovery and response design).
