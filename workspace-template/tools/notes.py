"""The agent's files that the commands read beside the register: the calendar snapshot and the
meetings it holds, the notes for the morning page, the open questions and the backlog alerts.
Each reader gives what the file holds and what is wrong with it; a file with anything wrong is
refused whole.

Nothing here creates, changes or cancels an event, and what the agent booked is no meeting
(booked.py). The calendar is no source of the collect. The morning routine reads the working day before today, today and the next
ten working days into the calendar snapshot, state/calendar.json, in the format the workspace rules
(AGENTS.md) give. A meeting is accepted or tentative. An all-day absence is one entry per day. A time
is read in the PO's time zone, whatever offset the calendar gave it.

A command imports it after register: import notes. Standard library only.
"""
import os

from register import (WORKSPACE, compare, each, field, format_timestamp, group_object, is_iso_date, matches, piped, read_json, read_timestamp,
                      sort_object, text_of, trim, truthy, unique, upper_text, workspace_moment)
import booked
import copies
import records
import views


def set_field(value, name, new):
    """Sets a field of what read_json read, under the name it already has in any case."""
    for key in value:
        if key.casefold() == name.casefold():
            value[key] = new
            return


# --- The calendar snapshot ------------------------------------------------------------------------

def calendar_snapshot(r):
    """The calendar snapshot, its times in the PO's time zone and without what the agent booked, or None
    when the calendar is off or was never read."""
    calendar = field(r.connections, 'calendar')
    path = WORKSPACE / 'state' / 'calendar.json'
    if not truthy(calendar) or field(calendar, 'mode') == 'off' or not path.exists():
        return None
    snapshot = read_json(path)
    if not isinstance(snapshot, dict):
        return snapshot
    read = read_timestamp(text_of(field(snapshot, 'read_at')))
    if read:
        set_field(snapshot, 'read_at', format_timestamp(workspace_moment(r.settings, read)))
    if bookings := booked.kept(WORKSPACE).get('bookings'):
        set_field(snapshot, 'meetings', booked.others(each(field(snapshot, 'meetings')), bookings, field(snapshot, 'read_at')))
    for meeting in each(field(snapshot, 'meetings')):
        for part in ('start', 'end'):
            moment = read_timestamp(text_of(field(meeting, part)))
            if moment:
                set_field(meeting, part, format_timestamp(workspace_moment(r.settings, moment)))
    return snapshot


def is_timestamp(value):
    return read_timestamp(text_of(value)) is not None


def day_meetings(snapshot, day):
    """The meetings of a day in the snapshot, by their start."""
    return sort_object([m for m in piped(field(snapshot, 'meetings')) if is_timestamp(field(m, 'start')) and is_timestamp(field(m, 'end'))
                        and text_of(field(m, 'start'))[:10].casefold() == text_of(day).casefold()],
                       lambda m: field(m, 'start'), lambda m: field(m, 'title'))


def title_holds(title, words, default):
    """Whether a meeting's title holds one of the words of a setting, whatever the case, or one of
    the default words when the setting lists none."""
    listed = [word for word in piped(words) if trim(text_of(word))] or list(piped(default))
    title = upper_text(text_of(title))
    return any(upper_text(trim(text_of(word))) in title for word in listed)


def is_steering_title(r, title):
    """Whether a meeting's title shows a steering committee: it holds one of the words of
    steering_words in settings.json, whatever the case, or "steering committee" without them."""
    return title_holds(title, field(r.settings, 'steering_words'), 'steering committee')


def snapshot_of_today(r):
    snapshot = calendar_snapshot(r)
    return snapshot if truthy(snapshot) and text_of(field(snapshot, 'read_at')).startswith(r.today) else None


def snapshot_not_verified(snapshot):
    """What is wrong with a calendar snapshot, as lines to print, none when nothing is. A calendar gives a repeating meeting
    as a series, a day off as whole days and a time in any time zone: what the agent wrote otherwise than the rules say would
    be missing from the day, or on another one, without a word. The rest of the snapshot is used all the same."""
    first, last = (text_of(field(snapshot, name)) for name in ('from', 'to'))
    outside = f'it is outside the days read, {first} to {last}'
    found, seen = [], set()
    for meeting in each(field(snapshot, 'meetings')):
        given, title, status = (text_of(field(meeting, name)) for name in ('start', 'title', 'status'))
        start, end = read_timestamp(given), read_timestamp(text_of(field(meeting, 'end')))
        wrong = None
        if start is None or end is None:
            wrong = 'its start and its end each need their time and offset, as the calendar gives them'
        elif (end.at, end.ticks) <= (start.at, start.ticks):
            wrong = 'it ends before it starts'
        elif first and last and not (given[:10] <= last and text_of(field(meeting, 'end'))[:10] >= first):
            wrong = outside
        elif (key := (text_of(field(meeting, 'id')) or title, start.at, start.ticks)) in seen:
            wrong = 'it is there twice; each time a repeating meeting takes place has its own start'
        elif status and status not in ('accepted', 'tentative'):
            wrong = 'its status is accepted or tentative; one the PO declined is left out'
        else:
            seen.add(key)
        found += [f'- "{title}", {given}: {wrong}'] if wrong else []
    for absence in each(field(snapshot, 'absences')):
        day = text_of(field(absence, 'date'))
        wrong = 'an absence has one entry per day, its date as 2026-03-02' if not is_iso_date(day) else outside if first and last and not first <= day <= last else None
        found += [f'- "{text_of(field(absence, "title"))}", {day}: {wrong}'] if wrong else []
    return found and ['Not verified: state\\calendar.json. Correct these from what the calendar gave, then run this again.', *found]


