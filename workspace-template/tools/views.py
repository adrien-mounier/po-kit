"""What the views of the register share: their labels, the stamp that opens each one, what the
collects covered, tables, the portfolio, the records a text cites and the checks verify makes of a
stored view, and HTML as the views write and read it.

A view is a document generated from the register, under views/. It is never edited, and it opens
with a stamp: the lines stamp gives. Its labels exist in several languages: tools/labels holds one
data file per language, named after it (en.json): one group of labels for the stamp, and one per
view. Adding a language means adding a file. What a record says is never translated.

A command imports it after register: import views. Standard library only.
"""
from datetime import datetime, timedelta, timezone
from html.entities import name2codepoint
import os
import re
import subprocess

# get_labels is here for the modules that take the labels of a view.
from register import (IDENTIFIER_LENGTH, NEWLINE, WORKSPACE, display_timestamp, each, field, get_labels, git, holds, label_files, matches, piped, plain_letters,
                      parse_day, ps_format, read_json, read_timestamp, read_all_text, sort_object, text_of, trim, trim_end, truthy, unique, write_text)
import records
import wiki_folders as wiki


# --- What the collects covered --------------------------------------------------------------------

def source_readiness():
    """The source set-up, state/source-readiness.json, or None before its first refresh."""
    path = WORKSPACE / 'state' / 'source-readiness.json'
    return read_json(path) if path.exists() else None


def coverage(r):
    """What the collect state says of each source declared in connections.json, in the order
    declared: its name (source), its mode, its entry of the collect state (read: None when it was
    never read) and whether the last collect covered it (covered).

    A source is not covered when the last collect did not read it, whether or not the collect said
    so. A source the last collect read carries the time of that collect. The calendar is no source
    of the collect: the daily and the day page read it into the calendar snapshot."""
    path = WORKSPACE / 'state' / 'last-collect.json'
    collect = read_json(path) if path.exists() else None
    said = []
    for name, connection in (r.connections or {}).items() if isinstance(r.connections, dict) else ():
        if name == 'calendar':
            continue
        scoped = scoped_coverage(r, name, collect)
        if scoped:
            said.append(scoped)
            continue
        read = field(field(collect, 'sources'), name)
        said.append({'source': name, 'mode': field(connection, 'mode'), 'read': read,
                     'covered': read is not None and name not in each(field(collect, 'not_covered'))
                     and field(read, 'collected_at') == field(collect, 'collected_at')})
    return said


def scoped_coverage(r, name, collect):
    """The coverage of a source read scope by scope, one per entry of its watch list: covered when
    the last collect read every scope whole; None for a source without active scopes."""
    state = source_readiness()
    scopes = [scope for scope in (field(state, 'scopes') or {}).values() if truthy(field(scope, 'active')) and field(scope, 'source') == name] \
        if isinstance(field(state, 'scopes'), dict) else []
    if not scopes:
        return None
    read = sort_object([scope for scope in scopes if truthy(field(scope, 'cutoff'))], lambda scope: ticks(field(scope, 'cutoff')))
    missing = [scope for scope in scopes if not truthy(field(scope, 'complete')) or field(scope, 'collected_at') != field(collect, 'collected_at')]
    counted = [field(scope, 'items') for scope in scopes if 'items' in {key.casefold() for key in scope}]
    return {'source': name, 'mode': field(field(r.connections, name), 'mode'), 'scoped': True,
            'covered': not missing and name not in each(field(collect, 'not_covered')),
            'read': {'cutoff': field(read[0], 'cutoff'), 'collected_at': field(read[0], 'collected_at'),
                     # Measure-Object adds them up as doubles.
                     'items': sum(float(items or 0) for items in counted) if counted else None, 'cap_reached': len(missing) > 0} if read else None}


def ticks(text):
    """The instant of a timestamp in .NET's ticks, ten-millionths of a second since the year 1, to
    order by; None when it is none."""
    moment = read_timestamp(text_of(text))
    return None if moment is None else (moment.at - YEAR_ONE) // timedelta(seconds=1) * 10 ** 7 + moment.ticks


YEAR_ONE = datetime(1, 1, 1, tzinfo=timezone.utc)


def format_cap_reached(read):
    """What a source read adds when the collect stopped at the cap."""
    return ', cap reached: the rest waits for the next collect' if truthy(field(read, 'cap_reached')) else ''


# --- The stamp ------------------------------------------------------------------------------------

