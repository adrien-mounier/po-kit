"""The register tool: the only program allowed to write the register. It runs without any model.

    python <workspace>/tools/register.py <command> [arguments] [-Today yyyy-mm-dd] [-Now timestamp]

It works on the workspace it sits in. -Today sets the date this run treats as today, and -Now the
moment it treats as now (as 2026-03-02T08:30:00+01:00), which also gives the date. Either goes
anywhere on the line, in any case, or shortened to its first letters (-T, -N). Standard library only.

Each command is one file under tools/commands: adding a command means adding a file. A command in
Python, commands/<name>.py, says what it does on its first line and defines run(r): r holds the run,
as r.workspace, r.tools, r.settings, r.connections, r.on_request_tools, r.today, r.now and
r.arguments, its own arguments. r.connections holds the sources, and r.on_request_tools what
connections.json says of the tools read only when the PO asks, which are none. run returns
the exit code, or nothing for success. It ends a failed run with stop(...), and finds the other
helpers of the register tool here, by import register.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import functools
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from types import SimpleNamespace
from typing import NamedTuple

sys.dont_write_bytecode = True
from source_readiness import ON_REQUEST, sources_of
from time_zone import po_time

TOOLS = Path(os.path.abspath(__file__)).parent
WORKSPACE = TOOLS.parent
NEWLINE = os.linesep
# The mark the installer leaves in a practice workspace (practice.py).
PRACTICE = '.git/po-kit-practice-workspace.json'


def is_practice(workspace=WORKSPACE):
    """Whether a folder is a practice workspace: it holds the mark itself, and not through a link."""
    mark = Path(workspace, PRACTICE)
    return mark.is_file() and not any(os.path.islink(path) or os.path.isjunction(path) for path in (mark, mark.parent))


class Stop(Exception):
    """Ends the run: its lines say why, and the run fails."""
    def __init__(self, *lines):
        super().__init__(*lines)
        self.lines = lines


def stop(*lines):
    raise Stop(*lines)


def print_utf8():
    """Agents read what the kit prints as UTF-8, whatever the console's code page; each line is out
    before a program the run starts prints its own. A Python program the run starts prints UTF-8
    too, what it says when it stops included."""
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'


def crashed(error):
    """An unexpected error ends the run as Windows PowerShell's error ended the old tool's: its message
    on one line of the error output, and a failure code. A listed difference: PowerShell also named
    the line of the script that failed."""
    print(re.sub(r'\s*[\r\n]+\s*', ' ', str(error)).strip() or type(error).__name__, file=sys.stderr)
    return 1


def write_host(*lines):
    """Lines as Write-Host printed them in the register tool in PowerShell, as a refusal prints them:
    each ended with a line feed alone, where print ends a line with the system's line end."""
    sys.stdout.flush()
    sys.stdout.buffer.write(''.join(f'{line}\n' for line in lines).encode('utf-8'))
    sys.stdout.buffer.flush()


def say(*lines):
    """Lines as the register tool in PowerShell printed them to its output: each ended with the
    system's line end, a line feed inside a text printed as it is."""
    sys.stdout.flush()
    sys.stdout.buffer.write(''.join(f'{line}{NEWLINE}' for line in lines).encode('utf-8'))
    sys.stdout.buffer.flush()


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
    if isinstance(value, Decimal):
        return format(value, 'f')
    if isinstance(value, float):
        # Fifteen significant digits, as 1E+20 or 0.3.
        return format(value, '.15G')
    return str(value)


# --- The state of the backup ------------------------------------------------------------------------
# state/backup-status.json, out of the history as it is about this machine: "last_good", when the last
# good backup was made, "last_failure", when and why one last could not be, with "asks_about", the folder
# whose files the PO must say, when it waits for that, and "failing", whether that is how the last one ended.

def backup_status():
    """What is kept of the backups: nothing before the first, or when the file cannot be read, so that
    nothing else fails for it."""
    try:
        return read_json(WORKSPACE / 'state' / 'backup-status.json') or {}
    except (OSError, ValueError):
        return {}


def backup_waits_for(status):
    """The folder that the PO must speak of before the next backup, or None."""
    return field(status.get('last_failure'), 'asks_about') if status.get('failing') else None


