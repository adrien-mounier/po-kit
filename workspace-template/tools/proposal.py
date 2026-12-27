"""The pending proposal, state/proposal.json: its lines validated in full, the lines that wait for the
PO, what an update changes, and the preview of it all.

A routine never writes a record. It leaves one proposal:
  { "operations": [ { "op": "create", "type": "subject", "interpreted": false, "fields": { ... } } ] }
A line of a proposal is an operation, numbered from 1 as preview shows it. Each one states
"interpreted": true when the routine interpreted its source (a decision, a status change, an
inferred deadline), false when it is a plain fact quoted from the source.

A record other than a subject names its subject in the field "subject": the identifier of a subject
of the register, or "line N" for the subject that line N, an earlier line of the same proposal,
creates. apply records the identifier that subject received.

An update changes fields of one record of the register, named by its identifier:
  { "op": "update", "id": "C-2026-001", "interpreted": true,
    "source": { "where": "...", "read_on": "yyyy-mm-dd" }, "fields": { "due_date": "2026-04-10" } }
or of the record that line N, an earlier line of the same proposal, creates, named "line N": the
estimate the agent proposes for a commitment it records, which waits for the PO when the commitment
itself is a plain fact. apply updates the identifier that record received. "fields" gives each field
to change with its whole new value, and "source" the source of the change, written as the source of
a record. For each field whose value changes, apply adds an entry to the history of the record, and
it moves the date updated:
  { "date": "2026-03-10", "field": "due_date", "previous": "2026-03-20", "new": "2026-04-10", "source": { ... } }
Closing a subject is an update of its status. No operation deletes a record.

A created record supersedes a record of the register, of any type but subject, by naming its
identifier in the field "supersedes". apply then marks the old record as an update would, with the
source of the new record: the status "superseded", and the identifier of the new record in
"superseded_by". Only the register tool does this: a proposal neither gives that status nor updates a
superseded record.

A decision that several people discussed names in "page" the page of the wiki that tells its story, as
"wiki/pilot-postponed.md": before that page is written, for it cites the identifier apply gives.

The source of a line may name the copy of its message among the raw sources, "copy". The collect a proposal
may hold beside its lines is collect.py's, and the messages it asks to keep whole copies.py's. A command imports it after
register: import proposal. Standard library only.
"""
import os
import re

import wiki_folders as wiki
from register import (SPACE, TOOLS, WORKSPACE, assert_register_committed, differs, field, holds, matches, piped, ps_json, read_json, stop,
                      text_of, trim, truthy)
import collect
import copies
import records
from records import format_value
from source_readiness import FIELDS
import views


def line_named(subject):
    """N when a record names "line N", nothing when it names a record of the register."""
    match = re.match('^line ([1-9][0-9]{0,5})$', subject) if isinstance(subject, str) else None
    return int(match[1]) if match else None


def line_of(operations, number):
    """The operation of a line, or None past the last."""
    return operations[number - 1] if number and 0 < number <= len(operations) else None


def is_type(type_name):
    """A record type the definitions hold."""
    return (re.match('^[a-z]+$', text_of(type_name)) is not None and not matches(type_name, 'common')
            and os.path.exists(os.path.join(TOOLS, 'definitions', f'{type_name}.json')))


def check_subject(subject, line, operations):
    """What is wrong with the subject named by the record of a line: nothing when it exists."""
    named = line_named(subject)
    if named:
        created = line_of(operations, named)
        exists = named < line and matches(field(created, 'op'), 'create', True) and matches(field(created, 'type'), 'subject', True)
    else:
        exists = matches((records.find_record(subject) or {}).get('type'), 'subject')
    return [] if exists else [f"subject '{subject}' exists neither in the register nor earlier in this proposal (the subject that line N creates is named 'line N')"]


def watch_added(operation, operations):
    """The entries a line adds to the watch list of a subject, as "people: the tech lead": all those
    of a subject it creates, and those an update gives that the subject did not hold, in the register
    or in the line of the proposal that creates it."""
    given = field(field(operation, 'fields'), 'watch_list')
    if not truthy(given) or (differs(field(operation, 'op'), 'update', True) and differs(field(operation, 'type'), 'subject', True)):
        return []
    had = None
    if matches(field(operation, 'op'), 'update', True):
        named = line_named(field(operation, 'id'))
        had = (field(field(line_of(operations, named), 'fields'), 'watch_list') if named
               else field((records.find_record(text_of(field(operation, 'id'))) or {}).get('record'), 'watch_list'))
    added = []
    for name in FIELDS:
        for value in piped(field(given, name)):
            if trim(text_of(value)) and not holds(field(had, name), value, True):
                added.append(f'{name}: {text_of(value)}')
    return added


