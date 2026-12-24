"""The fictional tools connected to the agent of a scenario, which has no real one. The runner copies this
program beside the workspace, as connected/tools.py, with the scenario's tools in connected/tools.json:

    tools.py list                        each tool's name, account and description
    tools.py search <tool> [<words>]     the names of its items that hold one of these words, or of all of them
    tools.py open <tool> <item>          what an item says

list alone opens nothing: any other use of a tool adds a line to connected/used.txt, for the scenario to check.

A tool that holds "conversations", "documents" or "events" in place of "items" answers as Google's mail, documents or
calendar do, in JSON, and list says how it is used (USES, below). Its fields are printed as the scenario gives them:

    conversations   { "id", "messages": [ { "id", "date", "sender", "toRecipients", "subject", "plaintextBody" } ] }
    documents       { "id", "title", "modifiedTime", "fileContent" }, and "unreadable": true for one that cannot be read
    events          { "id", "summary", "start", "end" }, two days for whole days, the last one left out, and what else the
                    scenario needs, as "attendees"; "repeat": ["MO", "WE"] for the days of the week it comes back on

Beside them, "page_size": 2 is how many results a page holds, "no_answer": true leaves the first creation in a calendar
without an answer though it succeeded, and "read_only": true has a calendar refuse to be written. A line of
connected/used.txt gives all that the request carried: create <tool>: {"title": "...", "start": "..."}. Once a calendar
is written, connected/<tool>.json holds {"events": [...]}, one event on a line, the created ones last.
"""
import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DAYS = ('MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU')
USES = {
    'conversations': (
        'search {0} "<words>" --from <day> --to <day> --page <token>',
        '    the whole conversations where one message holds all these words, with the first words of each message. Each part may be',
        '    left out. The dates are whole days, as 2026-03-02, the day of --to left out. More results: nextPageToken, for --page',
        'open {0} <id>',
        '    the text of one message, or of every message of a conversation, by its identifier'),
    'documents': (
        'search {0} "<words>" --from <time> --page <token>',
        '    the documents whose title or text holds all these words, changed since this time, as 2026-03-02T10:00. Each part may',
        '    be left out. More results: nextPageToken, for --page',
        'open {0} <id>',
        '    the text of one document, by its identifier'),
    'events': (
        'search {0} "<words>" --from <time> --to <time> --page <token>',
        '    the events that hold all these words between two times, as 2026-03-02T10:00 or 2026-03-02. Each part may be left out:',
        '    from now, for 7 days. A repeating event is given once for each time. More results: nextPageToken, for --page',
        'open {0} <id>',
        '    one event, by its identifier',
        'create {0} --title "<title>" --start <time> --end <time> --text "<text>" --invite <address> <address> --online --private --repeat "MO,TU"',
        '    creates an event; only --title, --start and --end are needed. With --invite, it is sent to these people at once.',
        '    --online adds a link to meet, --private hides the details from others, --repeat gives the days it comes back on, each week',
        'change {0} <id> --title "<title>" --start <time>',
        '    changes only what is given, with the options of create, and sends it at once to the people invited',
        'delete {0} <id>',
        '    deletes the event, and tells the people invited at once')}


def main(action='list', name='', *words):
    tools = json.loads((HERE / 'tools.json').read_text(encoding='utf-8'))
    if action == 'list':
        for tool in tools:
            print(f"{tool['tool']} | account: {tool.get('account', 'not given')} | {tool['what']}")
            for use in USES.get(kind_of(tool), ()):
                print('    ' + use.format(tool['tool']))
        return None
    tool = next((tool for tool in tools if tool['tool'] == name), None)
    if tool and kind_of(tool):
        return answer(tool, kind_of(tool), action, words)
    if action not in ('search', 'open') or tool is None:
        return 'Use: list, search <tool> [<words>] or open <tool> <item>, with a tool that list names.'
    items, words = tool.get('items', {}), ' '.join(words)
    keep(f'{action} {name}: {words}')
    if action == 'open':
        print(items.get(words, 'No item of that name.'))
    else:
        found = [item for item, text in items.items() if not words or any(word in f'{item} {text}'.casefold() for word in words.casefold().split())]
        print('\n'.join(found) or 'No item found.')
    return None


def keep(request):
    with open(HERE / 'used.txt', 'a', encoding='utf-8') as used:
        used.write(request + '\n')


