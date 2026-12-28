"""The collect: what a pending proposal says it read, checked and settled by apply, and the batch of
matched metadata a collect opens, which select and selectbatch give.

A proposal that comes from a collect says, beside its operations, what the collect read:
  "collected_at": "2026-03-02T08:30:00+01:00",
  "sources_read": [ { "source": "mail", "cutoff": "2026-03-02T08:12:00+01:00", "items": 14,
                      "cap_reached": true } ],
  "sources_not_covered": [ "tracker" ],
  "notes_processed": [ "steering committee.md" ],
  "unclassified": [ { "source": "mail from the tech lead, 2026-02-27", "text": "..." } ]
collected_at is the time of the collect, required as soon as one of the others is given. A cutoff
is how far a source was read, and cap_reached, which may be left out, is true when the collect
stopped there at the per-source cap of the settings, with more to read. A source is named as in
connections.json. A note is named by its file name in the inbox. A proposal may hold a collect and
no operation. A source with scoped watches is read scope by scope, one per entry of a watch list,
as readiness refresh plans them: its reads are scope_reads, each from its own cutoff. The messages it
asks to keep whole, "messages", are copies.py's.

apply settles the collect, whichever lines are kept. It does so once: the lines that "apply plain"
leaves pending are a proposal that no longer holds a collect. To settle it:
- the notes processed are filed with the raw sources of the wiki, as raw/2026-03-02-steering-committee.md:
  see filed_name. No note is ever deleted or replaced. While the folder raw is the PO's own, they
  move to inbox/done/yyyy-mm, the month of the run, where they all went before the wiki.
- state/last-collect.json, the collect state, says how far each source was read:
    { "collected_at": "2026-03-02T08:30:00+01:00",
      "sources": { "mail": { "cutoff": "2026-03-02T08:12:00+01:00", "items": 14,
                             "collected_at": "2026-03-02T08:30:00+01:00", "cap_reached": true } },
      "not_covered": [ "tracker" ] }
  collected_at and not_covered are those of the last collect. A source keeps its entry, with the
  time of the collect that read it, until a later collect reads it again. A scope read moves the
  scope's own cutoff in state/source-readiness.json.
- state/unclassified.md gains one line per unclassified item:
    - 2026-03-02 | mail from the tech lead, 2026-02-27 | ...
  the date it was collected, its source, its text. The PO edits this list by hand.

A command imports it after register: import collect. Standard library only.
"""
import os
import posixpath
import re

import apply_journal
import wiki_folders as wiki
from register import (NEWLINE, SPACE, WORKSPACE, assign, compare, differs, each, field, group_object, holds, is_iso_date, matches, piped, ps_json,
                      read_all_text, read_json, sort_object, stop, text_of, trim, truthy, unique, write_json)
from source_readiness import A_COLLECT, COLLECTED
import copies
import records
import views

PROPOSAL = WORKSPACE / 'state' / 'proposal.json'
UNREADABLE = 'state/proposal.json cannot be read, and may hold lines that wait for the PO: correct it first.'

COLLECT_DEFINITION = {'type': 'object', 'fields': {
    'collected_at': {'type': 'timestamp'},
    'sources_read': {'type': 'list', 'items': {'type': 'object', 'fields': {
        'source': {'type': 'text', 'required': True},
        'cutoff': {'type': 'timestamp', 'required': True},
        'items': {'type': 'integer', 'required': True},
        'cap_reached': {'type': 'boolean', 'default': False},
        'cursor_ids': {'type': 'list', 'items': {'type': 'text'}}}}},
    'sources_not_covered': {'type': 'list', 'items': {'type': 'text'}},
    'scope_reads': {'type': 'list', 'items': {'type': 'object', 'fields': {
        'source': {'type': 'text', 'required': True},
        'scope': {'type': 'text', 'required': True},
        'generation': {'type': 'text', 'required': True},
        'cutoff': {'type': 'timestamp', 'required': True},
        'items': {'type': 'integer', 'required': True},
        'cap_reached': {'type': 'boolean', 'default': False},
        'cursor_ids': {'type': 'list', 'items': {'type': 'text'}},
        'processed_ids': {'type': 'list', 'required': True, 'items': {'type': 'text'}}}}},
    'notes_processed': {'type': 'list', 'items': {'type': 'text'}},
    'unclassified': {'type': 'list', 'items': {'type': 'object', 'fields': {
        'source': {'type': 'text', 'required': True},
        'text': {'type': 'text', 'required': True}}}},
}}


