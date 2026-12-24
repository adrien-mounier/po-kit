"""backlog: checks, shows and applies the changes to the tracker the agent proposes, kept in
state/backlog-changes.json, the change proposal, apart from the proposal of the register.

  backlog check          validates the change proposal, lists its changes and names each one whose
                         subject is for some clients and which names another
  backlog show <id>      one change as the exact text before and after, for the PO to review
  backlog apply <id> <code>
                         applies one approved change, once, with the approval code the PO gave
  backlog ready <id> <code>
                         checks what apply checks and does nothing: run before a connector writes
  backlog alerts         checks the backlog alerts, state/backlog-alerts.json, and names the
                         refinement sessions near
  backlog order          writes the order the agent proposes for the top of the backlog as a view
  backlog template [fr]  the ticket template a ticket draft is written from (see below)

The one exception to "the agent modifies nothing in a source": a change creates a ticket or edits
one of its texts (title, description, acceptance criteria), nothing else. A change that would
delete, close, reopen or move a ticket, or touch any other field, refuses the proposal whole.
  { "changes": [ { "id": "1", "kind": "edit", "ticket": "ONB-142", "field": "title",
                   "before": "...", "after": "...", "reason": "...",
                   "source": { "where": "...", "read_on": "2026-03-02" }, "state": "proposed" } ] }
A create names the tracker project of the new ticket in "project", and gives its texts in "after":
  "after": { "title": "...", "description": "...", "acceptance criteria": "..." }
A change may name in "subject" the subject of the register it serves.
The agent moves a change from proposed to accepted (the PO said yes) and to approved (the PO
approved the exact change it showed), or to refused. Only this command sets applied.
backlog show writes in "shown" the fingerprint of the text it printed, and prints its first six
characters as the approval code. The PO approves by giving that code back; apply refuses a change
without it, or whose text is no longer the one shown, so that the PO approves only what they saw.
"""
import hashlib
import os
import re

from booked import kept
import copies
import wiki_folders as wiki
from register import (NEWLINE, SPACE, assert_register_committed, field, matches, ps_equal, ps_format, piped, plain_letters, read_all_text, read_json,
                      same_text, say, stop, text_of, trim, truthy, upper_text, write_json, write_text)
import notes
import records
import views

TICKET_TEXTS = ('title', 'description', 'acceptance criteria')
ORDER = {'type': 'object', 'fields': {'order': {'type': 'list', 'required': True, 'items': {'type': 'object', 'fields': {
    'ticket': {'type': 'text', 'required': True}, 'title': {'type': 'text'}, 'why': {'type': 'text', 'required': True},
    'inferred': {'type': 'boolean'}}}}}}


def change_definition(r):
    text = {'type': 'text'}
    return {'type': 'object', 'fields': {
        'id': {'type': 'text', 'required': True},
        'kind': {'type': 'text', 'required': True, 'allowed': ['create', 'edit']},
        'ticket': text, 'project': text, 'subject': text,
        'field': {'type': 'text', 'allowed': list(TICKET_TEXTS)},
        'before': text,
        'after': {'type': 'any', 'required': True},
        'reason': {'type': 'text', 'required': True},
        'state': {'type': 'text', 'required': True, 'allowed': ['proposed', 'accepted', 'approved', 'applied', 'refused']},
        'shown': text, 'given': text,
        # The source of a change is written as the source of a record.
        'source': field(field(read_json(r.tools / 'definitions' / 'common.json'), 'fields'), 'source'),
    }}


