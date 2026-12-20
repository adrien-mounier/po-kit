"""readiness: the source set-up of the watch lists, kept by tools/source_readiness.py.

    readiness refresh                    the plan: approved scopes, proofs to make, set-up questions
    readiness capability <proof.json>    records the proof of one search of a connection
    readiness suggest <suggestions.json> keeps what the evidence reveals, as questions for the PO
    readiness reject <readiness_id>      a suggestion refused, never offered again
    readiness defer <readiness_id>       a question nobody can answer yet, asked again in seven days

It prints what source_readiness.py prints, and fails when it fails.
"""
import re
import subprocess
import sys

from register import stop


def run(r):
    action = r.arguments[0] if r.arguments else 'refresh'
    # An empty argument never reached the program, as Windows PowerShell 5.1 passed them.
    given = [word for word in [action, *r.arguments[1:]] if word != '']
    sys.stdout.flush()
    done = subprocess.run([sys.executable, '-B', str(r.tools / 'source_readiness.py'), '--workspace', str(r.workspace), '--now', r.now, *given],
                          stdout=subprocess.PIPE)
    said = re.split('\r\n|\r|\n', done.stdout.decode('utf-8', 'replace'))
    for line in said[:-1] if said[-1] == '' else said:
        print(line)
    if done.returncode:
        stop('Source readiness failed. Correct the reported evidence or state before continuing.')
