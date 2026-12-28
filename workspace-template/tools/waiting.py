"""The lines that wait for the PO's answer, kept apart from the proposal that holds them, which the agent writes anew: a new
proposal that leaves one out is refused and gives it back, unless it says in "left_out" what became of it (#175). Nothing is
guessed: a line whose title or owner changed is another line until the agent says so, as a new one could stand in the place of one forgotten.

.git/po-kit-waiting.json holds:
- lines: each line as the last preview or apply left it, with since: the collect it came with, nothing for a proposal of no
  collect, or 'apply' once an apply left it waiting. Within the collect or the conversation it came with, the agent may take it out,
  and preview says so.
- read: what the collects not settled yet have read, for a message whose line waits not to be opened again.
It is in no history and no backup, as the proposal is in no commit. Standard library only.
"""
import re
import unicodedata
from pathlib import Path

import apply_journal
import records
import views
from copies import led_to, place, sources_of
from machine import remove
from notes import texts
from register import WORKSPACE, compare, each, field, matches, ps_json, read_json, text_of, trim, truthy, write_json

PROPOSAL = WORKSPACE / 'state' / 'proposal.json'
FILE = Path(WORKSPACE, apply_journal.WAITING)


# --- The lines ------------------------------------------------------------------------------------

def line_named(subject):
    """N when a record names "line N", nothing when it names a record of the register."""
    match = re.match('^line ([1-9][0-9]{0,5})$', subject) if isinstance(subject, str) else None
    return int(match[1]) if match else None


def is_update(operation):
    return matches(field(operation, 'op'), 'update', True)


def fields_of(operation):
    given = field(operation, 'fields')
    return given if isinstance(given, dict) else {}


def words(name):
    """A name whatever its capitals, its spaces and the marks of a sentence. A sign counts: C++ is not C#."""
    return re.findall(r'\w+|[^\w\s.,;:!?\'"\u2018\u2019\u201c\u201d\u00ab\u00bb()\[\]\u2026\u2010-\u2015-]', unicodedata.normalize('NFC', text_of(name)).casefold())


def name_of(operation, operations):
    """How a line is told: the title of what it creates, or the record it updates with the fields it changes."""
    if not is_update(operation):
        return trim(text_of(field(fields_of(operation), 'title')))
    named = line_named(field(operation, 'id'))
    record = name_of(operations[named - 1], []) if named and named <= len(operations) else text_of(field(operation, 'id'))
    return f"{record} ({', '.join(fields_of(operation))})"


def pairs(before, now):
    """Which line of now each line of before is, by their places: a line created, by its type, its title and its owner, and by its
    source when it has no owner; an update, by its record and all its fields. The likest first, as two lines may be alike."""
    found = {}

    def same_record(old, new):
        was, is_now = line_named(field(old, 'id')), line_named(field(new, 'id'))
        return found.get(was - 1) == is_now - 1 if was and is_now else not was and not is_now and matches(field(old, 'id'), field(new, 'id'), True)

    def same(old, new):
        if is_update(old) or is_update(new):
            return is_update(old) and is_update(new) and same_record(old, new) and {name.casefold() for name in fields_of(old)} <= {name.casefold() for name in fields_of(new)}
        was, is_now = ([words(field(fields_of(one), name)) for name in ('title', 'owner')] for one in (old, new))
        return matches(field(old, 'type'), field(new, 'type'), True) and was[0] == is_now[0] and (
            bool(was[1]) and was[1] == is_now[1] or not was[1] and one_source(old, new))

    def one_source(old, new):
        return [place(field(one, 'where')) for one in sources_of(old)] == [place(field(one, 'where')) for one in sources_of(new)]

    def same_source(old, new):
        return same(old, new) and one_source(old, new)

    def unchanged(old, new):
        return same(old, new) and ps_json(fields_of(old), True) == ps_json(fields_of(new), True)

    for updates in (False, True):  # An update may name the line that creates its record.
        for alike in (unchanged, same_source, same):
            for at, old in enumerate(before):
                if at not in found and is_update(old) == updates:
                    match = next((n for n, new in enumerate(now) if n not in found.values() and alike(old, new)), None)
                    if match is not None:
                        found[at] = match
    return found


# --- What is kept ---------------------------------------------------------------------------------

def kept():
    """The lines kept, and what was read."""
    try:
        given = read_json(FILE) if FILE.exists() else None
    except ValueError:  # Cut short, as when the computer goes off: the next preview or apply makes it again.
        given = None
    lines = [entry for entry in each(field(given, 'lines')) if isinstance(field(entry, 'operation'), dict)] if isinstance(given, dict) else []
    read = field(given, 'read') if isinstance(given, dict) else None
    return lines, read if isinstance(read, dict) else {}


def pending():
    """The proposal as it stands, empty when there is none, it holds a list or it cannot be read."""
    try:
        given = read_json(PROPOSAL) if PROPOSAL.exists() else None
    except ValueError:
        given = None
    return given if isinstance(given, dict) else {}


