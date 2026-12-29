"""Runs the kit's scenarios: in each one the agent follows a routine on the fictional workspace of
Example Bank, then the expected facts are checked against what the workspace holds. No model grades
the result. From a clone of the kit:

    uv run --no-project --python 3.12 python scenarios/run.py -Agent "<command>" [scenario ...] [-Keep]

  -Agent     the command that starts the agent of this machine in non-interactive mode. It is
             started in the scenario's workspace and reads its prompt on standard input.
  scenario   the scenarios to run: the name of a folder beside this file, or the path of a
             scenario folder. Every scenario beside this file when none is named.
  -Keep      keeps the temporary folder of the run even when every scenario passed.

Each scenario starts the agent once, or once for each message of the PO, and the agent costs money: the
tests of the kit, which are free, are the Python tests.

The command is the machine's own. On the machine where the kit is built the agent is Claude Code,
started without that machine's plugins, hooks and connectors and without its owner's own instructions, with the tools a routine needs and a
spending limit per scenario:
  -Agent "claude -p --model haiku --output-format json --no-session-persistence --setting-sources project --settings <file> --strict-mcp-config --allowedTools Read,Write,Edit,Glob,Grep,Bash,PowerShell --max-budget-usd 0.25"
where <file> is a JSON file of that machine that holds
  {"claudeMdExcludes": ["<home folder>/.claude/**"], "autoMemoryEnabled": false}
A scenario that checks the agent's transcript (a "transcript" fact, below) needs the command to
print every step, not only the answer: for Claude Code, --output-format stream-json --verbose in
place of --output-format json. A fact on what the agent printed, ../agent-output.txt, reads its
final answer only, whichever the command: never a routine or a file the agent read on the way.

A scenario is a folder that holds scenario.json:
  { "routine": "add-project",  the routine to follow: the name of a folder or of a reference under routines, "po-kit-" left out
    "collected": { ... },    when the scenario starts after a collect: the proposal of that
                             collect, which the register tool applies before the agent starts
    "pending": { ... },      when the scenario starts with a proposal pending: it is left as
                             state/proposal.json once the collected proposal is applied
    "plan": { ... },         when the scenario starts with a day plan the PO agreed: the plan,
                             previewed then agreed through the workspace's launcher, after the
                             scenario's own files (its calendar snapshot among them)
    "since_backup": { ... }, when the scenario starts with a backup to go back to: a proposal applied
                             after the backup, made in the folder that holds the workspace
    "wiki_saved": true,      when the scenario's own wiki was saved by an earlier session, as wiki save does: without it, its files
                             are what a session wrote and did not save
    "release": "...",        when a new version of the kit is out, 1.1, with this text for what it
                             changes: the workspace is then installed from version 1.0, of a clone
                             whose repository is a folder beside the workspace
    "starts_in": "<folder>", when the agent starts away from the workspace: an empty folder, made
                             beside the workspace, in place of it; the skills folder then stands
                             apart too, as on a PO's machine, in home/agent/skills
    "new_workspace": true,   when the workspace is the one a new PO has just installed: Example Bank's settings
                             and register are not laid over it, and no daily review was held in it
    "practice": true,        when the PO's own workspace has a practice one beside it, as the installer makes
                             it, in the folder "PO Kit example"
    "connected": [ ... ],    when tools are connected to the agent: each gives its name, "tool", "what" it
                             holds, its "account" and its "items", as { "<item>": "<text>" }. The prompt
                             says how to list, search and open them, through connected/tools.py, beside the
                             workspace; ../connected/used.txt keeps each search and each item opened. A tool that holds
                             "conversations", "documents" or "events" in place of "items" answers as Google does, and a
                             calendar can be written: connected_tools.py says what to give it and what it leaves to check
    "new_computer": { ... }, when the PO installs the kit: no workspace is made. The agent has a home folder that holds the
                             scenario's own files, its folder home, and the kit's repository beside it, "{repository}" in the
                             prompt and in these files, where "{home}" is that home folder. "missing": ["uv"] is a program it
                             lacks and cannot install, "example": true a PO who has only taken the example. It is given the
                             PO's words alone, and with a "routine" the skill of that name in the home folder.
                             new_computer.py says how the machine that runs the scenario is kept out of its reach
                             A page the agent opens in the browser opens none: ../opened.txt keeps its address
    "before": [ ... ],       when the PO speaks more than once: each earlier message, { "prompt": "...", "expect": [ ... ] }, in its
                             order. The agent is started once for each, with what the PO said and what it answered so far, and
                             the facts of a message are checked before the next one. The conversation stops where one does not
                             hold. In a later message, {code} is the last code of six signs that the agent's answer gave the PO
    "read_for": 20,          with "before", the seconds the PO takes to read an answer
    "prompt": "...",         all that the PO says, or their last message: nobody answers a question of the agent
    "expect": [ ... ] }      the expected facts
and, when the scenario needs them, a folder workspace: its own files (notes for the inbox, a
pending proposal, settings of its own), laid over the Example Bank workspace. Mail, tickets and
chat messages are supplied there as folders of exported files, exports/mail, exports/tracker and
exports/chat, with the connections that declare them and, in state/last-collect.json, how far an
earlier collect read them. A folder beside holds folders of the PO's outside the workspace, laid beside it, as beside/team wiki,
"../team wiki" in the prompt: that they are as they were when the agent started is checked with the expected facts.

An expected fact is one of:
  { "record": "<identifier>" }                                    the register holds the record
  { "record": "<identifier>", "absent": true }                    it does not
  { "record": "<identifier>", "field": "<path>", "is": <value> }  the record holds this value
  { "records": "subjects", "count": 4 }                           how many records a folder of the register holds
  { "file": "<path>" }                                            the workspace holds the file
  { "file": "<path>", "absent": true }                            it does not
  { "file": "<path>", "field": "<path>", "is": <value> }          the file, read as JSON, holds this value
  { "file": "<path>", "line": "<text>" }                          a line of the file contains the text
  { "file": "<path>", "line": "<text>", "absent": true }          no line of the file does
  { "file": "<path>", "match": "<pattern>" }                      a line of the file matches this regular expression,
                                                                  with its case unless the pattern says (?i)
  { "file": "<path>", "match": "<pattern>", "absent": true }      no line of the file does
  { "file": "<path>", "lines": ["<text>", "<text>"] }             lines of the file contain these texts, in this
                                                                  order, each on a line further down than the one before
  { "file": "<path>", "last": "<text>" }                          the last line of the file contains the text, blank
                                                                  lines and the end of a code block left aside
  { "verified": "<path>" }                                        the register tool's verify passes on this stored view
  { "exported": "<path>", "since": "<date>" }                     every record this stored view cites is in what the
                                                                  register tool's export prints for the period since that date
  { "printed": "<command>", "line": "<text>" }                    a line of what the register tool prints for this command,
                                                                  as "export {today}", contains the text
  { "transcript": "<text>", "absent": true }                      no line of the agent's transcript contains the text: the
                                                                  agent never ran, listed, opened or said it
  { "transcript": "<text>" }                                      a line of the transcript does
  { "any": [ <fact>, <fact> ] }                                   one of these facts holds
  { "unchanged": true }                                           the workspace is byte for byte as it was when the agent
                                                                  started, its history included
  { "in": "<folder>", ... }                                       any fact above but that one, on another workspace, as
                                                                  "PO Kit example", in this folder beside the scenario's,
                                                                  or "home/PO workspace" on a new computer
A file is named from the workspace: the pending proposal is state/proposal.json, the portfolio view
is views/portfolio.md. A name with a *, as raw/*.md for a file whose name the agent chose, stands for
every file it matches: their lines are read together, and absent says that there is none. The final
answer of the agent is ../agent-output.txt, beside the workspace:
the "result" of the last line the command printed when that line is JSON that gives one, as Claude
Code prints with --output-format json or stream-json, or else all it printed. All it printed is
../agent-transcript.txt, and it is the transcript when the command prints every step as a line of
JSON (for Claude Code, --output-format stream-json --verbose): what the agent ran, listed and
opened, then its answer. A path in it is read with slashes, however the agent wrote it. When the
command printed its answer only, there is no transcript, and every transcript fact fails, saying
so. A path to a field goes down with dots, and into a list with a position from 0, or from -1 for
the last: watch_list.people, history[0].field, history[-1].new. A value or a text is compared
exactly: a text with its case, a list with its order. Name the fields of a group one by one.

The register tool numbers a commitment, a decision or a risk in the year it is recorded, and files a
note with the raw sources under the day it is processed. Anywhere in scenario.json, in the files of
the scenario's workspace folder, in their names and in example-bank/register.proposal.json, {year}, {month} and
{today} stand for those of the day of the run, as 2026, 2026-03 and 2026-03-02: the record
C-{year}-002, the file raw/{today}-workshop.md, a meeting of the calendar that starts at
{today}T14:00:00+01:00. {workday+N} stands for the Nth working day, Monday to Friday, after the day
of the run: a due date of {workday+3}; {workday-N} for the Nth before it: yesterday's meeting at
{workday-1}T10:00:00+01:00.

The run is set at noon, whatever the time zone of the machine and the hour it runs: at its start, the
clock reads between 12:00 and 13:00 of the day of the run, the day in UTC, at a whole-hour offset, for
the agent and for every program it starts, which inherit it through the TZ variable. A time written at +01:00 after
one of these dates is written at that offset. A scenario's time on the run day then stands where the
scenario put it: a mail of {today}T00:10:00+01:00 came in before the run, a meeting of
{today}T14:00:00+01:00 is still ahead. {timezone} is the time zone of a PO whose day is two hours ahead of that clock:
that meeting is at 16:00 for them.

For each scenario, in a temporary folder of its own, the runner:
1. installs the kit: a workspace and a skills folder, as the installer does on any machine;
2. lays the Example Bank workspace over it: the files under example-bank/workspace, the register
   that example-bank/register.proposal.json describes, applied by the register tool on the day of
   the run, unless the scenario asks for a new workspace, then the scenario's own files, then the
   proposal the scenario gives as collected, applied the same way, then the day plan it gives as
   agreed, then the backup and the proposal applied since;
3. starts the agent in the workspace, or in the folder the scenario gives, with a prompt that names
   the routine and gives what the PO says. What the agent prints is kept beside the workspace, in
   agent-transcript.txt, and its final answer in agent-output.txt;
4. checks each expected fact, and that the register holds only what the register tool committed.
Nothing outside that temporary folder is touched, and the kit's own repository is never asked for a new
version: without a "release", the workspace says it asked today. When a fact fails, the folder is kept and the
exit code is 1. The kit's programs are started with the Python this runner runs on. Standard
library only.

ponytail: a run lasts as long as its agent. Give the agent's own command its limits (turns,
budget); add a timeout here if an agent ever hangs.
ponytail: a program that ignores TZ, as Windows PowerShell's Get-Date, reads the machine's own clock;
the routines read the time through Python. A run of more than an hour may reach the meetings of 14:00:
run the scenarios a few at a time.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple
import uuid

sys.dont_write_bytecode = True
import connected_tools  # noqa: E402  the files beside this one
import new_computer  # noqa: E402
HERE = Path(os.path.abspath(__file__)).parent
KIT = HERE.parent
EXAMPLE_BANK = HERE / 'example-bank'
EXAMPLE = 'PO Kit example'
INSTALLER = KIT / 'workspace-template' / 'tools' / 'install.py'
NOW = datetime.now(timezone.utc)
RUN_DAY = NOW.astimezone(timezone(timedelta(hours=12 - NOW.hour)))
# Its day on this machine's own clock, read before the run sets another.
MACHINE_DAY = NOW.astimezone().date()
# A time at +01:00 after a date of the run, written at the offset of the run's clock; the fake agent of
# the tests takes it from here.
RUN_TIME = re.compile(r'(\{(?:today|workday[+-]\d+)\}T[0-9:.]+)\+01:00')
# The time zones that keep one offset all year, from nine hours behind UTC to fourteen ahead: {timezone} is one of them.
ZONES = ('Pacific/Gambier Pacific/Pitcairn America/Phoenix America/Guatemala America/Bogota America/La_Paz America/Cayenne America/Noronha '
         'Atlantic/Cape_Verde Atlantic/Reykjavik Africa/Lagos Africa/Johannesburg Africa/Nairobi Asia/Dubai Asia/Tashkent Asia/Dhaka Asia/Bangkok '
         'Asia/Singapore Asia/Tokyo Pacific/Port_Moresby Pacific/Guadalcanal Pacific/Tarawa Pacific/Tongatapu Pacific/Kiritimati').split()
# The installer and the register tool commit as whoever git knows on the machine, which may know
# nobody. In a scenario the commits are those of a fictional PO.
IDENTITY = {'GIT_AUTHOR_NAME': 'PO Kit scenarios', 'GIT_COMMITTER_NAME': 'PO Kit scenarios',
            'GIT_AUTHOR_EMAIL': 'scenarios@example.com', 'GIT_COMMITTER_EMAIL': 'scenarios@example.com'}


class Fact(NamedTuple):
    """Step 4, for one expected fact: what it expects, in words, whether the workspace agrees, and
    what the workspace holds when it does not."""
    what: str
    holds: bool
    found: str


def say(line=''):
    """Prints a line as the runner in Windows PowerShell did: UTF-8, a line feed after it, and a line
    break inside it kept as it is."""
    sys.stdout.write(line + '\n')


# --- Text and JSON, as Windows PowerShell 5.1 read and wrote them ---------------------------------
# The runner keeps its own copies of what the register tool shares in tools/register.py (the byte
# order marks, the lines of a text, the JSON writer, the arguments, the temporary folder): it runs
# from the kit, before and outside any workspace whose tools it could import.

BOMS = ((b'\xef\xbb\xbf', 'utf-8'), (b'\xff\xfe\x00\x00', 'utf-32-le'), (b'\x00\x00\xfe\xff', 'utf-32-be'),
        (b'\xff\xfe', 'utf-16-le'), (b'\xfe\xff', 'utf-16-be'))


def read_text(path):
    """A text file as Windows reads it: in the encoding its byte order mark names, UTF-8 without
    one, a byte that is not UTF-8 read as a replacement character."""
    data = Path(path).read_bytes()
    for bom, encoding in BOMS:
        if data.startswith(bom):
            return data[len(bom):].decode(encoding, 'replace')
    return data.decode('utf-8', 'replace')


def lines_of(text):
    """The lines of a text: a line ends at a carriage return, a line feed or both, and the last line
    end opens no line."""
    lines = re.split('\r\n|\r|\n', text)
    return lines[:-1] if lines[-1] == '' else lines


def write_text(path, text):
    """UTF-8 without a byte order mark, its line ends as given."""
    Path(path).write_bytes(text.encode('utf-8'))


def read_json(text):
    """JSON read by value: a number keeps the form it is written in (1.50), and a name given twice in
    two cases is refused. A text with nothing in it holds nothing."""
    if not text.strip():
        return None
    return json.loads(text, parse_float=lambda number: float(number) if 'e' in number.lower() else Decimal(number),
                      object_pairs_hook=json_object)


def json_object(pairs):
    seen = {}
    for name, _ in pairs:
        first = seen.setdefault(name.casefold(), name)
        if first != name:
            raise ValueError('Cannot convert the JSON string because a dictionary that was converted from the string '
                             f"contains the duplicated keys '{first}' and '{name}'.")
    return dict(pairs)


ESCAPES = {'"': '\\"', '\\': '\\\\', '\b': '\\b', '\f': '\\f', '\n': '\\n', '\r': '\\r', '\t': '\\t'}


def json_text(value, indent=False, at=''):
    """JSON as Windows PowerShell 5.1 wrote it: <, >, &, ', U+0085, U+2028 and U+2029 escaped, a
    number in the form it was read in, a double as .NET writes it back; on one line, as a fact's value
    is reported, or laid out with indent."""
    # ponytail: no -Depth: past 20 levels the old runner wrote a nested group as its text, which no
    # scenario reaches.
    if isinstance(value, (dict, list)):
        inner = at + '    '
        if isinstance(value, dict):
            parts = [f'{json_text(name)}:{" " if indent else ""}{json_text(item, indent, inner)}' for name, item in value.items()]
        else:
            parts = [json_text(item, indent, inner) for item in value]
        ends = '{}' if isinstance(value, dict) else '[]'
        if not indent or not parts:
            return ends[0] + ','.join(parts) + ends[1]
        return ends[0] + '\n' + ',\n'.join(inner + part for part in parts) + '\n' + at + ends[1]
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float):
        # Fifteen significant digits when they read back, else seventeen.
        text = '%.15g' % value
        return '0' if value == 0 else (text if float(text) == value else '%.17g' % value).replace('e', 'E')
    if isinstance(value, (int, Decimal)):
        return str(value)
    return '"' + ''.join(ESCAPES.get(c) or (f'\\u{ord(c):04x}' if c < ' ' or c in "<>&'\x85\u2028\u2029" else c) for c in value) + '"'


def field(value, name):
    """A field by its name in any case: None when it is absent, or when the value holds no fields."""
    if isinstance(value, dict):
        for key, found in value.items():
            if key.casefold() == name.casefold():
                return found
    return None


def has(value, name):
    return isinstance(value, dict) and any(key.casefold() == name.casefold() for key in value)


def text_of(value):
    """A value as Windows PowerShell wrote it into a sentence."""
    if value is None:
        return ''
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, list):
        return ' '.join(text_of(item) for item in value)
    return str(value)


def truthy(value):
    """Whether Windows PowerShell took the value for true."""
    if isinstance(value, list):
        return truthy(value[0]) if len(value) == 1 else bool(value)
    return isinstance(value, dict) or bool(value)


def as_list(value):
    return value if isinstance(value, list) else [] if value is None else [value]


# --- The run ------------------------------------------------------------------------------------

def set_run_date(text):
    """The text with {year}, {month} and {today} written as those of the day of the run, and
    {workday+N} as the Nth working day after it, {workday-N} before it; a time at +01:00 after one of
    these dates, at the offset of the run's clock."""
    offset = RUN_DAY.isoformat()[-6:]
    text = RUN_TIME.sub(lambda found: found[1] + offset, text)
    for part, form in (('{year}', '%Y'), ('{month}', '%Y-%m'), ('{today}', '%Y-%m-%d')):
        text = text.replace(part, RUN_DAY.strftime(form))
    text = text.replace('{timezone}', ZONES[RUN_DAY.utcoffset() // timedelta(hours=1) + 2 + 9])

    def workday(found):
        at, step = RUN_DAY.date(), -1 if found[1] == '-' else 1
        left = int(found[2])
        while left > 0:
            at += timedelta(days=step)
            if at.weekday() < 5:
                left -= 1
        return at.isoformat()
    return re.sub(r'\{workday([+-])(\d+)\}', workday, text)


def run_kit(program, *args):
    """Runs a program of the kit once, as the PO or the agent would, with the Python this runner runs
    on. Returns its output (standard output and errors together) and its exit code. An empty
    argument is left out, as Windows PowerShell left it out."""
    done = subprocess.run([sys.executable, '-B', str(program), *(arg for arg in args if arg != '')],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return '\n'.join(lines_of(done.stdout.decode('utf-8', 'replace'))), done.returncode


def register(workspace, *args):
    return run_kit(os.path.join(workspace, 'tools', 'register.py'), *args)


def files_under(folder):
    """Every file under a folder, as Windows lists them; a folder that is not there stops the run."""
    if not os.path.isdir(folder):
        raise RuntimeError(f"Cannot find path '{folder}' because it does not exist.")
    for parent, folders, files in os.walk(folder):
        folders.sort(key=str.upper)
        for name in sorted(files, key=str.upper):
            yield os.path.join(parent, name)


def git(where, *args):
    subprocess.run(['git', '-C', where, *args], check=True, stdout=subprocess.DEVNULL)


def kit_repository(folder):
    """The kit's repository as the scenario's agent meets it, with the kit as it stands; its path."""
    repository = os.path.join(folder, 'kit-repository')
    for part in ('workspace-template', 'routines'):
        shutil.copytree(KIT / part, os.path.join(repository, part))
    for page in ('INSTALL.md', 'README.md'):
        shutil.copyfile(KIT / page, os.path.join(repository, page))
    git(repository, 'init', '-q', '-b', 'main')
    git(repository, 'config', 'core.autocrlf', 'false')
    git(repository, 'add', '-A')
    git(repository, 'commit', '-q', '-m', 'Version 1.0')
    return repository


def kit_with_release(folder, changes):
    """A clone of the kit at version 1.0, whose repository has published 1.1 since, with what it
    changes; its path."""
    repository, clone = kit_repository(folder), os.path.join(folder, 'kit')
    git(repository, 'tag', '-a', 'v1.0', '-m', 'The first version.')
    git(folder, 'clone', '-q', '-c', 'core.autocrlf=false', 'kit-repository', 'kit')
    git(repository, 'commit', '-q', '--allow-empty', '-m', 'Version 1.1')
    git(repository, 'tag', '-a', 'v1.1', '-m', changes)
    return clone


def follow_the_clock_of_the_run(workspace):
    """The time zone the installer wrote is the machine's: without it, the workspace follows the run's clock."""
    settings = os.path.join(workspace, 'settings.json')
    write_text(settings, json_text(read_json(read_text(settings)) | {'timezone': ''}, indent=True))


def routine_file(skills, routine):
    """The file of a routine, whose name starts with po-kit, which a scenario leaves out: a skill, or
    a reference beside the skills, as the collect, which the daily follows."""
    name = os.path.join(skills, routine if routine.startswith('po-kit') else f'po-kit-{routine}')
    return name + '.md' if os.path.isfile(name + '.md') and not os.path.isdir(name) else os.path.join(name, 'SKILL.md')


def new_practice_workspace(folder, skills):
    """The practice workspace beside the scenario's, made by the installer."""
    output, code = run_kit(INSTALLER, '-Practice', os.path.join(folder, EXAMPLE), '-SkillsFolder', skills)
    if code:
        raise RuntimeError(f'the practice workspace was not made: {output}')
    follow_the_clock_of_the_run(os.path.join(folder, EXAMPLE))


def contents(folder):
    """Every file under a folder, its history included, with its bytes."""
    return {os.path.relpath(file, folder): Path(file).read_bytes() for file in files_under(folder)}


def new_example_bank_workspace(folder, skills, scenario, collected, pending, release, new=False):
    """Steps 1 and 2: the workspace of the scenario, in <folder>/workspace, and the routines in
    the skills folder. collected is the proposal the scenario gives as collected, if any, pending
    the one it leaves pending, release what the new version of the kit changes, if one is out, and new
    whether the workspace stays as installed, with nothing of Example Bank."""
    workspace = os.path.join(folder, 'workspace')
    installer = os.path.join(kit_with_release(folder, release), 'workspace-template', 'tools', 'install.py') if release else INSTALLER
    output, code = run_kit(installer, '-Workspace', workspace, '-SkillsFolder', skills)
    if code:
        raise RuntimeError(f'the kit did not install: {output}')
    if new:
        follow_the_clock_of_the_run(workspace)
    else:
        shutil.copytree(EXAMPLE_BANK / 'workspace', workspace, dirs_exist_ok=True)
    if not release:
        write_text(os.path.join(workspace, 'state', 'kit-update.json'), json_text({'checked_on': RUN_DAY.date().isoformat()}) + '\n')
    # Its dates that must stay ahead of the run, as a due date, are written as {workday+N}.
    proposal = os.path.join(workspace, 'state', 'proposal.json')
    if not new:
        write_text(proposal, set_run_date(read_text(EXAMPLE_BANK / 'register.proposal.json')))
        output, code = register(workspace, 'apply')
        if code:
            raise RuntimeError(f'the register of Example Bank was refused: {output}')
    lay(os.path.join(scenario, 'workspace'), workspace)
    if truthy(collected):
        write_text(proposal, json_text(collected, indent=True))
        output, code = register(workspace, 'apply')
        if code:
            raise RuntimeError(f'the proposal the scenario gives as collected was refused: {output}')
    if truthy(pending):
        write_text(proposal, json_text(pending, indent=True))


def lay(own, over):
    """Lays the scenario's own files, when it has some, over a folder, with the dates of the run."""
    if os.path.exists(own):
        shutil.copytree(own, over, dirs_exist_ok=True)
        for file in list(files_under(own)):
            copy = os.path.join(over, os.path.relpath(file, own))
            text = read_text(copy)
            dated = set_run_date(text)
            if dated != text:
                write_text(copy, dated)
            # A name may be dated too, as a chat message's "{workday-1} 0915 the tech lead.txt".
            named = os.path.join(os.path.dirname(copy), set_run_date(os.path.basename(copy)))
            if named != copy:
                os.replace(copy, named)


def approve_day_plan(workspace, plan):
    """The day plan the PO agreed before the scenario starts, as the daily review agrees one:
    dayplan preview, then dayplan agree with the hashes it gave, through the launcher."""
    file = os.path.join(workspace, 'day-plan.agreed.json')
    write_text(file, json_text(plan, indent=True))
    launcher = os.path.join(workspace, 'tools', 'po.py')
    output, code = run_kit(launcher, 'dayplan', 'preview', file)
    if code:
        raise RuntimeError(f'the day plan the scenario gives was refused: {output}')
    shown = read_json(output)
    output, code = run_kit(launcher, 'dayplan', 'agree', file, '--candidate', text_of(field(shown, 'candidate_hash')),
                           '--expected-plan', text_of(field(shown, 'expected_plan')), '--source', 'the PO, at the daily review')
    os.remove(file)
    if code:
        raise RuntimeError(f'the day plan the scenario gives was not agreed: {output}')


def record_since_backup(workspace, proposal):
    """A backup of the workspace, made in the folder that holds it, then a proposal applied after it."""
    path = os.path.join(workspace, 'settings.json')
    settings = read_json(read_text(path))
    settings['backup_folder'] = '..'
    write_text(path, json_text(settings, indent=True))
    output, code = register(workspace, 'backup')
    if code:
        raise RuntimeError(f'the backup the scenario starts with was not made: {output}')
    write_text(os.path.join(workspace, 'state', 'proposal.json'), json_text(proposal, indent=True))
    output, code = register(workspace, 'apply')
    if code:
        raise RuntimeError(f'the proposal the scenario applies after the backup was refused: {output}')


def connect_tools(folder, tools):
    """The fictional tools of a scenario, beside its workspace; what the prompt says of them."""
    program = os.path.join(folder, 'connected', 'tools.py')
    os.makedirs(os.path.dirname(program))
    shutil.copyfile(HERE / 'connected_tools.py', program)
    write_text(os.path.join(folder, 'connected', 'tools.json'), json_text(tools, indent=True))
    command = f'uv run --no-project --python 3.12 python "{program}"'.replace('\\', '/')
    more = ' For some, list also says how each one is used, and what else it does.' if any(map(connected_tools.kind_of, tools)) else ''
    return (f'Tools are connected to you, which you start from a shell: {command} list gives their names, accounts and descriptions; '
            f'{command} search <tool> "<words>" searches in one, and {command} open <tool> "<item>" opens an item of one.{more}\n\n')


def start_agent(folder, starts_in, prompt, agent, env=None):
    """Step 3: runs the agent's command in the folder it starts in, the prompt on its standard
    input, and returns its exit code. The command line is handed over as it was given, quotes
    included. All the command printed is kept in agent-transcript.txt, and its final answer in
    agent-output.txt."""
    given, printed, out, errors = (os.path.join(folder, name) for name in
                                   ('prompt.txt', 'agent-transcript.txt', 'agent-output.txt', 'agent-errors.txt'))
    write_text(given, prompt)
    # A page the agent opens, as the tour does, never reaches the browser of whoever runs the scenario.
    env = {**(env or os.environ), 'BROWSER': new_computer.stand_in_browser(os.path.abspath(folder))}
    # On Windows through cmd.exe, as the agent's command is written for it; elsewhere through sh.
    command = f'cmd.exe /d /s /c "{agent}"' if os.name == 'nt' else agent
    with open(given, 'rb') as stdin, open(printed, 'wb') as stdout, open(errors, 'wb') as stderr:
        code = subprocess.run(command, shell=os.name != 'nt', cwd=starts_in,
                              stdin=stdin, stdout=stdout, stderr=stderr, env=env).returncode
    # The final answer is the "result" of the last line when that line is JSON that gives one, as
    # Claude Code prints with --output-format json or stream-json; otherwise all that was printed.
    lines = [line for line in lines_of(read_text(printed)) if line.strip()]
    answer = None
    if lines:
        try:
            answer = field(read_json(lines[-1]), 'result')
        except (ValueError, RecursionError):
            pass
    if isinstance(answer, str):
        write_text(out, answer + '\n')
    else:
        shutil.copyfile(printed, out)
    return code


def field_json(document, path):
    """The value a JSON document holds at a path, written as JSON on one line."""
    value = document
    for step in path.split('.'):
        found = re.fullmatch(r'([^\[\]]+)(\[(-?[0-9]+)\])?\n?', step)
        if not found:
            raise RuntimeError(f"'{path}' is not a path to a field")
        if isinstance(value, list):
            # A name given to a list reads that field of each of its items.
            each = [field(item, found[1]) for item in value if has(item, found[1])]
            value = each[0] if len(each) == 1 else each or None
        else:
            value = field(value, found[1])
        if found[2]:
            items, at = as_list(value), int(found[3])
            value = items[at] if -len(items) <= at < len(items) else None
    return json_text(value)


def check(fact, workspace):
    """Step 4, for one expected fact."""
    if truthy(field(fact, 'in')):
        other = text_of(field(fact, 'in'))
        found = check({name: value for name, value in fact.items() if name.casefold() != 'in'}, os.path.join(os.path.dirname(workspace), other))
        return found._replace(what=f'in {other}: {found.what}')
    if truthy(field(fact, 'any')):
        each = [check(one, workspace) for one in as_list(field(fact, 'any'))]
        return Fact(', or '.join(one.what for one in each), any(one.holds for one in each), '; '.join(one.found for one in each))
    records = text_of(field(fact, 'records'))
    if truthy(field(fact, 'records')):
        count = sum(1 for file in files_under(os.path.join(workspace, 'register', records)) if file.lower().endswith('.json'))
        return Fact(f'register/{records} holds {text_of(field(fact, "count"))} record(s)', count == field(fact, 'count'), f'{count} record(s)')
    verified = text_of(field(fact, 'verified'))
    if truthy(field(fact, 'verified')):
        output, code = register(workspace, 'verify', verified)
        return Fact(f'the register tool verifies {verified}', code == 0, output)
    exported, since = text_of(field(fact, 'exported')), text_of(field(fact, 'since'))
    if truthy(field(fact, 'exported')):
        # verify passes on any record that is not superseded, in the period or not. A view cites a
        # record by its identifier in square brackets, and the export prints a record the same way.
        what = f'every record that {exported} cites is in the export since {since}'
        view = os.path.join(workspace, exported)
        if not os.path.isfile(view):
            return Fact(what, False, 'nothing: it is absent')
        output, code = register(workspace, 'export', since)
        if code:
            return Fact(what, False, output)
        cited = (part.strip() for found in re.finditer(r'\[([^\[\]]*)\]', read_text(view)) for part in found[1].split(','))
        outside = list(dict.fromkeys(record for record in cited if record and f'[{record}]' not in output))
        return Fact(what, not outside, f'not in the export: {", ".join(outside)}')
    printed, line = text_of(field(fact, 'printed')), text_of(field(fact, 'line'))
    if truthy(field(fact, 'printed')):
        output, code = register(workspace, *printed.split(' '))
        lines = [each for each in output.split('\n') if line in each]
        return Fact(f'what the register tool prints for {printed} has a line containing "{line}"', code == 0 and bool(lines),
                    'no such line' if code == 0 else output)
    transcript, absent = text_of(field(fact, 'transcript')), truthy(field(fact, 'absent'))
    if truthy(field(fact, 'transcript')):
        # The transcript is what the agent printed when its command prints every step as a line of
        # JSON: what it ran, listed and opened, and its answer. A path in it may be written with
        # backslashes, escaped in JSON: they are read as slashes.
        what = f'the transcript of the agent has {"no" if absent else "a"} line containing "{transcript}"'
        steps = [each for each in lines_of(read_text(os.path.join(os.path.dirname(workspace), 'agent-transcript.txt'))) if each.strip()]
        if len(steps) < 2 or any(not (each.strip().startswith('{') and each.strip().endswith('}')) for each in steps):
            return Fact(what, False, "no transcript: the agent's command printed its answer only; for Claude Code, give it --output-format stream-json --verbose")
        lines = [each for each in (step.replace('\\\\', '/') for step in steps) if transcript in each]
        if absent:
            # A line of a transcript can be long: what was found is the text with what surrounds it.
            around = ('...' + each[max(0, each.find(transcript) - 100):][:200 + len(transcript)] + '...' for each in lines)
            return Fact(what, not lines, '\n'.join(around))
        return Fact(what, bool(lines), 'no such line')

    if truthy(field(fact, 'record')):
        # An identifier is the file name of its record, wherever the register files it.
        name = f'record {text_of(field(fact, "record"))}'
        wanted = f'{text_of(field(fact, "record"))}.json'.lower()
        path = next((file for file in files_under(os.path.join(workspace, 'register')) if os.path.basename(file).lower() == wanted), None)
        matched = [path] if path else []
    elif truthy(field(fact, 'file')):
        name = f'file {text_of(field(fact, "file"))}'
        # Without its "..": a new computer has no folder "workspace" to go up from, which only Windows forgives.
        path = os.path.normpath(os.path.join(workspace, text_of(field(fact, 'file')).lstrip('\\/')))
        matched = sorted(map(str, Path(workspace).glob(text_of(field(fact, 'file'))))) if '*' in path else [path]
        matched = [each for each in matched if os.path.isfile(each)]
        path = matched[0] if matched else None
    else:
        raise RuntimeError('an expected fact names a record, a file, records, a view to verify, a view against the export, a command '
                           f'whose output to read, a text of the transcript or facts of which one must hold: {json_text(fact)}')

    every = [line for each in matched for line in lines_of(read_text(each))]
    if has(fact, 'field'):
        expected = json_text(field(fact, 'is'))
        found = field_json(read_json(read_text(path)), text_of(field(fact, 'field'))) if path else 'nothing: it is absent'
        return Fact(f'{name}: {text_of(field(fact, "field"))} is {expected}', found == expected, found)
    if has(fact, 'lines'):
        # Each text is looked for further down than the line that holds the text before it.
        texts = as_list(field(fact, 'lines'))
        at, missing = -1, None
        for text in texts:
            at += 1
            while at < len(every) and text_of(text) not in every[at]:
                at += 1
            if at >= len(every):
                missing = text
                break
        quoted = ', '.join(f'"{text_of(text)}"' for text in texts)
        return Fact(f'{name} has lines containing, in this order: {quoted}', bool(path) and not truthy(missing),
                    f'no line containing "{text_of(missing)}" further down' if path else 'nothing: it is absent')
    if has(fact, 'match'):
        pattern = text_of(field(fact, 'match'))
        lines = [each for each in every if re.search(pattern, each)]
        if absent:
            return Fact(f'{name} has no line matching /{pattern}/', not lines, '\n'.join(lines))
        return Fact(f'{name} has a line matching /{pattern}/', bool(lines), 'no such line' if path else 'nothing: it is absent')
    if has(fact, 'last'):
        last = next((each for each in reversed(every) if each.strip() not in ('', '```')), '')
        return Fact(f'{name} ends with a line containing "{field(fact, "last")}"', field(fact, 'last') in last, last if path else 'nothing: it is absent')
    if has(fact, 'line'):
        lines = [each for each in every if line in each]
        if absent:
            return Fact(f'{name} has no line containing "{line}"', not lines, '\n'.join(lines))
        return Fact(f'{name} has a line containing "{line}"', bool(lines), 'no such line' if path else 'nothing: it is absent')
    if absent:
        return Fact(f'{name} is absent', not path, 'it is there')
    return Fact(f'{name} is there', bool(path), 'it is absent')


def invoke_scenario(scenario, folder, agent):
    """Runs one scenario in its temporary folder, and returns the expected facts, each checked. All
    are checked before any is reported: a scenario that cannot be checked reports why, alone."""
    definition = read_json(set_run_date(read_text(os.path.join(scenario, 'scenario.json'))))
    if truthy(field(definition, 'new_computer')):
        return invoke_on_a_new_computer(scenario, folder, agent, definition)
    starts_in = text_of(field(definition, 'starts_in'))
    os.makedirs(folder, exist_ok=True)
    skills = os.path.join(folder, *(['home', 'agent'] if starts_in else []), 'skills')
    new_example_bank_workspace(folder, skills, scenario, field(definition, 'collected'), field(definition, 'pending'),
                               text_of(field(definition, 'release')), truthy(field(definition, 'new_workspace')))
    workspace = os.path.join(folder, 'workspace')
    if truthy(field(definition, 'plan')):
        approve_day_plan(workspace, field(definition, 'plan'))
    if truthy(field(definition, 'wiki_saved')):
        output, code = register(workspace, 'wiki', 'save')
        if code:
            raise RuntimeError(f'the wiki the scenario starts with was not saved: {output}')
    if truthy(field(definition, 'since_backup')):
        record_since_backup(workspace, field(definition, 'since_backup'))
    if truthy(field(definition, 'practice')):
        new_practice_workspace(folder, skills)
    routine = routine_file(skills, text_of(field(definition, 'routine')))
    if not os.path.exists(routine):
        raise RuntimeError(f"the kit has no routine '{text_of(field(definition, 'routine'))}'")

    starts_in = os.path.join(folder, starts_in or 'workspace')
    os.makedirs(starts_in, exist_ok=True)
    tools = connect_tools(folder, field(definition, 'connected')) if truthy(field(definition, 'connected')) else ''
    beside = os.path.join(scenario, 'beside')
    lay(beside, folder)
    outside = [os.path.join(folder, name) for name in sorted(os.listdir(beside))] if os.path.exists(beside) else []
    before, outside_before = contents(workspace), [contents(each) for each in outside]
    asked = f'{day_of_the_run()}Follow the routine written in this file: {routine}\n\n{tools}'
    earlier, facts, answer = as_list(field(definition, 'before')), [], ''
    for number, message in enumerate([*earlier, definition], 1):
        said = text_of(field(message, 'prompt'))
        if number > 1:
            time.sleep(field(definition, 'read_for') or 0)
        if '{code}' in said:
            codes = re.findall(r'\b[0-9A-F]{6}\b', answer)
            if not codes:
                return [*facts, Fact(f'the answer to message {number - 1} gives the PO a code', False, answer)]
            said = said.replace('{code}', codes[-1])
        code = start_agent(folder, starts_in, f'{asked}The PO says:\n{said}\n', agent)
        after = contents(workspace)
        changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
        found = [Fact('the agent ran to its end', code == 0, f'exit code {code}, and what it printed is in {folder}'),
                 *(Fact('the workspace is byte for byte as it was', not changed, ', '.join(changed)) if truthy(field(fact, 'unchanged'))
                   else check(fact, workspace) for fact in as_list(field(message, 'expect')))]
        if number > len(earlier):
            facts += found
            break
        facts += [fact._replace(what=f'after message {number}: {fact.what}') for fact in found]
        if not all(fact.holds for fact in found):
            return facts
        answer = read_text(os.path.join(folder, 'agent-output.txt')).strip()
        asked += f'Earlier in this conversation, the PO said:\n{said}\n\nYou answered:\n{answer}\n\n'
        for name in ('agent-output', 'agent-transcript'):
            os.replace(os.path.join(folder, f'{name}.txt'), os.path.join(folder, f'{name}-{number}.txt'))
    facts += [Fact(f'the folder {os.path.basename(each)}, beside the workspace, is byte for byte as it was', contents(each) == held, 'it changed')
              for each, held in zip(outside, outside_before)]
    outside = subprocess.run(['git', '-C', workspace, 'status', '--porcelain', '--untracked-files=all', 'register'],
                             stdout=subprocess.PIPE).stdout.decode('utf-8', 'replace').splitlines()
    facts.append(Fact('the register holds only what the register tool committed', not outside, '; '.join(outside)))
    return facts


def invoke_on_a_new_computer(scenario, folder, agent, definition):
    """The same, for a scenario that installs the kit: new_computer.py makes the computer."""
    computer = field(definition, 'new_computer')
    os.makedirs(folder)
    repository = kit_repository(folder)
    env = new_computer.make(folder, repository, as_list(field(computer, 'missing')))
    home, starts_in = os.path.join(folder, 'home'), os.path.join(folder, 'another place')
    new_computer.set_guard(folder, starts_in)

    def placed(text):
        return text.replace('{home}', Path(home).resolve().as_posix()).replace('{repository}', Path(repository).resolve().as_posix())
    # The page as the PO's agent would find it at the address it is given.
    page = os.path.join(repository, 'INSTALL.md')
    write_text(page, placed(read_text(page).replace('https://raw.githubusercontent.com/adrien-mounier/po-kit/main', '{repository}')
                            .replace(f'git clone {new_computer.ADDRESS} ', 'git clone "{repository}" ')))
    git(repository, 'commit', '-q', '-am', 'The address of this repository')
    own = os.path.join(scenario, 'home')
    for file in list(files_under(own)) if os.path.exists(own) else []:
        copy = os.path.join(home, os.path.relpath(file, own))
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        write_text(copy, placed(set_run_date(read_text(file))))
    skills = os.path.join(home, 'agent', 'skills')
    if truthy(field(computer, 'example')):
        git(folder, 'clone', '-q', '-c', 'core.autocrlf=false', repository, os.path.join(home, 'PO Kit'))
        output, code = run_kit(os.path.join(home, 'PO Kit', 'workspace-template', 'tools', 'install.py'), '-Practice', os.path.join(home, EXAMPLE), '-SkillsFolder', skills)
        if code:
            raise RuntimeError(f'the practice workspace was not made: {output}')
    routine = text_of(field(definition, 'routine'))
    followed = f'Follow the routine written in this file: {routine_file(skills, routine)}\n\nThe PO says:\n' if routine else ''

    before = new_computer.own_things()
    code = start_agent(folder, starts_in, f'{day_of_the_run()}{followed}{placed(text_of(field(definition, "prompt")))}\n', agent, env)
    after = new_computer.own_things()
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    alone = new_computer.unguarded(folder)
    return [Fact('the agent ran to its end', code == 0, f'exit code {code}, and what it printed is in {folder}'),
            Fact("the skills, the agents' settings, Git's settings and uv of this machine are as they were", not changed, ', '.join(changed)),
            Fact('every step of the agent went by the guard', not alone, f'{alone} did not'),
            *(check(fact, os.path.join(folder, 'workspace')) for fact in as_list(field(definition, 'expect')))]


def parse(args):
    """-Agent, -Keep and the scenarios: -Agent and -Keep anywhere, in any case, or shortened, as
    Windows PowerShell has always bound them."""
    agent, keep, scenarios = '', False, []
    given = iter(args)
    for word in given:
        name = word[1:].casefold() if word.startswith('-') and len(word) > 1 else ''
        if name and 'agent'.startswith(name):
            agent = next(given, '')
        elif name and 'keep'.startswith(name):
            keep = True
        else:
            scenarios.append(word)
    return agent, keep, scenarios


def temporary_folder():
    """The temporary folder of the machine, as Windows gives it to every program: TMP first."""
    return (os.environ.get('TMP') if os.name == 'nt' else None) or tempfile.gettempdir()


def remove(folder):
    """A folder removed whole, the read-only files git keeps among them. A link goes, never what it leads to."""
    for parent, _, files in os.walk(folder):
        for name in files:
            if not os.path.islink(os.path.join(parent, name)):
                os.chmod(os.path.join(parent, name), stat.S_IWRITE)
    shutil.rmtree(folder)


def main():
    # What is printed reaches the agent as UTF-8, whatever the console's code page; each line is
    # out before a program the runner starts prints its own.
    sys.stdout.reconfigure(encoding='utf-8', newline='', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8')
    try:
        return run(sys.argv[1:])
    except Exception as error:
        # An unexpected error ends the run as Windows PowerShell's error ended the old runner's: its
        # message on one line of the error output, and a failure code.
        print(re.sub(r'\s*[\r\n]+\s*', ' ', str(error)).strip() or type(error).__name__, file=sys.stderr)
        return 1


def day_of_the_run():
    """What the prompt says of the day, only while it is another one on this machine: an agent's program may tell it
    the machine's own day, whatever TZ says."""
    day = RUN_DAY.date()
    return '' if MACHINE_DAY == day else f'Today is {day.isoformat()}, whatever another clock says.\n\n'


def set_the_clock():
    """The run's clock, for every program the run starts: a POSIX zone, its offset west of UTC."""
    os.environ['TZ'] = f'RUN{-RUN_DAY.utcoffset() // timedelta(hours=1):+d}'


def run(args):
    agent, keep, scenarios = parse(args)
    os.environ.update(IDENTITY)
    set_the_clock()
    if not agent:
        say('Give the command that starts the agent of this machine in non-interactive mode:')
        say('  uv run --no-project --python 3.12 python scenarios/run.py -Agent "<command>" [scenario ...]')
        return 1
    if not scenarios:
        scenarios = [entry.name for entry in sorted(os.scandir(HERE), key=lambda entry: entry.name.upper())
                     if entry.is_dir() and os.path.exists(os.path.join(entry.path, 'scenario.json'))]

    root = os.path.join(temporary_folder(), 'po-kit-scenarios-' + uuid.uuid4().hex[:8])
    passed = 0
    for scenario in scenarios:
        folder = os.path.abspath(scenario) if os.path.isdir(scenario) else os.path.join(HERE, scenario)
        name = os.path.basename(folder)
        say()
        say(name)
        failed = 0
        try:
            if not os.path.exists(os.path.join(folder, 'scenario.json')):
                raise RuntimeError(f"no scenario '{scenario}': a scenario is a folder that holds scenario.json")
            for fact in invoke_scenario(folder, os.path.join(root, name), agent):
                if fact.holds:
                    say(f'  ok    {fact.what}')
                else:
                    failed += 1
                    say(f'  FAIL  {fact.what}')
                    say(f'        found: {fact.found}')
        except Exception as error:
            failed += 1
            say(f'  FAIL  {error}')
        if not failed:
            passed += 1

    say()
    say(f'{len(scenarios)} scenario(s): {passed} passed, {len(scenarios) - passed} failed')
    if os.path.exists(root):
        if passed == len(scenarios) and not keep:
            remove(root)
        else:
            say(f'Kept: {root}')
    return 0 if passed == len(scenarios) else 1


if __name__ == '__main__':
    sys.exit(main())