def waiting_lines(r, operations):
    """The lines of a valid proposal that wait for the PO when the plain facts are applied without
    asking ("apply plain"), in the order of the proposal:
    - an interpreted line;
    - a line that adds to a watch list: it widens what the collects read, which is the PO's call;
    - a record attached to the subject that a waiting line creates, or an update of the record that a
      waiting line creates;
    - a line that updates or supersedes a record of the register which a waiting line also updates or
      supersedes: what the lines of a proposal leave of a record is judged together
      (proposal_result), so they are applied together. Except an update whose record a waiting line
      only updates too, when the updates that do not wait leave that record holding the rules on
      their own: the PO's change to a subject is recorded, and the scores proposed for it wait."""
    def changed(operation):
        return field(operation, 'id') if matches(field(operation, 'op'), 'update', True) else field(field(operation, 'fields'), 'supersedes')
    waiting = []
    while True:
        found = len(waiting)
        held = [record for line in waiting for record in piped(changed(operations[line - 1])) if truthy(record)]
        superseded = [old for line in waiting if matches(field(operations[line - 1], 'op'), 'create', True)
                      for old in piped(field(field(operations[line - 1], 'fields'), 'supersedes')) if truthy(old)]
        for line, operation in enumerate(operations, 1):
            if line in waiting:
                continue
            waits = (truthy(field(operation, 'interpreted')) or bool(watch_added(operation, operations))
                     or line_named(field(field(operation, 'fields'), 'subject')) in waiting
                     or (matches(field(operation, 'op'), 'update', True) and line_named(field(operation, 'id')) in waiting))
            if not waits and holds(held, changed(operation), True):
                alone = [other for other, given in enumerate(operations, 1) if other not in waiting and matches(field(given, 'op'), 'update', True)
                         and matches(field(given, 'id'), field(operation, 'id'), True)]
                waits = (differs(field(operation, 'op'), 'update', True) or holds(superseded, field(operation, 'id'), True)
                         or bool(proposal_result(r, operations, alone)))
            if waits:
                waiting.append(line)
        if len(waiting) == found:
            return sorted(waiting)


def changes(found, fields):
    """The fields of a record found by records.find_record that would change, each with its previous
    and its new value. A field given with the value the record already holds is not a change."""
    definition = records.get_definition(found['type'])['record']['fields']
    said = []
    for name, given in fields.items() if isinstance(fields, dict) else ():
        defined = field(definition, name)
        previous = field(found['record'], name)
        new = records.complete_value(defined, given)
        # Compared as they would be recorded, so that a list or a group of fields compares by content.
        if ps_json(records.complete_value(defined, previous), True) != ps_json(new, True):
            said.append({'field': name, 'previous': previous, 'new': new})
    return said


def check_status_proposed(type_name, fields):
    """Only the register tool marks a record as superseded. A subject is never superseded: its
    definition already refuses that status."""
    if differs(type_name, 'subject') and matches(field(fields, 'status'), 'superseded', True):
        return ["the status 'superseded' is set by the register tool, on the record that a created record names in 'supersedes'"]
    return []


def check_superseding(operation, line, superseded):
    """What is wrong with what a created record says about superseding: nothing when it names no
    record to supersede, or a record of the register that can be superseded. superseded then
    remembers that this line supersedes it."""
    found = check_status_proposed(field(operation, 'type'), field(operation, 'fields'))
    old = field(field(operation, 'fields'), 'supersedes')
    if not isinstance(old, str) or not trim(old):
        return found
    if matches(field(operation, 'type'), 'subject'):
        return found + ['a subject supersedes no record']
    record = records.find_record(old)
    if not record:
        found.append(f"record '{old}' to supersede does not exist in the register")
    elif matches(record['type'], 'subject'):
        found.append(f"'{old}' is a subject: a subject is closed, not superseded")
    elif matches(field(record['record'], 'status'), 'superseded', True):
        found.append(f"record '{old}' is already superseded by '{text_of(field(record['record'], 'superseded_by'))}'")
    elif old.casefold() in superseded:
        found.append(f"record '{old}' is already superseded by line {superseded[old.casefold()]}")
    else:
        superseded[old.casefold()] = line
    return found


