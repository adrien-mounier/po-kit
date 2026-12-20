"""brief: prints the brief of a meeting of the calendar snapshot, for the agent to give in the chat.
It writes nothing.

    brief                    every meeting of today
    brief 14:00              the meeting of today that starts at 14:00
    brief 2026-03-04 14:00   the meeting of that day that starts at 14:00
    brief 2026-03-03         every meeting of that day, as yesterday's for the daily review
    brief --start 2026-03-04T14:00:00+01:00 --meeting-id <identifier>
                             the one occurrence the calendar gives that identifier at that start;
                             --title <exact title> in its place when the calendar gives none

A brief is the one the morning page shows (meeting_context.meeting_brief): the subjects the meeting
concerns, their open commitments, the decisions awaited and, from the agent's notes in
state/morning.json, what matters and what each decision still lacks. Notes that cite a record
missing or superseded are left out, and brief says why. A record is cited as a view cites it:
Title [identifier].
"""
import re
import sys

from register import NEWLINE, each, field, is_iso_date, matches, piped, read_timestamp, same_text, stop, text_of, trim, truthy
import meeting_context
import notes
import records
from records import format_value


def say(*lines):
    """Each line ends with the system's line end, as the register tool in PowerShell printed it; a
    line feed inside a text is printed as it is."""
    sys.stdout.flush()
    sys.stdout.buffer.write(''.join(line + NEWLINE for line in lines).encode('utf-8'))
    sys.stdout.buffer.flush()


def start_of(meeting):
    return text_of(field(meeting, 'start'))


def run(r):
    given = [argument for argument in r.arguments if argument]
    if given and given[0] == '--start':
        if len(given) != 4 or read_timestamp(given[1]) is None or given[2] not in ('--meeting-id', '--title') or not trim(given[3]):
            stop('Use brief --start <timestamp> --meeting-id <native ID>, or --title <exact title> for a unique legacy occurrence.')
        calendar = notes.calendar_snapshot(r)
        if not truthy(calendar):
            stop('The calendar is unavailable; refresh the bounded snapshot before preparing this occurrence.')
        at, by = read_timestamp(given[1]), 'id' if given[2] == '--meeting-id' else 'title'
        meetings = [m for m in piped(field(calendar, 'meetings'))
                    if notes.same_moment(meeting_context.moment(field(m, 'start')), at) and matches(field(m, by), given[3], True)]
        if len(meetings) != 1 or not meeting_context.is_occurrence(meetings[0], field(calendar, 'meetings')):
            stop('The exact calendar occurrence is missing or ambiguous; reconcile it before preparing the brief.')
        day = start_of(meetings[0])[:10]
    else:
        date_only = len(given) == 1 and re.match(r'\d{4}-', given[0]) is not None
        day = given[0] if len(given) == 2 or date_only else r.today
        time = given[-1] if given and not date_only else None
        if len(given) > 2 or not is_iso_date(day) or (time and not re.search(r'^\d\d:\d\d$', time)):
            stop('brief takes the time a meeting starts, and its date when it is not today: brief 14:00, or brief 2026-03-04 14:00; '
                 'or a date alone for every meeting of that day: brief 2026-03-04.')
        calendar = notes.calendar_snapshot(r)
        if not truthy(calendar):
            stop('The calendar is off or was never read: there is no calendar snapshot, state\\calendar.json. The morning routine writes it.')
        of_day = notes.day_meetings(calendar, day)
        meetings = [m for m in of_day if not time or same_text(start_of(m)[11:16], time)]
        if time and not meetings:
            starts = ', '.join(start_of(m)[11:16] for m in of_day)
            stop(f'No meeting of {day} starts at {time} in the calendar snapshot. '
                 + (f'Its meetings start at {starts}.' if starts else 'It holds no meeting that day.'))

    # A record file that holds a list gives each of its items, as the register tool in PowerShell read it.
    all_records = [record for read in records.read_records() for record in each(read)]
    morning = notes.morning_notes(r, field(calendar, 'meetings'))
    say(f"Calendar read at {text_of(field(calendar, 'read_at'))}.")
    for meeting in meetings:
        brief = meeting_context.meeting_brief(r, meeting, all_records, morning['notes'], field(calendar, 'meetings'))
        note = brief['note']
        identifier = field(meeting, 'id')
        say(f"Calendar occurrence: {start_of(meeting)}; native ID: {text_of(identifier) if truthy(identifier) else 'unavailable; exact start/title only'}.", '')
        banks = f" Client banks: {', '.join(text_of(bank) for bank in piped(brief['banks']))}." if truthy(brief['banks']) else ''
        say(f"{day} {start_of(meeting)[11:16]}-{text_of(field(meeting, 'end'))[11:16]} {format_value(field(meeting, 'title'))}, {text_of(field(meeting, 'status'))}.{banks}")
        if truthy(field(meeting, 'attendees')):
            say(f"With: {format_value(field(meeting, 'attendees'))}")
        if trim(text_of(field(note, 'key'))):
            say(f"What matters: {format_value(field(note, 'key'))}")
        subjects = ', '.join(f"{format_value(field(s, 'title'))} [{text_of(field(s, 'id'))}]" for s in brief['subjects'])
        say(f"Subjects: {subjects or 'none of your subjects'}")
        if brief['scope_basis'] == 'unconfirmed':
            say('Subject association unconfirmed. Discovery candidates: ' + ', '.join(text_of(title) for title in records.member(brief['candidate_subjects'], 'title')))
        occurrence = field(note, 'occurrence')
        if truthy(occurrence):
            say(f"Occurrence: {text_of(field(occurrence, 'status'))}. Evidence: {text_of(field(occurrence, 'source'))}")
        if brief['commitments']:
            say('Open commitments:')
            for commitment in brief['commitments']:
                get = lambda name: field(commitment, name)
                said = [f"{format_value(get('owner'))} owes {format_value(get('owed_to'))}" if trim(text_of(get('owed_to'))) else format_value(get('owner'))]
                said += [f"due {text_of(get('due_date'))}"] if truthy(get('due_date')) else []
                said = [part for part in said if trim(part)]
                say(f"- {format_value(get('title'))} [{text_of(get('id'))}]" + (': ' + ', '.join(said) if said else ''))
        if brief['decisions']:
            say('Decisions awaited:')
            for decision in brief['decisions']:
                get = lambda name: field(decision, name)
                said = ([f"from {format_value(get('needed_from'))}"] if trim(text_of(get('needed_from'))) else []) + \
                    ([f"by {text_of(get('needed_by'))}"] if truthy(get('needed_by')) else [])
                lacks = trim(text_of(field(field(note, 'lacks'), text_of(get('id')))))
                say(f"- {format_value(get('title'))} [{text_of(get('id'))}]" + (': ' + ', '.join(said) if said else '') + '.'
                    + (' Still lacks: ' + lacks if lacks else ''))
    if morning['problems']:
        say('', 'Not verified: state\\morning.json. Its notes are left out; correct them, then ask again.', *(f'- {problem}' for problem in morning['problems']))
