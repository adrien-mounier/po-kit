"""bookings: what is left to book, move or delete in the PO's calendar for the work blocks they agreed, and the record of what was booked.

    bookings                                  what the agent does now in the calendar, or asks the PO
    bookings yes                              the PO allows it, for every plan they agree; no: they do not, and are not asked again
    bookings remove                           after a no, the PO wants what was booked and is still ahead taken out of their calendar
    bookings cannot                           no tool of the agent can write in this calendar: it is no answer of the PO's
    bookings booked <block> <identifier> <title> <start> <end> <people> <once or repeats> ...
                                              this block is in the calendar, as the event of this identifier, which holds this
    bookings found <identifier> <title> <start> <end> <people> <once or repeats> ...
                                              what the calendar holds now under the identifier of an event of the list
    bookings gone <identifier> ...            the calendar answered that there is no such event any more
    bookings ours <identifier>                the PO said that this event is the one booked; theirs: that it is their own
    bookings again <block>                    the PO wants an event they deleted booked again
    bookings session <title> <start> <end>    the PO agreed a session with the agent on a later day, as 2026-03-04T14:00
    bookings drop <session>                   the PO dropped a session of a later day
    bookings hours yes                        the PO wants the hours kept free at both ends of their day blocked in their calendar, as the
                                              settings give them now; no: they do not, or want the events left as they are

It reaches no calendar: the agent does, and does no more than what is printed here. It sets the agreed day plan, the calendar
snapshot and the list of what the agent booked, state/bookings.json (see tools/booked.py), side by side.

An event that is not in the list is the PO's own: nothing printed here ever names it or acts on it. One that already holds a
block, at its title and times, is left alone, and the block is not booked a second time.

An identifier may be recorded by mistake, and the PO changes their calendar. So nothing is recorded, moved nor deleted on an
identifier alone: the agent first opens the event and hands back all it holds, title, start, end, other people in it, repeated or
not, and this program says whether it is the one booked. A part that is missing is refused. When nothing ties the event to the
booking, the PO is asked; with other people in it, or repeated by the PO, it is left to them. The same hand-back closes a change
once made, so that one without a clear answer is looked at, never repeated blind.

Between the plan and the calendar, a move by the PO wins, always: an event is moved or deleted only from where it was last known to
stand. What the PO moved is taken in before a new plan is shown to them, so that the plan they agree is their last word; found
elsewhere all the same, the event stays there, and they are told. One they deleted is not booked again. After a restore, the list
and the plan may both be older than the calendar: nothing is written until the PO agrees a new plan.

A block enters the list when its creation is printed, before the agent makes it. So a creation that gave no answer, or an agent
that stopped halfway, leaves a block without an identifier, and the next run has the calendar read again before it is created again.
This program looks for the event in what was read, not the agent. The PO may have moved or renamed it meanwhile: one that has only
its title or only its times is asked about, never passed over.

The hours kept free of planned work, protected_hours in the settings, may be blocked by two events that repeat from Monday to
Friday. That is offered once, when nothing is left to book, and a no is final. They follow the settings only on another yes, asked
once each time the hours change; one the PO deleted or moved in the calendar stays so. They are the only repeating events that are
moved or deleted, as a whole series and on the same evidence as the others.

The permission is "writes": true on the calendar's entry in connections.json. The answer is kept in the list too: a no stands
when the calendar is connected again. The question is asked on one day; left without an answer, it waits until the PO speaks of it.
After a no, the events booked stay until the PO wants them out: that is asked once, with the no. The tour, a PO's first daily, does not ask: it says that the next daily will.
A practice workspace books nothing.
"""
from datetime import datetime, timezone
import json
import os
import re
import sys

from booked import UNSAID, alike, entries, instant, kept, others, read_since, same, shown, times
import notes
import records
from register import (TOOLS, Moment, field, format_timestamp, is_practice, json_text, read_json, read_timestamp, say, stop, text_of, workspace_moment,
                      write_json, write_text)
import views

QUESTION = ('May I write your work blocks in your calendar, each time you agree a plan? They are for you alone: nobody is invited. '
            'Colleagues who may see the details of your calendar will read their titles.')
HOLDS = '"<its title>" <its start> <its end> <people> <once or repeats>'
COPIED = (f'Copy all of it from the calendar, whatever you expected, but {UNSAID}: the title; the start and the end with their offset, as 2026-03-04T09:30:00+01:00, or their days alone when it '
          'lasts whole days; how many other people are in it, 0 for none; then once, or repeats when it comes back on other days.')
# The event that blocks each margin of the settings, by the purpose of the margin.
ENDS = {'arrival': 'start-of-day', 'overflow': 'end-of-day'}
SERIES = ('An event that repeats is always the whole series, never one of its days: open it, move it or delete it by the identifier of the series, and keep its '
          'days of the week. One that takes place no more from today on is gone.')
THE_DAY = re.compile(r'_\d{8}(T\d{6}Z?)?$')


def run(r):
    if is_practice():
        say('This is the example: nothing of it is ever booked in a calendar. Say nothing of it.')
        return
    held = kept(r.workspace)
    bookings = held.setdefault('bookings', [])
    verb, words = (r.arguments[0], [word.strip() for word in r.arguments[1:]]) if r.arguments else ('', [])
    acts, lines = [], []
    if verb in ('yes', 'no', 'cannot') and not words:
        answered(r, held, verb)
    elif verb == 'remove' and not words:
        if field(field(r.connections, 'calendar'), 'writes') is True:
            stop('The PO lets you write in their calendar: the plan says what stays there. When they want none of it any more, bookings no comes first. Nothing was recorded.')
        for booking in standing(r, held):
            booking['dropped'] = True
            booking.pop('refused', None)
        if held.get('hours', {}).pop('agreed', None):
            held['hours']['answer'] = 'no'
        save(r, held)
    elif verb == 'booked' and words and len(words) % 7 == 0:
        for at in range(0, len(words), 7):
            record(r, bookings, *words[at:at + 2], handed_back(r, *words[at + 2:at + 7]))
        save(r, held)
        left = waiting(r, bookings)
        if left:
            say(f"Recorded. No event is recorded yet for {', '.join(b['block'] for b in left)}: go on with each one you have not tried to create. "
                'For one you tried without a clear answer, run bookings: it says how to look for it.')
            return
    elif verb == 'found' and words and len(words) % 6 == 0:
        # One event given twice is one.
        given = {words[at]: (opened(r, held, words[at]), handed_back(r, *words[at + 1:at + 6])) for at in range(0, len(words), 6)}
        for need, there in given.values():
            act, line = found(r, held, *need, there)
            acts += [act] if act else []
            lines += [line] if line else []
        save(r, held)
    elif verb == 'gone' and words:
        given = [opened(r, held, event) for event in dict.fromkeys(words)]
        lines = [line for each in given if (line := gone(r, *each))]
        save(r, held)
    elif verb in ('ours', 'theirs') and len(words) == 1:
        lines = settled(r, held, verb, *words)
    elif verb == 'again' and len(words) == 1:
        # The last one, when that of another day had the same name.
        booking = next((b for b in reversed(bookings) if b['block'] == words[0] and b.get('closed') == 'deleted' and (b.get('repeats') or instant(b['end']) > instant(r.now))), None)
        if not booking:
            stop(f"The PO deleted no event of '{words[0]}'. Nothing was recorded.")
        bookings.remove(booking)
        save(r, held)
    elif verb == 'session' and len(words) == 3:
        agreed_ahead(r, held, *words)
    elif verb == 'drop' and len(words) == 1:
        dropped(r, held, *words)
    elif verb == 'hours' and words in (['yes'], ['no']):
        hours_answered(r, held, *words)
    elif verb:
        stop(f'bookings takes nothing; yes, no, remove or cannot; booked <block> "<identifier>" {HOLDS}; found "<identifier>" {HOLDS}; gone, ours or theirs "<identifier>"; again, then a block; '
             'session, then a title, a start and an end; drop, then a session; or hours, then yes or no. Nothing was recorded.',
             *([COPIED] if verb in ('booked', 'found') else []))
    show(r, held, acts, lines, verb)