def find_proposed_record(identifier, line, operations):
    """The record that the update of a line names, as records.find_record finds it: a record of the
    register, or the record that an earlier line of the proposal creates, as it would be recorded."""
    named = line_named(identifier)
    if not named:
        return records.find_record(identifier) if isinstance(identifier, str) else None
    created = line_of(operations, named) if named < line else None
    if (matches(field(created, 'op'), 'create', True) and is_type(field(created, 'type'))
            and isinstance(field(created, 'fields'), dict)):
        return {'type': field(created, 'type'),
                'record': records.complete_value(records.get_definition(field(created, 'type'))['record'], field(created, 'fields'))}
    return None


def check_update(r, operation, superseded, line, operations):
    """What is wrong with an update: nothing when it can be applied. superseded holds the records
    that earlier lines of the proposal supersede."""
    identifier = field(operation, 'id')
    found = find_proposed_record(identifier, line, operations)
    if not found:
        return [f"record '{text_of(identifier)}' does not exist in the register nor earlier in this proposal (an update names its record in "
                "'id': its identifier, or 'line N' for the record that line N creates)"]
    if matches(field(found['record'], 'status'), 'superseded', True):
        by = f"'{text_of(field(found['record'], 'superseded_by'))}'"
    else:
        by = f'line {superseded[text_of(identifier).casefold()]}' if truthy(superseded.get(text_of(identifier).casefold())) else None
    if by:
        return [f"record '{text_of(identifier)}' is superseded by {by}: it is no longer updated"]
    record = records.get_definition(found['type'])['record']
    fields = field(operation, 'fields')
    named = lambda name: any(key.casefold() == name for key in fields)
    problems = records.check_value(r, field(field(record, 'fields'), 'source'), field(operation, 'source'), 'source')
    if not isinstance(fields, dict):
        problems.append('the operation gives no fields')
    else:
        problems += records.check_value(r, record, fields, '', partial=True)
        subject = field(fields, 'subject')
        if (truthy(field(field(record, 'fields'), 'subject')) and isinstance(subject, str) and trim(subject)
                and differs((records.find_record(subject) or {}).get('type'), 'subject')):
            problems.append(f"subject '{subject}' does not exist in the register")
        problems += check_status_proposed(found['type'], fields)
        if named('supersedes'):
            problems.append("field 'supersedes' is given when a record is created: an update cannot change it")
        # A new value of a benefit is dated: the date it held before is that of another value.
        if matches(found['type'], 'benefit') and named('current_value') and not named('measured_on'):
            problems.append("a new 'current_value' is given with its 'measured_on', the date it was measured")
    if not problems and not changes(found, fields):
        problems.append('the update changes nothing: the record already holds every value given')
    return problems


def proposal_result(r, operations, lines):
    """What the result of these lines of a proposal, each one valid, would break of the error rules of
    the check (records.record_rules): one reason per rule broken, on the last line that touches the
    record. A record that several lines update is judged as they leave it together."""
    found = []
    updated = {}
    for line in lines:
        operation = operations[line - 1]
        if matches(field(operation, 'op'), 'create', True):
            record = records.complete_value(records.get_definition(field(operation, 'type'))['record'], field(operation, 'fields'))
            found += [f"Line {line}: {broken['reason']}" for broken in records.record_rules(r, field(operation, 'type'), record)]
            continue
        key = text_of(field(operation, 'id')).casefold()
        if not truthy(updated.get(key)):
            updated[key] = find_proposed_record(field(operation, 'id'), line, operations)
        record = updated[key]
        for change in changes(record, field(operation, 'fields')):
            records.set_field(record['record'], change['field'], change['new'])
        record['line'] = line
    for record in updated.values():
        found += [f"Line {record['line']}: {broken['reason']}" for broken in records.record_rules(r, record['type'], record['record'])]
    return found


def check_owner(fields):
    """An owner is one person the source names: two people given as alternatives are no owner."""
    owner = field(fields, 'owner')
    if isinstance(owner, str) and re.search(f'{SPACE}(or|ou){SPACE}', owner, re.I):
        return [f"field 'owner' is '{owner}': an owner is one person the source names; when it names none, leave the owner out and keep an open question"]
    return []


