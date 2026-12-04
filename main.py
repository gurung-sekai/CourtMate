
"""Run the CourtMate chatbot in the terminal."""

import argparse
import sys
from pathlib import Path

from engine.conversation_logger import ConversationLogger
from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever


def main(log_path: str | Path | None = None, *, participant_id: str | None = None) -> None:
    """Start a chat with CourtMate."""

    # Redirected Windows stdout may use a legacy encoding (e.g. cp1252).
    # Preserve the stream encoding but replace unsupported QA characters.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    project_folder = Path(__file__).resolve().parent

    dataset_file = (
        project_folder / "data" / "COMP3074-CW1-Dataset.csv"
    )

    qa_retriever = QARetriever(dataset_file)
    matcher = build_matcher(project_folder, qa_retriever)

    # The dialogue manager owns the conversation state.
    manager = DialogueManager(matcher, qa_retriever)
    manager.session.awaiting_name = True
    # Logging is enabled only when a path is provided.
    logger = (
        ConversationLogger(log_path, participant_id=participant_id)
        if log_path is not None
        else None
    )

    print("CourtMate: Welcome to CourtMate!")
    print("CourtMate: What's your name? Try 'my name is Alex'.")
    print("CourtMate: Type 'help' to discover what I can do.\n")

    while True:
        try:
            message = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nCourtMate: Goodbye!")
            break

        # Let the dialogue manager decide how to respond.
        turn = manager.process(message)

        # Record the interpretation and resulting session state.
        if logger is not None:
            logger.log(turn, manager.session)

        print(f"CourtMate: {turn.response}")

        if turn.should_exit:
            break



if __name__ == "__main__":
    # Redirected Windows stdout may use cp1252; preserve its encoding but
    # replace unsupported characters instead of crashing on Unicode QA text.
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(
        description="CourtMate command-line chatbot"
    )

    parser.add_argument(
        "--log",
        action="store_true",
        help="Save conversation messages locally as JSONL"
    )

    parser.add_argument("--participant-id", help="Optional non-identifying study code (6–10 letters/digits)")
    args = parser.parse_args()
    if args.participant_id and not args.log:
        parser.error("--participant-id requires --log")

    if args.log:
        print(
            "CourtMate: Logging enabled. "
            "Conversation messages will be saved locally."
        )

    main(
        log_path=(
            Path(__file__).resolve().parent
            / "logs"
            / "conversation.jsonl"
            if args.log else None
        ), participant_id=args.participant_id
    )

