"""Stands in for the agent in the tests of the scenario runner. It starts no model: it is started in
the workspace, reads its prompt on standard input as an agent does, and does as told. Rewritten in
Python from fake-agent.ps1. It starts the kit's programs with the Python it runs on.

  -Note <name>      saves the prompt as a note of the inbox, as a routine saves a pasted text
  -MakeExample      first, has the installer make the practice workspace beside the PO's own, as the
                    routine po-kit does from the installation record
  -InstallKit <language>
                    first, installs the kit in the home folder of a new computer, as the install page says: its clone
                    unless it is there, the PO's workspace, then the note of the install deleted
  -In <folder>      then works in this folder, as "../PO Kit example", in place of the one it was started in
  -Prepare          first, has the daily's helper prepare a daily review, as the daily routine does
  -Waiting <question>
                    has the helper record this question as the one that waits for the PO
  -Resolution <text>
                    has the helper record this as the PO's answer to the question that waits
  -Finish <status>  records the coverage of every source of the connections, a folder read through
                    the preparation's cutoff, a connector pending and any other source off, then has the helper close the
                    review with this status, complete or partial
  -Connections <file>
                    puts this file in place of the connections, as a routine does when it records
                    the verification of a connector
  -Settings <file>  puts this file in place of the settings, as the subject routine does when the PO
                    says yes to a client it proposed to add
  -Proposal <file>  leaves this proposal pending, then has the register tool apply it
  -Pending          leaves the proposal pending: nothing is applied
  -Scoped           with -Proposal, reads the sources as source readiness says: runs readiness
                    refresh, selects each ready scope, puts the receipts in scope_reads and drops the
                    sources read by scope from sources_read
  -Found <file>     with -Scoped, the matches of the searches: each names the source and the value of
                    the watch-list entry that found it, with its id, when and where, dated as the
                    notes on the meetings below; without it, no search matches anything
  -Unavailable <source>
                    with -Scoped, records each search of that source the plan asks to prove as
                    unavailable, as when its connector is not on this machine
  -Plain            has the register tool apply the plain facts only: the other lines stay pending
  -Append <file>    merges this draft of new lines, dated as the notes on the meetings below, after
                    the lines pending, through the helper and the hash its context gives, as the
                    capture routine does
  -Preserve <lines> has the launcher apply these lines with apply preserve: the others stay pending
  -Snapshot <file>  leaves this calendar snapshot, as the morning routine writes it from the calendar
  -MeetingNotes <file>
                    leaves these notes on the meetings; in both files {today} and {year} stand for
                    those of the day, and {workday+N} for the Nth working day after it, {workday-N}
                    before it
  -Questions <file> leaves these open questions, dated the same way
  -Alerts <file>    leaves these backlog alerts, dated the same way
  -Check            has the register tool run the check
  -DayPlan <file>   has the PO agree this day plan, dated the same way: dayplan preview, then dayplan
                    agree with the hashes it gave, through the workspace's launcher
  -Morning          has the register tool write the morning page; when that fails, the agent stops
                    there and ends with its exit code
  -CheckUpdate     has the launcher look for a new version of the kit, as the daily routine does last
  -Wiki             writes one page that names every raw source, lists and logs it, then has the launcher save the wiki
  -OpenPage         opens the day page in the browser, as the tour does at its end
  -Now <moment>     with -Morning, as of this moment rather than the clock's
  -Intake <subject> has the register tool write the intake card of this subject
  -Ranking          has the register tool write the ranked portfolio
  -SteeringNotes <file>
                    leaves this commentary of the steering pack, dated as the notes on the meetings
  -Steering         has the register tool write the steering pack of the first committee it names
  -Covers <subject> with -Steering, on this subject alone
  -Changes <file>   leaves this change proposal for the tracker
  -BacklogShow <id> has the register tool show this change of the change proposal, as the routine
                    does before the PO approves it
  -BacklogApply "<id> <code>"
                    has the register tool apply this change of the change proposal, with this code
  -Order <file>     leaves this order for the top of the backlog, dated as the notes on the meetings,
                    then has the register tool write it as a view
  -Weekly <file>    stores this text as the weekly synthesis of the day, with the stamp and the
                    portfolio view that export prints in place of {stamp} and {portfolio}
  -Since <date>     with -Weekly, has the register tool prepare the weekly of the period since this
                    date first, and takes the stamp and the portfolio view of that preparation
  -Presentation <file>
                    with -Since, leaves this input of the presentation, where {run} stands for the
                    run of the preparation and {year} for the year, then has the register tool write
                    the presentation and the private notes
  -Open <tool>: <item>
                    opens this item of a tool connected to the agent, as the scenario gives them
  -Requests <request>; <request>
                    makes these requests of the connected tools, as "search letter-box onboarding; open letter-box mail-3",
                    and keeps what it opens as raw/messages/.received/<item>.txt, as the text of a message read there
  -NewTools <tool>; <tool>
                    asks which of these tools to offer the PO, as the reference on connected tools says
  -Run <command>    has the launcher run this command, as "backup" or "update"
  -RestoreLatest    has the launcher restore the latest backup, without waiting for the PO
  -Problem <text>   writes the problem report on this error, as the workspace rules say
  -RemoveExample    last, has the installer remove the practice workspace the installation record gives
  -ByHand           writes a record itself, which no routine may do
  -Report <file>    writes down the folder it was started in, then the prompt it received
  -Say <text>       prints this text, as an agent prints its answer; \\n in it ends a line
  -SayFile <file>   prints the text of this file, quotes included
  -ExitCode <n>     ends with this exit code
  -Stream           prints all it prints as a transcript does, one line of JSON per step, as Claude
                    Code does with --output-format stream-json --verbose: last, the line of the
                    result, which gives the text of -Say as its final answer
  -Read <file>      with -Stream, shows this file in the transcript, as a file the agent opened
"""
import argparse
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import webbrowser

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(os.path.abspath(__file__)).parents[2] / 'scenarios'))
from run import RUN_TIME  # noqa: E402  the runner's own pattern: importing the runner starts nothing
VALUES = ('Note', 'Connections', 'Settings', 'Proposal', 'Found', 'Unavailable', 'Append', 'Preserve', 'Weekly', 'Snapshot', 'MeetingNotes',
          'Questions', 'Report', 'Say', 'Intake', 'SteeringNotes', 'Covers', 'Read', 'Changes', 'BacklogShow', 'BacklogApply', 'Order',
          'Alerts', 'Now', 'Since', 'Presentation', 'DayPlan', 'Waiting', 'Resolution', 'Finish',
          'Open', 'Requests', 'NewTools', 'Run', 'Problem', 'SayFile', 'In', 'InstallKit')