def stamp(r, labels, client=None):
    """The stamp that opens every view, as lines of Markdown. It is produced here and nowhere else:
      > Generated: 2026-03-02T09:15:00+01:00.
      > Register state: 4b825dc642cb.
      > Last collect: 2026-03-02T08:30:00+01:00.
      > Sources not covered by the last collect: mail, tracker.
    or, in place of the last two lines, that no collect has run yet. A view kept to one client
    adds a line that names it.

    The register state is the start of the name git gives to the content of register/, which git
    rev-parse <commit>:register prints for any commit of the workspace history. The same register
    gives the same name, whatever the commit. It is read from what git has staged, so the caller
    sees to it that the register on disk is the one staged: a command that only reads the register
    calls assert_register_committed first, and apply stages what it wrote."""
    words = field(labels, 'stamp')
    said = lambda name, *args: ps_format(text_of(field(words, name)), *args)
    lines = [said('generated', display_timestamp(r.settings, r.now)),
             said('register_state', ' '.join(git('write-tree', '--prefix=register/'))[:12])]
    path = WORKSPACE / 'state' / 'last-collect.json'
    if path.exists():
        not_covered = [source['source'] for source in coverage(r) if not source['covered']]
        lines.append(said('last_collect', display_timestamp(r.settings, field(read_json(path), 'collected_at'))))
        lines.append(said('not_covered', ', '.join(not_covered) if not_covered else field(words, 'none')))
    else:
        lines.append(said('no_collect'))
    if client:
        lines.append(said('client', client))
    return [f'> {line}' for line in lines]


# --- Tables and the portfolio ---------------------------------------------------------------------

def width(text):
    """The length of a text as .NET counts it: in UTF-16 code units."""
    return len(text.encode('utf-16-le')) // 2


def write_table(header, rows):
    """A Markdown table with aligned columns, as lines: readable as plain text, and rendered by a
    chat. The last column holds the long text and is left unpadded."""
    lines = [header] + rows
    widths = [max(width(line[column]) for line in lines) for column in range(len(header))]
    widths[-1] = width(header[-1])
    table = []
    for number, line in enumerate(lines):
        table.append('| ' + ' | '.join(cell + ' ' * max(0, widths[column] - width(cell)) for column, cell in enumerate(line)) + ' |')
        if number == 0:
            table.append('|' + '|'.join('-' * (w + 2) for w in widths) + '|')
    return table


def table_row(cells):
    """The cells of a row of a table, each on one line and its bars escaped, so that the table holds."""
    return [records.LINE_BREAK.sub(' ', text_of(cell)).replace('|', '\\|') for cell in cells]


def subject_title(subject, client=None):
    """A subject as a row names it: its title, its identifier, and its clients when it names any; that client alone in a view
    kept to one."""
    clients = client if client and truthy(field(subject, 'clients')) else field(subject, 'clients')
    return f"{text_of(field(subject, 'title'))} [{text_of(field(subject, 'id'))}]" + (f' ({records.format_value(clients)})' if truthy(clients) else '')


def format_clearance(subject, clearance, by, on):
    """The clearance of a subject in words, on one line. A cleared subject also says who cleared it
    and when, as far as its record gives them: by and on are the words for it, with {0} where the
    name and the date go."""
    clearance = text_of(clearance)
    if matches(field(subject, 'clearance'), 'cleared', True):
        if truthy(field(subject, 'cleared_by')):
            clearance += ' ' + ps_format(by, records.format_value(field(subject, 'cleared_by')))
        if truthy(field(subject, 'cleared_on')):
            clearance += ' ' + ps_format(on, field(subject, 'cleared_on'))
    return clearance


def mark_name(r):
    """The name the settings give the mark, as written; empty when they name none."""
    return trim(text_of(field(r.settings, 'mark')))


def listed_clients(r):
    """The clients the settings list; none when they list none."""
    return [client for client in piped(field(r.settings, 'clients')) if truthy(client)]