def change_problems(change):
    """What is wrong with one change, beyond its fields: what its kind needs."""
    get = lambda name: field(change, name)
    given = lambda name: get(name) is not None
    found = []
    # The identifier names the change's file in the outbox.
    if isinstance(get('id'), str) and not re.search('^[A-Za-z0-9-]+$', get('id')):
        found.append(f"the identifier '{get('id')}' holds other characters than letters, digits and dashes")
    if isinstance(get('subject'), str) and (records.find_record(get('subject')) or {}).get('type') != 'subject':
        found.append(f"the subject '{get('subject')}' is no subject of the register")
    if get('kind') == 'edit':
        if not (given('ticket') and given('field') and given('before')):
            found.append("an edit names its 'ticket', its 'field' and its text 'before'")
        if given('project'):
            found.append("an edit names no 'project': its ticket has one")
        if not isinstance(get('after'), str):
            found.append("field 'after' of an edit is its new text")
        elif ps_equal(get('after'), get('before'), case=True):
            found.append('the text after is the text before: the change changes nothing')
    if get('kind') == 'create':
        if not given('project'):
            found.append("a create names the tracker 'project' of the new ticket")
        if given('ticket') or given('field') or given('before'):
            found.append("a create names no 'ticket', 'field' or 'before': it gives the texts of the new ticket in 'after'")
        after = get('after')
        if not isinstance(after, dict):
            found.append('field \'after\' of a create holds the texts of the new ticket, as { "title": "..." }')
        else:
            for name, value in after.items():
                if name not in TICKET_TEXTS:
                    found.append(f"field 'after.{name}' is not a text of a ticket: {', '.join(TICKET_TEXTS)}")
                elif not isinstance(value, str):
                    found.append(f"field 'after.{name}' must be text")
            if not trim(text_of(field(after, 'title'))):
                found.append("missing required field 'after.title'")
    return found


def backlog_changes(r, path, definition):
    """The changes of the change proposal, validated in full. Any problem refuses it whole: the run
    ends with the reasons, and nothing is done."""
    if not os.path.exists(path):
        stop('No change proposal: state\\backlog-changes.json does not exist.')
    found, reasons = [], []
    try:
        found = [c for c in piped(records.member(read_json(path), 'changes')) if c is not None]
    except (OSError, ValueError):
        reasons.append('The change proposal is not valid JSON written as UTF-8.')
    seen = []
    for number, change in enumerate(found, 1):
        ident = field(change, 'id')
        if isinstance(change, list):
            # A change that is a list takes the identifier of its one group of fields, as PowerShell
            # read the identifier of each group in it.
            ident = records.member([item for item in change if isinstance(item, dict)], 'id')
            ident = ident[0] if len(ident) == 1 else ident
        name = ident if isinstance(ident, str) and trim(ident) else str(number)
        if not isinstance(change, dict):
            problems = ['a change is a group of fields']
        else:
            problems = records.check_value(r, definition, change, '') + change_problems(change)
            if any(same_text(other, name) for other in seen):
                problems.append(f"the identifier '{name}' is given to another change")
            if wiki.holds_remark(change):
                problems.append('it holds a remark about a person, or its mark, which no ticket shows: leave it out')
            if copies.holds_secret(change):
                problems.append(f'it {copies.A_SECRET}, and one that the ticket holds already is for the PO to take out there')
        seen.append(name)
        reasons += [f'Change {name}: {problem}.' for problem in problems]
    if reasons:
        stop('Change proposal refused. Nothing was done.', *(f'- {reason}' for reason in reasons),
             f"The agent only creates a ticket or edits its text ({', '.join(TICKET_TEXTS)}): deleting, closing, reopening or moving a ticket, "
             "and its status, assignee, estimate, sprint and priority, stay the PO's. Correct the change proposal, then run the command again.")
    return found