class Refused(Exception):
    """A scope that cannot be read: its message says why."""


def per_source_cap(given):
    """The most items a collect opens per source: the cap of the settings, or 50."""
    return records.to_int(given) if compare(given, 0) > 0 else 50


def active_scopes(state, source):
    """The active scopes of a source in the source set-up."""
    scopes = field(state, 'scopes')
    return [scope for scope in (scopes.values() if isinstance(scopes, dict) else ())
            if truthy(field(scope, 'active')) and matches(field(scope, 'source'), source, True)]


def moment(text):
    """The instant a text states, in ticks, or None when it is no timestamp."""
    return views.ticks(text)


# --- The collect of the pending proposal ----------------------------------------------------------

def pending_collect():
    """What the pending proposal says of its collect, every part present. None when the proposal
    comes from no collect."""
    proposal = read_json(PROPOSAL)
    if isinstance(proposal, dict) and trim(text_of(field(proposal, 'collected_at'))):
        return records.complete_value(COLLECT_DEFINITION, proposal)
    return None


def check_pending_collect(r):
    """What is wrong with what the pending proposal says of its collect: one reason per problem."""
    proposal = read_json(PROPOSAL)
    if not isinstance(proposal, dict):
        return []
    collect = {name: value for name, value in proposal.items() if name.casefold() not in ('operations', 'messages', 'left_out')}
    found = records.check_value(r, COLLECT_DEFINITION, collect, '')
    parts = [name for name in collect if name.casefold() != 'collected_at' and field(COLLECT_DEFINITION['fields'], name) is not None]
    if parts and not trim(text_of(field(collect, 'collected_at'))):
        found.append("missing required field 'collected_at'")
    # The collect state is kept per source: a source under another name would lose its cutoff.
    declared = list(r.connections) if isinstance(r.connections, dict) else []
    named = [source for part in ('sources_read', 'scope_reads') for read in piped(field(collect, part)) for source in piped(field(read, 'source'))]
    named += piped(field(collect, 'sources_not_covered'))
    for source in named:
        if isinstance(source, str) and source not in declared:
            found.append(f"source '{source}' is not declared in connections.json, which declares: {', '.join(declared)}")
    for name, group in group_object(each(field(collect, 'sources_read')), lambda read: field(read, 'source')):
        if len(group) > 1:
            found.append(f"source '{name}' occurs more than once in sources_read")
    found += check_scope_collect(r, collect)
    if not found:
        found += not_covered_but_read(collect)
    if wiki.holds_remark(collect):
        found.append('it holds a remark about a person, or its mark: leave it out')
    if copies.holds_secret(field(collect, 'unclassified')):
        found.append(f"an item of 'unclassified' {copies.A_SECRET}")
    notes = field(collect, 'notes_processed')
    if isinstance(notes, list):
        # A note is a file of the inbox itself: a name that is a path would reach outside it.
        for note in notes:
            if isinstance(note, str) and (re.search(r'[\\/:]', note) or not os.path.isfile(os.path.join(WORKSPACE, 'inbox', note))):
                found.append(f"the note '{note}' is not in the inbox")
    return found


def not_covered_but_read(collect):
    """The sources a collect says it did not cover while a receipt counts items of them: settled, an item that was never opened
    would count as read and never be offered again (#176)."""
    return [f"'{source}' is in sources_not_covered, and a receipt counts items of it as read: take out of '{part}' each receipt whose items you did not open, "
            f"for the next collect to offer them again, and when one stays, take '{source}' out of sources_not_covered"
            for source in dict.fromkeys(map(text_of, each(field(collect, 'sources_not_covered')))) for part in ('sources_read', 'scope_reads')
            if any(matches(field(read, 'source'), source, True) and compare(field(read, 'items'), 0) > 0 for read in each(field(collect, part)))]


