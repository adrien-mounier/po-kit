"""What the agent booked in the PO's calendar, state/bookings.json, which only the command bookings writes:

    { "permission": { "answer": "yes", "on": "2026-03-02" },
      "ahead": [ { "block": "session-20260304-1400", "title": "...", "start": "...", "end": "..." } ],
      "bookings": [ { "block": "budget-cut", "title": "Budget cut for the sponsor", "start": "2026-03-02T10:00:00+01:00",
                      "end": "2026-03-02T11:00:00+01:00", "event": "<the calendar's identifier>", "asked_at": "...", "booked_at": "..." } ] }

ahead holds the sessions agreed for a later day, which no day plan holds yet. A booking is written before the agent creates its
event: until the calendar's identifier is recorded, event is null, and the event may or may not be there. Its day is that of its
start, in the PO's time zone. An event is the agent's by this list alone, and all others are the PO's.

Everything that reads the calendar snapshot, state/calendar.json, takes its meetings through others(): a session the agent
booked is no meeting. Standard library only, and no other file of the kit.
"""
from datetime import datetime
import json
from pathlib import Path


def kept(workspace, name='bookings'):
    path = Path(workspace) / 'state' / f'{name}.json'
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}


def instant(text):
    """The moment a time with its offset states, or None: 10:00+01:00 and 09:00Z are the same."""
    try:
        at = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else None


def same(one, other):
    """Whether two blocks or events carry the same title at the same times, whatever the offsets they are written in."""
    start, end = instant(one.get('start')), instant(one.get('end'))
    return (start is not None and end is not None and str(one.get('title')).strip() == str(other.get('title')).strip()
            and (start, end) == (instant(other.get('start')), instant(other.get('end'))))


def others(meetings, bookings):
    """The meetings of a calendar snapshot without the agent's own: by the calendar's identifier, or, for a booking whose
    identifier is not known or not in the snapshot, by its title and times."""
    if not bookings:
        return meetings
    known = {m.get('id') for m in meetings if isinstance(m, dict)}
    by_id = {b['event'] for b in bookings if b['event']}
    unseen = [b for b in bookings if not b['event'] or b['event'] not in known]
    return [m for m in meetings if not isinstance(m, dict) or not (m.get('id') in by_id or any(same(b, m) for b in unseen))]
