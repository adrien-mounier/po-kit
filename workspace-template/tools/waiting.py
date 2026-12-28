"""The lines that wait for the PO's answer, kept apart from the proposal that holds them, which the agent writes anew: a new
proposal that leaves one out is refused and gives it back, unless it says what the PO said of it in "left_out" (#175).

.git/po-kit-waiting.json holds the lines as the last preview or apply left them, each with since: the collect it came with,
nothing for a proposal of no collect, or 'apply' once an apply left it waiting. Within the collect or the conversation a line
came with, the agent corrects it freely. It is in no history and no backup, as the proposal is in no commit. Standard library only.
"""
import re

import records
from collect import PROPOSAL
from copies import led_to, place
from machine import remove
from register import WORKSPACE, differs, each, field, matches, ps_json, read_json, text_of, trim, truthy, write_json

FILE = WORKSPACE / '.git' / 'po-kit-waiting.json'


def line_named(subject):
    """N when a record names "line N", nothing when it names a record of the register."""
    match = re.match('^line ([1-9][0-9]{0,5})$', subject) if isinstance(subject, str) else None
    return int(match[1]) if match else None


def is_update(operation):
    return matches(field(operation, 'op'), 'update', True)


def fields_of(operation):
    given = field(operation, 'fields')
    return given if isinstance(given, dict) else {}


def name_of(operation, operations):
    """How a line is told: the title of what it creates, or the record it updates with the fields it changes."""
    if not is_update(operation):
        return trim(text_of(field(fields_of(operation), 'title')))
    named = line_named(field(operation, 'id'))
    record = name_of(operations[named - 1], []) if named and named <= len(operations) else text_of(field(operation, 'id'))
    return f"{record} ({', '.join(fields_of(operation))})"


def pairs(before, now):
    """Which line of now each line of before has become, by their places. The PO may have changed anything in it: a line created is
    known by its title, failing that by its source and a word of its title, as another fact of the same note is another line; an update by
    its record, and by its fields, failing that by one of them."""
    found = {}

    def words(line):
        return set(re.findall(r'\w{4,}', text_of(field(fields_of(line), 'title')).casefold()))

    def same_place(old, new):
        where = [place(field(field(fields_of(line), 'source'), 'where')) for line in (old, new)]
        return where[0] and where[0] == where[1]

    def created(old, new, exactly):
        return matches(field(old, 'type'), field(new, 'type'), True) and (
            matches(field(fields_of(old), 'title'), field(fields_of(new), 'title')) if exactly else same_place(old, new) and words(old) & words(new))

    def updated(old, new, exactly):
        was, is_now = line_named(field(old, 'id')), line_named(field(new, 'id'))
        if was and is_now and found.get(was - 1) != is_now - 1 or bool(was) != bool(is_now) or not was and differs(field(old, 'id'), field(new, 'id'), True):
            return False
        had, has = ({name.casefold() for name in fields_of(line)} for line in (old, new))
        return had == has if exactly else bool(had & has)

    for updates, same in ((False, created), (True, updated)):
        for exactly in (True, False):
            for at, old in enumerate(before):
                if at not in found and is_update(old) == updates:
                    match = next((n for n, new in enumerate(now) if n not in found.values() and is_update(new) == updates and same(old, new, exactly)), None)
                    if match is not None:
                        found[at] = match
    return found


def kept():
    try:
        given = read_json(FILE) if FILE.exists() else []
    except ValueError:  # Cut short, as when the computer goes off: the next preview or apply makes it again.
        return []
    return [entry for entry in each(given) if isinstance(field(entry, 'operation'), dict)]


def collected_at():
    """The collect the pending proposal comes from, or nothing."""
    given = read_json(PROPOSAL) if PROPOSAL.exists() else None
    return trim(text_of(field(given, 'collected_at'))) if isinstance(given, dict) else ''


def keep(operations, since=None):
    """Keeps these lines as those that wait now, in place of the last."""
    if not operations:
        remove(FILE)
        return
    before, now = kept(), collected_at()
    came = {new: field(before[old], 'since') for old, new in pairs([field(entry, 'operation') for entry in before], operations).items()}
    given = read_json(PROPOSAL)
    messages = [message for message in each(field(given, 'messages')) if isinstance(message, dict)] if isinstance(given, dict) else []
    write_json(FILE, [{'since': since or came.get(at, now), 'operation': operation, 'messages': [message for message in messages if led_to(message, operation)]}
                      for at, operation in enumerate(operations)])


def keep_as_pending():
    """Keeps the lines of the proposal as it stands, once something else than a preview or an apply changed it. One that cannot be read keeps none."""
    try:
        given = read_json(PROPOSAL) if PROPOSAL.exists() else None
    except ValueError:
        given = None
    keep([line for line in each(field(given, 'operations')) if isinstance(line, dict)] if isinstance(given, dict) else [])


def recorded(operation):
    """Whether an update has nothing left to change: its record is gone, superseded, or holds what it gives."""
    if not is_update(operation) or line_named(field(operation, 'id')):
        return False
    found = records.find_record(text_of(field(operation, 'id')))
    return not found or matches(field(found['record'], 'status'), 'superseded', True) or not records.changes(found, fields_of(operation))


def forgotten(operations):
    """The lines that wait and that the pending proposal leaves out: those it says nothing of, each as it was kept with its name,
    and those it says the PO dropped, each with why."""
    entries, now = kept(), collected_at()
    before = [field(entry, 'operation') for entry in entries]
    found = pairs(before, operations)
    given = read_json(PROPOSAL) if entries else None
    said = [(trim(text_of(field(one, 'line'))), trim(text_of(field(one, 'why')))) for one in each(field(given, 'left_out')) if isinstance(one, dict)] \
        if isinstance(given, dict) else []
    said = [one for one in said if all(one)]
    missing, dropped, gone = [], [], set()
    for at, entry in enumerate(entries):
        if at in found or recorded(before[at]):
            continue
        name = name_of(before[at], before)
        why = next((one for one in said if matches(one[0], name)), None)
        if why:
            said.remove(why)
            dropped.append(why)
            gone.add(at + 1)
        # What updates a line that the PO dropped goes with it.
        elif field(entry, 'since') != now and line_named(field(before[at], 'id')) not in gone:
            missing.append((name, entry))
    return missing, dropped


def refusal(missing):
    """What a proposal that forgets these lines is told: each of them whole, as the file it stood in is written over."""
    said = ['Proposal refused. Nothing was written. It leaves out line(s) that wait for the PO, who has not answered. Put each back in "operations", as given '
            'here and before your own lines, and number again each "line N" that names another line. When the PO did drop one, say so beside "operations" instead: '
            '"left_out": [ { "line": "<its name, as here>", "why": "<what the PO said>" } ]. Never decide it for them.']
    for name, entry in missing:
        said += [f'- {name}', ps_json(field(entry, 'operation'), True)]
        said += [f'  with, in "messages": {ps_json(message, True)}' for message in each(field(entry, 'messages'))]
    return said