def naming_no_other(r, labels, client, lines):
    """The lines of a view, as they are; kept to one client, with other words in place of the name of any other, wherever it stands: a
    title, an identifier, a next step, who cleared a subject, a gate, the mark, and whatever its capitals and its accents. The PO may
    send that view to the client.
    ponytail: a client is known by its name, not by a short form or a clue; a client named as a label of the view hides that label."""
    if not client:
        return lines
    subjects = records.read_records_of('subject')
    other = text_of(field(field(labels, 'portfolio'), 'another_client'))
    # A name by its words, as a text writes them, and as an identifier does, where a letter outside a to z is a dash.
    letters = lambda text: plain_letters(text).replace('\xdf', 'ss').lower()
    words = lambda text: tuple(re.findall(r'[^\W_]+', letters(text)))
    slug = lambda text: tuple(re.findall('[a-z0-9]+', plain_letters(text).lower()))
    names = {text_of(name) for name in [*listed_clients(r), *(name for subject in subjects for name in piped(field(subject, 'clients')))]}
    in_texts = {words(name) for name in names} - {()}
    in_identifiers = in_texts | {slug(name) for name in names} - {()}
    own = {words(client), slug(client)}

    def without(text, known):
        """The names are sought in the plain letters of the text, and taken out of the text as it is."""
        # The place in the text of each plain letter.
        at = [i for i, c in enumerate(text) for _ in letters(c)] + [len(text)]
        # The longest name first: "North Bank" does not name a client called "North". A bar parts the cells of a table.
        sought = '|'.join(r'(?:[^\w|]|_)+'.join(name) for name in sorted(known, key=lambda name: len(' '.join(name)), reverse=True)) or '(?!)'
        parts, end = [], 0
        for found in re.finditer(rf'(?<![^\W_])(?:{sought})(?![^\W_])', ''.join(map(letters, text))):
            if words(found[0]) not in own:
                parts += [text[end:at[found.start()]], other]
                end = at[found.end()]
        return ''.join(parts) + text[end:]

    def without_in_identifier(identifier):
        kept = without(identifier, in_identifiers)
        # One cut at its longest may end with the beginning of a name: less the dash it was cut at, plus the number of a second one.
        whole = re.fullmatch(rf'.{{{IDENTIFIER_LENGTH - 1},{IDENTIFIER_LENGTH}}}?(-\d+)?', identifier)
        if whole:
            number = whole[1] or ''
            body = kept[:len(kept) - len(number)]
            begins = lambda known, end: any('-'.join(name).startswith(end.lower()) for name in known)
            for start in [0, *(dash.end() for dash in re.finditer('-', body))]:
                if begins(in_identifiers, body[start:]) and not begins(own, body[start:]):
                    return body[:start] + other + number
        return kept

    identifiers = '|'.join(re.escape(text_of(field(subject, 'id'))) for subject in subjects)
    return [''.join(without_in_identifier(part) if i % 2 else without(part, in_texts) for i, part in enumerate(re.split(rf'(?<=\[)({identifiers})(?=\])', line)))
            for line in lines]


def format_mark(subject, yes, no, not_given):
    """The mark of a subject in the words given: yes, no, or not given."""
    mark = field(subject, 'mark')
    return yes if equals_bool(mark, True) else no if equals_bool(mark, False) else not_given


def equals_bool(value, wanted):
    """value -eq $true or $false: a text is compared with True or False, a number with 1 or 0."""
    if isinstance(value, list):
        return truthy([item for item in value if equals_bool(item, wanted)])
    if isinstance(value, bool):
        return value is wanted
    if isinstance(value, str):
        return value.casefold() == str(wanted).casefold()
    return value == int(wanted) if records.is_number(value) else False


def active_subjects(client=None):
    """The active subjects, in the order of their identifiers. Given a client, only those that name
    it or name no client."""
    return [subject for subject in records.read_records_of('subject')
            if matches(field(subject, 'status'), 'active', True) and (not client or not truthy(field(subject, 'clients')) or holds(field(subject, 'clients'), client, True))]


def score(subject):
    """Value times feasibility, as the register tool in PowerShell multiplied them: numbers by value, a
    text on the right read as the number it holds, a text or a list on the left repeated; any other
    pair stops the run."""
    value, feasibility = field(subject, 'value_score'), field(subject, 'feasibility_score')
    if isinstance(value, (str, list)):
        return value * records.to_int(feasibility)
    if records.is_number(value):
        if isinstance(feasibility, bool):
            feasibility = int(feasibility)
        elif isinstance(feasibility, str):
            given = trim(feasibility)
            feasibility = int(given) if re.fullmatch('[+-]?[0-9]+', given) else float(given)
        if records.is_number(feasibility):
            return float(value) * float(feasibility) if isinstance(value, float) or isinstance(feasibility, float) else value * feasibility
    raise RuntimeError(f"The operation '{text_of(value)} * {text_of(feasibility)}' is not defined.")