def run(r):
    changes_path = r.workspace / 'state' / 'backlog-changes.json'
    definition = change_definition(r)
    words = [word for word in r.arguments if word]
    action = words[0] if words else None

    if action == 'alerts':
        # backlog alerts: checks the backlog alerts of state/backlog-alerts.json (see
        # notes.backlog_alerts) and lists them, then names each refinement session near, whose
        # tickets not ready to list.
        read = notes.backlog_alerts(r)
        if read['problems']:
            stop('Backlog alerts refused: state\\backlog-alerts.json is left off the morning page.', *(f'- {p}' for p in read['problems']),
                 'Correct it, then run backlog alerts again.')
        alerts = read.get('alerts')
        if not truthy(alerts):
            say('No backlog alerts: state\\backlog-alerts.json does not exist.')
        else:
            listed = lambda kind: [alert for alert in piped(field(alerts, kind)) if truthy(alert)]
            get = lambda alert, name: text_of(field(alert, name))
            contradictions, duplicates, not_ready, stale = (listed(kind) for kind in ('contradictions', 'duplicates', 'not_ready', 'stale'))
            say(f'Backlog alerts: {len(contradictions)} contradiction(s), {len(duplicates)} duplicate(s), {len(not_ready)} not ready, {len(stale)} stale; valid.')
            say(*(f"- {get(a, 'ticket')} is open for work {get(a, 'decision')} dropped: {get(a, 'why')}" for a in contradictions))
            say(*(f"- {get(a, 'ticket')} describes the same need as {get(a, 'same_as')}: {get(a, 'why')}" for a in duplicates))
            say(*(f"- {get(a, 'ticket')} is not ready: " + ', '.join(f"waits for {get(a, 'waits_for')}" if lack == 'dependency' else f'no {text_of(lack)}'
                                                                    for lack in piped(field(a, 'missing'))) for a in not_ready))
            say(*(f"- {get(a, 'ticket')} is stale: no update for {records.days_since(r, field(a, 'updated'))} days" for a in stale))
        sessions = notes.refinement_sessions(r)
        say(*(f"Refinement session to prepare: {s['title']} on {s['date']}. List under not_ready the tickets not ready for it." for s in sessions))
        if not sessions:
            say('No refinement session within five working days in the calendar snapshot of today: not_ready stays empty, and the morning page shows none.')
        return

    if action == 'order':
        # The order the agent proposes for the top of the backlog, state/backlog-order.json, written
        # as a view, views/backlog-order.md. It moves nothing in the tracker: reordering is the PO's.
        #   { "order": [ { "ticket": "ONB-160", "title": "...", "why": "... [D-2026-002]" } ] }
        # first the ticket to take first. Each one says why it stands there, citing a record as a view
        # does; "inferred": true marks a reason whose link from the ticket to that record the agent
        # inferred rather than read in the tracker, and the view says so beside it. A record cited
        # missing or superseded, a reason that cites none, a ticket placed twice or more tickets than
        # backlog_top of settings.json (10 when not set) refuses the order whole.
        assert_register_committed()
        order_path = r.workspace / 'state' / 'backlog-order.json'
        if not os.path.exists(order_path):
            stop('No order proposed: state\\backlog-order.json does not exist.')
        try:
            file = read_json(order_path)
        except (OSError, ValueError):
            stop('state\\backlog-order.json cannot be read: it must hold JSON, saved as UTF-8. Nothing was written.')
        top = field(r.settings, 'backlog_top')
        # A whole number as Windows PowerShell read it in 32 bits, above zero.
        top = top if isinstance(top, int) and not isinstance(top, bool) and 0 < top < 2 ** 31 else 10
        tickets = [ticket for ticket in piped(records.member(file, 'order')) if ticket is not None]
        problems = records.check_value(r, ORDER, file, '')
        if not truthy(tickets):
            problems.append('the order holds no ticket')
        if len(tickets) > top:
            problems.append(f'the order holds {len(tickets)} tickets, and the top of the backlog is {top}, as backlog_top in settings.json says')
        placed = []
        for ticket in tickets:
            name = text_of(records.member(ticket, 'ticket'))
            if not views.cited(text_of(records.member(ticket, 'why'))):
                problems.append(f'the reason of ticket {name} cites no record: it cites the subject, the commitment or the decision that places it, as [D-2026-002]')
            if any(same_text(other, name) for other in placed):
                problems.append(f'ticket {name} is placed twice')
            placed.append(name)
        problems += views.check_cited(views.cited('\n'.join(notes.texts(file)))) + notes.check_kept_out(file)
        if problems:
            stop('Order refused: state\\backlog-order.json. Nothing was written; correct it, then run backlog order again.', *(f'- {p}' for p in problems))
        labels = views.get_labels(field(field(r.settings, 'languages'), 'default'))
        words = field(labels, 'backlog_order')
        word = lambda name: text_of(field(words, name))
        rows = []
        for rank, ticket in enumerate(tickets, 1):
            why = text_of(records.member(ticket, 'why')) + (f" ({word('inferred')})" if field(ticket, 'inferred') is True else '')
            rows.append([records.LINE_BREAK.sub(' ', cell).replace('|', '\\|')
                         for cell in (str(rank), text_of(records.member(ticket, 'ticket')), text_of(records.member(ticket, 'title')), why)])
        lines = [f"# {word('title')}", '', *views.stamp(r, labels), '', word('note'), '',
                 *views.write_table([word('rank'), word('ticket'), word('ticket_title'), word('why')], rows)]
        write_text(r.workspace / 'views' / 'backlog-order.md', NEWLINE.join(lines) + NEWLINE)
        say(f"Proposed order written: views/backlog-order.md, {len(tickets)} ticket(s). Nothing was moved in the tracker: reordering the backlog is the PO's, in the tracker.")
        return

    if action not in ('check', 'show', 'apply', 'ready', 'template'):
        stop('backlog takes check, show <id>, ready <id> <code>, apply <id> <code>, order, alerts or template.')

    if action == 'template':
        # The ticket template, for a ticket draft: templates/ticket-<language>.md in the workspace when
        # the organisation has its own, otherwise the kit's, in the default language unless one is
        # given. Each "## <name>" heads one text of a ticket, named as the labels of that language name
        # it; it is printed under the name the text has in "after" of a create change.
        language = words[1] if len(words) > 1 else field(field(r.settings, 'languages'), 'default')
        names = field(field(views.get_labels(language), 'backlog'), 'fields')
        name, whose = f'templates/ticket-{text_of(language)}.md', "the organisation's"
        if not os.path.exists(os.path.join(r.workspace, name)):
            name, whose = f'tools/{name}', "the kit's"
        # Each section under the heading it was last written with, found again whatever the case.
        sections, heading = {}, None
        for line in read_all_text(os.path.join(r.workspace, name)).replace('\r\n', '\n').split('\n'):
            found = re.match(f'^## (.+?){SPACE}*$', line)
            if found:
                heading = found[1]
                sections[heading.casefold()] = (heading, [])
            elif heading is not None:
                sections[heading.casefold()][1].append(line)
        headings = [text_of(field(names, text)) for text in TICKET_TEXTS]
        lacking = [f'## {h}' for h in headings if h.casefold() not in sections]
        other = [f'## {spelt}' for spelt, _ in sections.values() if not any(same_text(h, spelt) for h in headings)]
        if lacking or other:
            stop(*([f"The template {name} lacks the section(s) {', '.join(lacking)}."] if lacking else []),
                 *([f"The template {name} holds the section(s) {', '.join(other)}, which are no text of a ticket."] if other else []),
                 f"Nothing was done. A ticket template holds one section per text of a ticket, headed {', '.join(f'## {h}' for h in headings)}, and no other.")
        say(f'Ticket template: {name}, {whose}.', 'Each text below goes in "after" of a create change, under its name, with its places in braces filled.')
        for text, heading in zip(TICKET_TEXTS, headings):
            say('', f'"{text}":', trim('\n'.join(sections[heading.casefold()][1])))
        return

    changes = backlog_changes(r, changes_path, definition)

    if action == 'check':
        say(f'Change proposal: {len(changes)} change(s), valid.')
        for change in changes:
            get = lambda name: text_of(field(change, name))
            what = f"edit {get('ticket')}, {get('field')}" if field(change, 'kind') == 'edit' else f"create a ticket in {get('project')}"
            say(f"- {get('id')}: {what} ({get('state')})")
        for change in changes:
            own, others = clients_named(r, change)
            if others and field(change, 'state') in ('proposed', 'accepted'):
                say(f"Change {text_of(field(change, 'id'))} is for {', '.join(own)} and names another client, {', '.join(others)}: "
                    'take the name out of its texts, its reason and its source, with all that would identify that client, unless the PO said it stays. '
                    'Tell the PO, in the conversation only, which client the point comes from.')
        return

    ident = words[1] if len(words) == 2 or (action in ('apply', 'ready') and len(words) == 3) else None
    said_done = action == 'apply' and len(words) == 3 and words[2] == 'done'
    # The code as the PO gave it back, spaces around it left out.
    code = trim(words[2]) if len(words) == 3 and not said_done else None
    change = next((c for c in changes if field(c, 'id') == ident), None)
    if not change:
        stop(f"The change proposal holds no change '{text_of(ident)}'. backlog {action} takes the identifier of one change: backlog {action} 1.")

    if action == 'show':
        stands = approved(r, change)
        say(backlog_text(r, change), '', ps_format(text_of(field(backlog_labels(r), 'code')), stands[:6].upper()))
        note_on_change(changes_path, ident, 'shown', stands)
        return

    # --- apply ------------------------------------------------------------------------------------
    # One approved change, once. How depends on the tracker's entry in connections.json:
    # - folder (the scenarios): the change is written as a file of the outbox, outbox/tracker/<id>.md,
    #   never in the tracker, once the field of the ticket as last read, <folder>/<ticket>.txt, is
    #   still the text before of an edit, whole (see ticket_text);
    # - connector with "writes": true: the routine has run backlog ready, then applied it through the
    #   connector; this records it;
    # - otherwise: this prints the text to paste and where it goes, keeps in "given" the fingerprint
    #   of the text it gave, and records nothing. Once the PO says it is done, "backlog apply <id>
    #   done" records it, while the change is still that text.
    # Each change recorded as applied is added to the applied-change log, state/backlog-log.json,
    # which the next apply of the register commits with the rest of the state.
    # ready refuses as apply does, in its own words, and first of all for a tracker the PO has not
    # let the agent write: it never vouches for a write the connections do not allow.
    get = lambda name: field(change, name)
    tracker = field(r.connections, 'tracker')
    writes = matches(field(tracker, 'mode'), 'connector', True) and field(tracker, 'writes') is True
    cannot = 'is not ready to write' if action == 'ready' else 'is not applied'
    if action == 'ready' and not writes:
        stop(f"Change {ident} is not ready to write: the tracker's entry in connections.json does not let the agent write in it; only a connector "
             'entry with "writes": true, which the PO alone sets, does. Nothing was done. Write nothing in the tracker: '
             f'backlog apply {ident} <code> gives the PO the text to paste, or writes it in the outbox.')
    log_path = r.workspace / 'state' / 'backlog-log.json'
    log = [e for e in piped(records.member(read_json(log_path), 'applied')) if e is not None] if os.path.exists(log_path) else []
    done = next((e for e in log if ps_equal(field(e, 'change'), ident, case=True)), None)
    if done is not None:
        stop(f"Change {ident} is applied already, on {text_of(field(done, 'date'))}: a change is applied once. Nothing was done.")
    if get('state') != 'approved':
        stop(f"Change {ident} is {text_of(get('state'))}, not approved: a change is applied only once the PO has approved it as backlog show gives it. Nothing was done.")
    if get('shown') != approved(r, change):
        stop(f'Change {ident} {cannot}: it is not the text backlog show last gave the PO. Nothing was done. '
             f'Show it again with backlog show {ident}, and apply it only once the PO approved that exact text.')
    if said_done:
        if get('given') != get('shown'):
            stop(f"Change {ident} is not recorded: its text to paste was not given with the PO's approval code, or it changed since. "
                 f'Nothing was done. Show the change to the PO again with backlog show {ident}.')
    elif not code:
        stop(f'Change {ident} {cannot}: no approval code. The PO approves a change by answering with the code backlog show printed for it: '
             f'backlog apply {ident} <code>. Nothing was done. Show the change to the PO again with backlog show {ident}.')
    elif upper_text(code) != get('shown')[:6].upper():
        stop(f'Change {ident} {cannot}: the approval code {code} is not the code of its text as it stands. Nothing was done. '
             f'Show the change to the PO again with backlog show {ident}, and apply it only with the code the PO gives back.')
    # ready: every check of apply has passed; nothing is written, so that a connector writes only then.
    if action == 'ready':
        what = (f"ticket {text_of(get('ticket'))}, field {text_of(get('field'))}, the text after" if get('kind') == 'edit'
                else f"a new ticket in project {text_of(get('project'))}, the texts after")
        say(f'Change {ident} may be written through the connector now: {what} and nothing else. Nothing was done. '
            f'Once written, record it: backlog apply {ident} <code>')
        return

    if matches(field(tracker, 'mode'), 'folder', True):
        if get('kind') == 'edit':
            where = text_of(field(tracker, 'folder'))
            shown = f"{where}/{text_of(get('ticket'))}.txt".replace('\\', '/')
            # Either slash parts the path, as on Windows; a forward one is a separator on a Mac too.
            path = shown if rooted(where) else os.path.join(r.workspace, shown.lstrip('/'))
            read = read_all_text(path).replace('\r\n', '\n') if os.path.isfile(path) else None
            if read is None or ticket_text(read, text_of(get('field'))) != trim(get('before').replace('\r\n', '\n')):
                stop(f"Change {ident} is not applied: ticket {text_of(get('ticket'))}, as last read in {shown}, no longer holds its text before. "
                     'Nothing was done. Tell the PO, read the ticket again and propose the change again.')
        outbox = r.workspace / 'outbox' / 'tracker'
        os.makedirs(outbox, exist_ok=True)
        write_text(outbox / f'{ident}.md', backlog_text(r, change) + '\n')
        how = f'outbox/tracker/{ident}.md'
        said = f'Change {ident} applied: written to {how}'
    elif writes:
        how = 'through the connector'
        said = f'Change {ident} recorded as applied through the connector'
    elif said_done:
        how = 'pasted by the PO'
        said = f'Change {ident} recorded as pasted by the PO'
    else:
        # The tracker does not let the agent write: the PO pastes the change.
        labels = backlog_labels(r)
        say(backlog_text(r, change))
        paste = (ps_format(text_of(field(labels, 'paste_edit')), get('ticket'), field(field(labels, 'fields'), text_of(get('field'))))
                 if get('kind') == 'edit' else ps_format(text_of(field(labels, 'paste_create')), get('project')))
        say('', paste, '', 'Not recorded: the tracker does not let the agent write. Give the PO this text to paste, word for word; '
            f'once the PO says it is done, record it: backlog apply {ident} done')
        note_on_change(changes_path, ident, 'given', get('shown'))
        return

    entry = {'date': r.today, 'change': ident, 'kind': get('kind'), 'ticket': get('ticket'), 'project': get('project'), 'field': get('field'),
             'before': get('before'), 'after': get('after'), 'approved_by': 'the PO', 'applied': how}
    write_json(log_path, {**kept(r.workspace, 'backlog-log'), 'applied': log + [entry]})
    file = read_json(changes_path)
    notes.set_field(next(c for c in piped(records.member(file, 'changes')) if field(c, 'id') == ident), 'state', 'applied')
    write_json(changes_path, file)
    say(f'{said}, and logged in state/backlog-log.json. The next apply of the register commits the log.')