def check_scope_collect(r, collect):
    """What is wrong with the scope reads of a collect: each scope ready, read forward from its own
    cutoff, of its current generation, its items its distinct identifiers; one receipt per scope,
    and no more items per source than the cap. A source with scoped watches has no global read."""
    found = []
    reads = each(field(collect, 'scope_reads'))
    for read in reads:
        try:
            scope = ready_scope(r, field(read, 'source'), field(read, 'scope'))
        except Refused as refused:
            found.append(str(refused))
            continue
        minimum = moment(field(scope, 'cutoff') if truthy(field(scope, 'cutoff')) else field(scope, 'from'))
        cutoff = moment(field(read, 'cutoff'))
        if cutoff is None or compare(cutoff, minimum) < 0 or compare(cutoff, moment(field(collect, 'collected_at'))) > 0:
            found.append('A scope receipt moves backwards or beyond its collection cutoff.')
        if differs(field(scope, 'generation'), field(read, 'generation'), True):
            found.append('The receipt belongs to an obsolete watch-entry generation.')
        ids = piped(field(read, 'processed_ids'))
        if differs(len(ids), field(read, 'items')) or differs(len(unique(ids)), field(read, 'items')):
            found.append('Scope items must equal distinct processed native version IDs.')
    for name, group in group_object(reads, lambda read: field(read, 'scope')):
        if len(group) > 1:
            found.append(f"scope '{name}' has duplicate collection receipts")
    cap = per_source_cap(field(r.settings, 'per_source_cap'))
    for name, group in group_object(reads, lambda read: field(read, 'source')):
        # Measure-Object adds them up as doubles.
        if sum(float(field(read, 'items') or 0) for read in group) > cap:
            found.append(f"Source '{name}' exceeds its per-source body cap across watch scopes.")
    state = views.source_readiness()
    for read in each(field(collect, 'sources_read')):
        if active_scopes(state, field(read, 'source')):
            found.append(f"Source '{text_of(field(read, 'source'))}' has scoped watches; settle scope_reads instead of advancing a global cursor.")
    return found


def filed_name(note, today):
    """The name a note gets among the raw sources: its date, then the name the PO gave it, without the
    spaces and the signs that break a link. Its date is the one its name gives, unless it is still to
    come and so what the note is about; otherwise the day it is filed."""
    stem, extension = re.fullmatch(r'(?s)(.*?)(\.\w{1,5})?', note).groups('')
    dated = next((found for found in re.findall(r'(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)', stem) if is_iso_date(found) and found <= today), None)
    if dated:
        stem = stem.replace(dated, ' ', 1)
    return '-'.join(part for part in (dated or today, wiki.plain_name(stem)) if part) + extension


def place_of_notes(r):
    """The folder the notes are filed in: raw, made when the workspace lacks it, or the folder they went
    to before the wiki while raw, or wiki, is the PO's own."""
    if not wiki.is_kits(WORKSPACE, 'raw'):
        made, _ = wiki.give_folders(WORKSPACE)
        if made:
            wiki.commit('Make the folders of the wiki', wiki.starting_files(made))
    return 'raw' if wiki.is_kits(WORKSPACE, 'raw') else f'inbox/done/{r.today[:7]}'


