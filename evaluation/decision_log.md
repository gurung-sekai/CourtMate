# CourtMate decisions and evidence log

Keep a dated entry when a design change, evaluation result or project scope decision affects the coursework. This helps prepare the architecture, conversational-design, evaluation and discussion sections within the report's word limit.

| Date | Decision | Teaching or specification basis | Evidence and limitations |
| --- | --- | --- | --- |
| 2026-11-23 | Evaluate ten intent decisions plus QA and OUT_OF_SCOPE as twelve routing outcomes. | Coursework brief intent matching and QA requirements; Lab 4 performance evaluation. | Questionnaire and scripts prepared; no independent observations yet. |
| 2026-11-23 | Split by participant before tuning and preserve held-out data. | Lab 4 on train/test separation; Lecture 15 on unbiased task design. | Fixed-seed Python script and synthetic tests. |
| 2026-11-23 | Prioritise measured conversational design rather than adding unrelated features. | Coursework rubric includes all six principles and evaluation as separate criteria. | Decision based on independent reviews, not yet on a usability study. |

| 2026-11-23 | Record generative AI assistance transparently. | Coursework report item 2 requires an AI-use statement. | ChatGPT assisted with architecture, code changes, regression tests and evaluation materials, including direct GitHub edits. A previous decision log also records Claude code/audit critiques; confirm the full scope against actual usage before submission. |

Do not claim that the form has been approved, sent or piloted until those actions have happened.

| 2026-11-23 | Used rule-based NLG to render readable times, dates, duration, and acknowledged slots. | Lab 3 sections 2, 3.4 and 3.5; Conversational Design Lab 2.1 and 2.5; Lecture 11 conversational markers. | New scenario and realisation tests; independent usability evidence still pending. |
| 2026-11-23 | Kept explicit transaction confirmation while accepting a small list of whole-message approvals and offering repair when users decline. | Conversational Design Lab 2.1-2.2; Lecture 11 confirmation and errors; Lecture 17 recovery and progressivity. | Tests prevent 'yes but 8pm', questions and negated responses from booking. User testing still needed. |
| 2026-11-23 | Added contextual help, helpful invalid-input examples, and recovery from ambiguous intent choices. | Conversational Design Lab 2.2 and 2.6; Lecture 17's discussion of Kirschthaler et al. (2020) and Porcheron et al. (2018). | Regression scenarios are developer-authored; do not report research-paper results as our measured results. |

| 2026-11-23 | Use explicit period context to resolve an hour, ask for one specific value otherwise, and avoid redundant social clarification. | Coursework section 1.2: prompt design, error handling, confirmation and context. | Developer-authored acceptance tests; independent usability evidence remains pending. |
| 2026-11-23 | Expand the questionnaire to four booking scenarios and eight stratified QA questions. | Coursework evaluation indicators: breadth, reproducibility and rigorous performance testing. | Seed 3074, question-type quotas, unique question texts. Dataset priming and historical answer quality remain limitations. No participant results yet. |

| 2026-11-23 | Repair unsafe implicit identity updates, relative-date idioms and clock formats; clarify ambiguous sport spelling. | Robustness and conversational recovery indicators. | Regression tests and scripted stress testing; no participant evidence yet. |
| 2026-11-23 | Add read-only availability and session-owned booking views; retain explicit confirmation before writes. | Transaction progressivity, confirmation and scope control. | Uses existing in-memory service; no authentication or persistence. |
| 2026-11-23 | Tag opt-in logs with session IDs and optional pseudonymous participant codes. | Usability measurement and data minimisation. | Raw dialogue remains potentially identifying; use approved consent and private storage. |

| 2026-11-23 | Extend UK date idioms, allow contextual bare names, confirm spelling repairs, and align read-only alternative selection with booking dialogue. | Error prevention, clarification and progressivity. | Synthetic regression tests; no independent participant results yet. Matcher weights and training data unchanged. |

| 2026-11-23 | Define next weekday as the following calendar week and test all 49 reference/target weekday pairs. | Error prevention and reproducibility; a Monday-only clock masked the defect. | Weekday matrix regression tests; synthetic verification, not user accuracy evidence. |
| 2026-11-23 | Separate verification from validation; compare raw matcher and full routing and vary entity reference clocks. | Rigorous and reproducible evaluation. | Protocol updated; no participant data or measured accuracy yet. |

| 2026-11-23 | Preserve the terminal encoding but replace unrepresentable output characters to avoid redirected Windows stdout crashes. | System execution robustness and portability. | Subprocess regression forces cp1252; CI covers Linux and Windows. No changes to intent matching, extraction or booking logic. |

| 2026-11-23 | Reject multi-court requests explicitly, avoid impossible time alternatives, report decimal duration policy errors, guard non-name replies and recognise midday. | Error prevention, honest feedback and confirmation. | Regression verification before freezing; classifier training examples and thresholds remain unchanged. |

| 2026-11-24 | Centralise task cleanup, command handling, booking regex, duration overlap checks, number alternatives and repeated wording; document routing priority, BST conversion and QA threshold rationale. | Readability and maintainability; preserve the pre-evaluation system. | No tests removed; add a regression for clearing stale required_repair when abandoning a draft. All four classifier baseline files are byte-for-byte unchanged. |

## Pre-evaluation freeze

The frozen executable source revision is `4a68044fd2f68c5634ab0b9deaaf14af7256433c` (24 November 2026), superseding `70cfe55`. The subsequent decision-log commit records this revision without changing executable source or training data. Use this source revision for baseline performance evaluation, record the exact checkout and configuration in the results, and make subsequent functional changes only in response to development-set or usability evidence. Do not tune on held-out test data.

## 26 November 2026 — usability preparation

- Added an isolated evaluation harness and three fixture tests in `3b3ea59`. A comparison against the pre-evaluation freeze shows only evaluation documentation, the launcher and fixture tests changed; chatbot runtime source and training examples are unchanged. The automated regression and stress workflow passed on Windows and Linux (run 45815004084).
- The researcher verified Task 2 on macOS: all tennis courts occupied at 19:00, three alternative times offered, and 20:00 reservation confirmed after explicit approval. This was a technical check, not participant usability evidence.
- Use the revised 25-prompt elicitation form before usability interaction; keep all participant performance responses sealed until the revised system is frozen. Rotate all six task orders, recording actual order and the incomplete balance with five participants.
- Developer review identified potential limitations with number words, approximate time phrases, explicit afternoon/evening hours and question-form corrections. Record pilot evidence before changing behaviour; add regression tests and compare versions if a change is justified. No participant findings are asserted.

## 28 November 2026 — scripted development refinement

- The supplied 36-scenario runner is developer-scripted, with automated repairs based on draft slots; it is not a participant observation record. Preserve it as `evaluation/run_scenarios.py` with the same fixed clock and inputs, separating correct reservations from full scenario success.
- Baseline source: `873c9fd0ef363a8802bbecb6949578e3b566a058`. A top-level pending intent clarification can loop or discard supplied booking details. Restrict recovery to affirmative explicit booking requests with court/sport evidence when no draft exists; route the original message through existing validation and confirmation. Expand anchored polite booking prefixes and add regression tests. Do not tune the matcher or change booking policy. Re-run the fixed development scenarios on both revisions before claiming measured improvement.