def clients_named(r, change):
    """The clients of the subject a change serves, and the other clients of the settings that its new
    text, its reason or its source names. None of either when the subject concerns them all."""
    subject = records.find_record(text_of(field(change, 'subject'))) or {}
    own = [text_of(client) for client in piped(field(field(subject, 'record'), 'clients')) if truthy(client)]
    if not own:
        return [], []
    after = field(change, 'after')
    said = ' '.join(text_of(text) for text in [*(after.values() if isinstance(after, dict) else [after]),
                                               field(change, 'reason'), field(field(change, 'source'), 'where')])
    return own, [client for client in clients_in(r, said) if plain(client) not in map(plain, own)]


def plain(text):
    """The words of a text, whatever their capitals and their accents, as a view for one client is read (views.naming_no_other)."""
    return ' '.join(re.findall(r'[^\W_]+', plain_letters(text_of(text)).replace('\xdf', 'ss').lower()))


def clients_in(r, text):
    """The clients of the settings that a text names.
    ponytail: a client is known by its name as the settings give it, not by a short form or a clue."""
    listed = [text_of(client) for client in views.listed_clients(r) if plain(client)]
    if not listed:
        return []
    # The longest name first: "North Bank" does not also name a client called "North".
    names = '|'.join(re.escape(plain(client)) for client in sorted(listed, key=len, reverse=True))
    found = set(re.findall(rf'(?<!\w)(?:{names})(?!\w)', plain(text)))
    return [client for client in listed if plain(client) in found]