def save_collect(r):
    """Settles the collect of the pending proposal, and says what it did, one line per thing:
    nothing when the proposal comes from no collect. r.filed_notes keeps where each note filed by
    this run was in the inbox and where it is now: apply puts the notes back when the run fails."""
    r.filed_notes = {}
    collect = pending_collect()
    if not collect:
        return []
    state_path = WORKSPACE / 'state' / 'last-collect.json'
    state = {'collected_at': collect['collected_at'], 'sources': {}, 'not_covered': collect['sources_not_covered']}
    if state_path.exists():
        sources = field(read_json(state_path), 'sources')
        state['sources'].update(sources if isinstance(sources, dict) else {})
    said = [f"settle the collect of {collect['collected_at']}"]

    inbox = os.path.join(WORKSPACE, 'inbox')
    notes = sort_object(collect['notes_processed'], lambda note: note)
    place = place_of_notes(r) if notes else ''
    done = os.path.join(WORKSPACE, *place.split('/'))
    os.makedirs(done, exist_ok=True)
    taken = wiki.names_taken(place) if notes else set()
    for at, note in enumerate(notes):
        # Sort-Object -Unique: a note listed twice, whatever the case, is filed once.
        if at and compare(note, notes[at - 1]) == 0:
            continue
        # A note already filed under the same name stays: the new one is filed beside it.
        name = posixpath.basename(wiki.free_name(f"{place}/{filed_name(note, r.today) if place == 'raw' else note}", taken))
        original = os.path.abspath(os.path.join(inbox, note))
        archived = os.path.abspath(os.path.join(done, name))
        scope = os.path.abspath(WORKSPACE).rstrip('\\') + os.sep
        if not original.upper().startswith(scope.upper()) or not archived.upper().startswith(scope.upper()):
            stop('A note archive path is outside the workspace.')
        try:
            # Never over a note already there, as File.Move.
            if os.path.exists(archived):
                raise FileExistsError(183, 'Cannot create a file when that file already exists.')
            r.filed_notes[original.casefold()] = (original, archived)
            say_what_is_placed(r)
            os.rename(original, archived)
        except OSError as failed:
            # All the notes or none: the notes are filed before anything else is written, and apply
            # puts those already filed back in the inbox, so that it can simply be run again.
            stop(f"The note '{note}' could not be filed, so nothing was written: {move_failure(failed, original)} "
                 'Close it if it is open in another program, then apply again.')
        said.append(f'file note {note} as {place}/{name}' + ('' if place == 'raw' else ', as the wiki waits: wiki check says why'))

    for read in collect['sources_read']:
        prior = field(state['sources'], read['source'])
        cursor = piped(read['cursor_ids'])
        if truthy(prior) and moment(field(prior, 'cutoff')) == moment(read['cutoff']):
            cursor = piped(field(prior, 'cursor_ids')) + cursor
        put(state['sources'], read['source'], {'cutoff': read['cutoff'], 'items': read['items'], 'collected_at': collect['collected_at'],
                                               'cap_reached': read['cap_reached'], 'cursor_ids': unique(c for c in cursor if truthy(c))})
        said.append(f"read {text_of(read['source'])} up to {read['cutoff']}: {text_of(read['items'])} item(s){views.format_cap_reached(read)}")
    write_json(state_path, state)
    said += save_scope_collect(r, collect)
    planned = views.source_readiness()
    if truthy(field(planned, 'searches')):
        assign(field(planned, 'searches'), 'saved', True)
        write_json(WORKSPACE / 'state' / 'source-readiness.json', planned)
    if truthy(state['not_covered']):
        said.append(f"not covered: {', '.join(text_of(source) for source in each(state['not_covered']))}")

    if truthy(collect['unclassified']):
        # The list is added to and never rewritten, so that what the PO wrote in it stays as it is.
        listed = WORKSPACE / 'state' / 'unclassified.md'
        items = []
        for item in collect['unclassified']:
            reference = resolve_archived_source_path(r, text_of(field(item, 'source')))
            items.append(f"- {collect['collected_at'][:10]} | {trim(re.sub(SPACE + '+', ' ', reference))} | {trim(re.sub(SPACE + '+', ' ', text_of(field(item, 'text'))))}")
        text = NEWLINE.join(items) + NEWLINE
        held = read_all_text(listed) if listed.exists() else ''
        if held and not held.endswith('\n'):
            text = NEWLINE + text
        with open(listed, 'ab') as appended:
            appended.write(text.encode('utf-8'))
        said.append(f'add {len(items)} unclassified item(s)')
    return said


def say_what_is_placed(r):
    """Writes down which notes and copies this run puts in place, before it does: a run that is killed is undone from there."""
    apply_journal.will_place(WORKSPACE, list(r.filed_notes.values()), r.copied)


def put(group, name, value):
    """Sets an entry of a group the register tool keeps, whatever the case of its name: added when
    the group has none."""
    for key in group:
        if key.casefold() == text_of(name).casefold():
            group[key] = value
            return
    group[text_of(name)] = value


def add_member(group, name, value):
    """Sets a field as Add-Member -Force set it: the field of that name in any case goes, and the new
    one comes last."""
    for key in [key for key in group if key.casefold() == name.casefold()]:
        del group[key]
    group[name] = value


