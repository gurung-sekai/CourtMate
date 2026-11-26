# Utterance collection and evaluation protocol

Status: planned and not yet authorised or carried out.

## Research questions

- Can CourtMate route independent, unseen user messages to the correct intent, the QA retriever, or a clear refusal?
- Does it recognise booking entities correctly, and how often does it silently use an incorrect value?
- Can the QA retriever find the right source question when independently paraphrased?
- Can users complete booking tasks with understandable prompts and recover from errors? (Separate usability study.)

This package prepares performance data, not a substitute for a usability study.

## Prior to recruitment

1. Verify module/school ethics requirements, approved collection tool, consent wording, storage, retention, withdrawal and quotation permissions with teaching staff.
2. Freeze the twelve labels and form question IDs; document revisions if necessary.
3. Trial the form with one consenting adult, confirm comprehension, CSV column names and privacy settings.
4. Do not put names, student IDs, contacts or raw responses on public GitHub.
5. Record whether any volunteers are also in the later usability study.

## Data collection

Aim for five independent adults initially. Each gets the same 25 prompts, giving up to 125 utterances before skipped answers. Collect before any chatbot interaction or exposure to usability tasks. Do not present command words or suggested chatbot replies. Avoid taking answers from a generative AI tool.

Do not promise anonymity if your approved survey platform identifies accounts or timestamps. Prevent collection of those fields where possible, and review free-text responses for accidental identifiers before analysis.

Keep the untouched source export private; make any redactions in a separate working copy and document them.

## Processing and gold labels

The form export contains one row per participant. prepare_responses.py produces one row per answer, with exactly these columns:

    participant_id,prompt_id,utterance,gold_intent

gold_intent is left blank intentionally. Annotate each utterance based on the participant's actual request, following routing_labels.md; do not assign labels solely by prompt ID. Record exclusions or ambiguous cases separately. Have a second person review a sample of labels where feasible.

The QuestionID for QA prompts comes from prompt_key.csv and can be stored in a separate private QA evaluation file. Eight questions are selected across five question types using sample_qa_questions.py (seed 3074). Use the supplied dataset as the retrieval reference, not as an up-to-date fact source; predefine acceptable alternative answers before scoring. The original-question paraphrasing task primes participants and measures paraphrase robustness, not fully spontaneous QA.

## Freeze the development/test separation

Use the existing controlled development set for error analysis and tuning. Reserve all participant elicitation responses for held-out evaluation, keeping them sealed during development and pilot review. Freeze implementation, training, thresholds and scoring rules before opening the participant data for independent gold annotation and one final evaluation. Do not tune on held-out outcomes. The participant-level split utility is retained for alternative study designs but is not needed here. Usability task utterances are not eligible as held-out examples.

The initial intent matcher is trained on the examples in domain/intents.json. If expanding training examples, write new examples independently; freeze training and thresholds before running the final test. Use dev data for threshold calibration and development-only error analysis. Measure the frozen baseline first, inspect error patterns, make a principled change, re-measure on development data, then evaluate the final held-out set once.

## Intended analyses (Lab 4)

- Full twelve-way routing: confusion matrix and appropriate accuracy/macro-F1; inspect OOS false acceptances and incorrect QA routing. Record the exact freeze commit (`git rev-parse HEAD`), reference clock and configuration. Compare raw `IntentMatcher.predict` to actual first-turn dialogue routing on the same ten-intent subset, treating unknown/ambiguous outcomes as non-correct predictions and reporting their counts separately. The full routing includes deterministic booking, availability and identity rules; this matched-subset comparison isolates the contribution of the routing layer.
- Ten-intent comparison: developer-written training phrases, a simple baseline, current TF-IDF matcher and (if justified) one Lab 2 classifier fitted only on training data. Use the same controlled development examples and separate held-out participant examples.
- Entity extraction: per-slot exact match and silent-error rate (incorrect resolved value without a warning), with critical examples. Annotate actual values and statuses from the utterance, not just the scenario. Repeat relative-date extraction against seven consecutive fixed UK reference dates (Monday–Sunday at 14:00 local time), record each timestamp, derive gold dates separately for each clock, and distinguish ambiguous values from omissions. Report per-weekday results and aggregate across clocks without treating repeated utterances as independent participants. Interpret "next weekday" as the following Monday–Sunday calendar week; record genuine ambiguity in actual user meaning separately. The four BOOK scenarios vary sport, dates, times and durations.
- QA retrieval: exact-match correctness of the original QuestionID / acceptable answer and rank-based measures where meaningful.
- Record all thresholds, library versions, inclusion rules and observed limitations.

Do not compute performance metrics from this questionnaire until real data has been collected and annotated. Any initial sample sizes and performance targets are plans, not measured results.

## Early usability pilot and later study

Keep the questionnaire's one-person wording/export pilot (exclude it from held-out results if wording changes) separate from the early 1-2 person chatbot usability pilot. For the latter, observe task completion, errors, turns and ability to recover on a frozen baseline version. Follow Lab 4 and Lecture 15 for task design and CUQ use, and only run after the relevant participant consent procedures are confirmed.

Later usability testing should cover a normal booking, an unavailable slot with alternatives, and an interruption/question. Record task order and rotate all six orders as specified in usability_protocol.md. Analyse completion, turns, errors, recovery and participant feedback. Fix the most severe issues and document the resulting changes. Written scenario replies are primed and not live interactions. With a small usability sample (e.g. 6–8 participants), report descriptive statistics and limitations rather than population-level or inferential claims.

## Reporting and provenance

Record decisions and measurable results throughout development. In the final report include the required AI-use statement, accurately describing the assistance used. State sample sizes, recruitment method, consent procedure, limitations, leakage safeguards and which evaluation results actually influenced design. Separate verification (automated regression and synthetic stress tests) from validation (independent participant performance and usability evidence). The weekday defect illustrates why a passing suite with a narrow reference clock cannot establish general robustness.

The practice exercise follows the coursework structure for architecture, conversational principles, performance and usability evaluation, and discussion. A narrated live demonstration and a zipped working project are separate deliverables in the specification.