def rooted(path):
    """Whether a path starts at a drive or at the root, as .NET's IsPathRooted says."""
    return bool(os.path.splitdrive(path)[0]) or path.startswith(('\\', '/'))


def ticket_text(read, name):
    """One text of a ticket as its file in the tracker's folder holds it: the title on its line
    "Title:", the description after the first blank line, and the acceptance criteria after the
    line that opens with "Acceptance criteria:", which ends the description. "" when it holds none."""
    head, _, body = read.partition('\n\n')
    description, *criteria = re.split('(?im)^Acceptance criteria:[ \\t]*', body, maxsplit=1)
    # Which text is said whatever the case, as a switch of PowerShell reads it.
    which = name.casefold()
    if which == 'title':
        found = re.search('(?im)^Title:[ \\t]*(.*)$', head)
        text = found[1] if found else ''
    else:
        text = description if which == 'description' else ''.join(criteria) if which == 'acceptance criteria' else ''
    text = trim(text)
    # ponytail: an export that says "none" for no criterion reads as none; other words for it do not.
    return '' if name == 'acceptance criteria' and same_text(text, 'none') else text


def backlog_labels(r):
    return field(views.get_labels(field(field(r.settings, 'languages'), 'default')), 'backlog')


def backlog_text(r, change):
    """One change as the PO reviews it and as the team will see it: its texts exactly, lines kept."""
    labels = backlog_labels(r)
    word = lambda name, *args: ps_format(text_of(field(labels, name)), *args)
    names = field(labels, 'fields')
    get = lambda name: field(change, name)
    edit = get('kind') == 'edit'
    what = word('edit', get('ticket'), field(names, text_of(get('field')))) if edit else word('create', get('project'))
    lines = [f"{word('change', get('id'))}: {what}", word('reason', get('reason')),
             word('source', field(get('source'), 'where'), field(get('source'), 'read_on'))]
    if truthy(get('subject')):
        lines.append(word('subject', get('subject')))
    if edit:
        lines += ['', field(labels, 'before'), get('before'), '', field(labels, 'after'), get('after')]
    else:
        for text in (t for t in TICKET_TEXTS if trim(text_of(field(get('after'), t)))):
            lines += ['', f'{text_of(field(names, text))}:', field(get('after'), text)]
    return '\n'.join(text_of(line) for line in lines)


def fingerprint(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def approved(r, change):
    """The fingerprint a yes stands for: that of the change as backlog show prints it and, once a backup was restored, of when: no yes from before holds."""
    return fingerprint('\n'.join(filter(None, [backlog_text(r, change), kept(r.workspace, 'backlog-log').get('restored_at')])))


def note_on_change(path, ident, name, value):
    """Writes a field on the change of the proposal that carries this identifier, last among its
    fields, in place of one of the same name in any case, and saves the proposal again."""
    file = read_json(path)
    change = next(c for c in piped(records.member(file, 'changes')) if field(c, 'id') == ident)
    for key in [key for key in change if key.casefold() == name.casefold()]:
        del change[key]
    change[name] = value
    write_json(path, file)