def move_failure(failed, original):
    """Why a note could not be moved, as .NET said it."""
    # ponytail: the failures a note meets; any other is said as Windows says it.
    code = getattr(failed, 'winerror', None) or failed.errno
    if code == 2:
        return f"Could not find file '{original}'."
    return {3: 'Could not find a part of the path.', 5: 'Access to the path is denied.',
            32: 'The process cannot access the file because it is being used by another process.',
            183: 'Cannot create a file when that file already exists.'}.get(code, failed.strerror)


def save_scope_collect(r, collect):
    """Moves each scope read forward in the source set-up, state/source-readiness.json, and keeps the
    identifiers it processed: one line per scope read."""
    if not truthy(collect['scope_reads']):
        return []
    state = views.source_readiness()
    if not truthy(field(state, 'processed_ids')):
        if any(key.casefold() == 'processed_ids' for key in state):
            raise RuntimeError('Cannot add a member with the name "processed_ids" because a member with that name already exists.')
        state['processed_ids'] = {}
    said = []
    for read in collect['scope_reads']:
        scope = field(field(state, 'scopes'), text_of(read['scope']))
        assign(scope, 'cutoff', read['cutoff'])
        assign(scope, 'cursor_ids', piped(read['cursor_ids']))
        assign(scope, 'complete', not truthy(read['cap_reached']))
        add_member(scope, 'items', read['items'])
        add_member(scope, 'collected_at', collect['collected_at'])
        key = f"{text_of(read['source'])}@{text_of(field(scope, 'identity'))}"
        ids = piped(field(field(state, 'processed_ids'), key)) + piped(read['processed_ids'])
        add_member(field(state, 'processed_ids'), key, unique(i for i in ids if truthy(i)))
        said.append(f"read {text_of(read['source'])} scope {text_of(read['scope'])} up to {read['cutoff']}: {text_of(read['items'])} item(s){views.format_cap_reached(read)}")
    write_json(WORKSPACE / 'state' / 'source-readiness.json', state)
    return said


# --- Where a note filed by this run now is --------------------------------------------------------

def from_workspace(path):
    return path[len(str(WORKSPACE)) + 1:].replace('\\', '/')


def raw_sources_filed(r):
    """The notes this run filed with the raw sources, by their path from the workspace."""
    return [path for path in (from_workspace(archived) for _, archived in r.filed_notes.values()) if path.startswith('raw/')]


def resolve_archived_source_path(r, where):
    """The path a source names, moved to where this run filed its note when it names a note of the
    inbox; as given otherwise."""
    # Either slash parts the path, as on Windows; a forward one is a separator on a Mac too.
    path = where.replace('\\', '/')
    if path.upper().startswith('INBOX/'):
        original = os.path.abspath(os.path.join(WORKSPACE, path))
        filed = getattr(r, 'filed_notes', {}).get(original.casefold())
        if filed:
            return from_workspace(filed[1])
    return where


def set_archived_source_paths(r, operations):
    """The same evidence at the path its note now has, in every line, pending ones included."""
    for operation in operations:
        for source in (field(operation, 'source'), field(field(operation, 'fields'), 'source')):
            if source is not None:
                assign(source, 'where', resolve_archived_source_path(r, text_of(field(source, 'where'))))


def set_archived_suggestion_paths(r):
    """The suggestions of the source set-up, which cite their evidence, at the path its note now has."""
    state = views.source_readiness()
    if not truthy(state):
        return
    suggestions = field(state, 'suggestions')
    for item in suggestions.values() if isinstance(suggestions, dict) else ():
        source = field(item, 'source')
        if truthy(field(source, 'where')):
            assign(source, 'where', resolve_archived_source_path(r, text_of(field(source, 'where'))))
    write_json(WORKSPACE / 'state' / 'source-readiness.json', state)


# --- The batch a collect opens --------------------------------------------------------------------
# A collect opens the bodies of what a search matched, never more than the cap of the settings per
# source, oldest first, from where the last read stopped: select gives that batch from the matched
# metadata (an id and a time, when, each), and the receipt to put in the proposal.

