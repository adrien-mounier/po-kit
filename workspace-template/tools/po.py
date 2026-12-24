"""The launcher: every command of the kit starts here, by its full path, from any folder.

    uv run --no-project --python 3.12 python <workspace>/tools/po.py <command> [arguments] [-DeferMorning]

It runs the register tool of the workspace it sits in, and gives back the tool's output and exit
code. It holds the operation lock of the workspace, state/operation.lock, for the length of the
operation, so that two sessions never write at once: an operation started while another runs is
refused and does nothing. The lock is the system's own lock on that file, not the file: a crash
releases it, and the file left behind blocks nothing. A command the running operation starts itself
carries the operation's token, PO_KIT_LOCK_TOKEN, and is let through.

Once a day plan is agreed and a calendar is connected, bookings runs too: it says what to book there.

A save (apply, dayplan agree, dayplan progress) gets a save receipt, state/morning-update.json:
started before the register tool runs, then verified against what the register and the day plan now
hold. Once verified, the day page is written again by morning. -DeferMorning, during a review, saves
and verifies now and leaves the page to the next morning. A page that cannot be written leaves the
save as it is: morning, run again, writes it, and nothing is applied twice.

After a verified save, after wiki save, after wiki forget once it removed something, and after morning, the launcher makes the backup of the day when
the PO chose a place for it, within the same operation; the saves made with -DeferMorning are in the backup that follows
the next morning. A backup that fails, or takes longer than BACKUP_SECONDS, changes neither what was
saved nor the exit code: the launcher says so, with the date of the last good one, and so do the receipt
and the day page. Standard library only.
"""
from contextlib import ExitStack
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
from machine import git
from operation_lock import follow_parent, operation_lock
from register import (backup_status, backup_waits_for, crashed, field, is_practice, print_utf8, read_json, record_backup, remember_message_folders, text_of,
                      through_windows_powershell, write_host)

TOOLS = Path(os.path.abspath(__file__)).parent
WORKSPACE = TOOLS.parent
REGISTER = [sys.executable, '-B', str(TOOLS / 'register.py')]
# Under the two minutes after which an agent's shell gives up on a command.
BACKUP_SECONDS = 60
MODEL = [sys.executable, '-B', str(TOOLS / 'morning' / 'model.py'), '--workspace', str(WORKSPACE)]


def main():
    print_utf8()
    try:
        return launch()
    except Exception as error:
        return crashed(error)


def launch():
    args = sys.argv[1:]
    follow_parent()
    # No bytecode is written in the workspace, by this run or by a program it starts.
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    defer_morning = any(word.casefold() == '-defermorning' for word in args)
    forward = [word for word in args if word.casefold() != '-defermorning']
    # The command and its first argument, past the clock the register tool takes anywhere; the clock
    # goes on to the morning that follows a save.
    clock, words = [], []
    given = iter(forward)
    for word in given:
        if word.casefold() in ('-now', '-today'):
            value = next(given, None)
            if value is not None:
                clock += [word, value]
                continue
        words.append(word)
    command = words[0] if words else ''
    is_save = command == 'apply' or (command == 'dayplan' and words[1:2] in (['agree'], ['progress']))
    # The wiki is neither in the register nor on the day page: its save has no receipt and writes no page.
    saves_wiki = words[:2] == ['wiki', 'save']
    forgets = words[:2] == ['wiki', 'forget']
    if defer_morning and not is_save and not saves_wiki:
        write_host('-DeferMorning goes with a save only: apply, wiki save, dayplan agree or dayplan progress. Nothing was done. To write the day page, run morning.')
        return 1
    with ExitStack() as held:
        try:
            env = held.enter_context(operation_lock(WORKSPACE, let_through=os.environ.get('PO_KIT_LOCK_TOKEN'), restoring=command == 'restore'))
        except FileExistsError as running:
            write_host(str(running))
            return 1
        remember_message_folders()
        before = (saves_wiki or forgets) and git(WORKSPACE, 'rev-parse', 'HEAD', check=False)
        code = operation(command, forward, clock, is_save, defer_morning, env)
        saved = (saves_wiki or forgets) and not code and git(WORKSPACE, 'rev-parse', 'HEAD', check=False) != before
        if saves_wiki and not code and not defer_morning or forgets and saved:
            back_up(clock, ['morning', *through_windows_powershell(clock, 'git')], env)
        if words[:2] == ['dayplan', 'agree'] and not code and not is_practice() and \
                field(field(read_json(WORKSPACE / 'connections.json'), 'calendar'), 'mode') == 'connector':
            subprocess.run([*REGISTER, 'bookings', *through_windows_powershell(clock, 'git')], env=env)
        if saves_wiki and saved:
            from wiki_folders import tell_the_po
            tell_the_po(before)
        # A restore brought other connections in.
        remember_message_folders()
        return code


