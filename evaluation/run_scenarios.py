"""Run 36 automated development scenarios (AI-assisted evaluation code).

Run from the repository root: python evaluation/run_scenarios.py
--root selects a checkout; --out saves detailed automated conversation traces.
A fixed clock makes runs comparable. Timings measure system processing, not
human task completion. The scripted scenarios are not participant sessions.
"""
import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Load the selected checkout, including its own booking service and QA data.
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path.cwd())
parser.add_argument("--out", type=Path)
args = parser.parse_args()
root = args.root.resolve()
sys.path.insert(0, str(root))
from evaluation.launch_usability import prepare, QARetriever, build_matcher, DialogueManager

qa = QARetriever(root / "data/COMP3074-CW1-Dataset.csv")
matcher = build_matcher(root, qa)
clock = lambda: datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)

# Repeat all six task orders twice with fixed wording variations.
orders = ["123", "231", "312", "132", "213", "321"] * 2
phrases = {
    1: [
        "Book badminton tomorrow at 6pm for 60 minutes",
        "I want badminton tomorrow evening around six for an hour",
        "Can I book badminton tomorrow at 18:00 for one hour?",
        "badminton tomorrow 6pm 1 hour",
        "I need a badminton court tomorrow at six in the evening for an hour",
        "Book a court",
        "Reserve badminton tomorrow at 6 pm for 60 mins",
        "badminton tomorrow around 6 for an hour",
        "I would like to play badminton tomorrow at 6pm for an hour",
        "Book badminton tomorrow at 18:00 for 60 minutes",
        "Can you reserve a badminton court tomorrow evening at six for sixty minutes?",
        "Badminton tomorrow at 6pm for 1 hour",
    ],
    2: [
        "Book tennis tomorrow at 7pm for an hour",
        "Tennis tomorrow evening at seven for an hour",
        "Can I reserve tennis tomorrow at 19:00 for 60 minutes?",
        "tennis tomorrow 7pm 1 hour",
        "I want tennis tomorrow at seven in the evening for one hour",
        "Book a court",
        "Reserve tennis tomorrow at 7 pm for 60 mins",
        "tennis tomorrow around seven for an hour",
        "I would like to play tennis tomorrow at 7pm for an hour",
        "Book tennis tomorrow at 19:00 for 60 minutes",
        "Can you reserve tennis tomorrow evening at seven for sixty minutes?",
        "Tennis tomorrow at 7pm for 1 hour",
    ],
    3: [
        "Book tennis the day after tomorrow at 5pm for 2 hours",
        "Tennis the day after tomorrow at five in the afternoon for a couple of hours",
        "Can I reserve tennis the day after tomorrow at 17:00 for 120 minutes?",
        "tennis day after tomorrow 5pm 2 hours",
        "I want tennis the day after tomorrow at five in the afternoon for two hours",
        "Book a court",
        "Reserve tennis the day after tomorrow at 5 pm for 120 mins",
        "tennis day after tomorrow around five for a couple of hours",
        "I would like to play tennis the day after tomorrow at 5pm for 2 hours",
        "Book tennis the day after tomorrow at 17:00 for 120 minutes",
        "Can you reserve tennis the day after tomorrow at five in the afternoon for two hours?",
        "Tennis day after tomorrow at 5pm for 2 hours",
    ],
}
rows = []
logs = []