def save(r, held, name='bookings'):
    """In one go: a list cut short would make the PO's of what the agent booked."""
    path = r.workspace / 'state' / f'{name}.json'
    write_text(f'{path}.tmp', json_text(held) + '\n')
    os.replace(f'{path}.tmp', path)


def answered(r, held, answer):
    connections = read_json(r.workspace / 'connections.json')
    calendar = field(connections, 'calendar')
    if field(calendar, 'mode') == 'connector':
        # A calendar connected again has no such word: after a "cannot", the PO is then asked.
        calendar['writes'] = answer == 'yes'
        write_json(r.workspace / 'connections.json', connections)
        r.connections = connections
    elif answer == 'yes':
        stop('No calendar is connected: nothing was recorded.')
    before = held.get('permission', {})
    held['permission'] = {**{name: before[name] for name in ('asked_on',) if name in before}, 'answer': answer, 'on': r.today}
    save(r, held)
    if answer == 'yes' and 'asked_on' not in before:
        # The question says it: this PO gave their yes before it was asked.
        say('Tell the PO in one line: colleagues who may see the details of your calendar will read the titles of what I book.')


# --- The list -------------------------------------------------------------------------------------

def waiting(r, bookings):
    """The blocks whose event is not known and whose time is not over."""
    return [b for b in bookings if not b['event'] and not b.get('closed') and (b.get('repeats') or instant(b['end']) > instant(r.now))]


def unknown(r, bookings, block):
    names = ', '.join(b['block'] for b in waiting(r, bookings)) or 'none'
    stop(f"No event is awaited for '{block}'. The blocks that wait for one: {names}. Nothing was recorded.")


def snapshot(r):
    path = r.workspace / 'state' / 'calendar.json'
    calendar = read_json(path) if path.exists() else None
    return calendar if isinstance(calendar, dict) else {}


def calendar_read(r):
    """Whether there is a calendar snapshot. One that cannot be read is morning's to say."""
    try:
        return bool(snapshot(r))
    except ValueError:
        return False


def meetings_of(calendar):
    return [m for m in calendar.get('meetings') or [] if isinstance(m, dict)]


def handed_back(r, title, start, end, people, repeats):
    """All that an event holds in the calendar, as the agent copied it. A time without its offset may be any clock's, and an event is
    moved on it; a day alone is that of an event that lasts whole days."""
    title, at = ' '.join(title.split()), []
    for text in (start, end):
        text = moment(r, f'{text}T00:00') if re.fullmatch(r'\d{4}-\d\d-\d\d', text) else text
        if not instant(text):
            stop(f"Give each time as the calendar does, with its offset, as 2026-03-04T14:00:00+01:00: '{text}' says no hour for sure. Nothing was recorded.")
        at.append(local(r, text))
    if not title or not re.fullmatch('[0-9]{1,4}', people) or repeats not in ('once', 'repeats') or not instant(at[0]) < instant(at[1]):
        stop(f'An event is handed back whole, as {HOLDS}. {COPIED} Nothing was recorded.')
    return {'title': title, 'start': at[0], 'end': at[1], 'people': int(people), 'repeats': repeats == 'repeats'}


def by_the_clock(r, booking, there):
    """An event of the calendar with its times as the PO's clock gives them: those of its first day, for one that repeats."""
    return {**there, 'title': ' '.join(str(there['title']).split()),
            **{part: on_first_day(r, booking, there[part]) if booking.get('repeats') else local(r, there[part]) for part in ('start', 'end')}}


def whole(booking, there):
    """What an event holds of a booking: whether it has its title, whether it has its times, and whether it is for the PO alone and
    repeated as it was booked."""
    return alike(there['title'], booking['title']), times(there) == times(booking), not there['people'] and there['repeats'] == bool(booking.get('repeats'))


def record(r, bookings, block, event, there=None):
    """The identifier of an event, with what the calendar holds under it, for a booking; without it, for an invitation, which
    invitation.py compares."""
    # The one that waits, or else the last of that name, whose identifier is corrected.
    booking = (next((b for b in waiting(r, bookings) if b['block'] == block), None)
               or next((b for b in reversed(bookings) if b['block'] == block and b['event'] and not b.get('closed')), None))
    if booking is None:
        unknown(r, bookings, block)
    if not event or re.search(r'[\s<>]', event):
        stop(f"'{event}' is not the identifier the calendar gives the event of {block}. Nothing was recorded.")
    if booking.get('repeats') and (THE_DAY.search(event) or not there['repeats']):
        stop(f'{block} is an event that repeats, and this is one day of it, or an event that takes place once. Open the series, by the identifier the calendar gives beside that of the day, '
             'and hand it back with repeats. When your tool cannot make an event repeat, tell the PO so, and run bookings hours no. Nothing was recorded.')
    if any(b['event'] == event for b in bookings if b is not booking):
        stop(f'This identifier is already the one of another block: open the event of {block} again and copy its own. Nothing was recorded.')
    calendar = snapshot(r)
    read = instant(calendar.get('read_at'))
    if booking['event'] != event and read and read <= instant(booking['asked_at']) and any(m.get('id') == event for m in meetings_of(calendar)):
        stop(f"This event was in the calendar before you were asked to create {block}: it is the PO's own. Leave it as it is. Nothing was recorded.")
    if event in booking.get('not', []):
        stop(f"This event is not {block}: it was there before, or the PO said that it is their own. Leave it as it is. Nothing was recorded.")
    there = there and by_the_clock(r, booking, there)
    title, hour, alone = whole(booking, there) if there else (True, True, True)
    looked = booking.get('looked')
    # Created at another hour than the one printed, as when its offset was left out.
    wrong_hour = title and not hour and alone and booking.get('new') and not looked
    if not (title and hour and alone or wrong_hour or looked and (title or hour)):
        differs = [each for fits, each in ((title, f'its title is not "{booking["title"]}"'), (hour, 'its times are others'),
                                           (alone, 'other people are in it' if there['people'] else 'it repeats')) if not fits]
        stop(f"The event of this identifier is not the one of {block}: {', and '.join(differs)}. Leave it as it is, open the one you created by the identifier the calendar gave you then, "
             'and hand that one back. When there is none, or you are not sure, run bookings: it says how to look for it. Nothing was recorded.')
    if booking['event'] != event:
        for name in ('seen', 'ours', 'question', 'known_at', 'change', 'moved', 'made'):
            booking.pop(name, None)
        booking.update(event=event, booked_at=r.now)
    if there:
        tie(booking, there, title and hour and alone, wrong_hour)


def tie(booking, there, fits, wrong_hour=False):
    """What the event just given to a booking says of it: it is the one, or the agent moves it to the hour asked, or the PO is asked."""
    if wrong_hour:
        booking.update(seen=True, made={part: there[part] for part in ('start', 'end')}, change={part: booking[part] for part in ('start', 'end')})
    elif not fits:
        booking['question'] = {part: there[part] for part in ('title', 'start', 'end')}
    elif booking.get('new') or not booking.get('looked'):
        booking['seen'] = True