def record_backup(at, failure=None, asks_about=None):
    last = {'last_failure': {'at': at, 'reason': failure, **({'asks_about': asks_about} if asks_about else {})}} if failure else {'last_good': at}
    write_json(WORKSPACE / 'state' / 'backup-status.json', {**backup_status(), **last, 'failing': bool(failure)})


# --- The folders of exported messages ---------------------------------------------------------------
# .git/po-kit-message-folders.json is what the backup goes by to leave these messages out: folders, every
# folder that connections.json was ever seen to name for the mail, the chat messages or the tickets, as it
# named it; places, where the workspace has been, since a folder in it that was named by a full path moves
# with it and its name does not; own, the folders of the workspace the PO said hold their own files. It is
# in no history, so that a restore, which brings older connections back, never makes the kit forget a
# folder; a backup carries it, for the computer it is brought back on.
MESSAGE_FOLDERS = WORKSPACE / '.git' / 'po-kit-message-folders.json'


def message_folders(connections):
    """The folders that connections name for the mail, the chat messages and the tickets, whatever the
    mode of the source now, as (source, folder named)."""
    return [(source, folder) for source, connection in (connections.items() if isinstance(connections, dict) else ())
            if source.casefold() not in ('notes', 'calendar') and isinstance(folder := field(connection, 'folder'), str) and folder.strip()]


def folders_remembered(workspace=WORKSPACE):
    path = Path(workspace, MESSAGE_FOLDERS.relative_to(WORKSPACE))
    held = read_json(path) if path.exists() else {'folders': []}
    return {'folders': [str(folder) for folder in held['folders']],
            **{name: [str(folder) for folder in held.get(name, [])] for name in ('places', 'own')}}


def keep_folders(held, workspace=WORKSPACE):
    path = Path(workspace, MESSAGE_FOLDERS.relative_to(WORKSPACE))
    partial = path.with_suffix('.partial')
    write_json(partial, {name: list(dict.fromkeys(folders)) for name, folders in held.items()})
    os.replace(partial, path)


def remember_message_folders(workspace=WORKSPACE):
    """Keeps the folders connections.json names now, and where the workspace is. The launcher calls it before
    and after every command, since the connections may be changed by hand before any commit holds them, and
    the installer at its end."""
    try:
        named = [folder for _, folder in message_folders(read_json(Path(workspace, 'connections.json')))]
        held = folders_remembered(workspace)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return  # The command says what is wrong with the connections, and backup with the list.
    places = [str(workspace), os.path.realpath(workspace)]
    if Path(workspace, '.git').is_dir() and not (set(named) <= set(held['folders']) and set(places) <= set(held['places'])):
        keep_folders({**held, 'folders': [*held['folders'], *named], 'places': [*held['places'], *places]}, workspace)


# --- Values as the register tool in PowerShell read them ------------------------------------------
# The register tool was written for Windows PowerShell 5.1, and what it printed and wrote follows
# that shell's rules. The helpers here keep them, so that the same register still gives the same
# text: what is blank, what is true, what a loop goes through, how texts are ordered.

# The characters .NET trims and matches as \s: Python also takes U+001C to U+001F for spaces.
WHITE_SPACE = '\t\n\v\f\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000'
SPACE = '[' + WHITE_SPACE.replace('\t', '\\t').replace('\n', '\\n').replace('\v', '\\v').replace('\f', '\\f').replace('\r', '\\r') + ']'


def trim(text):
    return text.strip(WHITE_SPACE)


def trim_end(text):
    return text.rstrip(WHITE_SPACE)


def each(value):
    """What a loop goes through: nothing for None, the items of a list, else the value alone."""
    return [] if value is None else value if isinstance(value, list) else [value]


def piped(value):
    """What a pipeline goes through: as each, except that None goes through once, as None."""
    return value if isinstance(value, list) else [value]


def truthy(value):
    """Whether a condition holds on a value: a list of one item is as true as its item."""
    if isinstance(value, list):
        return truthy(value[0]) if len(value) == 1 else bool(value)
    return True if isinstance(value, dict) else bool(value)


def is_number(value):
    return isinstance(value, (int, Decimal, float)) and not isinstance(value, bool)


def ps_format(template, *args):
    """A label with its {0}, {1}... filled in, as -f fills them: a list given alone fills them with its
    items, and a list among them is written as .NET names its type."""
    if len(args) == 1 and isinstance(args[0], list):
        args = args[0]
    filled = lambda value: 'System.Object[]' if isinstance(value, list) else text_of(value)
    return re.sub(r'\{\{|\}\}|\{([0-9]+)\}', lambda m: filled(args[int(m[1])]) if m[1] else m[0][0], template)


