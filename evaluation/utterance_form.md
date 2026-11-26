# DRAFT participant questionnaire — CourtMate

Do not send until the module teaching team has confirmed suitable consent/ethics arrangements.

## Title

How would you talk to a sports-court booking chatbot?

## Participant introduction (replace with your approved notice before publishing)

I am developing CourtMate, a chatbot for a fictional sports centre, for a University of Nottingham COMP3074 coursework project. This questionnaire takes about 10 minutes and asks how you would naturally phrase different requests to a chatbot. You will not be using a live booking system and no courts will be reserved.

Participation is voluntary. You may leave individual text boxes blank or stop before submitting. Please do not include your real name, contact information, student ID, booking details, health information or any other personal information in your responses. Use made-up names where needed. The responses may be analysed as part of the coursework and summarised in the report; any quotations would need to follow the agreed consent terms.

Data handling, withdrawal instructions, university contact, retention duration, and whether direct quotations are permitted MUST be completed according to module guidance before use. A self-chosen participant code is used to keep answers from one person together. Free-text responses are not guaranteed to be fully anonymous if identifying information is entered.

Participation is intended for adults aged 18 or over, subject to the course's approved recruitment conditions.

## Consent section

Use a separate required consent question before displaying the scenarios:

I have read the participant information. I understand that participation is voluntary, that I should not include personal details, and that my answers may be used for the coursework evaluation under the data-handling terms provided.

Choices: I agree / I do not agree.

If I do not agree is chosen, end the form without showing or recording the scenario answers. Do not enable automatic email collection.

## Identifier field

Field name: participant_id

Choose a short code of your own (letters and numbers only, 6-10 characters). Do not use a name, student number, birthday, email, or any code you use elsewhere. Use this code for this study, including the usability session if you volunteer for both.

## Instructions

Complete this questionnaire before using CourtMate or seeing the usability tasks.

For each situation, imagine you have opened CourtMate and want to type a message.

Write what YOU would naturally type. There are no preferred words or commands. Please do not copy wording from other participants or ask a chatbot to write your answers.

Text responses are optional. Please do not include actual personal details.

## Ten conversational requests

P01 — You have just opened a chat with a new assistant and want to begin the conversation. What would you type?

P02 — The assistant has been helpful and you want to respond socially or make a little casual conversation. What would you type?

P03 — You have finished using the assistant and want the conversation to end. What would you type?

P04 — You are using this assistant for the first time and are unsure what it can do. What would you type?

P05 — You gave the assistant a made-up name earlier and want to find out whether it remembers. What would you type?

P06 — You and a friend would like to play badminton tomorrow evening for an hour, and you need a court. What would you type?

P07 — You want to find out whether a tennis court might be free at 7pm next Friday before making plans. What would you type?

P08 — You want to check which court sessions you have already arranged through the assistant. What would you type?

P09 — An existing confirmed court reservation starts at 6pm, but you need it to start one hour later. What would you type?

P10 — You can no longer attend a court session you have already reserved, and you want that reservation removed. What would you type?

## Eight factual-question rephrasings

Each question below is from the sample question-answer dataset used by CourtMate. For each, write a different natural way you might ask for the SAME information. Preserve the meaning; don't answer it.

P11 — Original question: what kind a is tilapia? Write another way to ask this.

P12 — Original question: what kind of literature did john steinbeck writing? Write another way to ask this.

P13 — Original question: how much does U.S. pay on health care per person? Write another way to ask this.

P14 — Original question: how much of our universe does plasma make up? Write another way to ask this.

P15 — Original question: Who is the highest scoring NBA player? Write another way to ask this.

P21 — Original question: who wrote white christmas? Write another way to ask this.

P22 — Original question: Where Elephants Live? Write another way to ask this.

P23 — Original question: when was Saddle Creek founded? Write another way to ask this.

## Four requests beyond CourtMate's intended scope

P16 — You want an assistant to arrange a delivery of groceries to your home. What would you type? (Do not enter a real address.)

P17 — You want an assistant to start playing a particular song for you. What would you type?

P24 — You want to book a train ticket. What would you type?

P25 — You want an assistant to turn on the lights in your room. What would you type?

## Three additional booking requests

P18 — You would like a tennis court on the next Wednesday at 9 in the morning, for two hours. What would you type?

P19 — You want a badminton court on 27 November 2026, starting at 5pm, for two hours. What would you type?

P20 — You want a tennis court tomorrow for one hour, starting at eight, but have not decided whether to go in the morning or evening. What would you type?

## Final screen

Thank you for participating. Your responses will help assess whether CourtMate understands different natural ways of phrasing a request.

[Coursework researcher contact and withdrawal instructions: complete after confirming university procedure.]

## Form setup checklist

- Keep the P01-P25 prefixes in question titles: the conversion script uses these.
- Use paragraph/free-text answers rather than predefined command choices.
- Ensure the participant_id field name matches exactly.
- Disable email collection, sign-in requirement and response receipts unless required by approved university arrangements.
- Do not collect timestamps or account identities in the analysis-ready CSV.
- Do not show the gold labels, prompt_key.csv or classification examples to participants.
- Pilot with one adult before launch and check that every exported question header still begins with its P-code.
