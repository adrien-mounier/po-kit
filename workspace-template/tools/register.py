"""The register tool: the only program allowed to write the register. It runs without any model.

    python <workspace>/tools/register.py <command> [arguments] [-Today yyyy-mm-dd] [-Now timestamp]

It works on the workspace it sits in. -Today sets the date this run treats as today, and -Now the
moment it treats as now (as 2026-03-02T08:30:00+01:00), which also gives the date. Either goes
anywhere on the line, in any case, or shortened to its first letters (-T, -N). Standard library only.

Each command is one file under tools/commands: adding a command means adding a file. A command in
Python, commands/<name>.py, says what it does on its first line and defines run(r): r holds the run,
as r.workspace, r.tools, r.settings, r.connections, r.today, r.now and r.arguments, its own
arguments. run returns the exit code, or nothing for success. It ends a failed run with stop(...),
and finds the other helpers of the register tool here, by import register. A command with no Python
file yet runs on the register tool in PowerShell, tools/register.ps1, kept beside this one until
every command has its Python file.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace
from typing import NamedTuple

sys.dont_write_bytecode = True
from time_zone import po_time

TOOLS = Path(os.path.abspath(__file__)).parent
WORKSPACE = TOOLS.parent
NEWLINE = os.linesep


class Stop(Exception):
    """Ends the run: its lines say why, and the run fails."""
    def __init__(self, *lines):
        super().__init__(*lines)
        self.lines = lines


def stop(*lines):
    raise Stop(*lines)


def given_arguments():
    """The arguments of the run. A forwarding shim in PowerShell hands them over whole, as JSON in
    PO_KIT_ARGS: passed on its command line, an empty one and the quotes inside one would be lost."""
    given = os.environ.pop('PO_KIT_ARGS', None)
    return json.loads(given) if given is not None else sys.argv[1:]


def print_utf8():
    """Agents read what the kit prints as UTF-8, whatever the console's code page; each line is out
    before a program the run starts prints its own."""
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8')


# --- Files ----------------------------------------------------------------------------------------

def read_json(path):
    """Strictly UTF-8: a file saved in another encoding stops the run instead of being misread. A byte
    order mark is tolerated on the way in. A number keeps the form it is written in (1.50), a name
    given twice in two cases is refused, and a file with nothing in it holds nothing, as the register
    tool has always read them."""
    text = Path(path).read_bytes().decode('utf-8').lstrip('\ufeff')
    if not text.strip():
        return None
    return json.loads(text, parse_float=json_number, parse_int=json_integer, object_pairs_hook=json_object)


def json_number(text):
    return float(text) if 'e' in text.lower() else Decimal(text)


def json_integer(text):
    number = int(text)
    return number if -2 ** 63 <= number < 2 ** 63 else Decimal(text)


def json_object(pairs):
    seen = {}
    for name, _ in pairs:
        first = seen.setdefault(name.casefold(), name)
        if first != name:
            raise ValueError(f"The JSON holds the duplicated keys '{first}' and '{name}'.")
    return dict(pairs)


def field(value, name):
    """A field of what read_json read, by its name in any case, as the register tool has always read
    them: None when it is absent, or when the value holds no fields."""
    if isinstance(value, dict):
        for key, found in value.items():
            if key.casefold() == name.casefold():
                return found
    return None


def text_of(value):
    """A value as the register tool writes it into a sentence."""
    if value is None:
        return ''
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, list):
        return ' '.join(text_of(item) for item in value)
    return str(value)


def read_po_file(name):
    """settings.json or connections.json: a file of the workspace that the PO edits by hand, read
    before the command runs. When it cannot be read, the run ends with the reason."""
    try:
        return read_json(WORKSPACE / name)
    except (OSError, ValueError):
        stop(f'{name} cannot be read: it must hold JSON, saved as UTF-8. Nothing was done. '
             'Correct it, or save it again as UTF-8, then run the command again.')


def write_text(path, text):
    """Every file the register tool writes goes through here: UTF-8 without a byte order mark, its
    line ends as given (NEWLINE where the register tool has always written the system's own)."""
    Path(path).write_bytes(text.encode('utf-8'))


def write_json(path, value):
    write_text(path, json_text(value) + '\n')


def json_text(value, indent=''):
    """Python's own indented layout, with a number kept in the form it was read in."""
    inner = indent + '    '
    if isinstance(value, dict) and value:
        return '{\n' + ',\n'.join(f'{inner}{json_text(k)}: {json_text(v, inner)}' for k, v in value.items()) + f'\n{indent}}}'
    if isinstance(value, list) and value:
        return '[\n' + ',\n'.join(inner + json_text(v, inner) for v in value) + f'\n{indent}]'
    if isinstance(value, Decimal):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


# --- Git ------------------------------------------------------------------------------------------

def git(*args):
    """Runs git in the workspace and gives back the lines it prints; stops the run when git fails."""
    done = subprocess.run(['git', '-C', str(WORKSPACE), *args], stdout=subprocess.PIPE, encoding='utf-8', errors='replace')
    if done.returncode:
        stop(f'git {args[0]} failed. The last commit of the workspace is the recovery point.')
    return done.stdout.splitlines()


def assert_register_committed():
    """The refusal shared by the commands that must not run on a register edited outside the
    register tool. preview and apply call it before anything else, and so does any command that
    validates or writes records. When a file under the register differs from the last commit, the
    run ends with the list of these files and a failure code."""
    changes = git('status', '--porcelain', '--untracked-files=all', 'register')
    if not changes:
        return
    files = []
    for line in changes:
        # A line of git status: two letters for what happened to the file, a space, its path.
        letters = line[:2]
        happened = 'added' if re.search('[?A]', letters, re.I) else 'deleted' if re.search('D', letters, re.I) else 'modified'
        files.append(f'- {happened}: {line[3:]}')
    stop('The register differs from its last commit: these files were changed outside the register tool, '
         'or left by a run that failed. Nothing was done.', *files,
         'Put them back as they are in the last commit, then run the command again. A change that is wanted goes through a proposal.')


# --- Dates and timestamps -------------------------------------------------------------------------
# A timestamp is a date and time that carries its UTC offset. Every timestamp the register tool
# reads goes through read_timestamp, and every one it writes through format_timestamp. The present
# moment is r.now, already written this way.

class Moment(NamedTuple):
    """A moment to the ten-millionth of a second, as the register tool has always kept one: at, to the
    second, with its offset, and ticks, the ten-millionths past that second."""
    at: datetime
    ticks: int = 0


TIMESTAMP = re.compile(r'([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?(?:Z|([+-])([0-9]{2}):([0-9]{2}))')


def read_timestamp(text):
    """The moment a text states, or None when the text is not a timestamp. The offset is written
    +01:00 or Z, at most 14 hours, and fractions of a second are accepted."""
    match = TIMESTAMP.fullmatch(text or '')
    if not match:
        return None
    year, month, day, hour, minute, second, fraction, sign, offset_hours, offset_minutes = match.groups()
    offset = timedelta(hours=int(offset_hours or 0), minutes=int(offset_minutes or 0))
    if int(offset_minutes or 0) > 59 or offset > timedelta(hours=14):
        return None
    try:
        at = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second),
                      tzinfo=timezone(-offset if sign == '-' else offset))
        # A fraction finer than the ten-millionth is rounded to it, half to even.
        ticks = round(Decimal('0.' + (fraction or '0')) * 10 ** 7)
        if ticks == 10 ** 7:
            at, ticks = at + timedelta(seconds=1), 0
        at.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None
    return Moment(at, ticks)