def same_text(a, b):
    """Two texts equal whatever the case, as -eq compares them."""
    return text_of(a).casefold() == text_of(b).casefold()


def ps_equal(a, b, case=False):
    """a -eq b for one value a, or -ceq with case: b is read as the type of a. Against a text, b is
    its text (a list joined by spaces); against true or false, whether b is true; against a number,
    a text that holds a number is that number."""
    if a is None or b is None:
        return a is b
    if isinstance(a, str):
        return a == text_of(b) if case else same_text(a, b)
    if isinstance(a, bool):
        return a == truthy(b)
    if is_number(a):
        if isinstance(b, str):
            b = ps_number(b)
        return (is_number(b) or isinstance(b, bool)) and a == b
    return a is b


PS_NUMBER = re.compile(r'([+-]?)(?:0x([0-9a-f]+)|((?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:e[+-]?[0-9]+)?))(l|d)?(kb|mb|gb|tb|pb)?', re.IGNORECASE)


def ps_number(text):
    """The number a text holds as Windows PowerShell read one: white space around it, a sign, then
    digits with a point or an exponent, or hexadecimal ones after 0x, a whole number of 32 bits, or 64
    past them, so that 0xffffffff is -1; then the type l or d, and a multiplier kb to pb. None when it
    holds none. Kept from the register tool in PowerShell (#59): "apply 0x3" names line 3."""
    found = PS_NUMBER.fullmatch(trim(text))
    if not found:
        return None
    sign, hexadecimal, digits, kind, multiplier = found.groups()
    if hexadecimal:
        value = int(hexadecimal, 16)
        bits = 32 if value < 2 ** 32 and (kind or '').lower() != 'l' else 64
        if value >= 2 ** bits:
            return None
        number = Decimal(value - 2 ** bits if value >= 2 ** (bits - 1) else value)
    else:
        number = Decimal(digits)
    if multiplier:
        number *= 1024 ** ('kmgtp'.index(multiplier[0].lower()) + 1)
    return -number if sign == '-' else number


def matches(value, b, case=False):
    """value -eq b as a condition: a list keeps its items equal to b, and holds as they do."""
    if isinstance(value, list):
        return truthy([item for item in value if not isinstance(item, list) and ps_equal(item, b, case)])
    return ps_equal(value, b, case)


def differs(value, b, case=False):
    """value -ne b as a condition: a list keeps its items not equal to b, and holds as they do."""
    if isinstance(value, list):
        return truthy([item for item in value if isinstance(item, list) or not ps_equal(item, b, case)])
    return not ps_equal(value, b, case)


def holds(collection, b, case=False):
    """collection -contains b: an item of it equal to b; a value that is no list is a list of one."""
    return any(ps_equal(item, b, case) for item in piped(collection))


def compare(a, b):
    """How -lt, -gt and Sort-Object order two values: numbers by value, nothing just below zero against
    a number (0 -gt $null, -1 -lt $null) and before anything else, texts in the order of the
    machine's language whatever the case."""
    if a is None or b is None:
        if a is b:
            return 0
        other, sign = (b, -1) if a is None else (a, 1)
        return sign * (1 if other >= 0 else -1) if is_number(other) else sign
    if is_number(a) and is_number(b):
        return (a > b) - (a < b)
    return culture_compare(text_of(a), text_of(b))


def culture_compare(a, b):
    if a == b:
        return 0
    if sys.platform == 'win32':
        # The culture's word sort, as .NET asks Windows for it: case ignored, a hyphen almost.
        result = _compare_string(None, 0x08000001, a, -1, b, -1, None, None, 0)
        if result:
            return result - 2
    a, b = word_sort_key(a), word_sort_key(b)
    return (a > b) - (a < b)


# Off Windows, texts are ordered by word_sort_key, which gives Windows' order for Latin text as Windows
# 11 sorts in English (United States), probed character by character: the letters whatever their
# accents and case; then the accents; case never; then the hyphens and apostrophes, which Windows'
# word sort leaves out at first. Spaces, punctuation and symbols come before digits, and digits before
# letters, spaces and symbols in this order:
SYMBOLS = (' \xa0\t\n\x0b\x0c\r!"#$%&()*,./:;?@[\\]^_`{|}~\xa1\xa6\xa8\xaf\xb4\xb8\xbf‘’‚‛“”„‟‹›\xa2\xa3\xa4\xa5€'
           '+<=>\xb1\xab\xbb\xd7\xf7\xa7\xa9\xac\xae\xb0\xb6\xb7…†‡•')
