"""bookings: what is left to book in the PO's calendar of the work blocks they agreed, and the record of what was booked.

    bookings                                  what the agent does now in the calendar, or asks the PO
    bookings yes                              the PO allows it, for every plan they agree; no: they do not, and are not asked again
    bookings booked <block> <identifier> ...  these blocks are in the calendar, as the events of these identifiers
    bookings absent <block> ...               the agent looked for these blocks in the calendar, and they are not there
    bookings session <title> <start> <end>    the PO agreed a session with the agent on a later day, as 2026-03-04T14:00

It reaches no calendar: the agent does, and does no more than what is printed here. It sets the agreed day plan, the calendar
snapshot and the list of what the agent booked, state/bookings.json (see tools/booked.py), side by side.

An event that is not in the list is the PO's own: nothing printed here ever names it or acts on it. One that already holds a
block, at its title and times, is left alone, and the block is not booked a second time.

A block enters the list when its creation is printed, before the agent makes it. So a creation that gave no answer, or an agent
that stopped halfway, leaves a block without an identifier, and the next run has it looked for before it is created again.

The permission is "writes": true on the calendar's entry in connections.json. The answer is kept in the list too: a no stands
when the calendar is connected again. A practice workspace books nothing.
"""
from datetime import datetime, timezone
import json
import os
import re

from booked import instant, kept, same
from register import (Moment, field, format_timestamp, is_practice, json_text, read_json, read_timestamp, say, stop, text_of, workspace_moment,
                      write_json, write_text)

QUESTION = ('May I write your work blocks in your calendar, each time you agree a plan? They are for you alone: nobody is invited. '
            'Colleagues who may see the details of your calendar will read their titles.')


def run(r):
    if is_practice():
        say('This is the example: nothing of it is ever booked in a calendar. Say nothing of it.')
        return
    held = kept(r.workspace)
    bookings = held.setdefault('bookings', [])
    verb, words = (r.arguments[0], [word.strip() for word in r.arguments[1:]]) if r.arguments else ('', [])
    if verb in ('yes', 'no') and not words:
        answered(r, held, verb)
    elif verb == 'booked' and words and len(words) % 2 == 0:
        for block, event in zip(words[::2], words[1::2]):
            record(r, bookings, block, event)
        save(r, held)
        left = waiting(r, bookings)
        if left:
            say(f"Recorded. No event is recorded yet for {', '.join(b['block'] for b in left)}: go on with each one you have not tried to create. "
                'For one you tried without a clear answer, run bookings: it says how to look for it.')
            return
    elif verb == 'absent' and words:
        for block in words:
            bookings.remove(next((b for b in waiting(r, bookings) if b['block'] == block), None) or unknown(r, bookings, block))
        save(r, held)
    elif verb == 'session' and len(words) == 3:
        agreed_ahead(r, held, *words)
    elif verb:
        stop('bookings takes nothing; yes or no; booked, then a block and its identifier; absent, then a block; '
             'or session, then a title, a start and an end. Nothing was recorded.')
    show(r, held)


def save(r, held, name='bookings'):
    """In one go: a list cut short would make the PO's of what the agent booked."""
    path = r.workspace / 'state' / f'{name}.json'
    write_text(f'{path}.tmp', json_text(held) + '\n')
    os.replace(f'{path}.tmp', path)


def answered(r, held, answer):
    connections = read_json(r.workspace / 'connections.json')
    calendar = field(connections, 'calendar')
    if field(calendar, 'mode') == 'connector':
        calendar['writes'] = answer == 'yes'
        write_json(r.workspace / 'connections.json', connections)
        r.connections = connections
    elif answer == 'yes':
        stop('No calendar is connected: nothing was recorded.')
    held['permission'] = {'answer': answer, 'on': r.today}
    save(r, held)


# --- The list -------------------------------------------------------------------------------------

def waiting(r, bookings):
    """The blocks whose event is not known and whose time is not over."""
    return [b for b in bookings if not b['event'] and instant(b['end']) > instant(r.now)]