def search(r, held):
    """Looks, in the calendar as last read, for each event that was perhaps created without a clear answer. The one that is whole is
    the one booked; for one of its title alone, or at its times alone, the PO is asked. When the calendar, read again since the agent
    was told to, holds none, there is none: the block is booked anew. Gives those for which the calendar is still to be read."""
    calendar, left, events = snapshot(r), [], {}
    read, days = instant(calendar.get('read_at')), (str(calendar.get('from')), str(calendar.get('to')))
    # To the minute: the agent may write the time of its reading so.
    since = lambda at: read and instant(at) and read >= instant(at).replace(second=0, microsecond=0)
    for m in meetings_of(calendar):
        if None not in times(m):
            identifier = str(m.get('id') or '')
            events.setdefault(THE_DAY.sub('', identifier), []).append({**m, 'title': m.get('title'), 'people': len(m.get('attendees') or []), 'day': bool(THE_DAY.search(identifier))})
    for booking in waiting(r, held['bookings']):
        day, found = booking['start'][:10], []
        taken_by = {b['event'] for b in held['bookings']} | set(booking.get('not', []))
        for identifier, entries_of in events.items() if since(booking['asked_at']) else ():
            repeats = len(entries_of) > 1 or entries_of[0]['day']
            for m in entries_of if identifier not in taken_by else ():
                there = by_the_clock(r, booking, {**m, 'repeats': repeats})
                title, hour, alone = whole(booking, there)
                # On another day, a title proves little when the calendar was not read before the creation.
                near = there['start'][:10] == day or booking.get('new') or booking.get('repeats')
                if title and hour and alone or title and near or hour and alone:
                    found.append((not (title and hour and alone), not title, identifier, there))
        found.sort(key=lambda each: each[:2])
        if found and found[0][2]:
            other, _, identifier, there = found[0]
            alone = len({each[2] for each in found if not each[0]}) == 1
            booking.update(event=identifier, booked_at=r.now)
            tie(booking, there, not other and alone)
        elif (not found and since(booking.get('looked')) and calendar['read_at'] != booking.get('before')
              and (days[0] <= day <= days[1] or booking.get('repeats') and days[1] >= max(day, r.today))):
            held['bookings'].remove(booking)
        else:
            booking.update(looked=r.now, before=calendar.get('read_at'))
            left.append(booking)
    return left


def title_problems(title):
    """What keeps a title out of the calendar, where colleagues may read it. A remark about a person is the agent's to see."""
    return notes.check_kept_out(title) + ([] if title.isprintable() else ['It holds a line break or a hidden character.'])


def plan_problems(blocks):
    """What keeps the blocks of a plan from being booked, said before the PO agrees it."""
    tasks = [(b, b['title']) for b in blocks if isinstance(b, dict) and b.get('kind') == 'task' and isinstance(b.get('title'), str)]
    return [f"The title of the block '{b.get('id')}' cannot go in the calendar. {each}" for b, title in tasks for each in title_problems(title)] + \
        [f"'{b['id']}' is the name of an event that blocks a margin: give the block another ID." for b, _ in tasks if b.get('id') in ENDS.values()]


def agreed_ahead(r, held, title, start, end):
    form = r'\d{4}-\d\d-\d\dT\d\d:\d\d'
    if problems := title_problems(title):
        stop('The title of this session cannot go in the calendar.', *problems, 'Nothing was recorded.')
    if not title or not re.fullmatch(form, start) or not re.fullmatch(form, end) or start[:10] != end[:10] or not start < end:
        stop('A session takes its title, its start and its end on the same day, as "Prepare the weekly" 2026-03-04T14:00 2026-03-04T15:00. Nothing was recorded.')
    if start[:10] <= r.today:
        stop('A session of today is a block of the day plan: agree it there. Nothing was recorded.')
    session = {'block': f"session-{re.sub('[-:]', '', start).replace('T', '-')}", 'title': title, 'start': moment(r, start), 'end': moment(r, end),
               'agreed_at': r.now}
    ahead = held.setdefault('ahead', [])
    if again := next((each for each in ahead if same(session, each)), None):
        if behind(held, again['agreed_at']):
            again['agreed_at'] = r.now
            save(r, held)
    else:
        if any(each['block'] == session['block'] for each in ahead):
            stop('Another session is agreed at this start. Nothing was recorded.')
        ahead.append(session)
        save(r, held)


def dropped(r, held, block):
    ahead = held.get('ahead', [])
    session = next((each for each in ahead if each['block'] == block), None)
    if not session:
        stop(f"No session of a later day is named '{block}': {', '.join(each['block'] for each in ahead) or 'there is none'}. "
             'One of today leaves with a new plan. Nothing was recorded.')
    for booking, each in paired(r, [session], held['bookings']):
        if each:
            booking['dropped'] = True
    ahead.remove(session)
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


# --- The start and the end of the day -------------------------------------------------------------

def the_calendar(r):
    """The PO's calendar, by the name connections.json gives when the account holds several."""
    name = ' '.join(text_of(field(field(r.connections, 'calendar'), 'calendar')).split())
    return f'calendar "{name}"' if name else 'calendar'


def margins(r):
    """The hours the settings keep free of planned work now, by the name of the event that blocks them."""
    return {ENDS[period['purpose']]: [period['from'], period['to']] for period in field(r.settings, 'protected_hours') or [] if period.get('purpose') in ENDS}


def on_first_day(r, booking, text):
    """The time of day a calendar gives for one day of an event that repeats, on its first day: only the time of day tells."""
    return moment(r, booking['start'][:10] + local(r, text)[10:16])


def of_hours(r, held):
    """Each event that blocks an end of the day, or None before it is created, with its block as the PO agreed it, or None once
    they want none there."""
    hours, pairs = held.get('hours', {}), []
    if 'agreed' not in hours or field(field(r.connections, 'calendar'), 'writes') is not True:
        return []
    titles = field(views.get_labels(field(field(r.settings, 'languages'), 'default')), 'kept_hours')
    for name in ENDS.values():
        booking = next((b for b in held['bookings'] if b['block'] == name and b.get('repeats') and b.get('closed') != 'removed'), None)
        block, clock = None, hours['agreed'].get(name)
        if clock:
            day = booking['start'][:10] if booking else records.add_working_days(r.today, 1)
            # The hours as they were written: a PO in another time zone since has changed none.
            stands = booking and [booking['start'][11:16], booking['end'][11:16]] == clock
            start, end = (booking['start'], booking['end']) if stands else (moment(r, f'{day}T{at}') for at in clock)
            block = {'block': name, 'title': booking['title'] if booking else text_of(field(titles, name)), 'start': start, 'end': end,
                     'agreed_at': hours['agreed_at'], 'repeats': True}
        if booking or block:
            pairs.append((booking, block))
    return pairs


def wanted_of_hours(r, held, booking, block):
    """What the event of an end of the day needs, as wanted() gives it."""
    calendar = snapshot(r)
    if not booking['event'] or booking.get('closed') or behind(held, held['hours']['agreed_at']):
        return None
    if not block:
        return {'delete': True}
    if times(block) != times(booking) or booking.get('change'):
        return {'start': block['start'], 'end': block['end']}
    missing = (read_since(calendar, instant(booking.get('known_at') or booking['booked_at']), r.today) and str(calendar.get('to')) > r.today
               and str(calendar.get('to')) >= booking['start'][:10] and not any(m.get('id') == booking['event'] or same(booking, m) for m in meetings_of(calendar)))
    return 'open' if missing else None