# Left out at first, then weighed where they stand, the earlier the heavier, in this order.
WORD_SORT = "'-\u2212\u2010\u2011\u2027\u2043\u2012\u2013\u2014\u2015"
# The weight of each accent, added up on a letter that carries two; a letter without one weighs 2.
ACCENTS = {'\u0301': 14, '\u0300': 15, '\u0307': 16, '\u0302': 18, '\u0308': 19, '\u030c': 20, '\u0306': 21, '\u0304': 23,
           '\u0303': 25, '\u030a': 26, '\u0328': 27, '\u0327': 28, '\u030b': 29, '\u0309': 65, '\u031b': 80, '\u0323': 88, '\u0331': 100}
# Letters read as two, and letters read as another with an accent of their own.
EXPANDED = {'œ': 'oe', 'æ': 'ae', 'ß': 'ss', 'þ': 'th', 'ĳ': 'ij'}
MARKED = {'ø': ('o', 33), 'ł': ('l', 31), 'đ': ('d', 30), 'ð': ('d', 104), 'ı': ('i', 4), 'ħ': ('h', 30), 'ŀ': ('l', 17),
          '\u202f': (' ', 10)}

# The identifier of a subject is cut there.
IDENTIFIER_LENGTH = 60


def plain_letters(text):
    """A text without its capitals nor its accents, composed or not, "oe" for the ligature: the letters of an identifier."""
    # Lowered a character at a time, as .NET lowers a text: one that would become two stays itself.
    text = ''.join(c.lower() if len(c.lower()) == 1 else c for c in text).replace('\u0153', 'oe').replace('\xe6', 'ae')
    return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')


def word_sort_key(text):
    # ponytail: Latin text only. Another script, a digit or letter outside a to z and 0 to 9 once
    # its accents are set apart, and a symbol outside SYMBOLS come after their kind in code order,
    # where Windows has an order of its own; Windows set to French reads accents from the end of a
    # word. Probe CompareStringEx on Windows to add one.
    primary, accents, apart = [], [], []
    for c in unicodedata.normalize('NFD', text).lower():
        if unicodedata.combining(c):
            if accents:
                accents[-1] += ACCENTS.get(c, 2) - 2
        elif c in WORD_SORT:
            apart.append((-len(primary), WORD_SORT.index(c)))
        elif unicodedata.category(c) != 'Cf':  # a soft hyphen or a mark of direction weighs nothing
            for unit in EXPANDED.get(c, c):
                base, accent = MARKED.get(unit, (unit, 2))
                primary.append((0, SYMBOLS.index(base)) if base in SYMBOLS else (1, ord(base)) if base in '0123456789abcdefghijklmnopqrstuvwxyz'
                               else (2, ord(base)) if base.isalnum() else (0, len(SYMBOLS) + ord(base)))
                accents.append(accent)
    while accents and accents[-1] == 2:
        accents.pop()
    return primary, accents, apart


if sys.platform == 'win32':
    import ctypes
    _compare_string = ctypes.WinDLL('kernel32').CompareStringEx
    _compare_string.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_wchar_p,
                                ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]


def upper_text(text):
    """A text upper-cased as .NET's OrdinalIgnoreCase compares it: each character alone, so that
    the length stays (\u00df stays itself)."""
    return ''.join(c.upper() if len(c.upper()) == 1 else c for c in text)


def upper_ordinal(text):
    """A key that orders texts character by character whatever the case, as .NET's OrdinalIgnoreCase
    and the names of the files of a folder on Windows."""
    return upper_text(text).encode('utf-16-be', 'surrogatepass')


def sort_object(items, *keys):
    """The items in the order Sort-Object gives them: by each key, a function or (function, True)
    for a descending one, compared as compare does. Items whose keys tie come out in the order
    .NET Framework's quicksort leaves them, not in the order given."""
    keys = [key if isinstance(key, tuple) else (key, False) for key in keys]

    def order(a, b):
        for key, descending in keys:
            found = compare(key(a), key(b))
            if found:
                return -found if descending else found
        return 0
    return dotnet_sort(items, order)


