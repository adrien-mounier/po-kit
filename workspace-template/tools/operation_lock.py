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
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import uuid

RUNNING = ('A PO Kit operation is running on this workspace. Nothing was done. '
           'Run the command again once it has ended.')


@contextmanager
def operation_lock(workspace, let_through=None):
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
        write(held, json.dumps({'token': token, 'pid': os.getpid()}, separators=(',', ':')).encode('ascii'))
        yield dict(os.environ, PO_KIT_LOCK_TOKEN=token)
    finally:
        release(held)
        # The file stays: deleting it once the lock is released would race with the next operation.


def holder_token(path):
    """The token the operation holding the lock wrote, or None while it cannot be read."""
    try:
        return json.loads(path.read_bytes()).get('token')
    except (OSError, ValueError, AttributeError):
        return None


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
