"""The messages kept whole among the raw sources: a mail, a chat message, a ticket or a document that led to something is one file of
raw/messages, a short note on top, then the text as received.

The agent says which messages and what the note holds; this program copies the text, so that no word of it is written
again. It is told so in the pending proposal, beside its operations; that of a collect names every message a line rests on:
  "messages": [ { "where": "exports/mail/received/access delay.txt", "said_by": "the security lead", "said_on": "2026-04-01",
                  "about": "access delay", "why": "it says how fast an access is opened, and who asks for it" } ]
A message holds:
  where        the place of the original, written as the source of a record gives it
  said_by, said_on, about   who said it, when, and a few words that name the file
  why          what in it lasts, for the wiki; left out when it only led to a line of the proposal
  text         through a connector, where only the agent holds the text: the file of raw/messages/.received it wrote it in,
               as received. git ignores that folder, so neither the history nor a backup holds it. A message that is a
               file of an exported folder is read there by this program, whatever text says
  answers      in a chat, the places of the messages it answers, the first one first
  attachments  what came with it, each with its link
  part         for a very long document kept in part, which part text holds: the note says so, and apply has the PO told. A
               part shorter than A_PART is refused, since an agent had kept two sentences of a short document
  cut          the passages left out, each by the words around it, never by what it holds: "after", those before it, and
               "until", those after it, or else the end of the line; "what" it is, when it is no password nor key. With
               "person", it is a remark about that person: it stays when the PO's rules keep such remarks
               (wiki.remarks_kept), and the note says so by the mark [private: ...]

What is cut leaves a mark, [cut: ...]. A password or an access key that this program recognises, by the words before it or by
the header of its column, is cut whatever the agent says. A copy is thus the message with nothing else changed: same_message tells a cut from another change.

apply copies a message once a line that names it is recorded or, when it gives why, once its collect is settled; every
line that names it then names the copy too, as "copy" in its source. One that led to nothing is not copied; preview and apply
name to the agent those it read that nothing in the proposal names, or its list to sort alone. A message whose copy is there
already is not copied again; one that reads otherwise since, as a ticket or a document, gets a second copy, and the first stays. What
the PO had taken out of a copy, by wiki forget, does not come back with the message.

Standard library only.
"""
from bisect import bisect_left, bisect_right
import html
from itertools import count
import os
import posixpath
import re
import shutil
import subprocess

import wiki_folders as wiki
from register import WORKSPACE, each, field, git, matches, message_folders, ps_format, read_all_text, text_of, trim, write_text
from source_readiness import COLLECTED
import records
import views

# Where the agent writes the text that a connector gave it, until it is copied: .gitignore names it.
RECEIVED = f'{wiki.MESSAGES}/.received'
TEXT, TEXTS = {'type': 'text'}, {'type': 'list', 'items': {'type': 'text'}}
NEEDED = {'type': 'text', 'required': True}
DEFINITION = {'type': 'object', 'fields': {
    'where': NEEDED, 'said_by': NEEDED, 'said_on': {'type': 'date', 'required': True}, 'about': NEEDED, 'why': TEXT, 'text': TEXT,
    'answers': TEXTS, 'attachments': TEXTS, 'part': TEXT, 'forgotten': TEXT,
    'cut': {'type': 'list', 'items': {'type': 'object', 'fields': {'after': NEEDED, 'until': TEXT, 'what': TEXT, 'person': TEXT}}}}}
# What is said of a text of the agent that holds_secret refuses.
A_SECRET = 'holds a password or an access key, which is kept nowhere: leave it out'
# How many characters a part of a very long document holds at least, about ten pages: a shorter document is kept whole.
A_PART = 20_000
# What stands between the note and the text.
RULE = '\n---\n\n'
# --- How a sentence that speaks of a password is read ---
# The words that announce a password, a code or a key. After one, ":", "is", a dash or the bar of a table brings to a place where a value
# may stand: a value, or what is set aside there: a mark, or a rule, as "14-16 characters". The reading then goes on along the line,
# for a sentence may hold several: "Password: x (test), y (live)".
A_CODE = r"""\b(?:pass[ -]?(?:word|code|phrase)s?|passwd|pwd|pins?|(?:access|login|door) codes?|mots? de passe|mdp|codes? (?:d['’]acc[èe]s|de connexion))\b"""
A_KEY = (r"""\b(?:(?:api|access|secret|private)[ _-]?keys?|(?:access|api|bearer)[ _-]tokens?|cl[ée]s? (?:d['’]acc[èe]s|api|secr[èe]tes?)|"""
         r"""jetons? d['’]acc[èe]s)\b""")
