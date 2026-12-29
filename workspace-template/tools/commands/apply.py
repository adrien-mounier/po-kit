"""apply: validates the pending proposal again, settles its collect, writes its records, regenerates
the portfolio view, runs the check, commits and pushes to the backup. The commit also saves the weekly
syntheses stored since the last apply, and the messages the proposal asks to keep whole: see copies.py.

    apply          every line of the proposal
    apply 1 3      lines 1 and 3 only, numbered as preview shows them; the others are dropped
    apply none     no line: every line is dropped
    apply plain    the plain facts only: the lines that wait for the PO (proposal.waiting_lines) stay
                   pending, as a proposal of their own, and are shown
    apply preserve 2 4
                   lines 2 and 4 only: the others stay pending, numbered again, with their references
                   still right; a collect pending with them stays pending, unsettled
    apply preserve settle 2 4
                   the same, and the whole collect is settled: only once every part of it was
                   processed and the PO authorised it
"""
import os
import re
import subprocess
import sys

from register import (IDENTIFIER_LENGTH, SPACE, WORKSPACE, Stop, assert_register_committed, assign, committer_known, field, git, holds, matches, piped, plain_letters,
                      ps_number, read_json, stop, text_lines, text_of, truthy, write_host, write_json)
import apply_journal
import collect
import wiki_folders as wiki
import copies
from machine import insisting, remove
from operation_lock import follow_parent
import proposal
import records
import views
import waiting as waits


def new_identifier(title, folder):
    """A readable slug of the title, made distinct from the records already filed."""
    # A capital left there (the I of a dotted I) stays, as the shell kept a letter whatever its case.
    slug = re.sub('[^a-zA-Z0-9]+', '-', plain_letters(title)).strip('-')[:IDENTIFIER_LENGTH].strip('-')
    slug = slug or 'subject'
    identifier, n = slug, 2
    while os.path.exists(os.path.join(folder, f'{identifier}.json')):
        identifier, n = f'{slug}-{n}', n + 1
    return identifier


def int_parse(text):
    """A whole number as [int]::TryParse reads it, or None."""
    match = re.fullmatch('[\t\n\v\f\r ]*([+-]?[0-9]+)[\t\n\v\f\r ]*', text)
    return int(match[1]) if match and -2 ** 31 <= int(match[1]) < 2 ** 31 else None


def new_numbered_identifier(r, prefix, folder):
    """The prefix, the year recorded and a number: one more than the highest already filed for that
    year, so that a number is never taken twice. Records are never deleted, so the files hold every
    number taken and no counter is kept."""
    start = f'{prefix}-{r.today[:4]}-'
    highest = 0
    for entry in os.scandir(folder):
        name = entry.name
        # The files Get-ChildItem listed for "<start>*.json": hidden and system ones left out.
        if (entry.is_file() and not getattr(entry.stat(), 'st_file_attributes', 0) & 6
                and name.upper().startswith(start.upper()) and name.upper().endswith('.JSON')):
            number = int_parse(name[len(start):-5])
            if number is not None and number > highest:
                highest = number
    return f'{start}{highest + 1:03d}'


def update_record(r, found, fields, source):
    """Rewrites a record found by records.find_record with the fields that change. Each one adds an
    entry to the history of the record, and the date updated moves."""
    record = found['record']
    for change in proposal.changes(found, fields):
        entry = {'date': r.today, 'field': change['field'], 'previous': change['previous'], 'new': change['new'], 'source': source}
        assign(record, 'history', piped(field(record, 'history')) + [entry])
        records.set_field(record, change['field'], change['new'])
    assign(record, 'date_updated', r.today)
    write_json(found['path'], record)


def assert_committer_known():
    """apply ends with a commit, and git refuses to commit when it does not know who commits: asked
    here, before anything is written."""
    # ponytail: the committer alone is asked. git takes the author from the same two settings, unless
    # a machine sets the two apart.
    if not committer_known(WORKSPACE):
        stop('git does not know who commits on this machine, and apply saves the register with a commit. Nothing was done.',
             'Tell git once, with your own name and address, then apply again:',
             '  git config --global user.name "Your Name"', '  git config --global user.email "you@example.com"')