def check_page(operation, line, operations):
    """What is wrong with the page a decision names: nothing when it names none, or one of its own."""
    page = wiki.page_of(field(operation, 'fields'))
    if not page:
        return []
    if not wiki.can_be_a_page(page):
        return [f"field 'page' is '{page}': the page of a decision is one of its own in the wiki, 'wiki/<name>.md'"]
    others = [(text_of(field(record, 'id')), record) for record in records.every_record()]
    others += [(f'line {number}', field(other, 'fields')) for number, other in enumerate(operations[:line - 1], 1)]
    same = next((name for name, held in others if wiki.key(wiki.page_of(held)) == wiki.key(page) and name != text_of(field(operation, 'id'))), None)
    return [f"'{page}' is the page of {same}: a decision has its own, and the two link to each other"] if same else []


def messages_asked():
    """The messages the pending proposal asks to keep whole."""
    asked = records.member(read_json(collect.PROPOSAL), 'messages')
    return [message for message in asked if message is not None] if isinstance(asked, list) else asked


def without_copy(value):
    """A record or a source without the copy it names: the PO reads where the original is."""
    if not isinstance(value, dict):
        return value
    return {name: without_copy(held) if name.casefold() == 'source' else held for name, held in value.items() if name.casefold() != 'copy'}


def holds_secret_in(path):
    """Whether a file of the agent holds a password or an access key. One that cannot be read is told by morning."""
    try:
        return path.exists() and copies.holds_secret(read_json(path))
    except (OSError, ValueError):
        return False


def pending_proposal(r):
    """The operations of the pending proposal, validated in full. Any problem refuses the proposal
    whole: the run ends with the reasons and a failure code, and nothing is written."""
    if not collect.PROPOSAL.exists():
        stop('No proposal is pending.')
    reasons = []
    operations = []
    try:
        # A proposal written as a list gives the operations of each of its items, as .operations read
        # it in the register tool in PowerShell (kept, #59).
        operations = [operation for operation in piped(records.member(read_json(collect.PROPOSAL), 'operations')) if operation is not None]
    except (OSError, ValueError):
        reasons.append('The proposal is not valid JSON written as UTF-8.')
    if not reasons:
        reasons += [f'{reason}.' for reason in collect.check_pending_collect(r)]
    if not reasons:
        messages = messages_asked()
        if not truthy(operations) and not collect.pending_collect() and not messages:
            reasons.append('The proposal holds no operation and settles no collect.')
        reasons += [f'{reason}.' for reason in copies.problems(r, messages, operations)]
        # apply saves these files as well, those that their own command refused included.
        reasons += [f'state/{name}.json {copies.A_SECRET}.' for name in ('questions', 'morning', 'steering', 'backlog-changes', 'backlog-alerts', 'backlog-order')
                    if holds_secret_in(WORKSPACE / 'state' / f'{name}.json')]
        if not reasons and collect.pending_collect():
            reasons += [f'{reason}.' for reason in copies.not_named(r, messages, operations)]

    superseded = {}
    for line, operation in enumerate(operations, 1):
        get = lambda name: field(operation, name)
        problems = []
        if not isinstance(get('interpreted'), bool):
            problems.append('the operation must state "interpreted": true when it is interpreted, false when it is a plain fact')
        if matches(get('op'), 'update', True):
            problems += check_update(r, operation, superseded, line, operations)
        elif differs(get('op'), 'create', True):
            problems.append(f"unknown operation '{text_of(get('op'))}'; allowed: create, update")
        elif not is_type(get('type')):
            problems.append(f"unknown record type '{text_of(get('type'))}'")
        elif not isinstance(get('fields'), dict):
            problems.append('the operation gives no fields')
        else:
            record = records.get_definition(get('type'))['record']
            problems += records.check_value(r, record, get('fields'), '')
            subject = field(get('fields'), 'subject')
            if truthy(field(field(record, 'fields'), 'subject')) and isinstance(subject, str) and trim(subject):
                problems += check_subject(subject, line, operations)
            problems += check_superseding(operation, line, superseded)
        if isinstance(get('fields'), dict):
            problems += check_owner(get('fields')) + check_page(operation, line, operations)
        for copy in dict.fromkeys(trim(text_of(field(source, 'copy'))) for source in copies.sources_of(operation)):
            if copy and not copies.is_there(copy):
                problems.append(f"'{copy}' is no message copied among the raw sources")
        if copies.holds_secret(operation):
            problems.append(f'it {copies.A_SECRET}')
        if wiki.holds_remark(operation):
            problems.append('it holds a remark about a person, or its mark, which the register never holds: leave it out')
        reasons += [f'Line {line}: {problem}.' for problem in problems]
    # The error rules of the check guard the door: the result of a proposal breaks none of them.
    if not reasons and truthy(operations):
        reasons += [f'{reason}.' for reason in proposal_result(r, operations, range(1, len(operations) + 1))]
    if reasons:
        stop('Proposal refused. Nothing was written.', *(f'- {reason}' for reason in reasons))
    return operations