def ranked_subjects(client=None):
    """The active subjects as the ranked portfolio orders them: those with both a value and a
    feasibility score by value times feasibility, highest first, ties by value, then title
    (scored); the others by title (others)."""
    subjects = active_subjects(client)
    scored = lambda subject: field(subject, 'value_score') is not None and field(subject, 'feasibility_score') is not None
    title = lambda subject: text_of(field(subject, 'title'))
    return {'scored': sort_object([s for s in subjects if scored(s)], (score, True), (lambda s: field(s, 'value_score'), True), title),
            'others': sort_object([s for s in subjects if not scored(s)], title)}


def portfolio_horizons(labels, client=None):
    """The portfolio view below its title and its stamp, as lines: every active subject under its
    horizon. export prints these lines too, for the weekly synthesis that opens with them. Given a
    client, only the subjects that name it or name no client."""
    portfolio = field(labels, 'portfolio')
    words = lambda name: text_of(field(portfolio, name))
    subjects = active_subjects(client)
    # The benefits in play of each subject, open or achieved, follow its title when it has any.
    benefits = {}
    for benefit in records.read_records_of('benefit'):
        if holds(['open', 'achieved'], field(benefit, 'status'), True):
            # ponytail: the register tool in PowerShell stopped here on a benefit whose subject is
            # nothing or a list, which it could not count; kept until a ticket of its own fixes both.
            if field(benefit, 'subject') is None:
                raise RuntimeError('Index operation failed; the array index evaluated to null.')
            if isinstance(field(benefit, 'subject'), list):
                raise RuntimeError("The '++' operator works only on numbers. The operand is a 'System.Object[]'.")
            key = text_of(field(benefit, 'subject')).casefold()
            benefits[key] = benefits.get(key, 0) + 1
    lines = []
    for horizon in ('now', 'next', 'later'):
        lines += ['', f"## {text_of(field(field(portfolio, 'horizons'), horizon))}", '']
        rows = []
        for subject in (s for s in subjects if matches(field(s, 'horizon'), horizon, True)):
            get = lambda name: field(subject, name)
            clearance = format_clearance(subject, field(field(portfolio, 'clearances'), text_of(get('clearance'))), words('cleared_by'), words('cleared_on'))
            # ponytail: the register tool in PowerShell stopped on a subject without identifier, and
            # counted a subject whose identifier is a list by each of its items; kept, as above.
            if get('id') is None:
                raise RuntimeError('Index operation failed; the array index evaluated to null.')
            counted = ([benefits.get(text_of(item).casefold()) for item in get('id')] if isinstance(get('id'), list)
                       else benefits.get(text_of(get('id')).casefold()))
            # A date that is not confirmed is not shown, so that the view never promises it. The
            # clients of a subject follow its title; a subject that names none concerns them all.
            title = subject_title(subject, client) + (', ' + ps_format(words('benefits'), counted) if truthy(counted) else '')
            cells = [title, field(field(portfolio, 'kinds'), text_of(get('kind'))), clearance,
                     text_of(get('next_date')) if truthy(get('next_date_confirmed')) else '', text_of(get('next_step'))]
            rows.append(table_row(cells))
        lines += write_table([words('subject'), words('kind'), words('clearance'), words('next_date'), words('next_step')], rows) if rows else [words('no_subject')]
    return lines


def write_portfolio_view(r, labels, client=None):
    """Writes the portfolio view, views/portfolio.md: its title, its stamp, then its horizons. Given a
    client, the view keeps to its subjects, names no other, and its stamp says so. view writes it, and
    apply after every write."""
    lines = [f"# {text_of(field(field(labels, 'portfolio'), 'title'))}", ''] + stamp(r, labels, client) + naming_no_other(r, labels, client, portfolio_horizons(labels, client))
    write_text(WORKSPACE / 'views' / 'portfolio.md', NEWLINE.join(lines) + NEWLINE)


# --- The records a text cites ---------------------------------------------------------------------