def dotnet_sort(items, order):
    """The legacy DepthLimitedQuickSort of .NET Framework, which Windows PowerShell 5.1 sorts with."""
    keys = list(items)

    def swap_if_greater(a, b):
        if a != b and order(keys[a], keys[b]) > 0:
            keys[a], keys[b] = keys[b], keys[a]

    def quicksort(left, right, depth):
        while True:
            if depth == 0:
                # ponytail: .NET goes on with a heapsort past 32 levels, which no list of the
                # register reaches; the order of ties would differ there.
                keys[left:right + 1] = sorted(keys[left:right + 1], key=functools.cmp_to_key(order))
                return
            i, j = left, right
            middle = i + ((j - i) >> 1)
            swap_if_greater(i, middle)
            swap_if_greater(i, j)
            swap_if_greater(middle, j)
            pivot = keys[middle]
            while True:
                while order(keys[i], pivot) < 0:
                    i += 1
                while order(pivot, keys[j]) < 0:
                    j -= 1
                if i > j:
                    break
                if i < j:
                    keys[i], keys[j] = keys[j], keys[i]
                i += 1
                j -= 1
                if i > j:
                    break
            depth -= 1
            if j - left <= right - i:
                if left < j:
                    quicksort(left, j, depth)
                left = i
            else:
                if i < right:
                    quicksort(i, right, depth)
                right = j
            if left >= right:
                return

    if len(keys) > 1:
        quicksort(0, len(keys) - 1, 32)
    return keys


def group_object(items, key):
    """The items grouped as Group-Object groups them: by the text of their key whatever its case, in
    the order each group first appears, each named by the first spelling of its key."""
    groups = {}
    for item in items:
        name = text_of(key(item))
        groups.setdefault(name.casefold(), (name, []))[1].append(item)
    return list(groups.values())


def hashtable_key(value):
    """A value as a key of a hashtable of the register tool in PowerShell: a text whatever its case,
    any other value by its type and its value."""
    return value.casefold() if isinstance(value, str) else (type(value).__name__, text_of(value))


def unique(items):
    """The items once each, the first kept, as Select-Object -Unique keeps them: case counts, and
    None is left out."""
    kept = []
    for item in items:
        if item is not None and item not in kept:
            kept.append(item)
    return kept


def listed_files(folder):
    """The files of a folder that Get-ChildItem lists, in the order Windows gives them: hidden and
    system files left out."""
    found = [entry for entry in os.scandir(folder) if entry.is_file() and not getattr(entry.stat(), 'st_file_attributes', 0) & 6]
    return sorted(found, key=lambda entry: upper_ordinal(entry.name))


def label_files():
    return [entry for entry in listed_files(TOOLS / 'labels') if entry.name.lower().endswith('.json')]


def get_labels(language):
    """The labels of a language. A language without labels ends the run."""
    language = text_of(language)
    path = TOOLS / 'labels' / f'{language}.json'
    if not re.fullmatch('[a-z]+', language) or not path.exists():
        known = ', '.join(entry.name[:-5] for entry in label_files())
        stop(f"Unsupported language '{language}'. Nothing was written. Languages: {known}. view takes the language as an argument. "
             'Without one it is, in settings.json, languages.default for view and apply. It is always languages.sponsor for export.')
    return read_json(path)


def read_all_text(path):
    """A text file as .NET's ReadAllText reads it: a byte order mark says its encoding, UTF-8
    otherwise, a byte that is no UTF-8 read as a replacement character."""
    data = Path(path).read_bytes()
    for mark, encoding in ((b'\xef\xbb\xbf', 'utf-8'), (b'\xff\xfe\x00\x00', 'utf-32-le'), (b'\x00\x00\xfe\xff', 'utf-32-be'),
                           (b'\xff\xfe', 'utf-16-le'), (b'\xfe\xff', 'utf-16-be')):
        if data.startswith(mark):
            return data[len(mark):].decode(encoding, errors='replace')
    return data.decode('utf-8', errors='replace')


def text_lines(text):
    """The lines of a text as .NET's ReadAllLines splits them: a line ends at a carriage return, a
    line feed or both, and the last line end opens no line."""
    found = re.split('\r\n|\r|\n', text)
    return found[:-1] if found[-1] == '' else found


