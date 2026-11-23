# Phase 4.5B teaching alignment and example scenarios

This is a developer-authored evidence checklist, NOT an independent usability study.
The code uses standard-library string formatting, datetime, regex and the existing
similarity-based matcher. No LLM service, external chatbot framework or untaught NLP
library was added. These examples need a real CLI rehearsal before recording the
video; the tests are the source of verified actions and state transitions.

| Assessed principle | Example input sequence | Observable behaviour | Teaching justification |
| --- | --- | --- | --- |
| Prompt design | book a court | Prompts with badminton/tennis options | Coursework 1.2; Lecture 11 conversational markers |
| Discoverability | book a court; what can I say | Gives contextual choices without clearing the slot | Conv Design Lab 2.6; Kirschthaler et al. (2020), as discussed in Lecture 17 |
| Error handling | book a court; banana; banana | Re-prompts with an example, without guessing | Conv Design Lab 2.2; Lecture 17 recovery |
| Personalisation | my name is Alex; hello | Uses name and time-of-day greeting | Conv Design Lab 2.3 |
| Confirmation | my name is Alex; book tennis tomorrow at 6pm for an hour; yes please | Explicit whole-message approval commits exactly one booking | Conv Design Lab 2.1; Lecture 11 confirmations |
| Context tracking | book a court; What are stocks and bonds? | Answers the digression and retains the unresolved sport slot | Conv Design Lab 2.4-2.5; Lecture 11 context |

## Further verified repair and NLG examples

- "book tennis tomorrow at 6pm for an hour" gives a natural summary
  (for example, "tennis on Tue 17 Nov 2026 at 6pm for 1 hour")
  rather than raw database strings. Lab 3 section 3.4 addresses lexical
  choice and section 3.5 surface realisation.
- At an unfinished draft confirmation, "no" keeps the draft and asks whether
  to change a field or explicitly discard it; "discard draft" clears it.
  This demonstrates repair without an unintended booking.
- "yes but 8pm" must never directly commit a reservation: it is a
  correction requiring renewed confirmation.
- "tomorrow" can trigger ambiguous intent clarification; a confident
  unrelated "how are you" can now escape the choice.

## Academic reference notes

- Kirschthaler, Porcheron and Fischer (2020), *What Can I Say? Effects of
  Discoverability in VUIs on Task Performance and User Experience*,
  DOI 10.1145/3405755.3406119. Lecture 17 reports that automatic
  discoverability help improved task performance compared with baseline
  in their specific voice-interface study. CourtMate's textual prompts
  are inspired by the principle, not a replication of that experiment.
- Porcheron, Fischer, Reeves and Sharples (2018), *Voice Interfaces in
  Everyday Life*, DOI 10.1145/3173574.3174214. Lecture 17 uses this
  work to motivate response design as a resource for users' next turns,
  and recovery, repair and progressivity. CourtMate implements small
  text-based adaptations and should not claim equivalence to voice studies.
- Cathy Pearl (2017), *Designing Voice User Interfaces*, is discussed
  in Lecture 11's conversational marker and confirmation material.

## Remaining evidence

Performance benchmarking and independent participant-based usability
testing remain to be completed. A test passing establishes correctness
for that scenario, not general usability or an assessment grade.
