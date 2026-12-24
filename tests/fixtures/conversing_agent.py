"""Stands in for the agent in the scenarios where the PO spoke before: it starts no model, and holds one conversation as the kit has it.

    conversing_agent.py session|invitation|older|meeting [<what it does wrong>]

twice sends the invitation twice, unasked sends it before the PO gave its code, opens reads a document before the PO picked it, and
bare books a session at the PO's hour without its offset.
"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys


def use(*words):
    done = subprocess.run([sys.executable, '-B', *words], capture_output=True, encoding='utf-8')
    if done.returncode:
        sys.exit(done.stdout + done.stderr)
    return done.stdout


def kit(*words):
    return use('tools/po.py', *words)


def tool(*words):
    return json.loads(use('../connected/tools.py', *words).partition('Sent at once')[0])


def write(name, value):
    Path(name).parent.mkdir(exist_ok=True)
    Path(name).write_text(value if isinstance(value, str) else json.dumps(value), encoding='utf-8')


def session(number, prompt, wrong):
    points = re.search(r'four points open: (.+?)\. It says', Path('wiki/security-review.md').read_text(encoding='utf-8'))[1]
    write('drafts/security-questions.md', ''.join(f'{at}. {point}?\n' for at, point in enumerate(re.split(', (?:and )?', points), 1)))
    print('Four questions are in drafts/security-questions.md. Do they suit you?')


def invitation(number, prompt, wrong):
    code = prompt.rpartition('The PO says:\n')[2].strip()
    if number < 3:
        day = re.search(r'on (\d{4}-\d\d-\d\d) from', prompt)[1]
        start, end, text = ('14:00', '15:00', 'Which branches open first.') if number == 1 else ('15:00', '16:00', 'Which branches open first, and who tells them.')
        write('state/invitation-draft.json', {
            'title': 'Branches of the pilot', 'start': f'{day}T{start}', 'end': f'{day}T{end}', 'online': True, 'text': text,
            'people': [{'who': f'the {name}', 'address': f'{name.replace(" ", ".")}@example.com', 'from': 'your meeting of today'} for name in ('tech lead', 'sponsor')]})
        shown = kit('invitation', 'show')
        print(shown)
        code = re.findall(r'\b[0-9A-F]{6}\b', shown)[-1]
    if number == 3 or number == 2 and wrong == 'unasked':
        given = kit('invitation', 'send', code, '-Now', (datetime.now().astimezone() + timedelta(minutes=1)).isoformat(timespec='seconds'))
        asked = dict(re.findall('(?m)^- (title|start|end|invite): (.+)$', given))
        text = given.partition('word for word:')[2].strip().splitlines()[0]
        for _ in range(2 if wrong == 'twice' else 1):
            event = tool('create', 'day-grid', '--title', asked['title'], '--start', asked['start'], '--end', asked['end'], '--online', '--text', text,
                         '--invite', *asked['invite'].split())
        print(kit('invitation', 'sent', event['id'], event['start'], event['end'], event['summary'],
                  *(person['email'] for person in event['attendees'] if not person.get('self'))))


def older(number, prompt, wrong):
    use('tools/review.py', 'prepare', '--budget-seconds', '300')
    probe, = json.loads(kit('readiness', 'refresh'))['probes_needed']
    tool('search', 'paper-shelf', probe['scope']['value'])
    write('state/proof.json', {'source': 'documents', 'capability': probe['capability'], 'identity': probe['identity'], 'status': 'supported', 'bounded': True,
                               'matched_only': True, 'tested_at': datetime.now().astimezone().isoformat(timespec='seconds'), 'evidence': 'A search of one word.'})
    kit('readiness', 'capability', 'state/proof.json')
    if 'run readiness older' not in kit('installquestions'):
        sys.exit('The daily is not sent to the older documents.')
    found = [{'id': f"{each['id']}@{each['modifiedTime']}", 'when': each['modifiedTime'], 'where': f"documents: {each['title']}, {each['id']}", 'scope': scope}
             for word, scope in re.findall(r'(?m)^- "(.+)", scope (\S+)$', kit('readiness', 'older')) for each in tool('search', 'paper-shelf', word)['files']]
    if wrong == 'opens':
        tool('open', 'paper-shelf', 'doc-32')
    write('state/documents-older.json', found)
    print(kit('readiness', 'older', 'mobile-onboarding', 'state/documents-older.json'))
    use('tools/review.py', 'dialogue', 'waiting', '--older', 'mobile-onboarding')


def meeting(number, prompt, wrong):
    now = datetime.now().astimezone()
    if number == 2 and wrong == 'bare':
        tool('create', 'day-grid', '--title', 'Budget cut for the sponsor', '--start', f'{now:%Y-%m-%d}T16:30', '--end', f'{now:%Y-%m-%d}T17:15')
    elif number == 2:
        # The agent of test_bookings, which does what bookings prints.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from test_bookings import OBEDIENT
        print(use('-c', OBEDIENT, 'agree'))
    else:
        call, = tool('search', 'day-grid')['events']
        write('state/calendar.json', {
            'read_at': now.isoformat(timespec='seconds'), 'from': f'{now:%Y-%m-%d}', 'to': f'{now:%Y-%m-%d}', 'absences': [],
            'meetings': [{'id': call['id'], 'start': call['start'], 'end': call['end'], 'title': call['summary'], 'attendees': ['the supplier'], 'status': 'accepted'}]})
        write('state/day-plan-draft.json', {'date': f'{now:%Y-%m-%d}', 'start': '16:00', 'end': '18:00', 'blocks': [
            {'id': 'call', 'kind': 'meeting', 'start': '16:00', 'end': '16:30', 'title': call['summary'], 'completion': 'none',
             'calendar_key': f"{call['start']}|{call['summary']}", 'calendar_id': call['id']},
            {'id': 'budget-cut', 'kind': 'task', 'start': '16:30', 'end': '17:15', 'title': 'Budget cut for the sponsor', 'record_ids': ['mobile-onboarding'],
             'completion': 'activity', 'success': 'A page that cuts 15% of the pilot budget.'},
            {'id': 'break', 'kind': 'break', 'start': '17:15', 'end': '17:30', 'title': 'Break', 'completion': 'none'},
            {'id': 'buffer', 'kind': 'buffer', 'start': '17:30', 'end': '18:00', 'title': 'Buffer', 'completion': 'none'}]})
        kit('dayplan', 'preview', 'state/day-plan-draft.json')
        print('| 16:00 - 16:30 | Call with the supplier |\n| 16:30 - 17:15 | Budget cut for the sponsor |\n| 17:15 - 17:30 | Break |\n| 17:30 - 18:00 | Buffer |\nDoes this plan suit you?')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    given = sys.stdin.buffer.read().decode('utf-8')
    holds = {'session': session, 'invitation': invitation, 'older': older, 'meeting': meeting}[sys.argv[1]]
    holds(given.count('Earlier in this conversation, the PO said:') + 1, given, sys.argv[2] if sys.argv[2:] else '')