for i, order in enumerate(orders):
    for t in map(int, order):
        # Start each scenario with a fresh inventory and session.
        service = prepare(t, clock)
        bot = DialogueManager(matcher, qa, clock=clock, booking_service=service)
        bot.session.awaiting_name = True
        pid = f"S{i + 1:05d}"
        name = ["Alex", "Sam", "Jamie", "Taylor"][i % 4]
        turns = []
        conflict = False
        answered = False
        corrected = False
        repairs = 0
        expected = {
            "sport": "badminton" if t == 1 else "tennis",
            "date": "2026-11-30" if t == 3 else "2026-11-29",
            "start_time": {1: "18:00", 2: "19:00", 3: "17:00"}[t],
            "duration": 120 if t == 3 else 60,
        }

        def send(msg):
            """Process an automated turn and capture the draft state."""
            global conflict, answered, corrected
            start = time.perf_counter()
            r = bot.process(msg)
            elapsed = (time.perf_counter() - start) * 1000
            slots = dict(bot.session.frame.slots) if bot.session.frame else {}
            turns.append((msg, r.response, round(elapsed, 3), slots))
            logs.append([
                pid, t, len(turns), msg, r.response, round(elapsed, 3),
                json.dumps(slots),
            ])
            if t == 2 and (
                "unavailable" in r.response.lower()
                or "no available" in r.response.lower()
                or "fully booked" in r.response.lower()
                or "all courts for that sport are booked" in r.response.lower()
            ):
                conflict = True
            if t == 3 and "bondholders" in r.response.lower() and slots:
                answered = True
            if t == 3 and answered and slots.get("start_time") == "18:00":
                corrected = True

        send("My name is " + name)
        send(phrases[t][i])

        # Repair missing or incorrect slots, at most five times per scenario.
        for _ in range(5):
            slots = bot.session.frame.slots if bot.session.frame else {}
            if all(slots.get(k) == v for k, v in expected.items()):
                break
            missing = [k for k, v in expected.items() if slots.get(k) != v]
            k = missing[0]
            msg = {
                "sport": expected["sport"],
                "date": "day after tomorrow" if t == 3 else "tomorrow",
                "start_time": {
                    "18:00": "6pm", "19:00": "7pm", "17:00": "5pm"
                }[expected["start_time"]],
                "duration": str(expected["duration"]) + " minutes",
            }[k]
            if not slots:
                msg = (
                    f"Book {expected['sport']} on {expected['date']} "
                    f"at {expected['start_time']} for {expected['duration']} minutes"
                )
            send(msg)
            repairs += 1

        # Task 3 interrupts the booking with a QA question and a correction.
        if t == 3:
            send("What is the difference between stocks and bonds?")
            send([
                "Change the time to 6pm",
                "Can we make that six instead?",
                "Make it 18:00 instead",
                "6pm",
            ][i % 4])
            if not corrected:
                send("Change the time to 6pm")
                repairs += 1

        send("yes")
        if t == 2 and not service.list_bookings(name):
            send("8pm")
            send("yes")

        # Check actual stored reservations as well as task-specific behaviour.
        records = service.list_bookings(name)
        rec = records[-1] if records else None
        correct = bool(
            rec
            and rec.sport == expected["sport"]
            and rec.date == expected["date"]
            and rec.duration == expected["duration"]
            and (rec.start_time != "19:00" if t == 2 else rec.start_time == "18:00")
        )
        required = True if t == 1 else conflict if t == 2 else answered and corrected
        rows.append([
            pid, order, t, "I" if correct and required else "F",
            len(turns), repairs, round(sum(x[2] for x in turns), 3),
            correct, "N/A" if t != 2 else conflict,
            "N/A" if t != 3 else answered, "N/A" if t != 3 else corrected,
            rec.start_time if rec else "", rec.booking_id if rec else "", phrases[t][i],
        ])


def summary(group):
    """Aggregate scenario outcomes, turns and repair counts."""
    return {
        "attempts": len(group),
        "correct_reservations": sum(r[7] for r in group),
        "full_scenario_success": sum(r[3] == "I" for r in group),
        "total_turns": sum(r[4] for r in group),
        "median_turns": statistics.median(r[4] for r in group),
        "scripted_repairs": sum(r[5] for r in group),
    }


# Retain the original output schema for reproducible comparisons.
metrics = {
    "overall": summary(rows),
    "tasks": {
        str(t): summary([r for r in rows if r[2] == t]) for t in (1, 2, 3)
    },
    "failed_reservations": [r[:6] for r in rows if not r[7]],
    "failed_full_scenarios": [r[:6] for r in rows if r[3] == "F"],
}
print(json.dumps(metrics, indent=2))
if args.out:
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump({"metrics": metrics, "rows": rows, "logs": logs}, f, indent=2)