def given_path(base, given):
    """A path given on the command line: as it is when absolute, else from base. On Windows a path is
    absolute when it names its drive, as Split-Path -IsAbsolute read it: any other, one that starts
    with a slash included, is from base, as Join-Path joined it."""
    absolute = re.match('[A-Za-z]:', given) if os.name == 'nt' else given.startswith('/')
    return given if absolute else os.path.join(base, given.lstrip('\\/'))


def read_po_file(name):
    """settings.json or connections.json: a file of the workspace that the PO edits by hand, read
    before the command runs. When it cannot be read, the run ends with the reason."""
    try:
        return read_json(WORKSPACE / name)
    except (OSError, ValueError):
        stop(f'{name} cannot be read: it must hold JSON, saved as UTF-8. Nothing was done. '
             'Correct it, or save it again as UTF-8, then run the command again.')


def write_text(path, text, mode='w'):
    """Every file the kit writes goes through here: UTF-8 without a byte order mark, its line ends as
    given (NEWLINE where the register tool has always written the system's own); mode 'a' adds the
    text at the end of the file."""
    with open(path, mode + 'b') as file:
        file.write(text.encode('utf-8'))


def write_json(path, value):
    write_text(path, json_text(within_depth(value, 20)) + '\n')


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


def as_written(value):
    """A value as a Python program read it back from the JSON Windows PowerShell wrote for it: a
    number keeps its value, and a double with no fraction is a whole number."""
    if isinstance(value, dict):
        return {name: as_written(item) for name, item in value.items()}
    if isinstance(value, list):
        return [as_written(item) for item in value]
    if isinstance(value, Decimal):
        return json.loads(str(value))
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def assign(value, name, new):
    """Sets a field of what read_json read, under the name it already has in any case; a field it
    lacks stops the run, as setting one did in the register tool in PowerShell."""
    for key in value if isinstance(value, dict) else ():
        if key.casefold() == name.casefold():
            value[key] = new
            return
    raise RuntimeError(f"The property '{name}' cannot be found on this object. Verify that the property exists and can be set.")


# ConvertTo-Json in Windows PowerShell 5.1: what select and selectbatch print, and the compact text
# by which the register tool in PowerShell told two values apart (a number keeps its form, 1.50, and
# the fields of a group their order).

JS_ESCAPES = {'"': '\\"', '\\': '\\\\', '\b': '\\b', '\t': '\\t', '\n': '\\n', '\f': '\\f', '\r': '\\r'}


def ps_json(value, compress=False, depth=20):
    """A value as ConvertTo-Json -Depth writes it, -Compress or in that shell's wide layout, its lines
    ended by a line feed for print to end them."""
    compact = js_value(within_depth(value, depth))
    if compress or not compact.startswith(('{', '[')):
        return compact
    out = [compact[0]]
    (js_group if compact[0] == '{' else js_list)(compact, 1, out, '', 0)
    return ''.join(out)


def js_value(value):
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        return format(value, 'f')
    if isinstance(value, float):
        # .NET's round trip: fifteen significant digits when they read back, else seventeen.
        text = '%.15g' % value
        return '0' if value == 0 else (text if float(text) == value else '%.17g' % value).replace('e', 'E')
    if isinstance(value, list):
        return '[' + ','.join(js_value(item) for item in value) + ']'
    if isinstance(value, dict):
        return '{' + ','.join(f'{js_value(text_of(key))}:{js_value(item)}' for key, item in value.items()) + '}'
    return '"' + ''.join(JS_ESCAPES.get(c) or (f'\\u{ord(c):04x}' if c < ' ' or c in "<>&'\x85\u2028\u2029" else c) for c in text_of(value)) + '"'


def within_depth(value, depth, level=0):
    """A value as ConvertTo-Json -Depth took it: a group or a list nested deeper than the depth is
    written as its text. Kept from the register tool in PowerShell (#59)."""
    if isinstance(value, (dict, list)) and level > depth:
        return ps_text(value)
    if isinstance(value, dict):
        return {name: within_depth(item, depth, level + 1) for name, item in value.items()}
    if isinstance(value, list):
        return [within_depth(item, depth, level + 1) for item in value]
    return value


