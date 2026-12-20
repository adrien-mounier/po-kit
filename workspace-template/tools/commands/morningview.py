"""morningview: shows the day page through a small server on this machine, tools/morning/runtime.py,
which serves the generated views and the save receipts and writes nothing. It starts only when asked.

    morningview start     starts it and prints its address
    morningview status    gives the address while it runs (morningview alone does the same)
    morningview stop      stops it

What runtime.py prints is printed as it is, and its exit code is the command's.
"""
import subprocess
import sys

from register import TOOLS, WORKSPACE, stop


def run(r):
    action = r.arguments[0] if len(r.arguments) == 1 else 'status'
    if action not in ('start', 'status', 'stop'):
        stop('Use morningview start, status or stop.')
    sys.stdout.flush()
    return subprocess.run([sys.executable, '-B', str(TOOLS / 'morning' / 'runtime.py'), '--workspace', str(WORKSPACE), action]).returncode