def format_timestamp(moment):
    """Fractions of a second kept when there are any, to the ten-millionth; a whole second keeps the
    plain layout."""
    at = moment.at
    minutes = at.utcoffset() // timedelta(minutes=1)
    offset = f"{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"
    fraction = f'.{moment.ticks:07d}' if moment.ticks else ''
    return f'{at.year:04d}-{at.month:02d}-{at.day:02d}T{at.hour:02d}:{at.minute:02d}:{at.second:02d}{fraction}{offset}'


def is_iso_date(text):
    if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


# --- Run the command ------------------------------------------------------------------------------

def parse(args):
    """The command, -Today, -Now and the command's own arguments, as Windows PowerShell has always
    bound them: -Today and -Now anywhere, in any case, or shortened."""
    command, today, now, arguments = None, None, None, []
    given = iter(args)
    for word in given:
        name = word[1:].casefold() if word.startswith('-') else ''
        clock = 'Today' if name and 'today'.startswith(name) else 'Now' if name and 'now'.startswith(name) else None
        if clock:
            value = next(given, None)
            if value is None:
                print(f"Missing an argument for parameter '{clock}'. Specify a parameter of type 'System.String' and try again.", file=sys.stderr)
                sys.exit(1)
            if clock == 'Today':
                today = value
            else:
                now = value
        elif command is None:
            command = word
        else:
            arguments.append(word)
    return command or '', today, now, arguments