def hours_answered(r, held, answer):
    hours, now = held.setdefault('hours', {}), margins(r)
    if answer == 'yes':
        if field(field(r.connections, 'calendar'), 'writes') is not True:
            stop('The PO has not allowed you to write in their calendar: that comes first, with bookings yes. Nothing was recorded.')
        if not now and not hours.get('agreed'):
            stop('The settings keep no hour free of planned work: there is nothing to block. Nothing was recorded.')
        hours.update(agreed=now, agreed_at=r.now)
        for booking in held['bookings']:
            if booking.get('repeats'):
                booking.pop('question', None)
    elif hours.get('agreed'):
        # Those not created yet are not wanted any more, those that stand stay as they are.
        undone = [b for b in waiting(r, held['bookings']) if b.get('repeats')]
        held['bookings'] = [b for b in held['bookings'] if not any(b is each for each in undone)]
        hours['agreed'] = {name: clock for name, clock in hours['agreed'].items() if any(b['block'] == name and b.get('repeats') for b in held['bookings'])}
        if not hours['agreed']:
            hours.pop('agreed')
        if undone:
            say('Create none of these events. When you tried one without a clear answer, it may be in the calendar: tell the PO, who deletes it there.')
    hours.update(answer=answer, offered=now)
    save(r, held)


def question_on_hours(r, held):
    """The one question on these hours that is due now, or None. One left without an answer is given again on its day alone."""
    hours, now = held.get('hours', {}), margins(r)
    if field(field(r.connections, 'calendar'), 'writes') is not True:
        return None
    waits = 'answer' not in hours and hours.get('offered_on', r.today) == r.today
    if 'agreed' not in hours:
        due, before = now and waits, None
    else:
        # One the PO deleted is out of it.
        deleted = [b['block'] for b in held['bookings'] if b.get('repeats') and b.get('closed') == 'deleted']
        now, before = ({name: clock for name, clock in each.items() if name not in deleted} for each in (now, hours['agreed']))
        due = now != before and (hours.get('offered') != margins(r) or waits)
    if not due:
        return None
    ends = ', and '.join(f"the {name.split('-')[0]} of your day, {start} to {end}" for name, (start, end) in now.items())
    what = 'It takes one event that repeats' if len(now) == 1 else 'It takes two events that repeat'
    if before is None:
        return f'Shall I also block {ends}, in your calendar? {what} from Monday to Friday, for you alone: others see only "Busy".'
    return (f'Your hours changed. Shall I block {ends}, in your calendar, in place of what stands there? {what} from Monday to Friday, as before.' if now else
            'You keep no hour free any more. Shall I delete the events that block the start and the end of your day in your calendar?')


def ask_on_hours(r, held, question):
    hours = held.setdefault('hours', {})
    if hours.get('offered') != margins(r):
        hours.pop('answer', None)
    hours.update(offered=margins(r), offered_on=r.today)
    save(r, held)
    say(f'Ask the PO, once, in the message that tells them this: {question}',
        'On their yes, run bookings hours yes, which says what to do. On their no, run bookings hours no. When you asked it already in this conversation, do not ask again.')


# --- The plan and the list, side by side ----------------------------------------------------------

def plan_of(r):
    """Today's agreed plan, or None."""
    path = r.workspace / 'state' / 'day-plan.json'
    plan = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    return plan if plan.get('status') == 'agreed' and plan.get('date') == r.today else None


def agreed(r, held, plan):
    """The work blocks the PO agreed: those of today's plan, then the sessions of the days after."""
    today = plan['blocks'] if plan else []
    ahead = [each for each in held.get('ahead', []) if not taken_back(plan, each)]
    return ([{'block': b['id'], 'title': b['title'], 'start': moment(r, f"{r.today}T{b['start']}"), 'end': moment(r, f"{r.today}T{b['end']}"),
              'agreed_at': plan['agreed_at'], 'planned': True}
             for b in today if b['kind'] == 'task'] + [each for each in ahead if each['start'][:10] > r.today])


def taken_back(plan, session):
    """Whether a plan of today agreed since holds a session that the PO had moved to a later day."""
    return bool(plan) and instant(plan['agreed_at']) >= instant(session['agreed_at']) and \
        any((b['id'], b['title']) == (session['block'], session['title']) for b in plan['blocks'])


def paired(r, blocks, bookings):
    """Each booking with the block it stands for, or None: under its name and title on its day, or else at its title and times, or
    else under a title that one booking alone has on that day, or else under its name alone, as a block renamed, while its event is
    ahead, or else under its name and title on the day the PO moved it to. One the agent deleted stands for nothing, nor one that was
    never recorded and whose time is over; one that the PO dropped stands only for the same session agreed again."""
    left = [b for b in bookings if not b.get('repeats') and b.get('closed') != 'removed' and (b['event'] or instant(b['end']) > instant(r.now))]
    blocks, pairs = list(blocks), []
    by_title = lambda b, block: alike(b['title'], block['title']) and b['start'][:10] == block['start'][:10]
    whole_name = lambda b, block: b['block'] == block['block'] and by_title(b, block)
    renamed = lambda b, block: (b['block'], b['start'][:10]) == (block['block'], block['start'][:10]) and not b.get('closed') and instant(b['end']) > instant(r.now)
    moved = lambda b, block: b.get('moved') and b['block'] == block['block'] and alike(b['title'], block['title'])
    for fits in (whole_name, same, by_title, renamed, moved):
        for block in list(blocks):
            of_it = [b for b in left if fits(b, block) and (fits is same or not b.get('dropped'))]
            if of_it and (fits is not by_title or len(of_it) == 1):
                pairs.append((of_it[0], block))
                left = [b for b in left if b is not of_it[0]]
                blocks.remove(block)
    return pairs + [(b, None) for b in left]


def behind(held, agreed_at):
    """Whether something was agreed before a backup was restored: the calendar may have gone on without it."""
    return bool(held.get('restored_at')) and instant(agreed_at) <= instant(held['restored_at'])


def wanted(r, held):
    """What each event of the list needs: (its booking, its block or None, what), what being the change the plan asks, 'open' when
    the calendar as read today no longer shows the event, 'ask' when only the PO can say whether it is the one, or None."""
    calendar, plan, now, needs = snapshot(r), plan_of(r), instant(r.now), []
    for booking, block in paired(r, agreed(r, held, plan), held['bookings']):
        what, known, stays = None, instant(booking.get('known_at') or booking['booked_at']), apart(booking)
        if not booking['event'] or booking.get('closed'):
            pass
        elif block and not (block.get('planned') and behind(held, block['agreed_at'])):
            there = shown(calendar, booking, r.today)
            renamed = not alike(block['title'], booking['title']) or 'title' in (booking.get('change') or {})
            if stays and instant(block['agreed_at']) < instant(booking['moved']['at']):
                pass
            elif times(block) != times(booking) or booking.get('change') or stays or renamed:
                if instant(block['end']) > now:
                    what = {'start': block['start'], 'end': block['end'], **({'title': block['title']} if renamed and not title_problems(block['title']) else {})}
            elif (not there and instant(booking['end']) > now and read_since(calendar, known, r.today)
                  and str(calendar.get('from')) <= booking['start'][:10] <= str(calendar.get('to')) and not any(same(booking, m) for m in meetings_of(calendar))):
                what = 'open'
        elif not block and not stays and instant(booking['end']) > now:
            # Out of a plan agreed since the event was asked for, or last known. No plan today, or one that a restore brought back, says nothing.
            left_out = plan and booking['start'][:10] == r.today and instant(plan['agreed_at']) >= instant(booking.get('known_at') or booking['asked_at'])
            if (booking.get('dropped') or booking.get('change') or left_out) and not (plan and behind(held, plan['agreed_at'])):
                what = {'delete': True}
        needs.append((booking, block, what))
    needs += [(booking, block, wanted_of_hours(r, held, booking, block)) for booking, block in of_hours(r, held) if booking]
    if field(field(r.connections, 'calendar'), 'writes') is not True:
        # After a no, what the PO wants out of their calendar, and nothing else.
        needs = [(booking, None, {'delete': True} if booking.get('dropped') else None) for booking in standing(r, held)]
    return [(booking, block, ('ask' if still_asked(r, booking) else None) if booking.get('question') and booking['event'] else None if what and what == booking.get('refused') else what)
            for booking, block, what in needs]