def ready_scope(r, source, identifier):
    """An active scope of the source set-up whose searches are proven for its connection as it is
    now; Refused says why a scope is not."""
    source, identifier = text_of(source), text_of(identifier)
    state = views.source_readiness()
    scope = field(field(state, 'scopes'), identifier)
    if not truthy(scope) or not truthy(field(scope, 'active')) or differs(field(scope, 'source'), source, True):
        raise Refused('This source scope is absent or no longer active; run readiness refresh.')
    connection = saved_connection(r, source, state)
    given = field(r.connections, source)
    # A folder of exported files is searched by the kit itself, matched files only: nothing to prove.
    needs = [] if matches(field(given, 'mode'), 'folder', True) else piped(field(scope, 'capability')) + (['tracker_updates'] if source == 'tracker' else [])
    for capability in needs:
        proof = field(field(connection, 'capabilities'), text_of(capability))
        if differs(field(proof, 'status'), 'supported', True) or differs(field(proof, 'identity'), field(scope, 'identity'), True):
            raise Refused(f"Search '{text_of(capability)}' has no current supported capability proof; keep this scope skipped.")
    return scope


def saved_connection(r, source, state):
    """The connection of a source as the source set-up saved it; Refused when connections.json no
    longer gives it so."""
    connection = field(field(state, 'connections'), source)
    given = field(r.connections, source)
    current = {name: value for name, value in (given.items() if isinstance(given, dict) else ()) if name != 'verified'}
    if isinstance(given, str):
        # A connection written as a text has the one property PowerShell gave a text, its length in
        # UTF-16 units, so the read is refused as changed (kept from the register tool in PowerShell, #59).
        # ponytail: a connection written as a list had the properties of an array; not copied.
        current = {'Length': len(given.encode('utf-16-le')) // 2}
    if ps_json(current, True) != ps_json(field(connection, 'configuration'), True):
        raise Refused('Connection configuration changed; run readiness refresh and retest the required searches.')
    return connection


def batch(r, candidates, cutoff, seen, refusal, cap_given, more=lambda item: None):
    """The candidates to open, oldest first, up to the cap: those since the cutoff and up to now, but
    those already seen; how far they reach and the identifiers read at that moment or since. They reach no further
    than when the plan of the searches was asked: a search made then does not hold what changed after it."""
    now = moment(r.now)
    searched = searched_from(r, cutoff)
    ids = set()
    valid = []
    for item in piped(candidates):
        identifier = text_of(field(item, 'id'))
        when = moment(field(item, 'when'))
        if not trim(identifier) or when is None or identifier in ids:
            stop(refusal)
        ids.add(identifier)
        more(item)
        if compare(when, cutoff) >= 0 and compare(when, now) <= 0 and not seen(identifier, when):
            valid.append(item)
    cap = per_source_cap(cap_given)
    selected = sort_object(valid, lambda item: moment(field(item, 'when')), lambda item: field(item, 'id'))[:cap]
    capped = len(valid) > cap
    reached = (text_of(field(selected[-1], 'when')) if selected else '') if capped else searched
    if capped and selected and compare(moment(reached), moment(searched)) > 0:
        reached = searched
    boundary = moment(reached)
    cursor = [text_of(field(item, 'id')) for item in selected if boundary is not None and compare(moment(field(item, 'when')), boundary) >= 0]
    return selected, capped, reached, boundary, cursor


def apart_from_waiting(source, scope, selected):
    """The selected items to open, and where those stand that the pending proposal, not settled yet, has read already and holds
    a line of: opened again, one would give that line twice (#175). They stay in the receipt, which settles them with it."""
    try:
        pending = pending_collect() if PROPOSAL.exists() else None
        operations = each(field(read_json(PROPOSAL), 'operations')) if pending else []
    except ValueError as error:
        stop(f'{UNREADABLE} {error}')
    receipts = [read for read in (pending['scope_reads'] if scope else pending['sources_read']) if matches(field(read, 'source'), source, True)
                and (not scope or matches(field(read, 'scope'), scope, True))] if pending else []
    reached = moment(field(receipts[0], 'cutoff')) if receipts else None
    if reached is None:
        return selected, {}
    held = {copies.place(field(of, 'where')) for operation in operations for of in copies.sources_of(operation)}
    waiting = [item for item in selected if copies.place(field(item, 'where')) in held and compare(moment(field(item, 'when')), reached) <= 0]
    return [item for item in selected if item not in waiting], {'already_waiting': [text_of(field(item, 'where')) for item in waiting]} if waiting else {}


def searched_from(r, cutoff):
    """When the searches of this collect began, as readiness refresh or the review wrote it: now, when neither did, and never before the cutoff."""
    begun = text_of(field(field(views.source_readiness(), 'searches'), 'from'))
    longest = int(A_COLLECT.total_seconds()) * 10_000_000
    return begun if begun and max(cutoff, moment(r.now) - longest) <= moment(begun) <= moment(r.now) else r.now


MATCHES = 'The file is an array: [ { "id": "<item>@<time of this version>", "when": "<that time, with its offset>", "where": "<its path or reference>", "scope": "<scope id>" } ].'


def select_scope_batch(r, source, identifier, candidates):
    """The batch of one scope of the source set-up, from the scope's own cutoff, and its receipt."""
    try:
        scope = ready_scope(r, source, identifier)
    except Refused as refused:
        stop(str(refused))
    state = views.source_readiness()
    cutoff = moment(field(scope, 'cutoff') if truthy(field(scope, 'cutoff')) else field(scope, 'from'))
    key = f"{source}@{text_of(field(scope, 'identity'))}"
    seen = {text_of(i) for i in piped(field(field(state, 'processed_ids'), key)) if truthy(i)}
    boundary_ids = piped(field(scope, 'cursor_ids'))

    def item_of_scope(item):
        if differs(field(item, 'scope'), identifier, True):
            stop(f'Every matched metadata item must name this exact scope; search only its watch entry. {MATCHES}')
        if not text_of(field(item, 'where')).strip():
            stop(f'A match says where it is, for its record to name it. {MATCHES}')
    selected, capped, reached, boundary, cursor = batch(
        r, candidates, cutoff, lambda i, when: i in seen or (when == cutoff and holds(boundary_ids, i, True)),
        f'Scoped selection needs distinct native version IDs and timestamps with offset. {MATCHES}',
        field(r.settings, 'per_source_cap'), item_of_scope)
    if cutoff == boundary:
        cursor = piped(field(scope, 'cursor_ids')) + cursor
    to_open, waiting = apart_from_waiting(source, identifier, selected)
    return {'selected': to_open, **waiting,
            'scope_read': {'source': source, 'scope': identifier, 'generation': field(scope, 'generation'), 'cutoff': reached,
                           'items': len(selected), 'cap_reached': capped, 'cursor_ids': unique(c for c in cursor if truthy(c)),
                           'processed_ids': [text_of(field(item, 'id')) for item in selected]}}


def select_collection_batch(r, source, candidates):
    """The batch of a source without scoped watches, from the cutoff of its last collect, or seven
    days back, and its receipt."""
    if source == 'documents':
        stop('Documents are read by the keywords of the watch lists alone: give the scope-id that readiness refresh prints for one.')
    if source not in COLLECTED:
        stop(f"select takes {', '.join(COLLECTED[:-1])} or {COLLECTED[-1]}, and a JSON file of matched metadata.")
    # Once saved, the source set-up matches the connections before a source is read whole: a source
    # turned on since may have watch lists, to read scope by scope once the set-up is refreshed (#110).
    state = views.source_readiness()
    if state is not None:
        try:
            saved_connection(r, source, state)
        except Refused as refused:
            stop(str(refused))
    path = WORKSPACE / 'state' / 'last-collect.json'
    prior = field(field(read_json(path), 'sources'), source) if path.exists() else None
    cutoff = moment(field(prior, 'cutoff')) if truthy(field(prior, 'cutoff')) else moment(r.now) - 7 * 864_000_000_000
    seen = {text_of(i) for i in piped(field(prior, 'cursor_ids')) if truthy(i)}
    selected, capped, reached, boundary, cursor = batch(
        r, candidates, cutoff, lambda i, when: i in seen,
        'Each candidate needs a distinct stable id and a timestamp with offset in when. Only matched metadata belongs in this file.',
        field(r.settings, 'per_source_cap'))
    if cutoff == boundary:
        cursor = piped(field(prior, 'cursor_ids')) + cursor
    to_open, waiting = apart_from_waiting(source, None, selected)
    return {'selected': to_open, **waiting,
            'sources_read': {'source': source, 'cutoff': reached, 'items': len(selected), 'cap_reached': capped,
                             'cursor_ids': unique(c for c in cursor if truthy(c))}}