def run(args):
    command, today, now, arguments = parse(args)
    # The settings are read first: their time zone is the one of the run.
    settings = read_po_file('settings.json')

    # now is the moment of the run, as a timestamp, and today its date: the clock's, to the second,
    # unless -Now sets the moment or -Today its date alone. A run never reads the clock anywhere else.
    moment = read_timestamp(now) if now else Moment(datetime.now().astimezone().replace(microsecond=0))
    if moment is None:
        stop(f"The moment given as now must be a date and time with its UTC offset (as 2026-03-02T08:30:00+01:00), not '{now}'.")
    try:
        now = format_timestamp(Moment(po_time(text_of(field(settings, 'timezone')), moment.at), moment.ticks))
    except ValueError as unknown:
        stop(str(unknown))
    if not today:
        today = now[:10]
    elif not is_iso_date(today):
        stop(f"The date given as today must be an ISO date (yyyy-mm-dd), not '{today}'.")
    else:
        now = today + now[10:]

    commands = TOOLS / 'commands'
    in_python = commands / f'{command}.py'
    if not re.fullmatch('[a-z]+', command) or not (in_python.exists() or (commands / f'{command}.ps1').exists()):
        known = ', '.join(sorted({p.stem for p in commands.iterdir() if p.suffix in ('.py', '.ps1')}))
        stop(f"Unknown command '{command}'. Commands: {known}.")
    connections = read_po_file('connections.json')
    # The validation mode says what a routine has applied without asking the PO: nothing (all), or
    # the plain facts of a proposal (interpreted). A routine reads it in what preview prints.
    mode = text_of(field(settings, 'validation_mode'))
    if mode not in ('all', 'interpreted'):
        stop(f"The validation mode must be 'all' or 'interpreted', not '{mode}'. Nothing was done. It is validation_mode in settings.json.")
    check_project_folders(field(settings, 'project_folders'))

    if not in_python.exists():
        # ponytail: Windows only, as the register tool in PowerShell; it leaves once every command
        # has its Python file.
        return subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(TOOLS / 'register.ps1'), *args],
                              env=dict(os.environ, PO_KIT_LEGACY_REGISTER='1')).returncode
    spec = importlib.util.spec_from_file_location(f'commands.{command}', in_python)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    r = SimpleNamespace(workspace=WORKSPACE, tools=TOOLS, settings=settings, connections=connections,
                        today=today, now=now, arguments=arguments)
    return module.run(r) or 0


def check_project_folders(listed):
    """The project folders tied to a subject, none by default: a session opened in one, or in a folder
    under it, writes to that subject only. So each is tied to exactly one subject, and a folder tied
    to two, listed twice or under the folder of another subject, is refused."""
    folders = []
    for entry in listed if isinstance(listed, list) else [listed]:
        if entry is None:
            continue
        folder, subject = field(entry, 'folder'), field(entry, 'subject')
        if not (isinstance(folder, str) and folder and isinstance(subject, str) and subject):
            stop('Each project folder gives its folder and the one subject it is tied to, as { "folder": '
                 '"C:/projects/mobile-onboarding", "subject": "mobile-onboarding" }. Nothing was done. '
                 'It is project_folders in settings.json.')
        folders.append((folder, subject, os.path.abspath(os.path.join(WORKSPACE, folder)).rstrip('\\/') + os.sep))
    for folder, subject, path in folders:
        for _, other, outer in folders:
            if subject != other and path.upper().startswith(outer.upper()):
                stop(f"The project folder '{folder}' is tied to two subjects, {other} and {subject}. "
                     'Nothing was done. It is project_folders in settings.json.')


def main():
    print_utf8()
    # No bytecode is written in the workspace, by this run or by a program it starts.
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    try:
        return run(given_arguments())
    except Stop as stopped:
        for line in stopped.lines:
            print(line)
        return 1


if __name__ == '__main__':
    # A command finds the helpers here by import register: the run, not a second copy of this file.
    sys.modules['register'] = sys.modules['__main__']
    sys.exit(main())
