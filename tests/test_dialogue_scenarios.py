
"""Scenario-based tests for CourtMate's dialogue behaviour."""

import unittest
from datetime import datetime
from pathlib import Path
from datetime import timezone

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase


# Scenarios that the current Phase 3 implementation should pass.
CURRENT_SCENARIOS = {
    "no_context": [
        {
            "name": "Cold time input",
            "steps": [
                {
                    "input": "6pm",
                    "action": "fallback",
                    "phase": DialoguePhase.IDLE
                }
            ]
        },
        {
            "name": "Cold confirmation input",
            "steps": [
                {
                    "input": "yes",
                    "action": "fallback",
                    "phase": DialoguePhase.IDLE
                }
            ]
        }
    ],
    "identity": [
        {
            "name": "Name remembered across turns",
            "steps": [
                {
                    "input": "My name is James",
                    "action": "set_name",
                    "name": "James",
                    "phase": DialoguePhase.IDLE
                },
                {
                    "input": "What is my name?",
                    "action": "intent_response",
                    "name": "James",
                    "phase": DialoguePhase.IDLE
                }
            ]
        }
    ],
    "clarification": [
        {
            "name": "Current clarification baseline",
            "steps": [
                {
                    "input": "tomorrow",
                    "action": "clarify",
                    "phase": DialoguePhase.IDLE
                }
            ]
        }
    ],
    "termination": [
        {
            "name": "Farewell with name memory",
            "steps": [
                {
                    "input": "My name is James",
                    "action": "set_name",
                    "phase": DialoguePhase.IDLE
                },
                {
                    "input": "exit",
                    "action": "exit",
                    "should_exit": True,
                    "phase": DialoguePhase.IDLE
                }
            ]
        }
    ]
}


# Known defects: these tests should fail until the bugs are fixed.
KNOWN_FAILURES = {
    "cold_reference": {
        "name": "Reference without context must not reach QA",
        "steps": [
            {"input": "the first one", "action": "fallback"}
        ]
    },
    "choice_followup": {
        "name": "Clarification answer resolves the first option",
        "steps": [
            {"input": "tomorrow", "action": "clarify"},
            {"input": "the first one", "action": "resolve_choice"}
        ]
    }
}


# Future acceptance scenarios, deliberately skipped for now.
FUTURE_SCENARIOS = {
    "slot_answers": {
        "name": "Collect booking details",
        "steps": [
            {
                "input": "Book a badminton court",
                "action": "start_booking",
                "phase": DialoguePhase.COLLECTING,
                "slots": {"sport": "badminton"}
            },
            {
                "input": "Tomorrow",
                "action": "fill_slot",
                "phase": DialoguePhase.COLLECTING
            },
            {
                "input": "6pm",
                "action": "fill_slot",
                "slots": {"start_time": "18:00"}
            }
        ]
    },
    "confirmation": {
        "name": "Confirm a complete booking",
        "steps": [
            {"input": "My name is Alex", "action": "set_name"},
            {"input": "Book badminton", "action": "start_booking"},
            {"input": "Tomorrow", "action": "fill_slot"},
            {"input": "6pm", "action": "fill_slot"},
            {"input": "One hour", "action": "await_confirmation"},
            {"input": "Yes", "action": "confirm_booking", "phase": DialoguePhase.IDLE}
        ]
    },
    "abandonment": {
        "name": "Abandon an active booking",
        "steps": [
            {"input": "Book badminton", "action": "start_booking"},
            {"input": "start over", "action": "abandon_booking"}
        ]
    }
}


class TestDialogueScenarios(unittest.TestCase):
    """Evaluate multi-turn conversations as scenario sequences."""

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]

        cls.qa = QARetriever(
            root / "data" / "COMP3074-CW1-Dataset.csv"
        )
        cls.matcher = build_matcher(root, cls.qa)

    def run_scenario(self, scenario, use_subtests=True):
        """Run all steps through one fresh dialogue manager."""

        manager = DialogueManager(
            self.matcher, self.qa,
            clock=lambda: datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc),
        )

        for index, step in enumerate(scenario["steps"], start=1):

            if use_subtests:
                with self.subTest(
                    scenario=scenario["name"],
                    turn=index,
                    message=step["input"]
                ):
                    self.check_step(manager, step)
            else:
                self.check_step(manager, step)

    def check_step(self, manager, step):
        """Assert the action and any expected session changes."""

        turn = manager.process(step["input"])

        self.assertEqual(turn.action, step["action"])

        if "phase" in step:
            self.assertEqual(
                manager.session.phase,
                step["phase"]
            )

        if "name" in step:
            self.assertEqual(
                manager.session.name,
                step["name"]
            )

        if "should_exit" in step:
            self.assertEqual(
                turn.should_exit,
                step["should_exit"]
            )

        if "slots" in step:
            self.assertIsNotNone(manager.session.frame)

            for slot, expected in step["slots"].items():
                self.assertEqual(
                    manager.session.frame.slots[slot],
                    expected
                )

    def run_category(self, category):
        """Run each scenario independently within a category."""

        for scenario in CURRENT_SCENARIOS[category]:
            self.run_scenario(scenario)

    # Current behaviour tests.

    def test_current_no_context(self):
        self.run_category("no_context")

    def test_current_identity(self):
        self.run_category("identity")

    def test_current_clarification(self):
        self.run_category("clarification")

    def test_current_termination(self):
        self.run_category("termination")

    # The cold-reference QA regression is fixed. Contextual choice resolution remains pending.

    def test_cold_reference_requires_context(self):
        self.run_scenario(
            KNOWN_FAILURES["cold_reference"],
            use_subtests=False
        )

    def test_choice_followup_resolves_option(self):
        self.run_scenario(
            KNOWN_FAILURES["choice_followup"],
            use_subtests=False
        )

    # End-to-end dialogue scenarios; the confirmation scenario is now live.

    def test_future_slot_answers(self):
        self.run_scenario(FUTURE_SCENARIOS["slot_answers"])

    def test_future_confirmation(self):
        self.run_scenario(FUTURE_SCENARIOS["confirmation"])

    def test_future_abandonment(self):
        self.run_scenario(FUTURE_SCENARIOS["abandonment"])


if __name__ == "__main__":
    unittest.main()
