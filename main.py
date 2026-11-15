
"""Run CourtMate's command-line chatbot."""

import re
from pathlib import Path

from engine.intent_matcher import IntentMatcher 
from engine.qa_retriever import QARetriever

# Recognise clear name statements without treating every
# sentence containing "I am" as a person's name.
NAME_PATTERN = re.compile(
    r"(?:(?:hi|hello|hey)[!,.]?\s+)?"
    r"(?:my name is|call me)\s+"
    r"([A-Za-z]+(?:[-'][A-Za-z]+)*"
    r"(?:\s+[A-Za-z]+(?:[-'][A-Za-z]+)*)?)[.!]?",
    re.IGNORECASE
)

# Reject common commands and negations mistaken for names.
INVALID_NAME_WORDS = {
    "later", "back", "tomorrow", "today", "tonight", "now",
    "not", "important", "please", "again", "soon",
    "tennis", "badminton", "booking", "court"
}

# Only explicit farewell commands can end a session.
EXIT_PHRASES = {
    "quit", "exit", "goodbye", "bye",
    "see you later", "talk to you later", "i'm done for now"
}


def extract_name(message: str) -> str | None:
    """Recognise a name without confusing it with a command."""
    match = NAME_PATTERN.fullmatch(message.strip())
    if not match:
        return None

    candidate = match.group(1)
    if any(word.casefold() in INVALID_NAME_WORDS for word in candidate.split()):
        return None

    return candidate.title()


def small_talk_response(message: str) -> str:
    """Choose a simple response to common small-talk messages."""
    text = message.casefold()

    if "thank" in text:
        return "You're welcome!"

    if "how are you" in text or "how is your day" in text:
        return "I'm doing well! How can I help you today?"

    if "robot" in text or "bot" in text:
        return "Yes! I'm CourtMate, a sports booking chatbot."

    if "who made you" in text:
        return "I'm a student-built chatbot for a university project."

    return "Thanks for chatting! How can I help you?"


def respond(intent: str, message: str, name: str | None) -> str:
    """Choose a response based on the user's recognised intent."""

    if intent == "GREETING":
        if name:
            return f"Hello again, {name}! How can I help?"

        return "Hello! What's your name? You can say 'my name is Alex'."

    if intent == "GET_NAME":
        if name:
            return f"Your name is {name}!"

        return "I don't know your name yet. Try saying 'my name is Alex'."

    if intent == "HELP":
        return (
            "I can answer general knowledge questions using my QA dataset, "
            "remember your name, and recognise sports booking requests. "
            "Booking transactions are not available yet. "
            "You can also say 'hello' or ask 'what is my name?'."
        )

    if intent == "SMALL_TALK":
        return small_talk_response(message)

    if intent == "BOOK":
        return (
            "I understand you want to book a sports court. "
            "The booking feature is coming soon!"
        )

    if intent == "AVAILABILITY":
        return (
            "I understand you want to check availability. "
            "Live availability checking isn't implemented yet."
        )

    if intent == "VIEW_BOOKINGS":
        return "Viewing saved bookings isn't available yet."

    if intent == "MODIFY_BOOKING":
        return "Changing bookings isn't implemented yet."

    if intent == "CANCEL_BOOKING":
        return (
            "I understand you want to cancel a booking. "
            "No booking has been cancelled."
        )

    return "I'm not sure how to help with that yet."


def main() -> None:
    """Start an interactive conversation with CourtMate."""

    # Use the project location so the file can be found reliably.
    project_folder = Path(__file__).resolve().parent
    intents_file = project_folder / "domain" / "intents.json"


    # Load the QA dataset so CourtMate can answer general questions from user. 
    dataset_file = project_folder / "data" / "COMP3074-CW1-Dataset.csv"
    qa_retriever = QARetriever(dataset_file)

    # General questions help reduce misleading matches on words like "what".
    matcher = IntentMatcher(
        intents_file,
        background_questions=[row["Question"] for row in qa_retriever.records]
    )


    # Remember the user's name for the current session.
    name: str | None = None

    print("CourtMate: Welcome to CourtMate!")
    print("CourtMate: What's your name? Try 'my name is Alex'.")
    print("CourtMate: Type 'help' to discover what I can do.\n")

    while True:
        try:
            message = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nCourtMate: Goodbye!")
            break

        if not message:
            print("CourtMate: Please enter a message.")
            continue

        # Never end a session because of a fuzzy intent match.
        if message.casefold().strip(" .!?") in EXIT_PHRASES:
            print(f"CourtMate: Goodbye, {name or 'friend'}!")
            break

        # Explicit name statements take priority over intent matching.
        provided_name = extract_name(message)

        if provided_name:
            name = provided_name
            print(f"CourtMate: Nice to meet you, {name}!")
            continue

        result = matcher.predict(message)

        if result.status == "unknown":
            # Try question answering when no known intent was found.
            qa_result = qa_retriever.search(message)

            if qa_result is not None:
                print(f"CourtMate: {qa_result.answer}")
            else:
                print(
                    "CourtMate: Sorry, I couldn't find an answer. "
                    "Try asking for help."
                )

            continue

        if result.status == "ambiguous":
            options = " or ".join(
                intent.replace("_", " ").lower()
                for intent in result.alternatives
            )

            print(f"CourtMate: Did you mean {options}?")
            continue

        if result.intent == "GOODBYE":
            print("CourtMate: If you'd like to leave, say 'goodbye' or 'exit'.")
            continue

        response = respond(result.intent, message, name)
        print(f"CourtMate: {response}")


if __name__ == "__main__":
    main()