def ps_text(value, inner=False):
    """The text Windows PowerShell made of a value read from JSON: a group as @{name=value; ...}, a
    list as its items joined by spaces; inside either, a group is nothing and a list its type name."""
    # ponytail: a group the register tool built itself, rather than read, came out as its type name,
    # System.Collections.Hashtable; none of those reaches 10 levels.
    if isinstance(value, dict):
        return '' if inner or not value else '@{' + '; '.join(f'{name}={ps_text(item, True)}' for name, item in value.items()) + '}'
    if isinstance(value, list):
        return 'System.Object[]' if inner else ' '.join(ps_text(item, True) for item in value)
    return text_of(value)


# The wide layout, as the shell lays the compact text out: a field's value goes on after its name,
# and what it holds is indented to the column after that name.

def js_list(text, i, out, pad, spaces):
    out.append('\n')
    inner = pad + ' ' * spaces + '    '
    head = True
    while i < len(text):
        c = text[i]
        if c in '{[':
            out.append(inner + c)
            i = (js_group if c == '{' else js_list)(text, i + 1, out, inner, 0)
            head = False
        elif c == ']':
            out.append('\n' + pad + ' ' * spaces + c)
            return i
        elif c == ',':
            out.append(',\n')
            head = True
        else:
            out.append(inner + c if head else c)
            if c == '"':
                i = js_string(text, i + 1, out)
            head = False
        i += 1
    return len(text) - 1


def js_group(text, i, out, pad, spaces):
    out.append('\n')
    inner = pad + ' ' * spaces + '    '
    head, before_value, count = True, True, 0
    while i < len(text):
        c = text[i]
        if c in '{[':
            out.append(c)
            i = (js_group if c == '{' else js_list)(text, i + 1, out, inner, count)
            head = False
        elif c == '}':
            out.append('\n' + pad + ' ' * spaces + c)
            return i
        elif c == ':':
            out.append(':  ')
            count += 3
            before_value = False
        elif c == ',':
            out.append(',\n')
            head, before_value, count = True, True, 0
        else:
            out.append(inner + c if head else c)
            if c == '"':
                end = js_string(text, i + 1, out)
                if before_value:
                    # Counted as .NET counts a text, in UTF-16 units.
                    count = len(text[i:end + 1].encode('utf-16-le')) // 2
                i = end
            head = False
        i += 1
    return len(text) - 1


def js_string(text, i, out):
    """Copies a quoted text to its closing quote, and gives where that quote is."""
    start = i
    while i < len(text):
        if text[i] == '\\':
            i += 2
            continue
        if text[i] == '"':
            out.append(text[start:i + 1])
            return i
        i += 1
    out.append(text[start:])
    return len(text) - 1


# --- Programs started -----------------------------------------------------------------------------

