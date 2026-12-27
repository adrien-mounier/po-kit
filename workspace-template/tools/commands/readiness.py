"""readiness: the source set-up of the watch lists, kept by tools/source_readiness.py.

    readiness refresh                    the plan: approved scopes, proofs to make, set-up questions
    readiness capability <proof.json>    records the proof of one search of a connection
    readiness suggest <suggestions.json> keeps what the evidence reveals, as questions for the PO
    readiness reject <readiness_id>      a suggestion refused, never offered again
    readiness defer <readiness_id>       a question nobody can answer yet, asked again in seven days
    readiness older                      the subject whose older documents come next, for the daily: one a day, when nothing else was offered that day
    readiness older <subject>            how to find those of this subject, or the names that wait for the PO's answer
    readiness older <subject> <matches.json>      the names to show the PO, ten at most
    readiness older <subject> picked <id> <id>    their answer, or declined: what to read, and how
    readiness older <subject> read <id>  this one is read: what is left
    readiness older <subject> again      the PO said none before, and asks for them now

It prints what source_readiness.py prints, and fails when it fails.
"""
import subprocess
import sys

from commands.installquestions import may_offer_older_documents
from register import say, stop, text_lines, through_windows_powershell
from source_readiness import Readiness


def run(r):
    action = r.arguments[0] if r.arguments else 'refresh'
    if r.arguments == ['older'] and not Readiness(r.workspace, r.now).older_unread() and not may_offer_older_documents(r):
        say('No older document is to be offered today: say nothing of it to the PO.')
        return
    if action == 'refresh':
        action = 'searches'  # The searches of a collect come next; apply refreshes the plan itself, and none does.
    given = through_windows_powershell([action, *r.arguments[1:]])
    sys.stdout.flush()
    done = subprocess.run([sys.executable, '-B', str(r.tools / 'source_readiness.py'), '--workspace', str(r.workspace), '--now', r.now, *given],
                          stdout=subprocess.PIPE)
    for line in text_lines(done.stdout.decode('utf-8', 'replace')):
        print(line)
    if done.returncode:
        stop('Source readiness failed. Correct the reported evidence or state before continuing.')