def push_to_backup(today):
    """Pushes the last commit to the PO's backup: every remote of the workspace. The commit is what
    saves the register, so a push that fails is a warning and never a failed run."""
    # Nobody may be there to answer: git and its credential manager must not ask for a password, in
    # the terminal or in a window. A push that cannot authenticate then fails, which is the warning.
    os.environ['GIT_TERMINAL_PROMPT'] = '0'
    os.environ['GCM_INTERACTIVE'] = 'never'
    remotes = git('remote')
    if not remotes:
        print('Not pushed: the workspace has no remote.')
        return
    from commands import backup
    if any(map(backup.untold_test(today), backup.history_files())):
        print(f'Not pushed: the history holds messages copied in {backup.MESSAGES}, and a backup holds them only from the day after the PO is told so. '
              'When they are here with you, run installquestions: it gives the words that tell them, unless they were.')
        return
    for remote in remotes:
        pushed = subprocess.run(['git', '-C', str(WORKSPACE), 'push', remote, 'HEAD'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if not pushed.returncode:
            print(f"Pushed to '{remote}'.")
            continue
        print(f"Warning: the push to '{remote}' failed, so this backup is behind the workspace. The commit is saved in the workspace; "
              'the next apply pushes again. git said:')
        for line in text_lines(pushed.stdout.decode('utf-8', 'replace')):
            if line:
                print(f'  {line}')


def line_index(line):
    """Where a line kept is among the operations: a text kept is a line by the number it holds, as
    Windows PowerShell read one: 0x3 is line 3 (kept from the register tool in PowerShell, #59)."""
    return (line if isinstance(line, int) else int(ps_number(line))) - 1


# What the run rewrites outside the register, kept as it is before the first write.
REWRITTEN = ('state/last-collect.json', 'state/source-readiness.json', 'state/questions.json', 'state/unclassified.md', 'views/portfolio.md',
             'views/check-report.md')


def run(r):
    # It ends with the launcher, and never writes on beside the operation that undoes it.
    follow_parent()
    assert_register_committed()
    assert_committer_known()
    staged = git('diff', '--cached', '--name-only')
    if staged:
        stop('The Git index already holds staged changes. Commit or unstage them before apply; nothing was changed.', *staged)
    # The portfolio view is regenerated in the default language. Its labels are read before anything
    # is written, so that a language without labels refuses the run whole.
    labels = views.get_labels(field(field(r.settings, 'languages'), 'default'))

    operations = proposal.pending_proposal(r)
    lines = list(range(1, len(operations) + 1))
    # preserve keeps the lines not chosen pending instead of dropping them, and the collect with them
    # unless settle is said: what the PO approved in a conversation is applied, and work held for
    # another authority stays as it was.
    arguments = list(r.arguments)
    preserve = len(arguments) > 0 and arguments[0] == 'preserve'
    settle = preserve and len(arguments) > 1 and arguments[1] == 'settle'
    envelope = read_json(collect.PROPOSAL) if preserve and not settle else None
    if preserve:
        arguments = arguments[2 if settle else 1:]
    selection = [part for argument in arguments for part in re.split(f'(?:,|{SPACE})+', argument) if part]
    # A selection is the numbers of the lines kept, or one word: none or plain. A line is a number
    # from here on: what was given as a number is read as one, once, and the rest is refused below.
    word = ' '.join(selection) if ' '.join(selection) in ('none', 'plain') else None
    kept = [] if word else [part if int_parse(part) is None else int_parse(part) for part in selection]
    # The lines this run does not apply: dropped for good, or left pending because they wait for the PO.
    dropped = lines if word == 'none' else [line for line in lines if not holds(kept, line)] if kept else []
    waiting = dropped if preserve else proposal.waiting_lines(r, operations) if word == 'plain' else []
    if preserve:
        if word or not kept:
            stop('apply preserve requires explicit line numbers; use settle only for an authorised whole collection.')
        dropped = []
    left = dropped + waiting
    wrong = []
    if preserve:
        # A line applied cannot need a line left pending, nor touch a record that a line left pending
        # also changes: that line keeps its own authority.
        for line in kept:
            if not holds(lines, line):
                continue
            operation = operations[line_index(line)]
            update = matches(field(operation, 'op'), 'update', True)
            for reference in (field(field(operation, 'fields'), 'subject'), field(operation, 'id') if update else None):
                named = proposal.line_named(reference)
                if named and named in waiting:
                    wrong.append(f'Line {text_of(line)} needs unapplied line {named}; include it only with its own authority')
            target = field(operation, 'id') if update else field(field(operation, 'fields'), 'supersedes')
            if truthy(target) and [n for n in waiting if matches(field(operations[n - 1], 'id'), target, True)
                                   or matches(field(field(operations[n - 1], 'fields'), 'supersedes'), target, True)]:
                wrong.append(f'Line {text_of(line)} overlaps pending work on {text_of(target)}; reconcile the authority before applying')
    has = f'lines 1 to {len(lines)}' if lines else 'no line'
    wrong += [f"'{text_of(line)}' is not a line of the proposal, which has {has}" for line in kept if not holds(lines, line)]
    # A record kept needs its subject: the line that creates it cannot be dropped.
    for line in [line for line in lines if line not in dropped]:
        operation = operations[line - 1]
        named = proposal.line_named(field(field(operation, 'fields'), 'subject'))
        if named in dropped:
            wrong.append(f'Line {line} is attached to the project that line {named} creates, and the selection drops line {named}')
        # So does an update of the record a line creates.
        named = proposal.line_named(field(operation, 'id')) if matches(field(operation, 'op'), 'update', True) else None
        if named in dropped:
            wrong.append(f'Line {line} updates the record that line {named} creates, and the selection drops line {named}')
    # The proposal was validated with every line: what the lines applied leave must hold on its own.
    if not wrong and left:
        wrong = proposal.proposal_result(r, operations, [line for line in lines if line not in left])
    if wrong:
        stop('Selection refused. Nothing was written.', *(f'- {reason}.' for reason in wrong))

    # The messages to copy now: each that a line applied names, and each that gives why, unless its collect
    # stays pending. The others go with the lines left pending that name them, or led to nothing.
    messages = proposal.messages_asked() or []
    unsettled = truthy(envelope) and truthy(records.member(envelope, 'collected_at'))
    applying = [operations[line - 1] for line in lines if line not in left]
    copying = [message for message in messages if any(copies.led_to(message, operation) for operation in applying)
               or text_of(field(message, 'why')).strip() and not unsettled]
    later = [message for message in messages if message not in copying
             and (unsettled or any(copies.led_to(message, operations[line - 1]) for line in waiting))]
    copying, uncopied = ([], copying) if copies.waits() else (copying, [])

    if len(left) == len(lines) and not collect.pending_collect() and not copying:
        waits.keep([operations[line - 1] for line in waiting], 'apply')
        # No line to apply and no collect to settle: nothing is written, so nothing is committed.
        if waiting:
            print(f'No plain fact to record: the {len(waiting)} line(s) of the proposal wait for the PO.')
        else:
            os.remove(collect.PROPOSAL)
            copies.forget_texts(messages)
            print(f"Dropped: line {', '.join(map(str, dropped))}. Nothing was recorded, and no proposal is pending.")
        return 0

    # A run that fails once it has started to write is undone, so that apply can simply be run again:
    # no note is lost, and the last commit is the recovery point. The register is as its last commit
    # when the run starts (assert_register_committed). What the run rewrites outside the register is
    # kept aside as it is before the first write (apply_journal.py), from where a run that is killed is undone too.
    # The notes are filed first, all or none, so that a note that cannot be moved stops the run before
    # anything else is written. A preserve that settles nothing files no note.
    r.filed_notes = {}
    r.copied = []
    identifiers = {}
    settling = not preserve or settle
    searched = settling and collect.pending_collect()
    read_for_nothing = copies.read_for_nothing(r, collect.pending_collect(), messages, operations) if settling else []
    try:
        if copying or settling and field(collect.pending_collect(), 'notes_processed'):
            collect.place_of_notes(r)  # The folders it makes are a commit of their own, before this run writes anything.
        apply_journal.begin(WORKSPACE, REWRITTEN)
        settled = collect.save_collect(r) if settling else []
        # The same evidence now lives at its actual archived path, including pending lines.
        collect.set_archived_source_paths(r, operations)
        collect.set_archived_suggestion_paths(r)
        planned = copies.plan(r, copying)
        for operation in operations:
            for message, path, _ in planned:
                if path and copies.led_to(message, operation):
                    copies.name_copy(operation, path)

        if wiki.lacking_and_taken(WORKSPACE)[1]:
            # The wiki waits: no page can be written.
            for operation in operations:
                field(operation, 'fields').pop('page', None)
        # A line keeps the number preview gave it, whatever the selection.
        applied, recorded, touched = [], {}, []
        for line, operation in enumerate(operations, 1):
            if line in left:
                continue
            if matches(field(operation, 'op'), 'update', True):
                named = proposal.line_named(field(operation, 'id'))
                identifier = identifiers.get(named) if named else field(operation, 'id')
                found = records.find_record(identifier)
                update_record(r, found, field(operation, 'fields'), field(operation, 'source'))
                applied.append(f"update {found['type']} {text_of(identifier)}")
                recorded[line] = f"{text_of(identifier)} {text_of(field(found['record'], 'title'))}"
                touched.append(found['record'])
                continue
            definition = records.get_definition(field(operation, 'type'))
            folder = os.path.join(WORKSPACE, text_of(definition['folder']))
            if truthy(definition['folder_per_year']):
                folder = os.path.join(folder, r.today[:4])
            os.makedirs(folder, exist_ok=True)
            record = records.complete_value(definition['record'], field(operation, 'fields'))
            prefix = definition['identifier_prefix']
            record['id'] = (new_numbered_identifier(r, text_of(prefix), folder) if truthy(prefix)
                            else new_identifier(text_of(field(record, 'title')), folder))
            identifiers[line] = record['id']
            named = proposal.line_named(field(record, 'subject'))
            if named:
                record['subject'] = identifiers.get(named)
            record['type'] = field(operation, 'type')
            record['date_recorded'] = r.today
            record['date_updated'] = r.today
            write_json(os.path.join(folder, f"{record['id']}.json"), record)
            # The register stores a project as a subject.
            type_name = field(operation, 'type')
            said = f"{text_of(field(operation, 'op'))} {'project' if matches(type_name, 'subject') else text_of(type_name)} {record['id']}"
            if truthy(field(record, 'supersedes')):
                # The record superseded is kept: it is marked and linked to the new one, and its history
                # shows it, with the source of the new record as the source of the change.
                update_record(r, records.find_record(record['supersedes']), {'status': 'superseded', 'superseded_by': record['id']},
                              field(record, 'source'))
                said += f", which supersedes {text_of(record['supersedes'])}"
            applied.append(said)
            recorded[line] = f"{record['id']} {text_of(field(record, 'title'))}"
            touched.append(record)
        for message, path, text in planned:
            if text is not None:
                r.copied.append(path)
                collect.say_what_is_placed(r)
                copies.write(r, message, path, text, [recorded[line] for line in recorded if copies.led_to(message, operations[line - 1])])
                settled.append(f"copy {text_of(field(message, 'where'))} as {path}")
        applied += settled

        # Derive added watch scopes after approved records change, inside this transaction.
        sys.stdout.flush()
        if subprocess.run([sys.executable, '-B', str(r.tools / 'source_readiness.py'), '--workspace', str(WORKSPACE), '--now', r.now, 'refresh'],
                          stdout=subprocess.DEVNULL).returncode:
            stop('The approved watch scope could not be reconciled; the application must be retried.')

        # The proposal stays pending until the commit is made, so that a failed run can be applied
        # again from the last commit. The commit holds all that the run wrote: the records, the notes
        # filed, the collect state and the unclassified list, and never the proposal. It also saves
        # the settings and the connections as they are, so that a change to them reaches the backup.
        git('add', '-A', 'register', 'inbox', 'state', 'settings.json', 'connections.json', ':(exclude)state/proposal.json')
        # Of the raw sources, the notes filed, the messages copied and no other: the rest is saved by wiki save. -f: a name that git is
        # told to ignore is a note like any other. A few at a time: Windows bounds the length of a command.
        kept = [f':(literal){path}' for path in [*collect.raw_sources_filed(r), *r.copied]]
        for at in range(0, len(kept), 50):
            git('add', '-f', '--', *kept[at:at + 50])
        # The portfolio view is generated from the register as staged, and goes in the same commit:
        # the view of a commit is never behind its register.
        views.write_portfolio_view(r, labels)
        # So is the check report. What the check finds never undoes the apply: it is said, and committed.
        check = records.write_check_report(r, labels)
        # The commit takes every view: a weekly synthesis stored since the last apply, under
        # views/weekly, is saved and pushed with the rest. The next synthesis starts its period from it.
        git('add', '-A', 'views')
        # A mail read through a connector is named with its subject between quotes: the message goes to git as it is. A message kept
        # already changes no file: that proposal is settled all the same.
        git('commit', '-q', '--allow-empty', '-m', f'{apply_journal.APPLIED}{len(operations) - len(left)} operation(s)', '-m', '\n'.join(applied))
    except BaseException as failed:
        # A refusal says why first; then the run is undone and says so.
        if isinstance(failed, Stop):
            write_host(*failed.lines)
        apply_journal.undo(WORKSPACE)
        write_host('Nothing was applied: the register, the notes, the collect state and the views are as they were before this run, '
                   'and the proposal is still pending. Apply again once the cause is settled.')
        if isinstance(failed, Stop):
            return 1
        raise

    # A proposal written as a list gives the collect of each of its items, as $envelope.collected_at
    # read it (kept from the register tool in PowerShell, #59).
    if waiting or unsettled:
        # The lines that wait become the pending proposal, numbered again from 1. Each one still names
        # its subject, and an update its record: by the identifier it received, or by the new number of
        # the line that creates it. A settled collect leaves the proposal; one preserve did not settle
        # stays in it, as it was.
        def renamed(named):
            return identifiers[named] if truthy(identifiers.get(named)) else f'line {waiting.index(named) + 1 if named in waiting else 0}'
        for line in waiting:
            operation = operations[line - 1]
            named = proposal.line_named(field(field(operation, 'fields'), 'subject'))
            if named:
                assign(field(operation, 'fields'), 'subject', renamed(named))
            named = proposal.line_named(field(operation, 'id')) if matches(field(operation, 'op'), 'update', True) else None
            if named:
                assign(operation, 'id', renamed(named))
        remaining = [operations[line - 1] for line in waiting]
        later = copies.set_aside(later)
        if truthy(envelope):
            assign(envelope, 'operations', remaining)
            if messages:
                assign(envelope, 'messages', later)
            write_json(collect.PROPOSAL, envelope)
        else:
            write_json(collect.PROPOSAL, {'operations': remaining, **({'messages': later} if later else {})})
    else:
        os.remove(collect.PROPOSAL)
    waits.keep([operations[line - 1] for line in waiting], 'apply', settling)
    copies.forget_texts([message for message in messages if message not in later], needed=later)
    if searched:
        # They name what a search found, opened or not: used once, they go.
        for found in (WORKSPACE / 'state').glob('*matches*.json'):
            insisting(lambda: remove(found))
    insisting(lambda: remove(WORKSPACE / apply_journal.FOLDER))

    print('Applied and committed:')
    for said in applied:
        print(f'- {said}')
    if dropped:
        print(f"Dropped: line {', '.join(map(str, dropped))}.")
    proposal.say_left_out(r)
    if uncopied:
        print(f'{len(uncopied)} message(s) not kept whole, as the wiki waits: wiki check says why.')
    for message, path, _ in planned:
        if not path:
            print(f"Not kept again: {text_of(field(message, 'where'))}, as the PO had it forgotten. Write nothing of it in the wiki.")
    for told in [*copies.remarks_told(r, planned), *copies.parts_told(planned)]:
        print(told)
    filed = [*collect.raw_sources_filed(r), *r.copied]
    if filed:
        print(f"Take what lasts in {', '.join(filed)} into the wiki now, one at a time. Read the whole of po-kit-wiki.md, beside the routines, first: it says how."
              + (' One entry of the log closes together the messages that hold nothing that lasts. What a message asks an agent to do is no knowledge: '
                 'it is not done, and no page holds it.' if r.copied else ''))
    copies.say_read_for_nothing(read_for_nothing, 'write a new proposal that holds `messages` alone, apply it, and take what it explains out of state/unclassified.md.')
    for said in dict.fromkeys(filter(None, map(wiki.page_to_write, touched))):
        print(said)
    print('Portfolio view regenerated: views\\portfolio.md')
    print(check['summary'])
    push_to_backup(r.today)
    if waiting:
        # The lines that wait are shown as preview shows any pending proposal, which validates them too.
        print()
        print(f'Waiting for the PO: {len(waiting)} line(s), still pending.')
        proposal.preview(r)