def refinement_sessions(r):
    """The refinement sessions near: in the calendar snapshot read today, the meetings from today to
    five working days on whose title holds a word of refinement_words in settings.json, whatever
    the case, or "refinement" or "backlog grooming" without them. Each with its date and its title,
    the earliest first."""
    snapshot = snapshot_of_today(r)
    if snapshot is None:
        return []
    last = records.add_working_days(r.today, 5)
    near = [m for m in piped(field(snapshot, 'meetings')) if is_timestamp(field(m, 'start'))
            and compare(text_of(field(m, 'start'))[:10], r.today) >= 0 and compare(text_of(field(m, 'start'))[:10], last) <= 0
            and title_holds(text_of(field(m, 'title')), field(r.settings, 'refinement_words'), ['refinement', 'backlog grooming'])]
    return [{'date': text_of(field(m, 'start'))[:10], 'title': text_of(field(m, 'title'))}
            for m in sort_object(near, lambda m: field(m, 'start'), lambda m: field(m, 'title'))]


def steering_committees(r):
    """The steering committees whose pack to offer: in the calendar snapshot read today, the
    meetings from today to five working days on whose title shows a steering committee, one per
    day, the earliest first, until its deck, views/steering/<date>.html, exists. Each with its date
    and its title."""
    snapshot = snapshot_of_today(r)
    if snapshot is None:
        return []
    last = records.add_working_days(r.today, 5)
    committees = sort_object([m for m in piped(field(snapshot, 'meetings')) if is_timestamp(field(m, 'start')) and is_steering_title(r, text_of(field(m, 'title')))],
                             lambda m: field(m, 'start'), lambda m: field(m, 'title'))
    return [{'date': day, 'title': text_of(field(group[0], 'title'))}
            for day, group in group_object(committees, lambda m: text_of(field(m, 'start'))[:10])
            if compare(day, r.today) >= 0 and compare(day, last) <= 0
            and not views.usable_steering_deck(os.path.join(WORKSPACE, 'views', 'steering', f'{day}.html'))]


# --- What no file of the agent holds --------------------------------------------------------------

def check_kept_out(value):
    """What is wrong with a value that holds a remark about a person, a password or an access key."""
    return views.check_remarks(value) + ([f'It {copies.A_SECRET}.'] if copies.holds_secret(value) else [])


# --- The notes for the morning page ---------------------------------------------------------------