# What may stand between the words and the value: the bold or the tags that end there.
MARKUP = r'(?:\*\*|__|[*_]+(?=\s)|</?[a-z][^<>\n]*>)'
OPENING = r"""["'“«`]?\s?"""
# Neither the colon of an address nor that of an hour.
COLON = r'(?::(?!//|(?<=\d:)\d)|=)'
BRINGS = (rf'(?:\s*{COLON}(?:\s|{MARKUP})*+|\s+(?:is|are|was|were|will be|est|sont|[ée]tai(?:t|ent)|sera|seront)\s+(?:{MARKUP})*+)')
SPACE, ENDS = r'[ \t\xa0\u202f]', r'(?=[*_]*[.,;:)]*(?:[\s|<]|\Z))'
A_MEASURE = (rf'\d{{1,3}}(?:{SPACE}?[-–]{SPACE}?\d{{1,3}})?\+?(?:-|{SPACE})(?:characters?|chars?|letters?|digits?|signs?|symbols?|words?|times|errors?|attempts?|minutes?|hours?|days?|weeks?'
             rf'|months?|years?|caract[eè]res?|lettres?|chiffres?|signes?|symboles?|mots?|fois|erreurs?|essais|heures?|jours?|semaines?|mois|ans?){ENDS}')
RULE_SAID = (rf'(?:(?:every|each|at (?:least|most)|up to|after|min(?:imum)?|max(?:imum)?|tous les|toutes les|au (?:moins|plus)|après) )?{A_MEASURE}'
             r'(?: (?:at (?:least|most)|min(?:imum)?|max(?:imum)?|au (?:moins|plus)))?')
A_RULE = re.compile(rf'{RULE_SAID}\.?', re.I)
# A mark of a password is read as so many \0, which announce nothing.
SET_ASIDE = rf'(?:\0+|{RULE_SAID})'
A_LINK, MAIL = r'\[[^\[\]\n]*\]\([^()\n]*\)', r'[\w.+-]+@[\w-]+\.\w'
# The value: it holds a digit or a sign, and is no ticket's key, date, address, measure nor link. In a table, it ends with its cell.
VALUE, CELL = (rf"""((?!(?-i:[A-Z]{{2,5}}-\d+\b)|\d{{4}}-\d\d-\d\d|https?:|{A_MEASURE}|\(?{A_LINK})(?=[^\s\0{end}]*(?:\d|[!@#$%^&*+=~_]\w))[^\s\0{end}]{{3,}}[^\s\0{end}.,;:)"'”»`])"""
               for end in ('', '|'))
# Further on, where no word brings to it: letters and digits together, and no hour, version, "2-step", "SHA256", mail address nor file.
A_SIGHT = (rf"""(?<![^\s"'“«`(*_,;/|])((?!{A_MEASURE}|{MAIL}|(?-i:[A-Z]{{1,5}}-?\d[\d.-]*|\d{{1,3}}(?:-[a-z]+)+|\d\d?h[\dh-]*|v?\d+(?:\.\d+)+|\S+\.[a-z]{{2,4}}){ENDS})"""
           r"""(?=\S*\d)(?=\S*[^\W\d_])[^\s\0()\[\]/|<>"'”»`]{5,}[^\s\0()\[\]/|<>"'”»`.,;:!?])(?=[*_.,;:!?"'”»`]*(?:[\s|<)/]|\Z))""")
FIRST = re.compile('|'.join((
    r'\0+',
    # "Password: x", "**Password:** x", "The password for the test is x", "will be x", "Passwords: test = x".
    rf"(?:{A_CODE}(?:[^\n\0:=<]|<(?![a-z/])|</?[a-z][^<>\n:=]*>){{0,50}}?|{A_KEY}{MARKUP}*){BRINGS}(?:[\w'’-]+(?: [\w'’-]+){{0,2}}{SPACE}*{COLON}{SPACE}*)?{OPENING}(?:{VALUE}|{SET_ASIDE})",
    # "Password - x", and "Password for the test - x", but not "The policy on passwords changes - 2026".
    rf'(?:{A_CODE}|{A_KEY}){MARKUP}*(?:[ \t]+managers?)?(?:[ \t]+(?:for|of|to|de|du|des|pour)\b[^\n\0:=|–—-]{{0,40}}?)?[ \t]+[-–—][ \t]+{MARKUP}*+{OPENING}(?:{VALUE}|{SET_ASIDE})',
    # The next cell of a table.
    rf'(?:{A_CODE}|{A_KEY})[^\n\0:=|\]]{{0,50}}\|[ \t]*{MARKUP}*+{OPENING}(?:{CELL}|{SET_ASIDE})')), re.I)
# An address and a link are passed over whole.
PASSED = rf'(?>https?://\S+|{A_LINK}|[^\n])'
NEXT = re.compile('|'.join((
    # "x, y" and "x (test), y (live)", but no year.
    rf"""["'”»`]?(?: ?\([^()\n]{{0,30}}\))? ?(?:[,;/&+]|\b(?:and|or|et|ou)\b) ?(?!20\d\d\b|{MAIL}){OPENING}{VALUE}""",
    # In the same sentence, then in the next one.
    rf'(?:(?!\.\s){PASSED}){{0,50}}?(?:{BRINGS}{OPENING}(?!{MAIL})(?:{VALUE}|{SET_ASIDE})|{A_SIGHT}|{SET_ASIDE})',
    rf'{PASSED}{{0,50}}?{BRINGS}{OPENING}{A_SIGHT}')), re.I)