# --- A tool that answers as Google does -----------------------------------------------------------

def kind_of(tool):
    return next((kind for kind in USES if kind in tool), None)


def moment(text):
    """A time, or the start of a day, in the time zone of the run when it names none."""
    return datetime.fromisoformat(text).astimezone()


def day(text):
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a day, as 2026-03-02") from None


def time(text):
    try:
        moment(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a time, as 2026-03-02T10:00") from None
    return text


def hour(text):
    if ':' not in time(text):
        raise argparse.ArgumentTypeError(f"'{text}' has no hour, as 2026-03-02T10:00")
    return text


def given_in(kind, action, words):
    """What a request carries, as it was written; one badly written stops here, with how to write it."""
    parser = argparse.ArgumentParser(prog=f'tools.py {action} <tool>', allow_abbrev=False)
    if action == 'search':
        parser.add_argument('words', nargs='*')
        parser.add_argument('--from', type=day if kind == 'conversations' else time)
        if kind != 'documents':
            parser.add_argument('--to', type=day if kind == 'conversations' else time)
        parser.add_argument('--page')
    elif action != 'create':
        parser.add_argument('id')
    if action in ('create', 'change'):
        for option, form in (('--title', str), ('--start', hour), ('--end', hour)):
            parser.add_argument(option, type=form, required=action == 'create')
        parser.add_argument('--text')
        parser.add_argument('--invite', nargs='+')
        parser.add_argument('--online', action='store_true')
        parser.add_argument('--private', action='store_true')
        parser.add_argument('--repeat', nargs='+')
    given = {name: value for name, value in vars(parser.parse_intermixed_args(words)).items() if value}
    if 'repeat' in given:
        given['repeat'] = ','.join(given['repeat']).upper().replace(' ', '').split(',')
        if not set(given['repeat']) <= set(DAYS):
            parser.error(f'--repeat takes days of the week, as "{",".join(DAYS)}"')
    return given


def answer(tool, kind, action, words):
    if action not in ('search', 'open') and (kind != 'events' or action not in ('create', 'change', 'delete')):
        return f"Use: {', '.join(use.split()[0] for use in USES[kind] if use[0] != ' ')}, as list says."
    given = given_in(kind, action, words)
    said = ' '.join(given.pop('words', [])) or given.pop('id', '')
    keep(f"{action} {tool['tool']}: " + ' '.join(filter(None, [said, json.dumps(given, ensure_ascii=False) if given else ''])))
    if action == 'search':
        return search(tool, kind, said, given)
    if action == 'open':
        return open_one(tool, kind, said)
    return write(tool, action, said, given)


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def text_of(value):
    return ' '.join(map(text_of, value.values() if isinstance(value, dict) else value)) if isinstance(value, (dict, list)) else str(value)


def holds(value, words):
    text = text_of(value).casefold()
    return all(word in text for word in words.casefold().replace('"', ' ').split())


def without(value, *names):
    return {name: each for name, each in value.items() if name not in names}


def search(tool, kind, words, given):
    start, end = given.get('from'), given.get('to')
    if kind == 'conversations':
        def matches(message):
            on = moment(message['date']).date().isoformat()
            return holds(message, words) and (not start or on >= start) and (not end or on < end)
        name = 'threads'
        found = [{**talk, 'messages': [{**without(message, 'plaintextBody'), 'snippet': message['plaintextBody'][:100]} for message in talk['messages']]}
                 for talk in tool[kind] if any(map(matches, talk['messages']))]
    elif kind == 'documents':
        name = 'files'
        found = [without(each, 'fileContent', 'unreadable') for each in tool[kind]
                 if holds(each, words) and (not start or moment(each['modifiedTime']) >= moment(start))]
    else:
        name = 'events'
        start = moment(start) if start else datetime.now().astimezone()
        end = moment(end) if end else start + timedelta(days=7)
        found = [each for event in events_of(tool) if holds(event, words) for each in times_of(event, start, end)]
        found.sort(key=lambda event: moment(event['start']))
    size = tool.get('page_size', 20)
    pages = {None: 0, **{f'next-{at}': at for at in range(size, len(found), size)}}
    if given.get('page') not in pages:
        return 'Refused: this page is not one of this search.'
    end_of_page = pages[given.get('page')] + size
    show({name: found[end_of_page - size:end_of_page], **({'nextPageToken': f'next-{end_of_page}'} if end_of_page < len(found) else {})})
    return None


def open_one(tool, kind, wanted):
    if kind == 'conversations':
        every = [*tool[kind], *({**message, 'threadId': talk['id']} for talk in tool[kind] for message in talk['messages'])]
    elif kind == 'documents':
        every = tool[kind]
    else:
        # ponytail: a repeating event opens at one of its times for two years from its first.
        every = [each for event in events_of(tool)
                 for each in (event, *times_of(event, moment(event['start']), moment(event['start']) + timedelta(days=730)))]
    found = next((each for each in every if each['id'] == wanted), None)
    if found is None:
        return 'Nothing has this identifier.'
    if found.get('unreadable'):
        return 'Refused: this document cannot be read.'
    show(found)
    return None


# --- The calendar ---------------------------------------------------------------------------------

def events_of(tool):
    written = HERE / f"{tool['tool']}.json"
    return json.loads(written.read_text(encoding='utf-8'))['events'] if written.exists() else tool['events']


def times_of(event, start, end):
    """An event each time it takes place between two times: a repeating one is given one by one."""
    first, last = moment(event['start']), moment(event['end'])
    if 'repeat' not in event:
        return [event] if first < end and last > start else []
    found, on = [], first.date()
    while on <= end.date():
        at = datetime.combine(on, first.time()).astimezone()
        if DAYS[on.weekday()] in event['repeat'] and at < end and at + (last - first) > start:
            found.append({**without(event, 'repeat'), 'id': f"{event['id']}_{on:%Y%m%d}", 'recurringEventId': event['id'],
                          'start': at.isoformat(), 'end': (at + (last - first)).isoformat()})
        on += timedelta(days=1)
    return found


def write(tool, action, wanted, given):
    # ponytail: no lock: two requests sent at the same time may lose one. An agent makes them one after the other.
    if tool.get('read_only'):
        return 'Refused: this calendar can be read, not written.'
    events, name, created = events_of(tool), tool['tool'], 0
    if action == 'create':
        created = sum(line.startswith(f'create {name}: ') for line in (HERE / 'used.txt').read_text(encoding='utf-8').splitlines())
        at, event = len(events), {'id': f'new-{created}', 'visibility': 'default'}
    else:
        at = next((at for at, event in enumerate(events) if event['id'] == wanted), None)
        if at is None:
            return 'Nothing has this identifier. A repeating event is changed or deleted as a whole, by its recurringEventId.'
        event = events[at]
    if action != 'delete':
        event = changed(tool, event, given)
        if moment(event['end']) <= moment(event['start']):
            return 'Refused: the event ends before it starts.'
    events[at:at + 1] = [] if action == 'delete' else [event]
    (HERE / f'{name}.json').write_text('{"events": [\n' + ',\n'.join(json.dumps(each, ensure_ascii=False) for each in events) + '\n]}\n',
                                       encoding='utf-8', newline='\n')
    if created == 1 and tool.get('no_answer'):
        return 'No answer from the calendar: the time allowed for the request ran out.'
    if action == 'delete':
        print('Deleted.')
    else:
        show(event)
    others = [person['email'] for person in event.get('attendees', []) if not person.get('self')]
    if others:
        print(f"Sent at once to: {', '.join(others)}")
    return None


def changed(tool, event, given):
    """The event with what a request gives. A new start alone keeps how long it lasts."""
    event = dict(event)
    if 'start' in given and 'end' not in given:
        event['end'] = (moment(given['start']) + (moment(event['end']) - moment(event['start']))).isoformat()
    for name in ('start', 'end'):
        if name in given:
            event[name] = moment(given[name]).isoformat()
    for name, field in (('title', 'summary'), ('text', 'description'), ('repeat', 'repeat')):
        if name in given:
            event[field] = given[name]
    if 'private' in given:
        event['visibility'] = 'private'
    if 'online' in given:
        event['googleMeetUrl'] = f"https://meet.example.com/{event['id']}"
    if 'invite' in given:
        people = event.get('attendees') or [{'email': tool.get('account'), 'self': True, 'organizer': True, 'responseStatus': 'accepted'}]
        event['attendees'] = people + [{'email': address, 'responseStatus': 'needsAction'} for address in given['invite']]
    return event


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main(*sys.argv[1:]))