def standing(r, held):
    """The events of the list that are still ahead in the calendar."""
    return [b for b in held.get('bookings', []) if b['event'] and not b.get('closed') and (b.get('repeats') or instant((b.get('moved') or b)['end']) > instant(r.now))]


def still_asked(r, booking):
    """Whether the PO is still to say if an event is the one booked: until the day it is about is over, and on the day of the question for
    one that repeats. After that, it is left alone."""
    question = booking['question']
    if booking.get('repeats'):
        return question.get('on', r.today) == r.today
    return max(local(r, each['end'])[:10] for each in (booking, question)) >= r.today


# --- What the calendar holds ----------------------------------------------------------------------

def opened(r, held, event):
    """The booking whose event the agent was sent to open, with its block and what it needs."""
    needs = [need for need in wanted(r, held) if need[2] and need[2] != 'ask']
    return next((need for need in needs if need[0]['event'] == event), None) or stop(
        f"No event '{event}' is waiting to be opened. Those that are: {', '.join(b['event'] for b, _, _ in needs) or 'none'}. Nothing was recorded.")


def is_ours(held, booking, there):
    """Whether an event is the one booked. It is once the calendar gave it whole, or the PO said so, whatever they changed since; but
    one that carries the title of another booking is that one, under an identifier recorded in its place."""
    if booking.get('ours'):
        return True
    title, hour = given_by_the_agent(booking, there), times(there) in known_times(booking)
    if not title and any(alike(there.get('title'), b['title']) for b in held['bookings'] if b['event'] and not b.get('closed')):
        return False
    if title and hour and (booking.get('new') or not booking.get('looked')):
        booking['seen'] = True
    return bool(booking.get('seen'))


def given_by_the_agent(booking, there):
    """Whether an event carries a title that the agent gave it: the one booked, or the one it was sent to give it since."""
    return any(alike(there.get('title'), title) for title in (booking['title'], (booking.get('change') or {}).get('title')) if title)


def apart(booking):
    """Whether the PO put the event where no plan can follow it. It stays there, until they agree other times for its block."""
    return bool(booking.get('moved')) and times(booking['moved']) != times(booking)


def known_times(booking):
    """The times at which an event stands unless the PO moved it since: those last known, those the agent was sent to give it, those
    where the PO put it and no plan can follow, those of a creation at the wrong hour."""
    return times(booking), *(times(booking.get(name) or {}) for name in ('change', 'moved', 'made'))


def found(r, held, booking, block, want, there):
    """What follows from an event as the calendar holds it: the change to make now, or None, and what the plan followed, or None."""
    asked, repeats = isinstance(want, dict), booking.get('repeats')
    if repeats and not there['repeats']:
        stop(f"{booking['block']} is an event that repeats: open the series, not one of its days, and hand it back with repeats. When it truly takes place once now, the PO changed it: "
             f"run bookings gone \"{booking['event']}\". Nothing was recorded.")
    there = by_the_clock(r, booking, there)
    start, end, at, ours = there['start'], there['end'], times(there), is_ours(held, booking, there)
    # The calendar as last read showed people in it, and the agent sees none: one of the two is wrong.
    crowded = not there['people'] and any(m.get('id') == booking['event'] and m.get('attendees') for m in meetings_of(snapshot(r)))
    if not ours or crowded and not booking.get('ours'):
        booking['question'] = {part: there[part] for part in ('title', 'start', 'end')}
        return None, None
    if at not in known_times(booking) and not (asked and (repeats or at == times(want))):
        return None, taken(r, held, booking, block, start, end)
    booking.update(start=start, end=end, known_at=r.now)
    if asked and 'title' in want and (alike(there['title'], want['title']) or not given_by_the_agent(booking, there)):
        # Done, or the PO gave it a name of their own, which it keeps.
        booking['title'] = want['title']
        want = {part: want[part] for part in ('start', 'end')}
    if not asked or 'title' not in want and (at[1] <= instant(r.now) and not repeats if want.get('delete') else at == times(want)):
        for name in ('change', 'moved', 'made'):
            booking.pop(name, None)
        return None, None
    # A change to an event that the PO made repeat would be made to each of its times, which are theirs.
    if there['people'] or not repeats and (there['repeats'] or len(entries(snapshot(r), booking)) > 1):
        booking.pop('change', None)
        booking['refused'] = want
        return None, None
    booking['change'] = want
    return (booking, want), None


def gone(r, booking, block, want):
    """The event is no longer there: the agent deleted it, or else the PO did."""
    by_the_agent = 'delete' in (booking.get('change') or want)
    booking.update(closed='removed' if by_the_agent else 'deleted', closed_at=r.now)
    booking.pop('change', None)
    if by_the_agent or not block:
        return None
    if booking.get('repeats'):
        return (f"\"{booking['title']}\" is no longer in the calendar, and is not created again. "
                f"Only if they want it back: bookings again {booking['block']}")
    way = 'a new plan without it' if block.get('planned') else f"bookings drop {block['block']}"
    return (f"\"{block['title']}\" {when(r, block)} is no longer in the calendar, and is not booked again. Ask whether the session is dropped "
            f"(then {way}) or kept without an event. Only if they want it back in the calendar: bookings again {booking['block']}")


def settled(r, held, answer, event):
    booking = next((b for b in held['bookings'] if b['event'] == event and b.get('question')), None)
    if not booking:
        stop(f"There is no question for the PO on the event '{event}'. Nothing was recorded.")
    there, lines = booking.pop('question'), []
    if answer == 'ours':
        booking['ours'] = True
        of_it = next((each for b, each, _ in wanted(r, held) if b is booking), None)
        if of_it and times(there) not in known_times(booking) and not (booking.get('repeats') and booking.get('change')) \
                and not (of_it.get('planned') and behind(held, of_it['agreed_at'])):
            lines = [taken(r, held, booking, of_it, there['start'], there['end'])]
    else:
        booking.setdefault('not', []).append(booking['event'])
        for name in ('change', 'known_at', 'refused', 'seen'):
            booking.pop(name, None)
        # The one booked may be there under another identifier: it is looked for.
        booking.update(event=None, booked_at=None)
        booking.setdefault('looked', r.now)
        if booking not in waiting(r, held['bookings']):
            held['bookings'].remove(booking)
    save(r, held)
    return lines


# --- The plan follows the PO's own change ---------------------------------------------------------

