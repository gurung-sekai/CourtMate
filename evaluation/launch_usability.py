"""Researcher-only CourtMate launcher; run from the project root.
Optional approved logging: --log --participant-id P00001
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.booking_service import BookingService, COURTS_BY_SPORT
from engine.session import BookingFrame
from engine.uk_clock import to_uk_time
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.dialogue_manager import DialogueManager
from engine.conversation_logger import ConversationLogger


def prepare(task, clock):
    """Create a fresh inventory, with a guaranteed conflict only for task 2."""
    # Use a new inventory for each task; task 2 deliberately creates a conflict.
    service = BookingService(clock=clock)
    if task == 2:
        day = (to_uk_time(clock()).date() + timedelta(days=1)).isoformat()
        courts = COURTS_BY_SPORT['tennis']
        if not courts:
            raise RuntimeError('No tennis courts configured.')
        # Occupy each tennis court with a distinct fictional owner.
        for i in range(len(courts)):
            frame = BookingFrame(slots={'sport': 'tennis', 'date': day,
                                       'start_time': '19:00', 'duration': 60})
            result = service.create_booking(f'FixtureOwner{i+1}', frame)
            if not result.success:
                raise RuntimeError(f'Conflict setup failed: {result.message}')
        # Verify the conflict and that participants have alternative times.
        if service.find_available('tennis', day, '19:00', 60):
            raise RuntimeError('Conflict setup failed: a court remains free.')
        if not service.suggest_alternative_times('tennis', day, '19:00', 60):
            raise RuntimeError('Conflict setup failed: no alternatives available.')
    return service


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', type=int, choices=(1, 2, 3), required=True)
    parser.add_argument('--log', action='store_true')
    parser.add_argument('--participant-id')
    parser.add_argument('--check-only', action='store_true',
                        help='Verify setup without opening a session')
    args = parser.parse_args()
    if args.log and not args.participant_id:
        parser.error('--log requires a non-identifying --participant-id')
    if args.participant_id and not args.log:
        parser.error('--participant-id requires --log')
    if args.participant_id and not re.fullmatch(r'[A-Za-z0-9]{6,10}', args.participant_id):
        parser.error('Use a non-identifying code of 6-10 letters/digits')
    # Freeze the reference clock at launch so dates remain consistent.
    now = datetime.now(timezone.utc)
    clock = lambda: to_uk_time(now)
    service = prepare(args.task, clock)
    if args.check_only:
        print(f'Task {args.task} setup passed. Reference date: {clock().date()}')
        return
    qa = QARetriever(ROOT / 'data' / 'COMP3074-CW1-Dataset.csv')
    matcher = build_matcher(ROOT, qa)
    bot = DialogueManager(matcher, qa, clock=clock, booking_service=service)
    bot.session.awaiting_name = True
    # Save conversations only when logging is explicitly enabled.
    logger = None
    if args.log:
        path = ROOT / 'evaluation' / 'private' / f'{args.participant_id}_task{args.task}.jsonl'
        if path.exists():
            parser.error('Log already exists; preserve it and resolve duplicate session codes.')
        logger = ConversationLogger(path, participant_id=args.participant_id)
        print('CourtMate: Logging enabled. Conversation messages will be saved locally.')
    print('CourtMate: Welcome to CourtMate!')
    print("CourtMate: What's your name? Try 'my name is Alex'.")
    print("CourtMate: Type 'help' to discover what I can do.\n")
    while True:
        try:
            message = input('You: ').strip()
        except (KeyboardInterrupt, EOFError):
            print('\nCourtMate: Goodbye!')
            break
        turn = bot.process(message)
        if logger is not None:
            logger.log(turn, bot.session)
        print(f'CourtMate: {turn.response}')
        if turn.should_exit:
            break


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='replace')
    main()