def cited(text):
    """The records a text cites, once each. A text cites a record by its identifier in square
    brackets, as the portfolio view does: Title [identifier]. Several identifiers share brackets
    when commas separate them: [C-2026-001, D-2026-002]. Between square brackets, two things are
    read as a record cited: a numbered identifier by its shape (C-2026-004), wherever it stands and
    whether the register holds it or not, and, alone between commas, the identifier of a subject
    that the register holds. Whatever else the brackets hold is text, as a ticket reference in a
    title, [REQ#4521]."""
    prefixes = [text_of(field(read_json(file), 'identifier_prefix')) for file in records.definition_files()]
    numbered = f"(?<![A-Za-z0-9-])(?:{'|'.join(p for p in prefixes if p)})-[0-9]{{4}}-[0-9]+(?![A-Za-z0-9-])"
    found = []
    for brackets in re.finditer(r'\[([^\[\]]*)\]', text):
        held = brackets[1]
        found += [match[0] for match in re.finditer(numbered, held)]
        found += [part for part in (trim(p) for p in held.split(',')) if part and (records.find_record(part) or {}).get('type') == 'subject']
    return unique(found)


def check_cited(ids):
    """What is wrong with the records cited: one line per record that is not in the register or is
    superseded. A record that is done, dropped or closed is still a record to cite."""
    problems = []
    for identifier in ids:
        found = records.find_record(identifier)
        if not found:
            problems.append(f'{text_of(identifier)} is not in the register.')
        elif matches(field(found['record'], 'status'), 'superseded', True):
            problems.append(f"{text_of(identifier)} is superseded by {text_of(field(found['record'], 'superseded_by'))}.")
    return problems


def check_remarks(value):
    """What is wrong with a text, or with the texts of a value, that hold the mark of a remark about a person."""
    return ['It holds a remark about a person, or its mark, which only an answer to the PO shows: leave it out.'] if wiki.holds_remark(value) else []


def as_read(text):
    """A deck as its reader sees it: its text without its tags, its character references decoded."""
    return html_decode(re.sub('<[^>]*>', '', text))


def check_view(text, html=False, require_current=False, historical=False):
    """What is wrong with a view, as verify reads it: one line when its stamp is absent or not
    whole, then one per record it cites that is missing or superseded. Nothing when it is verified.
    A deck (html) is read as its reader sees it: its text without its tags, each line trimmed, and
    its stamp lines without the quote mark of Markdown."""
    if html:
        text = as_read(text)
    lines = '\n'.join(trim(line) if html else trim_end(line) for line in re.split(r'\r?\n', text))
    quote = '(?:> )?' if html else '> '
    stamped = False
    for file in label_files():
        words = field(read_json(file.path), 'stamp')
        generated, state, collect, not_covered, no_collect = (
            quote + '.+'.join(re.escape(part) for part in text_of(field(words, name)).split('{0}'))
            for name in ('generated', 'register_state', 'last_collect', 'not_covered', 'no_collect'))
        if re.search(f'(?m)^{generated}\\n{state}\\n(?:{no_collect}|{collect}\\n{not_covered})$', lines):
            stamped = True
    problems = [] if stamped else ['The stamp is absent, or not whole as the register tool gives it. export prints the stamp of the view to write from it.']
    if require_current and stamped:
        problems += check_current_view_revision(text, html)
    if historical:
        problems += check_historical_cited(cited(text), view_register_revision(text, html))
    else:
        problems += check_cited(cited(text))
    return problems + check_remarks(text)


def view_register_revision(text, html=False):
    """The register state a view's stamp names, or None."""
    if html:
        text = as_read(text)
    lines = '\n'.join(trim(line) for line in re.split(r'\r?\n', text))
    for file in label_files():
        label = text_of(field(field(read_json(file.path), 'stamp'), 'register_state'))
        pattern = '(?m)^(?:> )?' + '(?P<revision>[a-f0-9]{12,64})'.join(re.escape(part) for part in label.split('{0}')) + '$'
        match = re.search(pattern, lines)
        if match:
            return match['revision']
    return None


def check_current_view_revision(text, html=False):
    revision = view_register_revision(text, html)
    current = trim(' '.join(git('rev-parse', 'HEAD:register')))
    if not revision or not current.startswith(revision):
        return ['The view is stale: its register revision differs from the current committed register. Regenerate the current draft; use verify <path> --historical for an archive.']
    return []