def keep(operations, since=None, settled=False):
    """Keeps these lines as those that wait now, in place of the last. settled: their collect is, and the source set-up knows what it read."""
    if not operations:
        remove(FILE)
        return
    (before, read), given = kept(), pending()
    now = trim(text_of(field(given, 'collected_at')))
    came = {new: field(before[old], 'since') for old, new in pairs([field(entry, 'operation') for entry in before], operations).items()}
    messages = [message for message in each(field(given, 'messages')) if isinstance(message, dict)]
    if settled:
        read = {}
    elif now:
        read = {**read, **{f"{text_of(field(one, 'source'))}|{text_of(identifier)}": '' for one in each(field(given, 'scope_reads')) for identifier in each(field(one, 'processed_ids'))},
                **{text_of(field(one, 'source')): text_of(field(one, 'cutoff')) for one in each(field(given, 'sources_read'))}}
    write_json(FILE, {'lines': [{'since': since or came.get(at, now), 'operation': operation, 'messages': [message for message in messages if led_to(message, operation)]}
                                for at, operation in enumerate(operations)], 'read': read})


def keep_as_pending():
    """Keeps the lines of the proposal as it stands, once something else than a preview or an apply changed it."""
    keep([line for line in each(field(pending(), 'operations')) if isinstance(line, dict)])


def says(tells):
    """Whether a line kept, or a message it rests on, says what tells looks for, and the names of the lines that do."""
    lines = [field(entry, 'operation') for entry in kept()[0]]
    return tells('\n'.join(texts(kept()[0]))), [name_of(line, lines) for line in lines if tells('\n'.join(texts(line)))]


def forget(tells):
    """Takes out each line that says what the PO takes back, whatever became of the proposal. Its place stays, empty, for "line N"
    to name the same lines, and what updates its record to go with it."""
    if not FILE.exists():
        return
    lines, read = kept()
    for entry in lines:
        if tells('\n'.join(texts(entry['operation']))):
            entry.update(operation={}, messages=[])
        entry['messages'] = [message for message in each(field(entry, 'messages')) if not tells('\n'.join(texts(message)))]
    write_json(FILE, {'lines': lines, 'read': read})
    if not forgotten([line for line in each(field(pending(), 'operations')) if isinstance(line, dict)])[0]:
        keep_as_pending()  # As the agent corrected them.


def read_already(source, scope, item):
    """Whether a line that waits rests on this item, in the version that a collect not settled yet has read: opened again, it would
    give that line twice. A source without scoped watches keeps how far it was read, not each version."""
    lines, read = kept()
    if place(field(item, 'where')) not in {place(field(one, 'where')) for entry in lines for one in sources_of(field(entry, 'operation'))}:
        return False
    if scope:
        return f"{source}|{text_of(field(item, 'id'))}" in read
    reached = views.ticks(field(read, source))
    return reached is not None and compare(views.ticks(field(item, 'when')), reached) <= 0


# --- What a proposal forgets ----------------------------------------------------------------------

def recorded(operation):
    """Whether an update has nothing left to change: its record is gone, superseded, or holds what it gives."""
    if not is_update(operation) or line_named(field(operation, 'id')):
        return False
    found = records.find_record(text_of(field(operation, 'id')))
    return not found or matches(field(found['record'], 'status'), 'superseded', True) or not records.changes(found, fields_of(operation))


def forgotten(operations):
    """The lines that wait and that the pending proposal leaves out: those it says nothing of, each as it was kept with its name,
    and those it says what became of, each with why."""
    lines, given = kept()[0], pending()
    now = trim(text_of(field(given, 'collected_at')))
    before = [field(entry, 'operation') for entry in lines]
    found = pairs(before, operations)
    # A proposal that has nothing left of the last one of the conversation is no correction of it.
    same_talk = any(not truthy(field(lines[at], 'since')) for at in found)
    said = [(trim(text_of(field(one, 'line'))), trim(text_of(field(one, 'why')))) for one in each(field(given, 'left_out')) if isinstance(one, dict)]
    missing, told, gone = [], [], set()
    for at, entry in enumerate(lines):
        if at in found or recorded(before[at]):
            continue
        if not before[at]:  # The PO had it forgotten.
            gone.add(at + 1)
            continue
        name = name_of(before[at], before)
        why = next((one for one in said if one[1] and words(one[0]) == words(name)), None)
        if why:
            said.remove(why)
            told.append((name, why[1]))
            gone.add(at + 1)
        elif line_named(field(before[at], 'id')) in gone:
            continue  # What updates the record of a line left out goes with it.
        elif text_of(field(entry, 'since')) != now or not now and not same_talk:
            missing.append((name, entry))
        else:
            told.append((name, 'the proposal does not say why'))
    return missing, told


def refusal(missing):
    """What a proposal that forgets these lines is told: each of them whole, as the file it stood in is written over."""
    said = ['Proposal refused. Nothing was written. It leaves out line(s) that were shown to the PO or left waiting for them, and says nothing of what became of them. '
            'Put each back in "operations", whole as given here and before your own lines, and number again each "line N" that names another line. '
            'Only when the PO dropped one, or had its title or its owner changed, or when it is recorded by now, is held by another line or can no longer be recorded, say so beside "operations" instead: '
            '"left_out": [ { "line": "<its name, as here>", "why": "<what the PO said, or what became of it>" } ]. Never say for the PO what they did not say.']
    for name, entry in missing:
        said += [f'- {name}', ps_json(field(entry, 'operation'), True)]
        said += [f'  with, in "messages": {ps_json(message, True)}' for message in each(field(entry, 'messages'))]
    return said
