# CourtMate independent evaluation preparation

Status: DRAFT. The form has not been approved or distributed, and no participant data has been collected by this package.

This folder supports the two assessments of evaluation described in COMP3074 Lab 4:
- Performance testing of routing, intent matching, entity extraction and QA retrieval.
- User testing of the conversational experience (a separate study after this initial collection).

The official Coursework-2026 brief assesses both performance and usability, and the report must critically explain the methods and findings. Lecture 15 advises task descriptions that do not tell participants which commands to use.

## Contents

- routing_labels.md: the frozen twelve-category gold-label guide.
- utterance_form.md: form-ready, neutral scenarios with a draft consent notice.
- prompt_key.csv: prompt IDs and provisional expected routing outcomes.
- sample_qa_questions.py: reproducible question-type stratified sample from the supplied QA dataset.
- collection_protocol.md: pilot, privacy, annotation and evaluation procedures.
- prepare_responses.py: turn a form export into a four-column long-format CSV.
- split_participants.py: reproducible participant-level development/test split.
- decision_log.md: implementation and evaluation decisions for the report.

## Before recruiting anyone

1. Ask the module teaching team which ethics, consent, recruitment and retention procedures apply to coursework participant data.
2. Revise the DRAFT participant notice to match those instructions, including the university-approved contact and retention/withdrawal arrangements.
3. Configure the form not to request sign-in, emails, student IDs, names or demographic details unless specifically authorised.
4. Pilot the wording with one consenting adult. Correct confusing prompts before sending the final form.
5. Keep real responses private: evaluation/private/ is ignored by Git. Do not commit actual submissions or contact details.

## Recommended collection flow

Collect 10-15 volunteers if feasible. The form has thirteen intent scenarios (including four booking requests), eight QA paraphrase prompts, and two out-of-scope requests (23 text prompts per person). Participation and individual answers are voluntary: actual totals may be smaller.

1. Use the question IDs P01-P23 as the start of the form question titles.
2. Include a separate participant_id question. Ask for a self-chosen non-identifying code, used solely to keep one person's responses together. Do not ask for a real name.
3. Export consenting form responses as a CSV; keep the original export private.
4. Convert to long format. Example:

    python evaluation/prepare_responses.py --input evaluation/private/form_export.csv --output evaluation/private/utterances_unlabelled.csv

5. Freeze participant membership before model development:

    python evaluation/split_participants.py --input evaluation/private/utterances_unlabelled.csv --output-dir evaluation/private/splits --seed 3074

6. Annotate development utterances using routing_labels.md. Label the held-out test set separately after freezing the model, without using those examples for tuning.
7. Record the freeze commit and evaluate full routing on 12 categories. On the same ten-intent subset compare raw matcher and full dialogue routing; record ambiguous/unknown outcomes. Evaluate relative dates across seven weekday reference clocks. Follow collection_protocol.md for the dev baseline, error analysis, principled change, dev re-measurement and one held-out test.
8. Document the participant counts, number of excluded/ambiguous utterances, consent basis, split seed, limitations and results.

No synthetic examples in this repository should be reported as participant findings. Passing unit tests verifies the scripts, not chatbot accuracy.

## Teaching references

- Coursework-2026 brief, Deliverable 1 conversational architecture and Deliverable 2 evaluation criterion.
- COMP3074 Lab 4, sections 2 and 3: performance versus usability testing, appropriate metrics and participant validity.
- HAI Lecture 15, task definition and participant/data collection slides.
- HAI Lecture 17 and Conversational Design Lab: discovery, recovery and response design.
