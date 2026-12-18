"""The operation lock of a workspace, as the launcher (tools/po.ps1) holds it, for a tool of the kit
written in Python. Standard library only.

    with operation_lock(workspace) as env:
        ...  # run a command of the launcher with env: it is let through

The lock is the handle Windows holds on state/operation.lock, not the file: a crash releases it, and
the file left behind blocks nothing. A second operation is refused with FileExistsError. env is the
environment to give the commands the operation starts itself, which carries its token.
"""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import uuid

RUNNING = ('A PO Kit operation is running on this workspace. Nothing was done. '
           'Run the command again once it has ended.')


@contextmanager
def operation_lock(workspace):
    # ponytail: the Windows kernel's share lock, as the launcher's. A lock other systems release on
    # a crash too replaces both when the kit leaves Windows.
    path = Path(workspace) / 'state' / 'operation.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    write = kernel.WriteFile
    write.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    end = kernel.SetEndOfFile
    end.argtypes = [wintypes.HANDLE]
    # Read and write, others may read only (the token), opened whether or not it exists.
    handle = create(str(path), 0xC0000000, 1, None, 4, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        error = ctypes.get_last_error()
        if error in (32, 33):  # held by another operation
            raise FileExistsError(RUNNING)
        raise ctypes.WinError(error)
    token = uuid.uuid4().hex
    try:
        data = json.dumps({'token': token, 'pid': os.getpid()}, separators=(',', ':')).encode('ascii')
        written = wintypes.DWORD()
        if not write(handle, data, len(data), ctypes.byref(written), None) or not end(handle):
            raise OSError(ctypes.get_last_error(), 'Cannot write the token of the operation lock')
        yield dict(os.environ, PO_KIT_LOCK_TOKEN=token)
    finally:
        close(handle)
        # The file stays: deleting it once the handle is closed would race with the next operation.