def follow(r, held):
    """The plan takes the times of each event the PO moved, as the calendar read today shows them. Gives what to tell the PO, for
    told_of(). It writes nothing in the calendar."""
    calendar, plan, before, lines = snapshot(r), plan_of(r), json_text(held), []
    blocks = agreed(r, held, plan) + ([] if plan else [each for each in held.get('ahead', []) if each['start'][:10] == r.today])
    for booking, block in paired(r, blocks, held.get('bookings', [])):
        there = shown(calendar, booking, r.today)
        if not there or plan and behind(held, plan['agreed_at']) and (not block or block.get('planned')):
            continue
        ours = is_ours(held, booking, there)
        if times(there) in known_times(booking):
            continue
        there = by_the_clock(r, booking, there)
        start, end = there['start'], there['end']
        if ours and (block or instant(end) > instant(r.now)):
            lines.append(taken(r, held, booking, block, start, end))
        elif block:
            booking['question'] = {part: there[part] for part in ('title', 'start', 'end')}
    if json_text(held) != before:
        save(r, held)
    return lines


def taken(r, held, booking, block, start, end):
    """The block at the times where the PO put its event, in today's plan or among the sessions of later days; without a block, as
    when the plan leaves it out, the event stays there all the same. Gives the line for the PO, and the booking when it is worth
    saying what it now overlaps."""
    now = {'title': (block or booking)['title'], 'start': start, 'end': end}
    said = f"\"{now['title']}\" is now {when(r, now)} in the calendar, where you moved it"
    if booking.get('repeats'):
        # Until they say yes to other hours.
        held['hours']['agreed'][booking['block']] = [start[11:16], end[11:16]]
        booking.update(start=start, end=end, known_at=r.now)
        return f"\"{booking['title']}\" is now {when(r, booking)} in the calendar, where you moved it: it stays there.", None
    before = dict(booking)
    for name in ('change', 'dropped'):
        booking.pop(name, None)
    booking.update(known_at=r.now, moved={'start': start, 'end': end, 'at': r.now})
    if start[:10] != end[:10] or start[:10] < r.today:
        return f'{said}, which your plan cannot follow, and I did not change it: ask the PO what they want.', None
    today, ahead, planned = start[:10] == r.today, held.setdefault('ahead', []), bool(block and block.get('planned'))
    if planned:
        try:
            model().follow(r.workspace, block['block'], (start[11:16], end[11:16]) if today else None)
        except ValueError as error:
            # Tried again at the next run.
            booking.clear()
            booking.update(before)
            return f'{said}, and the plan could not follow: {error}', None
    elif block in ahead:
        ahead.remove(block)
    if not (planned and today):
        ahead.append({'block': booking['block'], **now, 'agreed_at': r.now})
    was = when(r, block or booking)
    booking.update(start=start, end=end)
    if today and not planned and plan_of(r):
        return f"{said} (it was {was}). Today's plan does not hold it: offer a re-plan.", None
    if not block:
        return f'{said} (it was {was}): it stays there.', {**now, 'block': booking['block']}
    return f"{said}. I changed your plan to match: your plan now says {when(r, now).removeprefix('on ')} (it was {was}).", {**now, 'block': block['block']}


def told_of(r, held, followed):
    """The lines for the PO, once every event moved was followed: two sessions that changed places overlap nothing."""
    plan, lines = plan_of(r), []
    taking = [(b['id'], b['title'], moment(r, f"{r.today}T{b['start']}"), moment(r, f"{r.today}T{b['end']}"))
              for b in (plan['blocks'] if plan else []) if not b.get('skipped')]
    taking += [(each['block'], each['title'], each['start'], each['end']) for each in held.get('ahead', []) if not plan or each['start'][:10] > r.today]
    taking += [(None, m.get('title'), m['start'], m['end']) for m in others(meetings_of(snapshot(r)), held['bookings'], snapshot(r).get('read_at')) if None not in times(m)]
    for said, now in followed:
        over = list(dict.fromkeys(f'"{title}"' for name, title, start, end in taking if now and name != now['block']
                                  and instant(start) < instant(now['end']) and instant(now['start']) < instant(end)))
        lines.append(f"{said} It overlaps {', '.join(over)}: offer a re-plan." if over else said)
    return lines


def model():
    """tools/morning/model.py, which alone writes the day plan."""
    if str(TOOLS / 'morning') not in sys.path:
        sys.path.insert(0, str(TOOLS / 'morning'))
    import model
    return model


def taken_in(r):
    """The plan follows what the PO moved, as the calendar last read shows it: gives what to tell them. This comes before the day page
    is written from the plan, and before a new plan is shown."""
    if is_practice() or field(field(r.connections, 'calendar'), 'mode') != 'connector':
        return []
    held = kept(r.workspace)
    if not held.get('bookings') or not calendar_read(r):
        return []
    return told_of(r, held, follow(r, held))


def for_the_page(r):
    lines = [f'Tell the PO: {each}' for each in taken_in(r)]
    held = kept(r.workspace)
    if held.get('bookings') and field(field(r.connections, 'calendar'), 'writes') is True and calendar_read(r) and any(what in ('open', 'ask') for _, _, what in wanted(r, held)):
        lines.append('An event you booked is no longer where it was. Run bookings: it says what to look at.')
    return lines


# --- What is left to do ---------------------------------------------------------------------------