# "Password: x" and "The password is x", with no word between that says whose it is.
ALONE = re.compile(rf'(?:{A_CODE}|{A_KEY}){BRINGS}{OPENING}\0*', re.I)
SEVERAL = re.compile(r'\b(?!pass\b|access\b|acc[èe]s\b|is\b|was\b)\w+s\b', re.I)
# Right after such a password, what is plainly said to be something else, "user: pilot01" or "The server is srv-01a", is passed over. After
# "Passwords: admin: x, user: y", y is a password, and so it is after "x (admin), user: y" and "x, live server: y".
SOMETHING_ELSE = re.compile(
    rf"""["'”»`*_)]*[.,;]?{SPACE}*(?:(?:and|et|the|le|l['’]) ?){{0,2}}(?:user(?:[ -]?(?:name|id))?|server|host(?:[ -]?name)?|(?:nom d['’])?utilisateur|identifiant"""
    rf'|serveur|h[ôo]te){BRINGS}{OPENING}(?:https?://\S+|[^\s\0,;:/|()]+)', re.I)
# A record cited, once it is found in the register.
CITED = re.compile(r'\[([\w-]+)\]')
# The name of a program, which "Password manager: 1Password" gives.
A_MANAGER = re.compile(r'\b(?:manager|gestionnaire)', re.I)
# What is a key wherever it stands.
KEYS = [re.compile(pattern, re.I | re.S) for pattern in (
    r'(-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))',
    r'\b((?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|sk-[\w-]{20,}|xox[abeprs]-[\w-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+)',
    r'://([^\s/:@]+:[^\s/@]+)@')]
# The header of a column that holds a password, a key or a token, and no "Password policy", "Token count" nor "Nombre de jetons".
# One that says "Key" or "Tokens" may be that of the tickets or of a count: there, a cell goes only when it looks like a key.
HEADER, HEADER_IN_DOUBT = (re.compile(
    rf"""(?:(?!(?:of|for|about|to|per|by|with|without|on|de|du|des|sur|par|avec|sans)\b)[\w.'’-]+\s+){{0,3}}(?:{names})"""
    r"""(?:\s*\([^()]*\)|\s*\d+|\s+(?:for|of|to|de|du|des|d['’]\w+|pour|provisoires?|temporaires?|initia(?:l|le|ux|les)|actuel(?:s|le|les)?|admin|api|ssh|wi-?fi)\b.*)?""", re.I)
    for names in (rf'{A_CODE}|{A_KEY}|token|jeton|secrets?', 'tokens|jetons|keys?|cl[ée]s?'))
LIKE_A_KEY = re.compile(r'(?![A-Z]{2,10}-\d+$|\d{4}-\d\d-\d\d|https?:)(?:(?=.*\d)(?=.*[^\W\d_]).{4,}|\S{16,})')
A_VALUE = re.compile(VALUE, re.I)
# A cell that holds nothing, and a line that only draws the table.
NOTHING, DRAWN = re.compile(r'[\s.–—*•?/-]*'), re.compile(r'[\s>+=:|_\u2500-\u257f-]*')


class Refused(Exception):
    """A message that cannot be copied as it is given: its text says why."""


def waits():
    """Whether nothing can be copied, as the folder raw is the PO's own."""
    return not wiki.is_kits(WORKSPACE, 'raw') and bool(wiki.lacking_and_taken(WORKSPACE)[1])


# --- Where a message is ---------------------------------------------------------------------------

def message_at(r, where):
    """The source a place names, then the file it is in and the path of that file in the folder of the source, both None
    through a connector. None when the place is that of no mail, chat message, ticket or document of the connections."""
    from commands.backup import folder_spellings, named_from, spellings, within
    path = named_from(WORKSPACE, where)
    if os.path.isfile(path):
        for source, folder in message_folders(r.connections):
            if within(spellings(path), folder_spellings(folder)):
                return source, path, os.path.relpath(os.path.realpath(path), os.path.realpath(named_from(WORKSPACE, folder))).replace('\\', '/')
    source = where.partition(':')[0]
    if ':' in where and source in COLLECTED and matches(field(field(r.connections, source), 'mode'), 'connector', True):
        return source, None, None
    return None


def text_in(path):
    """The text of a file as it is, its line ends included: in the encoding of Windows when it is no UTF-8."""
    text = read_all_text(path)
    if '\ufffd' in text:
        with open(path, 'rb') as file:
            data = file.read()
        if '\ufffd'.encode() not in data:
            return data.decode('cp1252', 'replace')
    return text


