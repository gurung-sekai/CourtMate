# Frozen routing labels — version 1, 23 November 2026

This describes the intended top-level routing decision, not only the output of the intent similarity classifier. Do not change the label inventory after beginning data collection without documenting a new evaluation version.

## Twelve gold categories

| Label | Meaning | Example of the intended next action |
| --- | --- | --- |
| GREETING | Start or acknowledge a conversation | Greet the user |
| SMALL_TALK | Casual conversation or social response | Give a brief conversational response |
| GOODBYE | End the interaction | End the session |
| HELP | Ask what the assistant supports or how to use it | Explain available functions |
| GET_NAME | Ask which name the assistant remembers | State or explain the remembered name |
| BOOK | Start a new sports-court reservation | Begin booking details |
| AVAILABILITY | Ask whether a court/time is available without necessarily reserving it | Check availability or truthfully state limitation |
| VIEW_BOOKINGS | Ask to see existing confirmed reservations | List reservations or truthfully state limitation |
| MODIFY_BOOKING | Change an already confirmed booking | Modify reservation or truthfully state limitation |
| CANCEL_BOOKING | Cancel an already confirmed booking | Start cancellation or truthfully state limitation |
| QA | Ask a factual question covered by the supplied QA corpus | Retrieve an answer from the question/answer dataset |
| OUT_OF_SCOPE | Request unsupported action or information outside CourtMate's QA dataset | Decline clearly and offer supported directions |

The first ten labels are the existing entries in domain/intents.json. QA and OUT_OF_SCOPE are evaluation outcomes, not extra intents that should be added to that training file.

## Annotation rules

- Label what the participant actually wrote and intended, NOT the phrase the developer expected and NOT the chatbot's prediction.
- Prompt IDs in prompt_key.csv provide a provisional intended label, not an automatic gold label. If the actual utterance asks for another action, annotate the actual action.
- Evaluate first-turn requests from an idle state to keep the task well defined. Dialogue context and name statements are covered by separate scenario/usability tests.
- A factual question whose correct answer is in the provided dataset is QA. An unsupported factual question outside that dataset is OUT_OF_SCOPE. Make the dataset-match decision separately from the model prediction.
- A direct availability enquiry is AVAILABILITY, while an instruction to reserve a court is BOOK.
- VIEW_BOOKINGS, MODIFY_BOOKING and CANCEL_BOOKING remain valid routing labels whether or not those optional features are eventually implemented. The bot should honestly explain any unimplemented action.
- A request for information about commands or features is HELP. A request to cancel an existing reservation is CANCEL_BOOKING. If a message genuinely blends multiple incompatible goals and one cannot be assigned responsibly, record it in a separate exclusions log, with a reason, rather than silently forcing a label.
- Do not add held-out utterances to the intent training examples. Do not tune thresholds on held-out outcomes.
- For QA paraphrase evaluation, retain the underlying source QuestionID (prompt_key.csv) in a separate private annotation table. Some entries in the supplied QA corpus have duplicate questions; inspect relevance carefully.

## Evaluation scope

1. Full routing: all twelve categories, counting a QA retrieval as QA only when the routing decision uses QA, and a rejection as OUT_OF_SCOPE only when it rejects.
2. Intent comparison: ten intent categories only, using developer-written training examples and the same independently written dev/test utterances.
3. Slot extraction: label and assess sport/date/start-time/duration for booking utterances separately.
4. QA retrieval: measure whether the correct source question/answer is retrieved on independent paraphrases, alongside the QA routing decision.

A green test suite is verification, not independent performance evaluation.