def operation(command, forward, clock, is_save, defer_morning, env):
    receipt = None
    if is_save:
        started = subprocess.run([*MODEL, 'begin-update', '--operation', command], stdout=subprocess.PIPE, encoding='utf-8', env=env)
        if started.returncode:
            write_host('The save receipt could not be started. Nothing was done.')
            return 1
        receipt = json.loads(started.stdout)
    # The register tool gets its arguments as the launcher in PowerShell handed them over, through
    # powershell.exe, which reads its command line as git does.
    code = subprocess.run([*REGISTER, *through_windows_powershell(forward, 'git')], env=env).returncode
    if receipt:
        finish = ['finish-update', '--id', receipt['id'], '--code', str(code)] + (['--defer-render'] if defer_morning else [])
        finished = subprocess.run([*MODEL, *finish], stdout=subprocess.PIPE, encoding='utf-8', env=env)
        if finished.returncode:
            write_host('The command ran, but what it saved could not be verified. Look at state/morning-update.json '
                  'and the last commit of the register before running it again.')
        else:
            finished = json.loads(finished.stdout)
            if finished.get('render_deferred'):
                write_host('Saved and verified. The day page is not written again yet: run morning before showing it as current.')
            if finished.get('should_render'):
                page = ['morning', *through_windows_powershell(clock, 'git')]
                written = not subprocess.run([*REGISTER, *page], env=env).returncode
                if not written:
                    subprocess.run([*MODEL, 'render-failed'], stdout=subprocess.DEVNULL, env=env)
                    write_host('The save holds, but the day page could not be written. Correct the cause above and run '
                          'morning again; do not run the save again.')
                back_up(clock, page if written else None, env)
    elif command == 'morning':
        if code:
            subprocess.run([*MODEL, 'render-failed'], stdout=subprocess.DEVNULL, env=env)
        back_up(clock, None if code else through_windows_powershell(forward, 'git'), env)
    return code


def back_up(clock, page, env):
    """The backup of the day, when a place is set, but in a practice workspace. page is the command that wrote the day page, if it was
    written: it is run again when the backup starts or stops failing, or waiting for an answer, which the page says."""
    try:
        if is_practice() or not text_of(field(read_json(WORKSPACE / 'settings.json'), 'backup_folder')).strip():
            return
        before = backup_status()
        failure = None
        try:
            code = subprocess.run([*REGISTER, 'backup', *through_windows_powershell(clock, 'git')], env=env, timeout=BACKUP_SECONDS).returncode
            if code and not backup_status().get('failing'):  # one that failed on its own said why, and kept it
                failure = f'The backup was stopped before its end (exit code {code}). No backup was made.'
        except subprocess.TimeoutExpired:
            failure = f'The backup took longer than {BACKUP_SECONDS} seconds and was stopped. No backup was made. The command backup has no such limit.'
        if failure:
            record_backup(datetime.now().astimezone().isoformat(timespec='seconds'), failure)
            write_host(failure)
        status = backup_status()
        if status.get('failing'):
            last = f"The last good one is of {status['last_good']}." if status.get('last_good') else 'There is none yet.'
            write_host(f'Only the backup is missing: everything else stands. {last} Tell the PO, and carry on.')
        subprocess.run([*MODEL, 'backup-ended'], stdout=subprocess.DEVNULL, env=env)
        if page and any(said(status) != said(before) for said in (lambda of: of.get('failing', False), backup_waits_for)):
            subprocess.run([*REGISTER, *page], stdout=subprocess.DEVNULL, env=env)
    except Exception as error:
        write_host(f'The backup could not be made: {error}. Everything else stands. Tell the PO, and carry on.')


if __name__ == '__main__':
    sys.exit(main())