def is_private(source, inside, text):
    """Whether an exported chat message is one that no watch list lets read."""
    # ponytail: a mail or a ticket is not judged, a watch list may write a person otherwise than an address does.
    kind, _, rest = inside.partition('/')
    if source.casefold() != 'chat' or kind.casefold() not in ('channels', 'group chats', 'one-to-one'):
        return False

    def watched(name):
        return {wiki.key(trim(text_of(value))) for subject in views.active_subjects() for value in each(field(field(subject, 'watch_list'), name))} - {''}
    conversation = wiki.key(rest.partition('/')[0])
    if kind.casefold() == 'one-to-one':
        return conversation not in watched('people') and not any(word in wiki.key(text) for word in watched('keywords'))
    return conversation not in watched('chat_channels')


def text_given(message):
    return text_of(field(message, 'text')).replace('\\', '/')


def is_text_given(given):
    return re.fullmatch(rf'{re.escape(RECEIVED)}/[^/]+', given) is not None


def received(r, message):
    """The text of a message as it was received, after those it answers."""
    texts = []
    for where in [*each(field(message, 'answers')), field(message, 'where')]:
        found = message_at(r, where)
        if found and found[1]:
            text = text_in(found[1])
            if is_private(found[0], found[2], text):
                raise Refused(f"no watch list covers '{where}': it is private, and is not copied")
        else:
            given = text_given(message) if where == field(message, 'where') else ''
            if not found or not is_text_given(given) or not (WORKSPACE / given).is_file():
                raise Refused(f"'{where}' is no file of a folder that connections.json names for a source of the collect; "
                              f"one read through a connector gives in 'text' the file of {RECEIVED} that holds its text, those it answers included")
            text = text_in(WORKSPACE / given)
        if not trim(text):
            raise Refused(f"'{where}' holds no text")
        texts.append(text)
    return RULE.join(texts)


# --- What is cut ----------------------------------------------------------------------------------

def without_cuts(message, text, words):
    """The text with a mark in place of each passage to leave out."""
    def as_mark(what):
        return ps_format(field(words, 'cut'), re.sub(r'[\[\]\s]+', ' ', what))

    def spaced(given):
        return r'\s+'.join(map(re.escape, given.split()))
    secret = as_mark(text_of(field(words, 'secret')))
    kept = wiki.remarks_kept()
    for passage in each(field(message, 'cut')):
        after, until, what, person = (trim(text_of(field(passage, name))) for name in ('after', 'until', 'what', 'person'))
        if person and kept:
            continue
        what = text_of(field(words, 'remark')) if person else what
        end = rf'(?s:.+?)(?=\s*{spaced(until)})' if until else r'[^\r\n]+'
        text, found = re.subn(rf'({spaced(after)}\s*){end}', lambda match: match[1] + (as_mark(what) if what else secret), text, flags=re.I)
        if person and not until and found > 1:
            raise Refused(f"'{after}' stands in {found} lines, and only the remark is left out: give more of the words before it in 'after', or those right after it in 'until'")
        if not found:
            raise Refused(f"nothing to cut after '{after}'" + (f" and until '{until}'" if until else '') + ': give these words as the message has them')
    return without_secrets(text, words)


def people_remarked(message):
    """The people that the message holds a remark about, as the agent names them."""
    return list(dict.fromkeys(person for passage in each(field(message, 'cut')) if (person := trim(text_of(field(passage, 'person'))))))


def private_mark(words, person):
    return ps_format(field(words, 'private'), re.sub(r'[\[\]\s]+', ' ', person))


class Columns:
    """The cells of a text to cut: those under the header of a password. It is given each table row by row, then its end.
    ponytail: a cell that spans several columns shifts those after it; read colspan if such a list ever comes."""

    def __init__(self, text):
        self.text, self.cuts = text, []
        self.end()

    def end(self):
        self.header, self.before = None, 0

    def row(self, cells, line=None):
        """Takes a row, its cells by where each starts and ends; line, where it starts, when spaces alone align them."""
        words = [' '.join(html.unescape(re.sub(r'<[^<>]*>', ' ', self.text[start:end])).split()) for start, end in cells]
        before, self.before = self.before, len(cells)
        if self.header is None:
            self.open(cells, words, line, before)
            return
        if words == self.header:
            return
        filled = [i for i, word in enumerate(words) if word]
        more, place = max(0, len(cells) - len(self.header)), None
        if len(cells) != len(self.header) and line is None and len(filled) == len(self.filled):
            # Tabs that align the columns: more of them after a short cell.
            more, place = 0, dict(zip(filled, self.filled))
        for i in filled:
            first, last = (place[i],) * 2 if place else (i - more, i)
            if line is not None and len(cells) != len(self.header):
                first, last = bisect_right(self.starts, cells[i][0] - line) - 1, bisect_left(self.starts, cells[i][1] - line) - 1
            if NOTHING.fullmatch(words[i]) or A_RULE.fullmatch(words[i]) or wiki.marks().gap.fullmatch(words[i]):
                continue
            if self.among(self.sure, first, last) or self.among(self.in_doubt, first, last) and LIKE_A_KEY.match(words[i]):
                self.cuts.append(cells[i])

    def open(self, cells, words, line, before):
        """Takes a row as the header of a table when it names a password; one that gives it beside its name is none."""
        def named(header):
            return [i for i, word in enumerate(words) if len(word) <= 60 and any(header.fullmatch(part.strip(' *_`:')) for part in re.split(r'[/&+,]|\b(?:and|or|et|ou)\b', word))]
        sure = named(HEADER)
        beside = [i + 1 for i in sure if i + 1 < len(words) and (A_VALUE.fullmatch(words[i + 1]) or wiki.marks().gap.search(words[i + 1]))]
        if beside:
            self.cuts += [cells[i] for i in beside if not wiki.marks().gap.search(words[i])]
        elif (sure or named(HEADER_IN_DOUBT)) and not len(cells) == before == 2:
            self.header, self.sure, self.in_doubt = words, sure, named(HEADER_IN_DOUBT)
            self.filled, self.starts = [i for i, word in enumerate(words) if word], [start - (line or 0) for start, _ in cells]

    def among(self, columns, first, last):
        at = bisect_left(columns, first)
        return at < len(columns) and columns[at] <= last

    def without(self, mark):
        parts, at = [], 0
        for start, end in self.cuts:
            parts += [self.text[at:start], mark]
            at = end
        return ''.join(parts) + self.text[at:]