# --- Preview --------------------------------------------------------------------------------------

def preview(r):
    """Shows the pending proposal as a numbered table, then what applying it settles of its collect,
    then the validation mode. It writes nothing."""
    assert_register_committed()
    operations = pending_proposal(r)
    rows = []
    for number, operation in enumerate(operations, 1):
        type_name, fields = field(operation, 'type'), field(operation, 'fields')
        if matches(field(operation, 'op'), 'update', True):
            # An update shows the record as it is, then each field that changes.
            found = find_proposed_record(field(operation, 'id'), number, operations)
            type_name, fields = found['type'], found['record']
            details = ([f"record: {text_of(field(operation, 'id'))}"] + [records.format_change(change) for change in changes(found, field(operation, 'fields'))]
                       + [f"source of the change: {format_value(without_copy(field(operation, 'source')))}"])
        else:
            details = []
            if truthy(field(fields, 'supersedes')):
                old = records.find_record(text_of(field(fields, 'supersedes'))) or {}
                details.append(f"supersedes: {text_of(field(fields, 'supersedes'))} ({text_of(old.get('type'))}: {format_value(field(old.get('record'), 'title'))})")
            details.append(records.format_fields(without_copy(fields), ('title', 'subject', 'evidence_level', 'supersedes', 'page')))
        # A line that adds to a watch list says so, and what following a person opens in chat, or a keyword in the documents.
        added = watch_added(operation, operations)
        if added:
            details.append(f"adds to the watch list, which waits for the PO even in apply plain: {', '.join(added)}")
            people = [entry[8:] for entry in added if entry.startswith('people: ')]
            chat = field(r.connections, 'chat')
            if truthy(people) and truthy(chat) and differs(field(chat, 'mode'), 'off', True):
                details.append(f"reads in full the one-to-one chat of the PO with: {', '.join(people)}")
            keywords, documents = [entry[10:] for entry in added if entry.startswith('keywords: ')], field(r.connections, 'documents')
            if keywords and truthy(documents) and differs(field(documents, 'mode'), 'off', True):
                details.append(f"reads each document, private ones included, that holds: {', '.join(keywords)}")
        cells = [str(number), text_of(field(operation, 'op')), text_of(type_name), format_value(field(fields, 'title')), format_value(field(fields, 'subject')),
                 format_value(field(fields, 'evidence_level')), 'yes' if truthy(field(operation, 'interpreted')) else 'no',
                 '; '.join(detail for detail in details if detail)]
        rows.append([cell.replace('|', '\\|') for cell in cells])

    print(f'Pending proposal: {len(operations)} operation(s). Nothing is written until it is applied.')
    print()
    for line in views.write_table(['#', 'Operation', 'Type', 'Title', 'Subject', 'Evidence', 'Interpreted', 'Details'], rows):
        print(line)

    # Under the table, what applying the proposal settles of its collect.
    pending = collect.pending_collect()
    if pending:
        parts = {
            'Notes to file': pending['notes_processed'],
            'Sources read': [f"{text_of(field(read, 'source'))}: {text_of(field(read, 'items'))} item(s), up to {text_of(field(read, 'cutoff'))}{views.format_cap_reached(read)}"
                             for read in pending['sources_read']],
            'Sources not covered': pending['sources_not_covered'],
            'Unclassified items': [f"{format_value(field(item, 'source'))} | {format_value(field(item, 'text'))}" for item in pending['unclassified']],
        }
        print()
        print(f"Collect of {pending['collected_at']}. It is settled when the proposal is applied, whichever lines are kept.")
        for name, value in parts.items():
            print()
            if truthy(value):
                print(f'{name}:')
                for item in piped(value):
                    print(f'- {text_of(item)}')
            else:
                print(f'{name}: none')

        found = copies.read_for_nothing(r, pending, messages_asked() or [], operations)
        if found:
            print()
            copies.say_read_for_nothing(found, 'add it, take what it explains out of `unclassified`, then preview again.')

    # Last, the validation mode of the settings: a routine reads here what waits for the PO.
    print()
    print(f"Validation mode: {text_of(field(r.settings, 'validation_mode'))}.")