def unknown(r, bookings, block):
    names = ', '.join(b['block'] for b in waiting(r, bookings)) or 'none'
    stop(f"No event is awaited for '{block}'. The blocks that wait for one: {names}. Nothing was recorded.")


def snapshot(r):
    path = r.workspace / 'state' / 'calendar.json'
    calendar = read_json(path) if path.exists() else None
    return calendar if isinstance(calendar, dict) else {}


def meetings_of(calendar):
    return [m for m in calendar.get('meetings') or [] if isinstance(m, dict)]


def record(r, bookings, block, event):
    # The one that waits, or else the last of that name, whose identifier is corrected.
    booking = next((b for b in waiting(r, bookings) if b['block'] == block), None) or next((b for b in reversed(bookings) if b['block'] == block), None)
    if booking is None:
        unknown(r, bookings, block)
    if not event or re.search(r'[\s<>]', event):
        stop(f"'{event}' is not the identifier the calendar gives the event of {block}. Nothing was recorded.")
    if any(b['event'] == event for b in bookings if b is not booking):
        stop(f'This identifier is already the one of another block: open the event of {block} again and copy its own. Nothing was recorded.')
    calendar = snapshot(r)
    read = instant(calendar.get('read_at'))
    if booking['event'] != event and read and read <= instant(booking['asked_at']) and any(m.get('id') == event for m in meetings_of(calendar)):
        stop(f"This event was in the calendar before you were asked to create {block}: it is the PO's own. Leave it as it is. Nothing was recorded.")
    booking.update(event=event, booked_at=r.now)


def agreed_ahead(r, held, title, start, end):
    form = r'\d{4}-\d\d-\d\dT\d\d:\d\d'
    if not title or not re.fullmatch(form, start) or not re.fullmatch(form, end) or start[:10] != end[:10] or not start < end:
        stop('A session takes its title, its start and its end on the same day, as "Prepare the weekly" 2026-03-04T14:00 2026-03-04T15:00. Nothing was recorded.')
    if start[:10] <= r.today:
        stop('A session of today is a block of the day plan: agree it there. Nothing was recorded.')
    session = {'block': f"session-{re.sub('[-:]', '', start).replace('T', '-')}", 'title': title, 'start': moment(r, start), 'end': moment(r, end)}
    ahead = held.setdefault('ahead', [])
    if not any(same(session, each) for each in ahead):
        if any(each['block'] == session['block'] for each in ahead):
            stop('Another session is agreed at this start. Nothing was recorded.')
        ahead.append(session)
        save(r, held)


def moment(r, local):
    """A time of the PO's wall clock, as 2026-03-02T10:00, with the offset their zone has at that very hour: the clocks may
    change on that day."""
    at = datetime.fromisoformat(local)
    if text_of(field(r.settings, 'timezone')).strip():
        offset = timezone.utc
        # Three times: from UTC, the first gives the offset of some hours away.
        for _ in range(3):
            offset = workspace_moment(r.settings, Moment(at.replace(tzinfo=offset))).at.tzinfo
        return format_timestamp(Moment(at.replace(tzinfo=offset)))
    now = read_timestamp(r.now).at
    # The machine's own zone, unless the run was given a time of another one.
    return format_timestamp(Moment(at.astimezone() if now.astimezone().utcoffset() == now.utcoffset() else at.replace(tzinfo=now.tzinfo)))


# --- What is left to do ---------------------------------------------------------------------------

def agreed(r, held):
    """The work blocks the PO agreed: those of today's plan, then the sessions of the days after."""
    path = r.workspace / 'state' / 'day-plan.json'
    plan = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    today = plan['blocks'] if plan.get('status') == 'agreed' and plan.get('date') == r.today else []
    return ([{'block': b['id'], 'title': b['title'], 'start': moment(r, f"{r.today}T{b['start']}"), 'end': moment(r, f"{r.today}T{b['end']}")}
             for b in today if b['kind'] == 'task'] + [each for each in held.get('ahead', []) if each['start'][:10] > r.today])