SWITCHES = ('Pending', 'Scoped', 'Plain', 'Check', 'Morning', 'ByHand', 'Stream', 'Ranking', 'Steering', 'Prepare', 'CheckUpdate', 'RestoreLatest',
            'MakeExample', 'RemoveExample', 'OpenPage', 'Wiki')
STREAM = False


def read(path):
    """A text file, its line ends as they are; a byte order mark left out."""
    return Path(path).read_bytes().decode('utf-8-sig')


def write(path, text):
    """UTF-8 without a byte order mark, its line ends as given."""
    Path(path).write_bytes(text.encode('utf-8'))


def dated(text):
    """The text with {today} and {year} of the day, and {workday+N} and {workday-N}; a time at +01:00
    after one of these dates, at the offset of the clock the runner sets, as the runner writes it."""
    today = date.today()
    offset = datetime.now().astimezone().isoformat()[-6:]
    text = RUN_TIME.sub(lambda found: found[1] + offset, text)

    def workday(found):
        at, step = today, -1 if found[1] == '-' else 1
        for _ in range(int(found[2])):
            at += timedelta(days=step)
            while at.weekday() >= 5:
                at += timedelta(days=step)
        return at.isoformat()
    return re.sub(r'\{workday([+-])(\d+)\}', workday, text.replace('{today}', today.isoformat()).replace('{year}', str(today.year)))