def show(r, held, acts=(), lines=(), verb=''):
    from commands.installquestions import tour_under_way
    calendar = field(r.connections, 'calendar')
    if field(calendar, 'mode') != 'connector':
        say('No calendar is connected: there is nothing to book.')
        return
    followed = [each for each in lines if isinstance(each, tuple)] + follow(r, held)
    told = [each for each in lines if isinstance(each, str)] + told_of(r, held, followed)
    if told:
        say('Tell the PO, each in one line:', *(f'- {each}' for each in told), *(['Then run morning, for the day page to show it.'] if followed else []))
    plan, bookings = plan_of(r), held['bookings']
    blocks, needs, look = agreed(r, held, plan), wanted(r, held), waiting(r, bookings)
    told_today = any(b.get('closed_at', '')[:10] == r.today or b.get('refused') and b['start'][:10] == r.today for b in bookings)
    allowed, stand = field(calendar, 'writes') is True, standing(r, held)
    if held.get('restored_at') and (allowed or stand) and not read_after(r, held['restored_at']):
        say('The workspace was restored, and the calendar may have changed since: write nothing in it. Read the calendar again into the calendar snapshot, '
            f"then run bookings{' no' if verb == 'no' else ''}.")
        return
    if not allowed and stopped(r, held, needs, acts, plan, verb):
        return
    if not allowed and stand and plan and behind(held, plan['agreed_at']) and 'answer' not in held.get('permission', {}):
        differ(r, held, plan, blocks)
        return
    ends, question = of_hours(r, held), question_on_hours(r, held)
    agreed_today = held.get('hours', {}).get('agreed_at', '')[:10] == r.today
    on_hours = question and 'agreed' in held.get('hours', {})
    if not (blocks or look or told_today or any(what for _, _, what in needs) or agreed_today or on_hours or any(not booking for booking, _ in ends)):
        say('The PO agreed no work block for today: there is nothing to book.')
        return
    if field(calendar, 'writes') is not True:
        if held.get('permission', {}).get('answer') == 'cannot' and field(calendar, 'writes') is False:
            say(f"None of your tools could write in this calendar on {held['permission']['on']}. If that still holds, write nothing there, ask nothing and say nothing of it.",
                f'If one can now, ask the PO this one question, then end your turn: {QUESTION}', 'On their yes, run bookings yes. On their no, run bookings no.')
        elif field(calendar, 'writes') is False or held.get('permission', {}).get('answer') == 'no':
            say('The PO does not want their work blocks in their calendar: write nothing there, ask nothing and say nothing of it.')
        elif 'answer' not in held.get('permission', {}) and held.get('permission', {}).get('asked_on', r.today) < r.today:
            say(f"The PO was asked on {held['permission']['asked_on']} whether you may write in their calendar, and did not answer: write nothing there, and ask nothing. "
                'Once they speak of it, run bookings yes or bookings no.')
        elif tour_under_way(r.workspace):
            say("This is the PO's first daily: book nothing in their calendar, and ask nothing about it. When one of your tools can create an event there, say in your last answer, "
                'in their language: "From your next daily, your yes to the plan can also book the day in your calendar, for you alone. I will ask you once."',
                'A PO who asks for it today, by themselves, has said yes: run bookings yes.')
        else:
            held['permission'] = {'asked_on': r.today}
            save(r, held)
            say(f'{"What you booked before stands in the calendar." if stand else "Nothing is booked yet."} Ask the PO this one question, then end your turn: {QUESTION}',
                'On their yes, run bookings yes, which says what to book. On their no, run bookings no: they are never asked again. When you asked it already in this conversation, do not ask again. '
                'When none of your tools can create an event there, do not ask: tell the PO so, and run bookings cannot.')
        return
    if plan and behind(held, plan['agreed_at']):
        differ(r, held, plan, blocks)
        return

    before, out = json_text(held), []
    look = search(r, held)
    needs, ends = wanted(r, held), of_hours(r, held)
    held['ahead'] = [each for each in held.get('ahead', []) if not taken_back(plan, each)]
    booking_of = {id(block): booking for booking, block in [*paired(r, blocks, bookings), *ends] if block}
    blocks += [block for _, block in ends if block]
    create, booked, left_out = [], [], []
    for block in blocks:
        booking = booking_of.get(id(block))
        if booking and booking in look:
            continue
        if booking and booking.get('closed'):
            left_out.append((block, 'its event was deleted from the calendar'))
        elif booking and booking['event']:
            booking.pop('dropped', None)
            if times(booking) == times(block) and not apart(booking):
                booked.append(booking)
            else:
                left_out.append((block, f"the calendar still holds it {when(r, booking.get('moved') or booking)}"
                                 + (', with other people in it or repeated: only the PO moves it' if booking.get('refused') else '')))
        elif instant(block['end']) <= instant(r.now):
            left_out.append((block, 'its time has passed'))
        elif title_problems(block['title']):
            left_out.append(({**block, 'title': block['block']}, 'its title holds what stays out of the calendar: change it in the plan'))
        elif any(same(m, block) for m in meetings_of(snapshot(r))):
            left_out.append((block, "the calendar already holds it, in an event of the PO's own"))
        elif behind(held, block['agreed_at']):
            left_out.append((block, 'agreed before the workspace was restored: it may be in the calendar already'))
        else:
            create.append(block)
    left_out = [(block, why) for block, why in left_out if agreed_today or not block.get('repeats')]
    if look:
        last = max(max(b['start'][:10] for b in look), r.today)
        out += ['Look before you create these: they may be in the calendar already.', *map(line, look),
                f"Read the PO's {the_calendar(r)} again into the calendar snapshot, state/calendar.json, with the time of this reading: its usual days, up to "
                f'{last} at least, every page, every event with its identifier{", that of the series for one that repeats" if any(b.get("repeats") for b in look) else ""}. '
                'Then run bookings, which looks for them there and says what comes next.']
    if create:
        calendar = snapshot(r)
        for block in create:
            new = str(calendar.get('read_at')).startswith(r.today) and str(calendar.get('from')) <= block['start'][:10] <= str(calendar.get('to'))
            his = list(dict.fromkeys(THE_DAY.sub('', m['id']) for m in meetings_of(calendar) if m.get('id') and (alike(m.get('title'), block['title']) or times(m) == times(block))))
            bookings.append({**{name: block[name] for name in ('block', 'title', 'start', 'end')}, 'event': None, 'asked_at': r.now, 'booked_at': None,
                             **({'new': True} if new else {}), **({'not': his} if his else {}), **({'repeats': True} if block.get('repeats') else {})})
        once, repeating = ([block for block in create if bool(block.get('repeats')) is each] for each in (False, True))
        zone = text_of(field(r.settings, 'timezone')).strip()
        if once:
            out += [f"Create in the PO's {the_calendar(r)}, through your calendar connection, with exactly these titles and times, their offset included, once each, for the PO alone "
                '(no attendee, no online meeting):', *map(line, once)]
        if repeating:
            out += [f"Create in the PO's {the_calendar(r)}, once each, with exactly these titles and times, events that repeat every week from Monday to Friday, with no last day, private "
                f"and shown as busy, for the PO alone (no attendee, no online meeting). The times are those of the first day, in the time zone {zone or 'of the PO'}, "
                'so that the hour stays the same when the clocks change:', *map(line, repeating), f'The identifier to record is that of the series. {SERIES} When your tool cannot make an event '
                'repeat, create none of these, tell the PO so, and run bookings hours no.']
        out += ['Then open each event by the identifier the calendar gave, and run its line with what the event holds there:',
                *(f"  bookings booked {block['block']} \"<its identifier>\" {HOLDS}" for block in create), COPIED,
                'A creation without a clear answer may have worked: do not repeat it, run bookings. When the calendar refuses to be written, stop there and tell the PO.']
    out += changes(r, needs, acts)
    # In the list before anything is printed: see the head of this file.
    if json_text(held) != before:
        save(r, held)
    if out:
        say(*out)
    if look or create or any(what for _, _, what in needs):
        return
    told = [f"\"{b['title']}\" {when(r, b)}" for b in booked
            if (agreed_today if b.get('repeats') else r.today in (b['start'][:10], b['booked_at'][:10]))]
    taken_out = [f"\"{b['title']}\" {when(r, b)}" for b in bookings if b.get('closed') == 'removed' and b['closed_at'][:10] == r.today
           and (not plan or instant(b['closed_at']) >= instant(plan['agreed_at']))]
    not_out = [f"\"{b['title']}\" {when(r, b)}" for b, block, _ in needs if not block and b.get('refused') and (agreed_today if b.get('repeats') else instant(b['end']) > instant(r.now))]
    not_booked = [f"\"{b['title']}\" {when(r, b)} ({why})" for b, why in left_out]
    say('Nothing is left to book.')
    if told or taken_out or not_out or not_booked:
        say('Tell the PO in one line, with no table: ' + ' '.join(filter(None, [
            told and f"Booked in your calendar, for you alone: {', '.join(told)}.", taken_out and f"Taken out of your calendar: {', '.join(taken_out)}.",
            not_out and f"Still in your calendar, with other people in it or repeated, for you to cancel: {', '.join(not_out)}.",
            not_booked and f"Not booked: {', '.join(not_booked)}."])))
    if old := [block for block, _ in left_out if block in held['ahead'] and behind(held, block['agreed_at'])]:
        say('Ask the PO whether these sessions, agreed before the workspace was restored, still stand. For each that does, run its line, or else bookings drop and its name:',
            *(f"  bookings session \"{each['title']}\" {each['start'][:16]} {each['end'][:16]}, or bookings drop {each['block']}" for each in old))
    if question:
        ask_on_hours(r, held, question)


