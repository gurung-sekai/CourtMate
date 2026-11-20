
"""Run CourtMate's command-line chatbot."""

from pathlib import Path

from engine.identity import extract_name
from engine.matcher_factory import build_matcher
from engine.nlg import respond, small_talk_response
from engine.qa_retriever import QARetriever

# Only explicit farewell commands can end a session.
EXIT_PHRASES = {
    "quit", "exit", "goodbye", "bye",
    "see you later", "talk to you later", "i'm done for now"
}



def main() -> None:
    """Start an interactive conversation with CourtMate."""

    # Use the project location so the file can be found reliably.
    project_folder = Path(__file__).resolve().parent

    # Load the QA dataset so CourtMate can answer general questions from user. 
    dataset_file = project_folder / "data" / "COMP3074-CW1-Dataset.csv"
    qa_retriever = QARetriever(dataset_file)

    # Build the intent matcher using the shared configuration.
    matcher = build_matcher(project_folder, qa_retriever)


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

        response = respond(
            result.intent,
            message,
            name,
            response_key=result.response_key
        )
        print(f"CourtMate: {response}")


if __name__ == "__main__":
    main()