def columns_of_html(text):
    columns, cells, opened = Columns(text), [], None
    for tag in re.finditer(r'<(/?)(table|tr|t[hd])\b[^<>]*>', text, re.I):
        if opened is not None:
            cells.append((opened, tag.start()))
        opened = None if tag[1] or tag[2].lower() in ('table', 'tr') else tag.end()
        if tag[2].lower() in ('table', 'tr'):
            if cells:
                columns.row(cells)
            cells = []
            if tag[2].lower() == 'table':
                columns.end()
    return columns


def columns_of_lines(text):
    """The tables of pipes, of tabs and of several spaces. A blank line ends one, unless a blank line follows its header: it then has one after each row."""
    columns, at, piped, blank, spaced = Columns(text), 0, False, False, None
    for whole in text.splitlines(keepends=True):
        line, at = at, at + len(whole)
        lead = re.match(r'(?: *>)* *', whole).end()
        held = whole[lead:].rstrip(' \r\n')
        if not held.strip():
            spaced = spaced is not False and columns.header is not None
            if blank or not spaced:
                columns.end()
                spaced = None
            blank = True
            continue
        blank = False
        if DRAWN.fullmatch(held):
            continue
        piped = piped if columns.header else bool(re.search('[|\u2502]', held))
        held = held.rstrip() if piped else held
        between = r'(?<!\\)[|\u2502]' if piped else r'\t' if '\t' in held else r' {2,}'
        ends = [(gap.start(), gap.end()) for gap in re.finditer(between, held)]
        cells = list(zip([0, *(end for _, end in ends)], [*(start for start, _ in ends), len(held)]))
        if piped and len(cells) > 1:
            cells = cells[held[0] in '|\u2502':len(cells) - (held[-1] in '|\u2502')]
        elif len(cells) < 2:
            # One word alone is a row whose last cells are empty.
            if ' ' in held:
                columns.end()
                spaced = None
            continue
        # Each without the spaces around it.
        cells = [(line + lead + start + len(cell) - len(cell.lstrip()), line + lead + start + len(cell.rstrip()) if cell.strip() else line + lead + end)
                 for start, end in cells for cell in [held[start:end]]]
        opened = columns.header is None
        columns.row(cells, line if between == r' {2,}' else None)
        spaced = None if opened else spaced or False
    return columns


def without_columns(text, mark):
    """The text with the mark in place of each cell under the header of a password, a key or a token. In linear time."""
    return columns_of_lines(columns_of_html(text).without(mark)).without(mark)


def places_of_secrets(text):
    """Where each password and each access key that a text holds starts and ends, but for the cells under the header of a password."""
    code = re.compile(A_CODE, re.I)
    # As long as what it stands for, so that the places are those of the text.
    text = wiki.marks().gap.sub(lambda mark: '\0' * len(mark[0]) if code.search(mark[0]) else mark[0], text)
    if CITED.search(text) and re.search(rf'{A_CODE}|{A_KEY}', text, re.I):
        # A record of the register holds no value; what else stands between brackets may be a password.
        known = {file['id'] for file in records.record_files()}
        text = CITED.sub(lambda cited: '\1' * len(cited[0]) if cited[1] in known else cited[0], text)
    places = [match.span(1) for pattern in KEYS for match in pattern.finditer(text)]
    at = 0
    while match := FIRST.search(text, at):
        head = text[match.start():match.start(match.lastindex) if match.lastindex else match.end()]
        alone = (match.lastindex or head.endswith('\0')) and ALONE.fullmatch(head) and not SEVERAL.search(head)
        while match:
            if match.lastindex:
                start, end = match.span(match.lastindex)
                if text[start:end].strip('*_') != '1Password' or not A_MANAGER.search(text, max(0, match.start() - 20), start):
                    places.append((start, end))
            at = match.end()
            while alone and (other := SOMETHING_ELSE.match(text, at)):
                at = other.end()
            alone, match = False, NEXT.match(text, at)
    return sorted(places)


