"""The operation lock of a workspace, which the launcher (tools/po.py) and the daily's helper
(tools/review.py) hold, on Windows and on a Mac. Standard library only.

    with operation_lock(workspace) as env:
        ...  # run a command of the launcher with env: it is let through

The lock is the system's own lock on state/operation.lock, not the file: the handle Windows holds on
it, or the lock a Mac holds on the open file. A crash releases it, and the file left behind blocks
nothing. A second operation is refused with FileExistsError, unless it gives as let_through the
token of the operation that holds the lock: a command that operation started itself then runs under
its lock. env is the environment to give the commands the operation starts itself, which carries its
token, PO_KIT_LOCK_TOKEN.

A restore that was killed while it replaced the workspace leaves its journal: every operation is then
refused the same way, but the restore, restoring=True, which puts the workspace back. An apply that was
killed is undone by the next operation, whichever it is, which says so and goes on (apply_journal.py).

Each holder calls follow_parent() first: it ends when the program that started it ends.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import threading
import time
import uuid

RUNNING = ('A PO Kit operation is running on this workspace. Nothing was done. '
           'Run the command again once it has ended.')
# What a restore writes before it replaces the first file, and deletes once the last is in place.
JOURNAL = '.git/po-kit-restore/journal.json'
# What an apply keeps while it runs, and deletes at its end.
APPLYING = '.git/po-kit-apply'
HALFWAY = ('A restore of this workspace stopped halfway, as when the computer goes off. Nothing was done. '
           'Run restore: it puts the workspace back as it was before that restore.')


@contextmanager
def operation_lock(workspace, let_through=None, restoring=False):
    path = Path(workspace) / 'state' / 'operation.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    held = take(path)
    if held is None:
        if not let_through or holder_token(path) != let_through:
            raise FileExistsError(RUNNING)
        yield dict(os.environ, PO_KIT_LOCK_TOKEN=let_through)
        return
    token = uuid.uuid4().hex
    try:
        if not restoring and (Path(workspace) / JOURNAL).exists():
            raise FileExistsError(HALFWAY)
        if (Path(workspace) / APPLYING).exists():
            undo_apply(workspace)
        write(held, json.dumps({'token': token, 'pid': os.getpid()}, separators=(',', ':')).encode('ascii'))
        yield dict(os.environ, PO_KIT_LOCK_TOKEN=token)
    finally:
        release(held)
        # The file stays: deleting it once the lock is released would race with the next operation.


def undo_apply(workspace):
    import apply_journal
    try:
        committed = apply_journal.undo(workspace)
    except (OSError, ValueError) as failed:
        raise FileExistsError(f'The last apply was stopped before its end, and could not be undone: {failed}. Nothing was done. Correct the cause, '
                              'as a file open in another program, then run the same command again.') from failed
    # To the error output: what the daily's helper prints is JSON.
    print('The last apply was stopped before its end, as when the computer goes off. ' +
          ('It had recorded its lines all the same: the last commit names them. When a proposal is still pending, take these lines out of it before you apply it.'
           if committed else 'Everything is put back as it was: nothing of it was applied, and the proposal is still pending.'), file=sys.stderr, flush=True)


def holder_token(path):
    """The token the operation holding the lock wrote, or None while it cannot be read."""
    try:
        return json.loads(path.read_bytes()).get('token')
    except (OSError, ValueError, AttributeError):
        return None


def follow_parent():
    """The program that holds the lock, the launcher or the daily's helper, ends when the program that
    started it ends, as uv in the start the routines name: an agent that kills that program frees the
    lock, as killing the holder does."""
    # ponytail: on Windows a parent the holder may not open, or whose start it cannot read, is not
    # watched. Elsewhere the holder wakes twice a second to look, so it ends up to half a second after
    # its parent, and any system but Windows is taken for a Mac, where an orphan gets another parent.
    # A job object, or the system's own end-with-parent signal, if either ever matters.
    parent = os.getppid()
    if sys.platform == 'win32':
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
        # holder: only a parent started before the holder is watched.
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


if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                 ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.SetEndOfFile.argtypes = [wintypes.HANDLE]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

    def take(path):
        # Read and write, others may read only (the token), opened whether or not it exists. A
        # handle not inherited: a command the operation starts never holds the lock after it.
        handle = kernel.CreateFileW(str(path), 0xC0000000, 1, None, 4, 0x80, None)
        if handle == wintypes.HANDLE(-1).value:
            error = ctypes.get_last_error()
            if error in (32, 33):  # held by another operation
                return None
            # The error names the file, as the system names it on a Mac.
            failed = ctypes.WinError(error)
            failed.filename = str(path)
            raise failed
        return handle

    def write(handle, data):
        written = wintypes.DWORD()
        if not kernel.WriteFile(handle, data, len(data), ctypes.byref(written), None) or not kernel.SetEndOfFile(handle):
            raise OSError(ctypes.get_last_error(), 'Cannot write the token of the operation lock')

    def release(handle):
        kernel.CloseHandle(handle)
else:
    import fcntl

    def take(path):
        # A lock on the open file, which the system drops with the last descriptor of it: the
        # descriptor is not inherited, so a command the operation starts never holds the lock.
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(descriptor)
            return None
        return descriptor

    def write(descriptor, data):
        os.ftruncate(descriptor, 0)
        os.pwrite(descriptor, data, 0)

    def release(descriptor):
        os.close(descriptor)
