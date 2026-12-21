"""The launcher: every command of the kit starts here, by its full path, from any folder.

    uv run --no-project --python 3.12 python <workspace>/tools/po.py <command> [arguments] [-DeferMorning]

It runs the register tool of the workspace it sits in, and gives back the tool's output and exit
code. It holds the operation lock of the workspace, state/operation.lock, for the length of the
operation, so that two sessions never write at once: an operation started while another runs is
refused and does nothing. The lock is the system's own lock on that file, not the file: a crash
releases it, and the file left behind blocks nothing. A command the running operation starts itself
carries the operation's token, PO_KIT_LOCK_TOKEN, and is let through.

A save (apply, dayplan agree, dayplan progress) gets a save receipt, state/morning-update.json:
started before the register tool runs, then verified against what the register and the day plan now
hold. Once verified, the day page is written again by morning. -DeferMorning, during a review, saves
and verifies now and leaves the page to the next morning. A page that cannot be written leaves the
save as it is: morning, run again, writes it, and nothing is applied twice. Standard library only.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
from operation_lock import operation_lock
from register import crashed, print_utf8, through_windows_powershell, write_host

TOOLS = Path(os.path.abspath(__file__)).parent
WORKSPACE = TOOLS.parent
REGISTER = [sys.executable, '-B', str(TOOLS / 'register.py')]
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
    if defer_morning and not is_save:
        write_host('-DeferMorning goes with a save only: apply, dayplan agree or dayplan progress. Nothing was done. To write the day page, run morning.')
        return 1
    with ExitStack() as held:
        try:
            env = held.enter_context(operation_lock(WORKSPACE, let_through=os.environ.get('PO_KIT_LOCK_TOKEN')))
        except FileExistsError as running:
            write_host(str(running))
            return 1
        return operation(command, forward, clock, is_save, defer_morning, env)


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
            if finished.get('should_render') and subprocess.run([*REGISTER, 'morning', *through_windows_powershell(clock, 'git')], env=env).returncode:
                subprocess.run([*MODEL, 'render-failed'], stdout=subprocess.DEVNULL, env=env)
                write_host('The save holds, but the day page could not be written. Correct the cause above and run '
                      'morning again; do not run the save again.')
    elif command == 'morning' and code:
        subprocess.run([*MODEL, 'render-failed'], stdout=subprocess.DEVNULL, env=env)
    return code


def follow_parent():
    """The launcher ends when the program that started it ends, as uv in the start the routines name:
    an agent that kills that program frees the lock, as killing the launcher does."""
    # ponytail: on Windows a parent the launcher may not open, or whose start it cannot read, is not
    # watched. Elsewhere the launcher wakes twice a second to look, so it ends up to half a second after
    # its parent, and any system but Windows is taken for a Mac, where an orphan gets another parent.
    # A job object, or the system's own end-with-parent signal, if either ever matters.
    parent = os.getppid()
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

        def started(process):
            """When a process started, in ticks of 100 ns; None when it cannot be told."""
            times = [wintypes.FILETIME() for _ in range(4)]
            if kernel.GetProcessTimes(process, *map(ctypes.byref, times)):
                return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
            return None

        # SYNCHRONIZE, to wait for its end, and PROCESS_QUERY_LIMITED_INFORMATION, to read when it started.
        handle = kernel.OpenProcess(0x00100000 | 0x1000, False, parent)
        parent_started, own_started = (started(handle) if handle else None), started(kernel.GetCurrentProcess())
        # The number of a parent that already ended may be another program's now, started after the
        # launcher: only a parent started before the launcher is watched.
        if None in (parent_started, own_started) or parent_started >= own_started:
            return

        def wait():
            kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
    else:
        # On a Mac a process whose parent ended is given another parent.
        def wait():
            while os.getppid() == parent:
                time.sleep(0.5)

    def end_with_parent():
        wait()
        os._exit(1)

    threading.Thread(target=end_with_parent, daemon=True).start()


if __name__ == '__main__':
    sys.exit(main())
