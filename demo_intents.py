
"""Demonstrate CourtMate's intent recognition."""

from engine.intent_matcher import IntentMatcher


matcher = IntentMatcher("domain/intents.json")

messages = [
    "hello",
    "i want to book badminton",
    "show my bookings",
    "cancel my booking",
    "pineapple spaceship galaxy"
]

for message in messages:
    result = matcher.predict(message)

    print(f"\nUser: {message}")
    print(f"Status: {result.status}")
    print(f"Intent: {result.intent}")
    print(f"Score: {result.score:.3f}")

    if result.alternatives:
        print(f"Possible intents: {result.alternatives}")