def without_secrets(text, words):
    mark = ps_format(field(words, 'cut'), field(words, 'secret'))
    parts, at = [], 0
    for start, end in places_of_secrets(text):
        if start >= at:
            parts += [text[at:start], mark]
        at = max(at, end)
    return without_columns(''.join(parts) + text[at:], mark)


def secrets_in(text):
    """The passwords and the access keys that a text holds. No message of the kit repeats one."""
    html_tables = columns_of_html(text)
    rest = html_tables.without('\0')
    return {text[start:end] for start, end in places_of_secrets(text)} | {
        columns.text[start:end] for columns in (html_tables, columns_of_lines(rest)) for start, end in columns.cuts} - {'\0'}


def words_before(text, secret):
    """The few words that a text holds before a password, wherever it stands there, for the agent to find it; no password is among them."""
    others = sorted(secrets_in(text), key=len, reverse=True)
    for found in re.finditer(re.escape(secret), text):
        before = text[:found.start()]
        for other in others:
            before = before.replace(other, '...')
        yield ' '.join(before.split()[-6:])


def holds_secret(value):
    """Whether a value, a group or a list holds a password or an access key."""
    if isinstance(value, (dict, list)):
        return any(map(holds_secret, value.values() if isinstance(value, dict) else value))
    return isinstance(value, str) and bool(secrets_in(value))


def same_message(one, other):
    """Whether two texts are one message, but for what was cut from either."""
    gap = wiki.marks().gap
    return one == other or wiki.is_cut_from(one, other, gap) or wiki.is_cut_from(other, one, gap)


# --- What the agent asks --------------------------------------------------------------------------

def place(value):
    """The place of a message, to be compared as a path is."""
    return wiki.key(trim(text_of(value)))


def sources_of(operation):
    """The sources an operation gives: that of its record, or of its change."""
    return [source for source in (field(field(operation, 'fields'), 'source'), field(operation, 'source')) if isinstance(source, dict)]


def led_to(message, operation):
    """Whether the source of an operation is this message."""
    return any(place(field(source, 'where')) == place(field(message, 'where')) for source in sources_of(operation))


def name_copy(operation, path):
    """Has the sources of an operation name the copy of their message."""
    for source in sources_of(operation):
        for name in [name for name in source if name.casefold() == 'copy']:
            del source[name]
        source['copy'] = path


def words_of(r):
    labels = views.get_labels(field(field(r.settings, 'languages'), 'default'))
    remarks = field(labels, 'remarks')
    return {**field(labels, 'copied_message'), 'remark': field(remarks, 'cut'), 'private': field(remarks, 'private')}


def problems(r, messages, operations=()):
    """What is wrong with the messages to copy, one reason per problem."""
    if messages is not None and not isinstance(messages, list):
        return ["'messages' must be a list"]
    found, seen, waiting, texts = [], set(), waits(), set()
    held, gone = ([], []) if waiting or not messages else (there_already(), forgotten())
    for number, message in enumerate(messages or [], 1):
        reasons = records.check_value(r, DEFINITION, message, '') if message is not None else ['it is empty']
        if not reasons:
            if place(field(message, 'where')) in seen:
                reasons.append('it is given twice: one entry per message')
            seen.add(place(field(message, 'where')))
            given = text_given(message)
            if is_text_given(given):
                if given.casefold() in texts:
                    reasons.append(f"its 'text' names the file of another message, {given}: write the text of each, whole, in a file of its own")
                texts.add(given.casefold())
            if holds_secret(field(message, 'about')):  # It names the file.
                reasons.append(f"its 'about' {A_SECRET}")
            if not trim(text_of(field(message, 'why'))) and not any(led_to(message, operation) for operation in operations):
                reasons.append("it led to no line, and no 'why' says what in it lasts: leave it out")
            try:
                if not waiting:
                    text = received(r, message)
                    kept = without_cuts(message, text, words_of(r))
                    before = next((name for where, _, name in gone if where == place(field(message, 'where'))), None)
                    if before and not trim(text_of(field(message, 'forgotten'))) and not its_copy(message, kept, [*held, *gone]):
                        reasons.append(f"the PO had something forgotten from an earlier copy of it, {before}, and this version may hold it still. Tell them so, with its name, "
                                       "before it is kept: what they want left out goes in 'cut', and what they answered in 'forgotten', without the words to forget")
                    if trim(text_of(field(message, 'part'))) and len(text) < A_PART:
                        reasons.append(f"its part holds {len(text)} characters, and only a very long document is kept in part, {A_PART} characters of it at least, "
                                       "about ten pages: give its whole text, as the connection gave it, without 'part'")
            except Refused as refused:
                reasons.append(str(refused))
        found += [f'Message {number}: {reason}' for reason in reasons]
    return found