def stopped(r, held, needs, acts, plan, verb):
    """What there is to do or to say, once the PO wants nothing written any more, of what was booked before. Gives whether there was."""
    calendar, out = snapshot(r), changes(r, needs, acts)
    there = lambda b: (not b.get('repeats') and shown(calendar, b, r.today)) or b.get('moved') or b
    name = lambda b: f"\"{b['title']}\" {when(r, {**b, **{part: local(r, there(b)[part]) for part in ('start', 'end')}})}"
    # Without those that the calendar, read since, no longer holds.
    stand = [b for b in standing(r, held) if b.get('repeats') or b.get('moved') or entries(calendar, b) or not read_since(calendar, instant(b.get('known_at') or b['booked_at']), r.today)
             or not str(calendar.get('from')) <= b['start'][:10] <= str(calendar.get('to'))]
    if out:
        save(r, held)
        say(*out)
    elif verb == 'no' and stand:
        say("Write nothing more in the PO's calendar. What you booked before is still there:", *(f'- {name(b)}' for b in stand),
            'Tell the PO, and ask them once: Shall I take these out of your calendar? On their yes, run bookings remove, which says what to do. On their no, they stay, and you say nothing more of it.')
    elif verb in ('remove', 'gone', 'found', 'ours', 'theirs'):
        taken_out = [name(b) for b in held['bookings'] if b.get('closed') == 'removed' and b['closed_at'][:10] == r.today]
        say('Tell the PO in one line: ' + ' '.join(filter(None, [f"Taken out of your calendar: {', '.join(taken_out)}." if taken_out else 'Nothing was taken out of your calendar.',
                                                                 stand and f"Still there, for you to delete: {', '.join(map(name, stand))}."])))
    elif plan and (left := [b for b in stand if not b.get('repeats')]) and held.get('permission', {}).get('answer') == 'no':
        say('The PO does not want their work blocks in their calendar: write nothing there, and ask nothing. Tell them in one line: This plan is not in your calendar, '
            f"which still holds, from before: {', '.join(map(name, left))}.")
    else:
        return False
    return True


def changes(r, needs, acts):
    """What to do of the events to move or delete: the changes that what was just handed back allows, then the events to open."""
    now, out = [booking for booking, _ in acts], []
    back = lambda booking: f"  bookings found \"{booking['event']}\" {HOLDS}"
    GONE = 'When the calendar answers that there is no such event, or that it is cancelled: bookings gone "<its identifier>".'
    moves, deletes = [each for each in acts if 'start' in each[1]], [booking for booking, want in acts if 'delete' in want]
    if moves:
        out += ['Move these events, and nothing else in the calendar. Change the start and the end, and the title only where a new one is given: who sees the event stays as it is.',
                *(f"- {b['block']}, event \"{b['event']}\": start {want['start']}, end {want['end']}" + (f", title \"{want['title']}\"" if 'title' in want else '') for b, want in moves)]
    if deletes:
        out += ['Delete these events, and nothing else in the calendar:', *(f"- {b['block']}, event \"{b['event']}\"" for b in deletes)]
    if acts:
        out += ['Then open each again, even without a clear answer, and run its line with what it holds now. Never repeat the change by yourself:', *map(back, now), COPIED, GONE,
                'When the calendar refuses the change, stop there and tell the PO.']
    ask = [booking for booking, _, what in needs if what == 'ask']
    for b in ask[:1]:
        b['question'].setdefault('on', r.today)
        out += ['Ask the PO, once, and leave this event as it is until they answer. When you asked it already in this conversation, do not ask again:',
                f"- {b['block']}: \"{b['question']['title']}\", {when(r, b['question'])}: is it the event I booked for \"{b['title']}\"? "
                f"Yes: bookings ours \"{b['event']}\". No, it is another one: bookings theirs \"{b['event']}\"."]
    to_open = [(booking, what) for booking, _, what in needs if what and what != 'ask' and not any(booking is each for each in now)]
    if to_open:
        for booking, what in to_open:
            if what != 'open':
                booking.setdefault('change', what)
        out += ['Open each of these events by its identifier, and change nothing yet:', *(f"- {b['block']}, event \"{b['event']}\"" for b, _ in to_open),
                'Run the line of each with what it holds, and you are told what to do with it:', *(back(b) for b, _ in to_open), COPIED, GONE,
                'When the calendar does not answer, record nothing and tell the PO.']
    return out + ([SERIES] if any(booking.get('repeats') for booking, _ in [*acts, *to_open]) else [])


def read_after(r, at):
    read = instant(snapshot(r).get('read_at'))
    return bool(read and read > instant(at))


def differ(r, held, plan, blocks):
    """After a restore, where the calendar and the plan that came back stand apart. Nothing is written for that plan."""
    events = [m for m in others(meetings_of(snapshot(r)), [b for b in held['bookings'] if b.get('repeats')], snapshot(r).get('read_at')) if None not in times(m) and local(r, m['start'])[:10] == r.today
              and instant(m['end']) > instant(r.now)]
    booking_of = {id(block): booking for booking, block in paired(r, blocks, held['bookings']) if block}
    lines, known = [], []
    for block in blocks:
        if block.get('planned') and instant(block['end']) > instant(r.now):
            identifier = (booking_of.get(id(block)) or {}).get('event')
            there = (next((m for m in events if identifier and m.get('id') == identifier), None) or next((m for m in events if same(m, block)), None)
                     or next((m for m in events if m.get('title') == block['title']), None))
            known.append(there)
            if not there:
                lines.append(f"\"{block['title']}\" {when(r, block)}: in the plan, not in the calendar")
            elif times(there) != times(block):
                lines.append(f"\"{block['title']}\": {when(r, block)} in the plan, {when(r, there)} in the calendar")
    planned = {(instant(start), title) for start, _, title in
               (key.partition('|') for key in [*plan.get('calendar_known', []), *(b.get('calendar_key', '') for b in plan['blocks'])])}
    lines += [f"\"{m['title']}\" {when(r, m)}: in the calendar, not in the plan" for m in events
              if not any(m is each for each in known) and (instant(m['start']), m['title']) not in planned]
    say("The workspace was restored, and today's plan with it: nothing in the calendar is created, moved or deleted for this plan.",
        *(['Tell the PO where the two differ, and offer a re-plan:', *(f'- {each}' for each in lines)] if lines else ['The plan and the calendar agree: there is nothing to say.']))


def local(r, text):
    """A time of the calendar, whatever its offset, as the PO's own clock gives it."""
    at = instant(text).replace(microsecond=0)
    if text_of(field(r.settings, 'timezone')).strip():
        return format_timestamp(workspace_moment(r.settings, Moment(at)))
    now = read_timestamp(r.now).at
    return format_timestamp(Moment(at.astimezone() if now.astimezone().utcoffset() == now.utcoffset() else at.astimezone(now.tzinfo)))


def line(block):
    return f"- {block['block']}: \"{block['title']}\", {block['start']} to {block['end']}"


def when(r, block):
    start, end = local(r, block['start']), local(r, block['end'])
    if block.get('repeats'):
        return f'{start[11:16]} to {end[11:16]}, Monday to Friday'
    until = '' if start[:10] == end[:10] else f'{views.day_in_words(r, end)} '
    return f"{'' if start[:10] == r.today else f'on {views.day_in_words(r, start)} '}{start[11:16]} to {until}{end[11:16]}"