def check_historical_cited(ids, revision):
    if not re.fullmatch('[a-f0-9]{12,64}', revision or ''):
        return ['The historical register revision is absent or invalid.']
    run = lambda *args, quiet=False: subprocess.run(['git', '-C', str(WORKSPACE), *args], stdout=subprocess.PIPE,
                                                    stderr=subprocess.DEVNULL if quiet else None, encoding='utf-8', errors='replace')
    tree = run('rev-parse', '--verify', revision + '^{tree}', quiet=True)
    if tree.returncode:
        return ['The register tree named by the archive is not available in this workspace history.']
    tree = ' '.join(tree.stdout.splitlines())
    paths = run('ls-tree', '-r', '--name-only', tree).stdout.splitlines()
    problems = []
    for identifier in ids:
        path = next((p for p in paths if os.path.splitext(os.path.basename(p))[0] == identifier and p.lower().endswith('.json')), None)
        if not path:
            problems.append(f'{identifier} is not in the historical register.')
            continue
        record = records_json(run('show', f'{tree}:{path}').stdout)
        if matches(field(record, 'status'), 'superseded', True):
            problems.append(f"{identifier} is superseded in the historical register by {text_of(field(record, 'superseded_by'))}.")
    return problems


def records_json(text):
    """A record's JSON given as text, read as read_json reads a file."""
    import json
    from register import json_number, json_integer, json_object
    return json.loads(text, parse_float=json_number, parse_int=json_integer, object_pairs_hook=json_object) if text.strip() else None


def usable_steering_deck(path):
    """Whether the deck of a committee exists and verify passes on it against the register as it
    stood when it was written: the morning page offers a deck once per committee, and a stale deck
    is no new offer."""
    if not os.path.isfile(path):
        return False
    return not check_view(read_all_text(path), html=True, historical=True)


# --- HTML -----------------------------------------------------------------------------------------

def html_encode(value):
    """A value on one line, as format_value gives it, made safe to put in an HTML page."""
    return web_encode(records.format_value(value))


def web_encode(text):
    """A text made safe to put in an HTML page, as .NET's WebUtility writes it: an apostrophe as
    &#39;, a character from U+00A0 to U+00FF by its number."""
    named = {'<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&#39;'}
    return ''.join(named.get(c) or (f'&#{ord(c)};' if '\xa0' <= c <= '\xff' else c) for c in text)


ENTITIES = dict(name2codepoint, apos=39)


def html_decode(text):
    """Character references decoded as .NET's WebUtility decodes them: a reference ends with a
    semicolon, a named one is HTML 4's, in its case, and a number from 1 to 65535; any other is
    left as it is."""
    def decoded(match):
        entity = match[1]
        if entity.startswith('#') and len(entity) > 1:
            # A number in hexadecimal digits alone, or in decimal ones with spaces and a sign around.
            hexadecimal = entity[1] in 'xX'
            digits = re.fullmatch('([0-9A-Fa-f]+)' if hexadecimal else r'[\t\n\v\f\r ]*[+-]?([0-9]+)[\t\n\v\f\r ]*', entity[2:] if hexadecimal else entity[1:])
            number = int(digits[1], 16 if hexadecimal else 10) if digits else 0
            return chr(number) if 0 < number <= 0xFFFF and not entity[1:].lstrip().startswith('-') else match[0]
        return chr(ENTITIES[entity]) if entity in ENTITIES else match[0]
    return re.sub('&([^;&]*);', decoded, text)


# --- Dates in the language of a view --------------------------------------------------------------
# The names .NET gives the days and the months in the culture of each language of tools/labels,
# culture in its morning group: Sunday first.

DAY_NAMES = {'en-GB': (('Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'),
                       ('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')),
             'fr-FR': (('dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'),
                       ('dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'))}
MONTH_NAMES = {'en-GB': (('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'),
                         ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')),
               'fr-FR': (('janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'),
                         ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'))}


def format_date(day, pattern, culture):
    """A date as .NET writes it with a custom format in a culture: "ddd d" is "Thu 26", "jeu. 26" in
    French; "d MMM yyyy" is "27 Feb 2026"."""
    def part(found):
        letters = found[0]
        count = len(letters)
        if letters[0] == 'd':
            return f'{day.day:0{min(count, 2)}d}' if count < 3 else DAY_NAMES[culture][count > 3][(day.weekday() + 1) % 7]
        if letters[0] == 'M':
            return f'{day.month:0{count}d}' if count < 3 else MONTH_NAMES[culture][count > 3][day.month - 1]
        return f'{day.year % 100:02d}' if count < 3 else f'{day.year:0{count}d}'
    return re.sub('d+|M+|y+', part, pattern)


def day_in_words(r, day):
    """A day as the PO is told of it, in the language of the workspace: "Thursday 5 March 2026", so that nobody works out its weekday."""
    labels = get_labels(field(field(r.settings, 'languages'), 'default'))
    return format_date(parse_day(day[:10]), 'dddd d MMMM yyyy', text_of(field(field(labels, 'morning'), 'culture')))