def not_named(r, messages, operations):
    """The lines of a collect that rest on a message that 'messages' does not name, one reason per message."""
    if waits():
        return []
    named, found = {place(field(message, 'where')) for message in each(messages)}, {}
    for line, operation in enumerate(operations, 1):
        for source in sources_of(operation):
            where = text_of(field(source, 'where'))
            if place(where) in named or place(where) in found or trim(text_of(field(source, 'copy'))):
                continue
            at = message_at(r, where)
            if at and at[1] and is_private(at[0], at[2], text_in(at[1])):
                found[place(where)] = f"Line {line}: no watch list covers '{where}': it is private, and nothing of it is recorded"
            elif at:
                found[place(where)] = (f"Line {line}: '{where}' is a message, to be kept whole: name it in 'messages', beside 'operations', "
                                       "with its 'where', 'said_by', 'said_on' and 'about', and 'why' when something in it lasts")
    return list(found.values())


def read_for_nothing(r, collect, messages, operations):
    """The messages of a collect that nothing in its proposal names, or its list to sort alone, one line each: who, when, what about
    and where. Of those its scopes read, only one that is a file of an exported folder is known, and not one read through a connector."""
    if not collect or waits():
        return []
    named = {place(field(message, 'where')) for message in messages} | {place(field(source, 'where')) for operation in operations for source in sources_of(operation)}
    to_sort = [trim(text_of(field(item, 'source'))) for item in each(field(collect, 'unclassified'))]
    folders, words, seen, found = message_folders(r.connections), words_of(r), [], {}
    for read in each(field(collect, 'scope_reads')):
        for identifier in each(field(read, 'processed_ids')):
            # An exported file is its path, a ticket its key, then its version: the time it is of.
            item, _, version = text_of(identifier).rpartition('@')
            inside = [f'{folder}/{item}.txt'.replace('\\', '/') for source, folder in folders if matches(source, field(read, 'source'), True)]
            seen += [(where, at, version[:10]) for where in [item, *inside] if item and (at := message_at(r, where)) and at[1]][:1]
    seen += [(where, at, '') for where in to_sort if (at := message_at(r, where))]
    for where, at, day in seen:
        if place(where) in named or place(where) in found:
            continue
        text = ''
        if at[1]:
            try:
                text = text_in(at[1])
            except OSError:
                continue
            if is_private(at[0], at[2], text):
                continue
        top = {name.casefold(): value for name, value in re.findall(r'(?m)^(\w+):[ \t]*(\S[^\r\n]*)', re.split(r'\r?\n[ \t]*\r?\n', text, maxsplit=1)[0])}
        about = without_secrets(top.get('subject') or top.get('title') or '', words)
        waits_there = any(place(where) in place(source) for source in to_sort) and 'only in `unclassified`'
        found[place(where)] = ', '.join(filter(None, (top.get('from'), day, about and f'"{about[:80]}"', waits_there))) + f': {where}'
    return list(found.values())


def say_read_for_nothing(found, then):
    """Has the agent look again at what read_for_nothing gives. It refuses nothing, and is no question to the PO."""
    if found:
        print(f'For you to check, not for the PO: {len(found)} message(s) that you read, and that nothing in this proposal names, or `unclassified` alone:',
              *(f'- {said}' for said in found[:10]), *([f'- and {len(found) - 10} more'] if len(found) > 10 else []),
              'Look at each again. One that says something that lasts, as how a process works or who decides what, goes in `messages` with its `why`, '
              f'even when it is about no subject: {then} '
              'One that waits for the PO to say which subject it belongs to, that led to an open question, that holds only a remark about a person, or that holds nothing useful, is right as it is.', sep='\n')


def is_there(copy):
    return wiki.is_copied_message(copy) and '..' not in copy and (WORKSPACE / copy.replace('\\', '/')).is_file()


# --- The copies -----------------------------------------------------------------------------------

def there_already():
    """The copies there are: the place of the original, the text and the path of each."""
    return [copy for name in wiki.files_of(wiki.MESSAGES) if (copy := parts_of(name, read_all_text(WORKSPACE / name)))]


def parts_of(name, copy):
    note, _, text = copy.partition(RULE)
    lines = note.split('\n')
    return (place(lines[2].partition(': ')[2]), text, name) if text and len(lines) > 2 else None


def forgotten():
    """The copies the PO had something taken out of, or deleted, as they were before: as there_already gives them."""
    found = []
    for commit in git('log', '--format=%H', f'--grep=^{wiki.FORGET}$', '--', wiki.MESSAGES):
        for name in wiki.listed('diff-tree', '-r', '--no-commit-id', '--name-only', '--diff-filter=MD', '-z', commit, '--', wiki.MESSAGES):
            before = subprocess.run(['git', '-C', str(WORKSPACE), 'show', f'{commit}^:{name}'], stdout=subprocess.PIPE, check=True).stdout
            found += [copy for copy in [parts_of(name, before.decode('utf-8', 'replace'))] if copy]
    return found


