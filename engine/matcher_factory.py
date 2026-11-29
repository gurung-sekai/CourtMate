
"""Create the shared intent matcher."""

from pathlib import Path

from engine.intent_matcher import IntentMatcher
from engine.qa_retriever import QARetriever


def build_matcher(
    project_root: str | Path,
    qa_retriever: QARetriever
) -> IntentMatcher:
    """Build the matcher using QA questions as background data."""

    intents_file = Path(project_root) / "domain" / "intents.json"

    # Use dataset questions to reduce misleading intent matches.
    background_questions = [
        row["Question"] for row in qa_retriever.records
    ]

    return IntentMatcher(
        intents_file,
        background_questions=background_questions
    )
