
"""Generate CourtMate's conversational responses."""


SMALL_TALK_RESPONSES = {
    "wellbeing": "I'm doing well! How can I help you today?",
    "thanks": "You're welcome!",
    "identity": "Yes! I'm CourtMate, a sports booking chatbot.",
    "creator": "I'm a student-built chatbot for a university project.",
    "pleasant": "Thanks for chatting! How can I help you?"
}


def small_talk_response(response_key: str | None) -> str:
    """Select a response using the matched training example."""
    return SMALL_TALK_RESPONSES.get(
        response_key,
        "Thanks for chatting! How can I help you?"
    )


def respond(
    intent: str,
    message: str,
    name: str | None,
    response_key: str | None = None,
    *,
    hour: int | None = None,
) -> str:
    """Choose a response based on the user's recognised intent."""

    if intent == "GREETING":
        # The session clock enables time-aware personalisation (Conv Design Lab 2.3).
        greeting = (
            "Good morning" if hour is not None and 5 <= hour < 12 else
            "Good afternoon" if hour is not None and 12 <= hour < 18 else
            "Good evening" if hour is not None else "Hello"
        )
        if name:
            return f"{greeting}, {name}! How can I help?"

        return f"{greeting}! What's your name? You can say 'my name is Alex'."

    if intent == "GET_NAME":
        if name:
            return f"Your name is {name}!"

        return "I don't know your name yet. Try saying 'my name is Alex'."

    if intent == "HELP":
        return (
            "I can answer general knowledge questions using my QA dataset, "
            "remember your name, and help you book a badminton or tennis court. "
            "Say 'book a court' to begin; I will ask for the date, time and duration. "
            "Please give your name before confirming. "
            "You can also say 'hello' or ask 'what is my name?'."
        )

    if intent == "SMALL_TALK":
        return small_talk_response(response_key)

    if intent == "BOOK":
        return (
            "I understand you want to book a sports court. "
            "Say 'book a court' to start a booking."
        )

    if intent == "AVAILABILITY":
        return (
            "I can check availability when you make a booking, but not as a separate request yet. "
            "Say 'book a court' to begin, or ask a question."
        )

    if intent == "VIEW_BOOKINGS":
        return "I can't view bookings yet. I can make a new booking or answer a question."

    if intent == "MODIFY_BOOKING":
        return "I can't modify bookings yet. I can make a new booking or answer a question."

    if intent == "CANCEL_BOOKING":
        return (
            "I can't cancel bookings yet. "
            "I can make a new booking or answer a question."
        )

    return "I'm not sure how to help with that yet."