def is_forgotten(copy):
    """Whether a copy that is not there was deleted because the PO took it back, and not by mistake."""
    return not wiki.listed('ls-files', '-z', '--', f':(literal){copy}') and any(wiki.key(name) == wiki.key(copy) for _, _, name in forgotten())


def its_copy(message, text, copies_of_old):
    """The path of the copy that holds a message already. What is as late as the last copy, or later, is that one or a new one: a document
    may return to an earlier wording."""
    def order(name):
        name = posixpath.basename(name)
        return name[:10], len(name), name  # The day, then the number a second copy takes.
    of_it = [(name, copy) for where, copy, name in copies_of_old if where == place(field(message, 'where'))]
    last = max((name for name, _ in of_it), key=order, default=None)
    same = [name for name, copy in of_it if same_message(copy, text)]
    return last if last in same else same[0] if same and text_of(field(message, 'said_on')) < order(last)[0] else None


def plan(r, messages):
    """Where each message is copied: the message, the path, and the text to write, None when its copy is there already. No
    path when the PO had its copy deleted."""
    held, gone = there_already(), forgotten() if messages else []
    taken = wiki.names_taken(wiki.MESSAGES)
    planned = []
    for message in messages:
        text = without_cuts(message, received(r, message), words_of(r))
        path = its_copy(message, text, [*held, *gone])
        if path:
            planned.append((message, path if is_there(path) else None, None))
            continue
        about = re.sub(r'[\W_]+', '-', text_of(field(message, 'about')).lower())[:60].strip('-')
        path = wiki.free_name(f"{wiki.MESSAGES}/{field(message, 'said_on')}-{about or 'message'}.md", taken)
        planned.append((message, path, text))
    return planned


def write(r, message, path, text, led=()):
    """Writes one copy: the note, then the text. led names the records it led to."""
    words, why = words_of(r), trim(text_of(field(message, 'why')))
    note = {'said_by': field(message, 'said_by'), 'said_on': field(message, 'said_on'), 'original': field(message, 'where'),
            'why': '; '.join([*led, *([why] if why else [])]), 'attachments': '; '.join(map(text_of, each(field(message, 'attachments')))), 'part': trim(text_of(field(message, 'part')))}
    lines = [without_secrets(f"- {ps_format(field(words, name), ' '.join(text_of(value).split()))}", words) for name, value in note.items() if value]
    if wiki.remarks_kept():
        lines += [f'- {private_mark(words, person)}' for person in people_remarked(message)]
    (WORKSPACE / wiki.MESSAGES).mkdir(parents=True, exist_ok=True)
    write_text(WORKSPACE / path, '\n'.join([*lines, '', text_of(field(words, 'information')), '']) + RULE + text)


def remarks_told(r, planned):
    """What the agent is to do about the remarks in the messages just copied, one line for each."""
    kept, words = wiki.remarks_kept(), words_of(r)
    return list(dict.fromkeys(
        f'Kept whole in {path}: a remark about {person}. On their page, its paragraph opens with {private_mark(words, person)}. '
        f'The list, the log and your line to the PO say "a note on {person}", and nothing of what it holds.' if kept else
        f'Left out of {path}: a remark about a person. Tell the PO that one was left out, and nothing of what it said; no page, record or question holds it.'
        for message, path, text in planned if text is not None for person in people_remarked(message)))


def parts_told(planned):
    """What the agent is to tell the PO of each message just copied in part."""
    return [f'{path} holds only a part of the original: {part}. Tell the PO, with the name of the document.'
            for message, path, text in planned if text is not None and (part := trim(text_of(field(message, 'part'))))]


def set_aside(messages):
    """Copies the text of each message that stays pending under a name the agent never gives, and gives the messages with it: the agent
    may write the next text under the name of this one."""
    aside = []
    for message in messages:
        given = text_given(message)
        if is_text_given(given) and not given.startswith(f'{RECEIVED}/waiting-') and (WORKSPACE / given).is_file():
            name = next(name for name in (f'{RECEIVED}/waiting-{n}.txt' for n in count(1)) if not (WORKSPACE / name).exists())
            shutil.copyfile(WORKSPACE / given, WORKSPACE / name)
            message = {**{key: value for key, value in message.items() if key.casefold() != 'text'}, 'text': name}
        aside.append(message)
    return aside


def forget_texts(messages, needed=()):
    """Deletes the texts the agent wrote for messages now copied, or that led to nothing, but one that another message needs."""
    needed = [text_given(message).casefold() for message in needed]
    for message in messages:
        given = text_given(message)
        if given.casefold() in needed:
            continue
        if is_text_given(given):
            (WORKSPACE / given).unlink(missing_ok=True)