def show(r, held):
    calendar = field(r.connections, 'calendar')
    if field(calendar, 'mode') != 'connector':
        say('No calendar is connected: there is nothing to book.')
        return
    blocks = agreed(r, held)
    if not blocks:
        say('The PO agreed no work block for today: there is nothing to book.')
        return
    if field(calendar, 'writes') is not True:
        if field(calendar, 'writes') is False or held.get('permission', {}).get('answer') == 'no':
            say('The PO does not want their work blocks in their calendar: write nothing there, ask nothing and say nothing of it.')
        else:
            say(f'Nothing is booked yet. Ask the PO this one question, then end your turn: {QUESTION}',
                'On their yes, run bookings yes, which says what to book. On their no, run bookings no: they are never asked again. '
                'When none of your tools can create an event there, do not ask: tell the PO so, and run bookings no.')
        return
    bookings, meetings = held['bookings'], meetings_of(snapshot(r))
    # What was asked and never recorded, in the plan still or not: its event may be there.
    look = waiting(r, bookings)
    create, booked, left_out = [], [], []
    for block in blocks:
        booking = next((b for b in bookings if same(b, block) or (b['block'], b['start'][:10]) == (block['block'], block['start'][:10])), None)
        if booking in look:
            continue
        if booking and booking['event']:
            if (instant(booking['start']), instant(booking['end'])) == (instant(block['start']), instant(block['end'])):
                booked.append(booking)
            else:
                left_out.append((block, f'the calendar still holds it {when(r, booking)}'))
        elif instant(block['end']) <= instant(r.now):
            left_out.append((block, 'its time has passed'))
        elif any(same(m, block) for m in meetings):
            left_out.append((block, "the calendar already holds it, in an event of the PO's own"))
        else:
            create.append(block)
    if look:
        first, last = min(look, key=lambda b: instant(b['start'])), max(look, key=lambda b: instant(b['end']))
        say("Look before you create anything: these may be in the calendar already. Read the events of the PO's calendar "
            f"between {first['start']} and {last['end']}, every page, and look for:",
            *map(line, look),
            'An event with exactly this title and these times is there: run bookings booked <block> "<its identifier>". None is: run bookings absent <block>, '
            'which says what comes next. Two or more are: record nothing, touch none, and tell the PO.')
    if create:
        # In the list before they are printed: see the head of this file.
        bookings += [{**block, 'event': None, 'asked_at': r.now, 'booked_at': None} for block in create]
        save(r, held)
        say("Create in the PO's calendar, through your calendar connection, with exactly these titles and times, once each, for the PO alone "
            '(no attendee, no online meeting):',
            *map(line, create),
            'Then open each event by the identifier the calendar gave, and record it: bookings booked <block> "<its identifier>", several blocks in one command if you '
            'like. A creation without a clear answer may have worked: do not repeat it, run bookings. When the calendar refuses to be written, stop there and tell the PO.')
    if look or create:
        return
    told = [f"\"{b['title']}\" {when(r, b)}" for b in booked if r.today in (b['start'][:10], b['booked_at'][:10])]
    not_booked = [f"\"{b['title']}\" {when(r, b)} ({why})" for b, why in left_out]
    say('Nothing is left to book.')
    if told or not_booked:
        say('Tell the PO in one line, with no table: ' + ' '.join(filter(None, [
            told and f"Booked in your calendar, for you alone: {', '.join(told)}.", not_booked and f"Not booked: {', '.join(not_booked)}."])))


def line(block):
    return f"- {block['block']}: \"{block['title']}\", {block['start']} to {block['end']}"


def when(r, block):
    start, end = (format_timestamp(workspace_moment(r.settings, read_timestamp(block[part]))) for part in ('start', 'end'))
    return f"{'' if start[:10] == r.today else f'on {start[:10]} '}{start[11:16]} to {end[11:16]}"