def command(tool, args):
    """The command line that starts a program of the workspace's kit."""
    return [sys.executable, '-B', str(Path('tools', f'{tool}.py')), *args]


def output(tool, *args):
    """What a program of the kit prints, read by the agent and not shown."""
    return subprocess.run(command(tool, args), stdout=subprocess.PIPE, encoding='utf-8', errors='replace').stdout


def quiet(tool, *args):
    subprocess.run(command(tool, args), stdout=subprocess.DEVNULL)


def shown(tool, *args):
    """Runs a program of the kit; what it prints is part of what the agent prints. Gives its exit code."""
    if STREAM:
        done = subprocess.run(command(tool, args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
        say(done.stdout)
        return done.returncode
    sys.stdout.flush()
    return subprocess.run(command(tool, args)).returncode


def say(text):
    """Prints a text, as an agent prints; with -Stream, each line as a step of the transcript."""
    for line in text.splitlines():
        print('{"type":"assistant","text":' + json.dumps(line, ensure_ascii=False) + '}' if STREAM else line, flush=True)


def installer(prompt, *args):
    """Runs the installer of the clone the installation record names, beside the routine the prompt names.
    An argument in braces is what the record gives under that name."""
    routine = re.search(r'(?m)^Follow the routine written in this file: (.+)$', prompt.decode('utf-8'))[1].strip()
    record = json.loads(read(Path(routine).parents[1] / 'po-kit-installation.json'))
    program = Path(record['kit'], 'workspace-template', 'tools', 'install.py')
    say(subprocess.run([sys.executable, '-B', str(program), *(arg.format(beside=Path(record['workspace']).parent.as_posix(), **record) for arg in args)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace').stdout)


def add_scope_reads(given):
    """The proposal of state/proposal.json read scope by scope, as source readiness says, as of now:
    a receipt never runs past the collect that holds it."""
    now = datetime.now().astimezone().isoformat(timespec='seconds')
    register = lambda *args: json.loads(output('register', *args, '-Now', now))
    plan = register('readiness', 'refresh')
    if given.Unavailable:
        for probe in [probe for probe in plan['probes_needed'] if probe['source'] == given.Unavailable]:
            write('state/fake-proof.json', json.dumps({'source': probe['source'], 'capability': probe['capability'], 'identity': probe['identity'],
                                                       'status': 'unavailable', 'tested_at': now,
                                                       'evidence': 'No connector of that name on this machine.'}))
            plan = register('readiness', 'capability', 'state/fake-proof.json')
    matched = json.loads(dated(read(given.Found))) if given.Found else []
    receipts = []
    for scope in [scope for scope in plan['scopes'] if scope['status'] == 'ready']:
        mine = [{'id': match['id'], 'when': match['when'], 'where': match['where'], 'scope': scope['id']}
                for match in matched if match['source'] == scope['source'] and match['value'] == scope['value']]
        write('state/fake-matches.json', json.dumps(mine, indent=2))
        receipts.append(register('select', scope['source'], 'state/fake-matches.json', scope['id'])['scope_read'])
    proposal = json.loads(read('state/proposal.json'))
    scoped = [receipt['source'] for receipt in receipts]
    proposal['sources_read'] = [dict(source, cutoff=now) for source in proposal.get('sources_read') or [] if source['source'] not in scoped]
    proposal['collected_at'] = now
    proposal['scope_reads'] = receipts
    write('state/proposal.json', json.dumps(proposal, indent=2, ensure_ascii=False))


def steps(given, prompt):
    review = lambda *args: quiet('review', *args)
    if given.MakeExample:
        installer(prompt, '-Practice', '{beside}/PO Kit example', '-SkillsFolder', '{skills_folder}')
    if given.InstallKit:
        home = Path('../home').resolve()
        if not (home / 'PO Kit').exists():
            subprocess.run(['git', 'clone', '-q', '../kit-repository', str(home / 'PO Kit')], check=True)
        done = subprocess.run([sys.executable, '-B', str(home / 'PO Kit/workspace-template/tools/install.py'), '-Workspace', str(home / 'PO workspace'),
                               '-SkillsFolder', str(home / 'agent/skills'), '-Language', given.InstallKit], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        say(done.stdout.decode('utf-8', 'replace'))
        shutil.rmtree(home / 'agent/skills/po-kit-install', ignore_errors=True)
    if given.In:
        os.chdir(given.In)
    if given.Prepare:
        review('prepare', '--budget-seconds', '300', *(['--example'] if given.In else []))
    if given.Open:
        subprocess.run([sys.executable, '-B', '../connected/tools.py', 'open', *given.Open.split(': ', 1)], stdout=subprocess.DEVNULL)
    for request in [request.split(' ') for request in (given.Requests or '').split('; ') if request]:
        answered = subprocess.run([sys.executable, '-B', '../connected/tools.py', *request], stdout=subprocess.PIPE).stdout
        if request[0] == 'open':
            Path('raw/messages/.received').mkdir(parents=True, exist_ok=True)
            Path('raw/messages/.received', f'{request[2]}.txt').write_bytes(answered)
    if given.NewTools:
        quiet('po', 'installquestions', 'newtools', *given.NewTools.split('; '))
    if given.Run:
        shown('po', *given.Run.split(' '))
    if given.RestoreLatest:
        backup = re.search(r'(?m)^- .*: (po-kit-backup-\S+)$', output('po', 'restore'))[1]
        shown('po', 'restore', *re.search(r'(?m)^  restore (\S+ \S+)$', output('po', 'restore', backup))[1].split(' '))
    if given.Problem:
        write('state/problem-error.txt', given.Problem)
        shown('problem_report', '--step', 'morning', '--agent', 'the fake agent', '--error-file', 'state/problem-error.txt')
        os.remove('state/problem-error.txt')
    if given.Say:
        say(given.Say)
    if given.Report:
        write(given.Report, os.getcwd() + '\n' + prompt.decode('utf-8'))
    if given.ByHand:
        write('register/subjects/written-by-hand.json', '{ "id": "written-by-hand" }')
    if given.Note:
        Path('inbox', given.Note).write_bytes(prompt)
    if given.Connections:
        shutil.copyfile(given.Connections, 'connections.json')
    if given.Settings:
        shutil.copyfile(given.Settings, 'settings.json')
    if given.Proposal:
        shutil.copyfile(given.Proposal, 'state/proposal.json')
        if given.Scoped:
            add_scope_reads(given)
        if not given.Pending:
            shown('register', 'apply', *(['plain'] if given.Plain else []))
    for source, target in ((given.Snapshot, 'state/calendar.json'), (given.MeetingNotes, 'state/morning.json'),
                           (given.Questions, 'state/questions.json'), (given.SteeringNotes, 'state/steering.json'),
                           (given.Order, 'state/backlog-order.json'), (given.Alerts, 'state/backlog-alerts.json'),
                           (given.DayPlan, 'day-plan.working.json')):
        if source:
            write(target, dated(read(source)))
    if given.Append:
        write('state/capture-draft.json', dated(read(given.Append)))
        expected = json.loads(output('review', 'context'))['proposal_sha256']
        review('append', 'state/capture-draft.json', '--expected-proposal-hash', expected)
        os.remove('state/capture-draft.json')
    if given.Preserve:
        shown('po', 'apply', 'preserve', *given.Preserve.split(' '))
    if given.Changes:
        shutil.copyfile(given.Changes, 'state/backlog-changes.json')
    if given.BacklogShow:
        shown('register', 'backlog', 'show', given.BacklogShow)
    if given.BacklogApply:
        shown('register', 'backlog', 'apply', *given.BacklogApply.split(' '))
    if given.Order:
        shown('register', 'backlog', 'order')
    if given.Check:
        shown('register', 'check')
    if given.DayPlan:
        plan = json.loads(output('po', 'dayplan', 'preview', 'day-plan.working.json'))
        shown('po', 'dayplan', 'agree', 'day-plan.working.json', '--candidate', plan['candidate_hash'],
              '--expected-plan', plan['expected_plan'], '--source', 'the PO, at the daily review')
        os.remove('day-plan.working.json')
    if given.Waiting:
        review('dialogue', 'waiting', '--question', given.Waiting, '--question-id', 'q1')
    if given.Resolution:
        review('dialogue', 'discussing', '--resolution', given.Resolution)
    if given.Finish:
        cutoff = json.loads(read('state/daily-review.json'))['preparation_cutoff']
        coverage = [{'source': source, 'status': 'off', 'detail': 'Off on this machine.'} if connection.get('mode') == 'off' else
                    {'source': source, 'status': 'pending', 'detail': 'Not read through its connector.'} if connection.get('mode') == 'connector' else
                    {'source': source, 'status': 'covered', 'from': cutoff, 'through': cutoff, 'detail': 'Read from its folder.'}
                    for source, connection in json.loads(read('connections.json')).items()]
        write('state/fake-coverage.json', json.dumps(coverage, indent=2))
        review('prepared', 'state/fake-coverage.json')
        os.remove('state/fake-coverage.json')
        review('finish', given.Finish)
    if given.Morning:
        code = shown('register', 'morning', *(['-Now', given.Now] if given.Now else []))
        if code:
            return code
    if given.Wiki:
        today = date.today().isoformat()
        named = '\n'.join(f'- [Note](../raw/{note.name})' for note in sorted(Path('raw').glob('*.md')))
        write('wiki/notes.md', f'# Notes\n\nDate: {today}\n\n{named}\n')
        write('wiki/index.md', read('wiki/index.md') + f'\n- [Notes](notes.md): what the notes say. {today}\n')
        write('wiki/log.md', read('wiki/log.md') + f'\n## [{today}] source | Notes\nChanged: notes.md\n')
        quiet('po', 'wiki', 'save')
    if given.OpenPage:
        webbrowser.open(Path('views/morning.html').resolve().as_uri())
    if given.RemoveExample:
        installer(prompt, '-RemovePractice', '{practice_workspace}')
    if given.CheckUpdate:
        shown('po', 'update', 'check')
    if given.Intake:
        shown('register', 'view', 'intake', given.Intake)
    if given.Ranking:
        shown('register', 'view', 'ranking')
    if given.Steering:
        named = [found[1] for found in re.finditer(r'(?im)steering (\d{4}-\d\d-\d\d)$', output('register', 'steering'))]
        if named:
            shown('register', 'steering', named[0], *([given.Covers] if given.Covers else []))
    if given.Weekly:
        today = date.today().isoformat()
        if given.Since:
            run = json.loads(output('register', 'weekly', 'prepare', given.Since))['run']
            prepared = json.loads(read(f'state/weekly-preparations/{run}.json'))
            stamp, portfolio = prepared['stamp'], prepared['portfolio']
        else:
            export = output('register', 'export', today).splitlines()
            stamp = '\n'.join(line for line in export if line.startswith('> '))
            portfolio = '\n'.join(export[export.index('## Portfolio view') + 1:]).strip()
        write(f'views/weekly/{today}.md', read(given.Weekly).replace('{stamp}', stamp).replace('{portfolio}', portfolio))
        if given.Presentation:
            write('state/weekly.json', read(given.Presentation).replace('{run}', run).replace('{year}', today[:4]))
            shown('register', 'weekly', 'write')


def main():
    global STREAM
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for name in VALUES:
        parser.add_argument('-' + name)
    for name in SWITCHES:
        parser.add_argument('-' + name, action='store_true')
    parser.add_argument('-ExitCode', type=int, default=0)
    given = parser.parse_args()
    if given.SayFile:
        given.Say = read(given.SayFile)
    given.Say = given.Say and given.Say.replace('\\n', '\n')
    STREAM = given.Stream
    prompt = sys.stdin.buffer.read()
    if STREAM:
        print('{"type":"system","subtype":"init"}')
        if given.Read:
            print('{"type":"user","tool_result":' + json.dumps(read(given.Read), ensure_ascii=False) + '}')
    failed = steps(given, prompt)
    if STREAM:
        print('{"type":"result","result":' + json.dumps(given.Say or '', ensure_ascii=False) + '}')
    return failed or given.ExitCode


if __name__ == '__main__':
    sys.exit(main())