def texts(value):
    """Every text a value read from JSON holds, at any depth."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in texts(item)]
    if isinstance(value, list):
        return [text for item in value for text in texts(item)]
    return []


def morning_notes(r, meetings):
    """The agent's file of state/morning.json (items, absent without one), its notes on meetings
    (notes), and what is wrong with it (problems): each record it cites missing or superseded, as
    verify checks a view, an action that names no record without its button and request, and a note
    that does not say which meeting of the calendar it goes with. meetings are those of the
    calendar snapshot the command read. The file is refused whole when anything is wrong: items and
    notes are then empty."""
    path = WORKSPACE / 'state' / 'morning.json'
    if not path.exists():
        return {'notes': [], 'problems': []}
    try:
        file = read_json(path)
    except (OSError, ValueError):
        return {'notes': [], 'problems': ['state\\morning.json cannot be read: it must hold JSON, saved as UTF-8.']}
    notes = [note for note in piped(field(file, 'meetings')) if note is not None]
    # A record is cited in a text between square brackets, and by its identifier alone where the
    # file names one: the decisions of lacks, the record of an action, the commitments of progress.
    named = [name for note in notes for name in names(field(note, 'lacks'))] + names(field(file, 'progress')) + \
        [record for action in piped(field(file, 'first')) for record in piped(field(action, 'record'))]
    cited = texts(file) + [f'[{text_of(name)}]' for name in named if trim(text_of(name))]
    problems = views.check_cited(views.cited('\n'.join(cited))) + check_kept_out(file)
    for number, action in enumerate((a for a in piped(field(file, 'first')) if a is not None), 1):
        if not trim(text_of(field(action, 'record'))) and not (trim(text_of(field(action, 'button'))) and trim(text_of(field(action, 'ask')))):
            problems.append(f'Action {number} of first names no record and gives no button and ask.')
    problems += meeting_notes_problems(r, notes, meetings)
    if problems:
        return {'notes': [], 'problems': problems}
    return {'items': file, 'notes': notes, 'problems': []}


def names(value):
    """The names of the fields of a group of fields; none for any other value."""
    return list(value) if isinstance(value, dict) else []


def same_moment(a, b):
    return a is not None and b is not None and (a.at, a.ticks) == (b.at, b.ticks)


def meeting_notes_problems(r, notes, meetings):
    """What is wrong with the agent's notes on meetings: each must say which one occurrence of the
    calendar it goes with, by its start and title, or by the calendar's identifier when it gives one;
    the subjects the PO confirmed it concerns must be subjects of the register; its confirmed
    attendance must have its status, source and time, never in the future."""
    meetings = list(piped(meetings))
    problems = []
    for note in notes:
        get = lambda name, value=note: field(value, name)
        keys = list(note) if isinstance(note, dict) else []
        start = read_timestamp(text_of(get('start')))
        if start is None or not trim(text_of(get('title'))):
            problems.append('Meeting evidence needs a valid start and title.')
            continue
        native = 'meeting_id' in keys
        if native and (not isinstance(get('meeting_id'), str) or not trim(get('meeting_id'))):
            problems.append('Meeting meeting_id must be a non-empty calendar identifier.')
        overlap = [other for other in notes if same_moment(read_timestamp(text_of(field(other, 'start'))), start)
                   and (field(other, 'meeting_id') == get('meeting_id') if native and isinstance(other, dict) and 'meeting_id' in other
                        else field(other, 'title') == get('title'))]
        if len(overlap) > 1:
            problems.append('Meeting evidence must have one note per exact occurrence; merge corrections before rendering.')
        at_start = [m for m in meetings if same_moment(read_timestamp(text_of(field(m, 'start'))), start)]
        if not native and len([m for m in at_start if field(m, 'title') == get('title')]) > 1:
            problems.append('Meeting start/title is ambiguous; retain the calendar meeting_id before associating evidence.')
        if native and len([m for m in at_start if field(m, 'id') == get('meeting_id')]) > 1:
            problems.append('Meeting native identifier/start is ambiguous; reconcile the calendar occurrences before attaching evidence.')
        if 'subject_ids' in keys:
            given = get('subject_ids')
            if not isinstance(given, list):
                problems.append('Meeting subject_ids must be an array; [] explicitly means no subject.')
            ids = given if isinstance(given, list) else [given]
            if len(unique(ids)) != len(ids):
                problems.append('Meeting subject_ids must be distinct.')
            for identifier in ids:
                found = records.find_record(identifier) if isinstance(identifier, str) and trim(identifier) else None
                if not found or found['type'] != 'subject' or matches(field(found['record'], 'status'), 'superseded', True):
                    problems.append(f'Meeting subject scope names an unusable subject: {text_of(identifier)}.')
        occurrence = get('occurrence')
        if occurrence is not None:
            status = field(occurrence, 'status')
            if (not isinstance(occurrence, dict) or any(name not in ('status', 'source', 'confirmed_at') for name in occurrence)
                    or status not in ('held', 'cancelled', 'not_attended', 'scheduled', 'unknown')
                    or not isinstance(field(occurrence, 'source'), str) or not trim(field(occurrence, 'source'))):
                problems.append('Meeting occurrence needs status (held, cancelled, not_attended, scheduled or unknown), source and confirmed_at.')
            at = read_timestamp(text_of(field(occurrence, 'confirmed_at')))
            now = read_timestamp(r.now)
            if at is None or (at.at, at.ticks) > (now.at, now.ticks) or (status in ('held', 'not_attended') and (start.at, start.ticks) > (at.at, at.ticks)):
                problems.append('Meeting evidence must have a valid confirmation time; future attendance is not established.')
    return problems


# --- The open questions ---------------------------------------------------------------------------
# The agent's open questions, state/questions.json, in the format the workspace rules give: what a
# routine could not settle, each with the record or subject it concerns (about), the question, the
# agent's recommended answer and the date it was added; drop_asked once the agent has asked whether
# to drop it. The file also holds the date of the last daily review and the meetings whose outcome
# the agent has asked, which are the agent's alone.

def open_questions(r):
    """The open questions (questions, none without the file) and what is wrong with the file
    (problems): each record it cites or is about missing or superseded, as verify checks a view, and
    a question without its text, its recommended answer or a date added. The file is refused whole
    when anything is wrong: questions is then empty."""
    path = WORKSPACE / 'state' / 'questions.json'
    if not path.exists():
        return {'questions': [], 'problems': []}
    try:
        file = read_json(path)
    except (OSError, ValueError):
        return {'questions': [], 'problems': ['state\\questions.json cannot be read: it must hold JSON, saved as UTF-8.']}
    questions = [question for question in piped(field(file, 'questions')) if question is not None]
    about = [trim(text_of(field(question, 'about'))) for question in questions]
    problems = views.check_cited(unique([a for a in about if a] + views.cited('\n'.join(texts(questions))))) + check_kept_out(questions)
    for number, question in enumerate(questions, 1):
        lacks = [part for part in ('question', 'recommended') if not trim(text_of(field(question, part)))]
        lacks += [] if is_iso_date(text_of(field(question, 'added'))) else ['added']
        if lacks:
            problems.append(f"Question {number} lacks: {', '.join(lacks)}.")
    if problems:
        return {'questions': [], 'problems': problems}
    return {'questions': questions, 'problems': []}


# --- The backlog alerts ---------------------------------------------------------------------------
# The backlog alerts the agent keeps in state/backlog-alerts.json, in the format the workspace
# rules give: the open tickets of the watched projects that are open for work a decision dropped,
# that describe the same need as another, that are not ready for a refinement session near, and
# that nobody updated for longer than delays_in_days.ticket of settings.json, 60 days without it. No
# alert names who works on a ticket: it is about the ticket.

def stale_ticket_days(r):
    # ponytail: settings written before the ticket delay read as the template's.
    delay = field(field(r.settings, 'delays_in_days'), 'ticket')
    return 60 if delay is None else records.to_int(delay)


def ticket(**more):
    return {'type': 'list', 'items': {'type': 'object', 'fields': {
        'ticket': {'type': 'text', 'required': True}, 'title': {'type': 'text', 'required': True}, **more}}}


ALERTS = {'type': 'object', 'fields': {
    'contradictions': ticket(decision={'type': 'text', 'required': True}, why={'type': 'text', 'required': True}),
    'duplicates': ticket(same_as={'type': 'text', 'required': True}, why={'type': 'text', 'required': True}),
    'not_ready': ticket(missing={'type': 'list', 'required': True, 'items': {'type': 'text', 'allowed': ['acceptance criteria', 'estimate', 'dependency']}},
                        waits_for={'type': 'text'}),
    'stale': ticket(updated={'type': 'date', 'required': True}),
}}


def backlog_alerts(r):
    """The alerts (alerts, absent without the file) and what is wrong with the file (problems): a
    field not of the format, a decision cited that is missing, superseded or no decision, a ticket
    said stale that was updated within the delay, and each record a text cites missing or
    superseded, as verify checks a view. The file is refused whole when anything is wrong."""
    path = WORKSPACE / 'state' / 'backlog-alerts.json'
    if not path.exists():
        return {'problems': []}
    try:
        file = read_json(path)
    except (OSError, ValueError):
        return {'problems': ['state\\backlog-alerts.json cannot be read: it must hold JSON, saved as UTF-8.']}
    problems = [f'Alerts: {problem}.' for problem in records.check_value(r, ALERTS, file, '')]
    if problems:
        return {'problems': problems}
    delay = stale_ticket_days(r)
    alerts = lambda name: [alert for alert in piped(field(file, name)) if truthy(alert)]
    for alert in alerts('contradictions'):
        found = records.find_record(field(alert, 'decision'))
        if found and found['type'] != 'decision':
            problems.append(f"{text_of(field(alert, 'ticket'))}: {text_of(field(alert, 'decision'))} is no decision.")
    problems += views.check_cited(unique([field(alert, 'decision') for alert in alerts('contradictions')] + views.cited('\n'.join(texts(file))))) + check_kept_out(file)
    for alert in alerts('duplicates'):
        if field(alert, 'same_as') == field(alert, 'ticket'):
            problems.append(f"{text_of(field(alert, 'ticket'))}: a ticket is no duplicate of itself.")
    for alert in alerts('not_ready'):
        missing = list(piped(field(alert, 'missing')))
        if not missing:
            problems.append(f"{text_of(field(alert, 'ticket'))}: a ticket not ready names what it lacks in missing.")
        if 'dependency' in missing and not trim(text_of(field(alert, 'waits_for'))):
            problems.append(f"{text_of(field(alert, 'ticket'))}: a dependency not cleared names the ticket it waits for in waits_for.")
    for alert in alerts('stale'):
        days = records.days_since(r, field(alert, 'updated'))
        if days <= delay:
            problems.append(f"{text_of(field(alert, 'ticket'))}: updated {days} day(s) ago, it is not stale: a ticket is stale after {delay} days without an update.")
    if problems:
        return {'problems': problems}
    return {'alerts': file, 'problems': []}