def through_windows_powershell(args, reader='python'):
    """The arguments a program received when the register tool in PowerShell started it with these, on
    every system. Windows PowerShell 5.1 wrote each on the program's command line, between quotes when
    it held white space outside quotes, its own quotes and backslashes left as they were, and left an
    empty one out; the program then split that line by its own rules. Python and uv read two quotes
    inside quotes as one quote; powershell.exe, and git before Git for Windows 2.56, reader 'git',
    read them as one quote that ends the quoted part. An old fault, kept until its ticket corrects it (#92): a quote in an argument that
    holds a space is lost, or splits the argument in two."""
    line = ' '.join(f'"{word}"' if needs_quotes(word) else word for word in args if word != '')
    found, i = [], 0
    while i < len(line):
        if line[i] in ' \t':
            i += 1
            continue
        word, quoted = '', False
        while i < len(line) and (quoted or line[i] not in ' \t'):
            if line[i] == '\\':
                end = len(line) - len(line[i:].lstrip('\\'))
                slashes = end - i
                if line[end:end + 1] == '"':
                    # Backslashes before a quote: one for two, and an odd one makes the quote a quote.
                    word += '\\' * (slashes // 2) + '"' * (slashes % 2)
                    i = end + slashes % 2
                else:
                    word += line[i:end]
                    i = end
            elif line[i] == '"':
                if quoted and line[i + 1:i + 2] == '"':
                    word += '"'
                    i += 2
                    quoted = reader == 'python'
                else:
                    quoted = not quoted
                    i += 1
            else:
                word += line[i]
                i += 1
        found.append(word)
    return found


def needs_quotes(text):
    """Windows PowerShell 5.1's test: white space outside the quotes the text holds."""
    quotes = 0
    for c in text:
        if c == '"':
            quotes += 1
        elif c.isspace() and quotes % 2 == 0:
            return True
    return False


# --- Git ------------------------------------------------------------------------------------------

def git(*args, given=None):
    """Runs git in the workspace and gives back the lines it prints; stops the run when git fails. given is what it reads."""
    done = subprocess.run(['git', '-C', str(WORKSPACE), *args], stdout=subprocess.PIPE, encoding='utf-8', errors='replace', input=given)
    if done.returncode:
        stop(f'git {args[0]} failed. The last commit of the workspace is the recovery point.')
    return done.stdout.splitlines()


def committer_known(folder):
    """Whether git knows who commits in a folder; what git says on the way is not shown."""
    return subprocess.run(['git', '-C', str(folder), 'var', 'GIT_COMMITTER_IDENT'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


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


def workspace_moment(settings, moment):
    """The same instant in the PO's time zone, timezone in settings.json, to the ten-millionth; as
    the moment gives it when the setting is empty. An unknown zone ends the run."""
    try:
        return Moment(po_time(text_of(field(settings, 'timezone')), moment.at), moment.ticks)
    except ValueError as unknown:
        stop(str(unknown))


def display_timestamp(settings, text):
    """A timestamp as a view shows it: in the PO's time zone, to the second, its fraction cut. A
    text that is no timestamp is shown as it is."""
    moment = read_timestamp(text_of(text))
    return format_timestamp(Moment(workspace_moment(settings, moment).at)) if moment else text_of(text)


def is_iso_date(text):
    if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def parse_day(text):
    """A date written yyyy-mm-dd, as [DateTime]::ParseExact reads it: anything else ends the run."""
    text = text_of(text)
    if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        raise ValueError(f"String '{text}' was not recognized as a valid DateTime.")
    return date.fromisoformat(text)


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
    now = format_timestamp(workspace_moment(settings, moment))
    if not today:
        today = now[:10]
    elif not is_iso_date(today):
        stop(f"The date given as today must be an ISO date (yyyy-mm-dd), not '{today}'.")
    else:
        now = today + now[10:]

    commands = TOOLS / 'commands'
    in_python = commands / f'{command}.py'
    if command in ('context', 'append', 'begin', 'prepare', 'dialogue', 'prepared', 'finish', 'calendar-window'):
        stop(f"'{command}' is a command of the daily's helper: run it with {(TOOLS / 'review.py').as_posix()} in place of po.py.")
    if not re.fullmatch('[a-z]+', command) or not in_python.exists():
        known = ', '.join(sorted(p.stem for p in commands.iterdir() if p.suffix == '.py'))
        stop(f"Unknown command '{command}'. Commands: {known}.")
    if command in ('backup', 'restore', 'update') and is_practice():
        if (command, arguments) == ('update', ['check']):
            return 0  # No update is offered there: the daily has nothing to tell.
        stop('This is a practice workspace: it is never backed up, updated nor restored. Nothing was done.')
    if command == 'apply' or (command == 'wiki' and arguments[:1] in (['save'], ['forget'], ['older'])):
        from commands.installquestions import keep_to_the_example
        keep_to_the_example(WORKSPACE, saving=True)
    connections = read_po_file('connections.json')
    # The validation mode says what a routine has applied without asking the PO: nothing (all), or
    # the plain facts of a proposal (interpreted). A routine reads it in what preview prints.
    mode = text_of(field(settings, 'validation_mode'))
    if mode not in ('all', 'interpreted'):
        stop(f"The validation mode must be 'all' or 'interpreted', not '{mode}'. Nothing was done. It is validation_mode in settings.json.")
    check_project_folders(field(settings, 'project_folders'))

    module = load_command(command)
    r = SimpleNamespace(workspace=WORKSPACE, tools=TOOLS, settings=settings, connections=sources_of(connections),
                        on_request_tools=field(connections, ON_REQUEST),
                        today=today, now=now, arguments=arguments)
    return module.run(r) or 0


def load_command(command):
    """The module of a command, tools/commands/<command>.py, loaded afresh."""
    spec = importlib.util.spec_from_file_location(f'commands.{command}', TOOLS / 'commands' / f'{command}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
        return run(sys.argv[1:])
    except Stop as stopped:
        write_host(*stopped.lines)
        return 1
    except Exception as error:
        return crashed(error)


if __name__ == '__main__':
    # A command finds the helpers here by import register: the run, not a second copy of this file.
    sys.modules['register'] = sys.modules['__main__']
    sys.exit(main())
