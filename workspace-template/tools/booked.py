"""What the agent booked in the PO's calendar, state/bookings.json, which only the command bookings writes, and a restore:

    { "permission": { "asked_on": "2026-03-02", "answer": "yes", "on": "2026-03-02" },
      "restored_at": "...",
      "ahead": [ { "block": "session-20260304-1400", "title": "...", "start": "...", "end": "...", "agreed_at": "..." } ],
      "bookings": [ { "block": "budget-cut", "title": "Budget cut for the sponsor", "start": "2026-03-02T10:00:00+01:00",
                      "end": "2026-03-02T11:00:00+01:00", "event": "<the calendar's identifier>", "asked_at": "...", "booked_at": "..." } ] }

ahead holds the sessions agreed for a later day, which no day plan holds yet. A booking is written before the agent creates its
event: until the calendar's identifier is recorded, event is null, and the event may or may not be there. Its day is that of its
start, in the PO's time zone. An event is the agent's by this list alone, and all others are the PO's.

What else a booking may hold, each only when it says something:
    known_at     when the event was last known to have these times, once that is later than booked_at
    new          the calendar as read before the creation had no such event
    looked       when the agent was last told to read the calendar again, to look for an event created without an answer; before is the
                 read_at of the reading that did not show it
    seen, ours   the calendar gave the event as it was booked, whole, once; the PO said that it is the one
    moved        where the PO put the event in the calendar, and when the agent learnt it: other times than start and end when no plan
                 can follow it there, as over midnight, and it then stays there
    made         the times the agent gave the event by mistake, until it is moved to those asked
    change       the change the plan asks, from the moment the agent is sent to open the event until the calendar shows it done
    question     what the event held when nothing tied it to the booking: the PO is asked whether it is the one, first on the day "on"
    refused      the change not made because other people are in the event, or the PO made it repeat
    not          identifiers of the PO's own events that look like it: they were there before it was created, or the PO said so
    dropped      a session of a later day that the PO dropped, or an event they wanted out of their calendar after a no
    closed       "removed" when the agent deleted the event, "deleted" when the PO did: it is not booked again
    repeats      true for the two events that block the start and the end of the PO's day, each week from Monday to Friday. The
                 event is the series, start and end are those of its first day, and its time is never over
hours is what the PO said of these two: the kept hours they agreed to have there, "agreed", by the name of the event, at "agreed_at";
those they were last asked about, "offered", on the day "offered_on"; and their "answer", once they gave it.
restored_at is when a backup was last restored: the calendar may have changed since that list was written, by the agent too.

Everything that reads the calendar snapshot, state/calendar.json, takes its meetings through others(): a session the agent
booked is no meeting. Standard library only, and no other file of the kit.
"""
from datetime import datetime
import json
from pathlib import Path
import re
import unicodedata


# A title is handed back inside quotes on a command line, where these signs end the title or change it. alike() passes over them.
UNSAID = 'leave out of the title any quotation mark, dollar sign or backquote it holds'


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


def alike(one, other):
    """Whether two titles are the same but for their capitals, their spaces and their signs: the agent copies them by hand."""
    one, other = (str(title).strip() for title in (one, other))
    plain, against = (re.findall(r'\w+', unicodedata.normalize('NFKC', title).casefold()) for title in (one, other))
    return plain == against if plain or against else one == other


def same(one, other):
    """Whether two blocks or events carry the same title at the same times, whatever the offsets they are written in. One that
    repeats is the same on each of its days."""
    (start, end), (first, last) = times(one), times(other)
    if None in (start, end, first, last) or not alike(one.get('title'), other.get('title')):
        return False
    if one.get('repeats') or other.get('repeats'):
        # The clocks may have changed between two of its days.
        apart = (first - start).total_seconds() % 86400
        return end - start == last - first and min(apart, 86400 - apart) <= 3600
    return (start, end) == (first, last)


def times(event):
    return instant(event.get('start')), instant(event.get('end'))


def read_since(calendar, at, today):
    """Whether the calendar snapshot was read today and after a moment. One read earlier shows what was there before."""
    read = instant(calendar.get('read_at'))
    return bool(read and at and str(calendar['read_at']).startswith(today) and read > at)


def entries(calendar, booking):
    """What a calendar snapshot holds under the identifier of a booking: several once the PO made the event repeat."""
    return [m for m in calendar.get('meetings') or [] if isinstance(m, dict) and m.get('id') == booking['event'] and None not in times(m)]


def shown(calendar, booking, today):
    """The event of a booking, as a calendar snapshot read since its times were last known shows it, or None."""
    if booking['event'] and not booking.get('closed') and read_since(calendar, instant(booking.get('known_at') or booking['booked_at']), today):
        found = entries(calendar, booking)
        return found[0] if len(found) == 1 else next((m for m in found if times(m) == times(booking)), None)
    return None


def others(meetings, bookings, read_at=None):
    """The meetings of a calendar snapshot, read at that time, without the agent's own: by the calendar's identifier, or, for a booking
    whose identifier is not known or not in the snapshot, by its title and times. One deleted before the calendar was read, and there
    all the same, is the PO's now: they took it back."""
    if not bookings:
        return meetings
    known = {m.get('id') for m in meetings if isinstance(m, dict)}
    back = lambda b: b.get('closed_at') and instant(read_at) and instant(read_at) > instant(b['closed_at'])
    by_id = {b['event'] for b in bookings if b['event'] and not back(b)}
    unseen = [b for b in bookings if not b.get('closed') and (not b['event'] or b['event'] not in known)]
    return [m for m in meetings if not isinstance(m, dict) or not (m.get('id') in by_id or any(same(b, m) for b in unseen))]
