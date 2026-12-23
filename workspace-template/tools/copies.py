"""The messages kept whole among the raw sources: a mail, a chat message or a ticket that led to something is one file of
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
  cut          the passages left out, each by the words around it, never by what it holds: "after", those before it, and
               "until", those after it, or else the end of the line; "what" it is, when it is no password nor key. With
               "person", it is a remark about that person: it stays when the PO's rules keep such remarks
               (wiki.remarks_kept), and the note says so by the mark [private: ...]

What is cut leaves a mark, [cut: ...]. A password or an access key that this program recognises is cut whatever the agent
says. A copy is thus the message with nothing else changed: same_message tells a cut from another change.

apply copies a message once a line that names it is recorded or, when it gives why, once its collect is settled; every
line that names it then names the copy too, as "copy" in its source. One that led to nothing is not copied. A message whose copy is there
already is not copied again; one that reads otherwise since, as a ticket, gets a second copy, and the first stays. What
the PO had taken out of a copy, by wiki forget, does not come back with the message.

Standard library only.
"""
import os
import re
import subprocess

from commands import wiki
from register import WORKSPACE, each, field, git, matches, message_folders, ps_format, read_all_text, text_of, trim, write_text
import records
import views

# Where the agent writes the text that a connector gave it, until it is copied: .gitignore names it.
RECEIVED = f'{wiki.MESSAGES}/.received'
TEXT, TEXTS = {'type': 'text'}, {'type': 'list', 'items': {'type': 'text'}}
NEEDED = {'type': 'text', 'required': True}
DEFINITION = {'type': 'object', 'fields': {
    'where': NEEDED, 'said_by': NEEDED, 'said_on': {'type': 'date', 'required': True}, 'about': NEEDED, 'why': TEXT, 'text': TEXT,
    'answers': TEXTS, 'attachments': TEXTS,
    'cut': {'type': 'list', 'items': {'type': 'object', 'fields': {'after': NEEDED, 'until': TEXT, 'what': TEXT, 'person': TEXT}}}}}
# What stands between the note and the text.
RULE = '\n---\n\n'
# A gap, as the labels of each language write it.
GAP = re.compile(r'\[(?:cut:|coupé :) [^\[\]\n]+\]')
# The words that announce a password, a code or a key, and what may stand between one and its value: the bold or the tags that end there.
A_CODE = r'''\b(?:pass[ -]?(?:word|code|phrase)s?|passwd|pwd|pins?|access codes?|mots? de passe|mdp|codes? d['’]acc[èe]s)\b'''
A_KEY = (r'''\b(?:(?:api|access|secret|private)[ _-]?keys?|(?:access|api|bearer)[ _-]tokens?|cl[ée]s? (?:d['’]acc[èe]s|api|secr[èe]tes?)|'''
         r'''jetons? d['’]acc[èe]s)\b''')
MARKUP = r'(?:\*\*|__|[*_]+(?=\s)|</?[a-z][^<>\n]*>)'
OPENING = r'''["'“«`]?\s?'''
# The value: it holds a digit or a sign, and is no ticket's key, date nor address. In a table, it ends with its cell.
VALUE, CELL = (rf'''((?!(?-i:[A-Z]{{2,5}}-\d+\b)|\d{{4}}-\d\d-\d\d|https?:)(?=[^\s{end}]*(?:\d|[!@#$%^&*+=~_]\w))[^\s{end}]{{3,}}[^\s{end}.,;:)"'”»`])'''
               for end in ('', '|'))
SECRETS = [re.compile(pattern, re.I | re.S) for pattern in (
    # "Password: x", "**Password:** x", "The password for the test is x", "will be x".
    rf'(?:{A_CODE}[^\n:=]{{0,50}}?|{A_KEY}{MARKUP}*)(?:\s*[:=](?:\s|{MARKUP})*+|\s+(?:is|are|will be|est|sont|sera|seront)\s+(?:{MARKUP})*+){OPENING}{VALUE}',
    # "Password - x", and "Password for the test - x", but not "The policy on passwords changes - 2026".
    rf'(?:{A_CODE}|{A_KEY}){MARKUP}*(?:[ \t]+(?:for|of|to|de|du|des|pour)\b[^\n:=|–—-]{{0,40}}?)?[ \t]+[-–—][ \t]+{MARKUP}*+{OPENING}{VALUE}',
    # The next cell of a table.
    rf'(?:{A_CODE}|{A_KEY})[^\n:=|\]]{{0,50}}\|[ \t]*{MARKUP}*+{OPENING}{CELL}',
    r'(-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))',
    r'\b((?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|sk-[\w-]{20,}|xox[abeprs]-[\w-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+)',
    r'://([^\s/:@]+:[^\s/@]+)@')]


class Refused(Exception):
    """A message that cannot be copied as it is given: its text says why."""


def waits():
    """Whether nothing can be copied, as the folder raw is the PO's own."""
    return not wiki.is_kits(WORKSPACE, 'raw') and bool(wiki.lacking_and_taken(WORKSPACE)[1])


# --- Where a message is ---------------------------------------------------------------------------

def message_at(r, where):
    """The source a place names, then the file it is in and the path of that file in the folder of the source, both None
    through a connector. None when the place is that of no mail, chat message or ticket of the connections."""
    from commands.backup import folder_spellings, named_from, spellings, within
    path = named_from(WORKSPACE, where)
    if os.path.isfile(path):
        for source, folder in message_folders(r.connections):
            if within(spellings(path), folder_spellings(folder)):
                return source, path, os.path.relpath(os.path.realpath(path), os.path.realpath(named_from(WORKSPACE, folder))).replace('\\', '/')
    source = where.partition(':')[0]
    if ':' in where and source in ('mail', 'tracker', 'chat') and matches(field(field(r.connections, source), 'mode'), 'connector', True):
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
            given = text_of(field(message, 'text')).replace('\\', '/') if where == field(message, 'where') else ''
            if not found or not is_text_given(given) or not (WORKSPACE / given).is_file():
                raise Refused(f"'{where}' is no file of a folder that connections.json names for the mail, the tracker or the chat; "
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
        if not found:
            raise Refused(f"nothing to cut after '{after}'" + (f" and until '{until}'" if until else '') + ': give these words as the message has them')
    return without_secrets(text, words)


def people_remarked(message):
    """The people that the message holds a remark about, as the agent names them."""
    return list(dict.fromkeys(person for passage in each(field(message, 'cut')) if (person := trim(text_of(field(passage, 'person'))))))


def private_mark(words, person):
    return ps_format(field(words, 'private'), re.sub(r'[\[\]\s]+', ' ', person))


def without_secrets(text, words):
    mark = ps_format(field(words, 'cut'), field(words, 'secret'))
    for pattern in SECRETS:
        text = pattern.sub(lambda match: match[0][:match.start(1) - match.start()] + mark + match[0][match.end(1) - match.start():], text)
    return text


def holds_secret(value):
    """Whether a value, a group or a list holds a password or an access key."""
    if isinstance(value, (dict, list)):
        return any(map(holds_secret, value.values() if isinstance(value, dict) else value))
    return isinstance(value, str) and any(pattern.search(value) for pattern in SECRETS)


def same_message(one, other):
    """Whether two texts are one message, but for what was cut from either."""
    return one == other or wiki.is_cut_from(one, other, GAP) or wiki.is_cut_from(other, one, GAP)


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
    found, seen, waiting = [], set(), waits()
    for number, message in enumerate(messages or [], 1):
        reasons = records.check_value(r, DEFINITION, message, '') if message is not None else ['it is empty']
        if not reasons:
            if place(field(message, 'where')) in seen:
                reasons.append('it is given twice: one entry per message')
            seen.add(place(field(message, 'where')))
            if not trim(text_of(field(message, 'why'))) and not any(led_to(message, operation) for operation in operations):
                reasons.append("it led to no line, and no 'why' says what in it lasts: leave it out")
            try:
                if not waiting:
                    without_cuts(message, received(r, message), words_of(r))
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


def plan(r, messages):
    """Where each message is copied: the message, the path, and the text to write, None when its copy is there already. No
    path when the PO had its copy deleted."""
    held, gone = there_already(), forgotten() if messages else []
    # One deleted since it was saved is to be put back: its name is not free.
    taken = {wiki.key(name) for name in wiki.listed('ls-files', '-z', '--', wiki.MESSAGES)}
    planned = []
    for message in messages:
        text = without_cuts(message, received(r, message), words_of(r))
        path = next((name for where, copy, name in [*held, *gone] if where == place(field(message, 'where')) and same_message(copy, text)), None)
        if path:
            planned.append((message, path if is_there(path) else None, None))
            continue
        about = re.sub(r'[\W_]+', '-', text_of(field(message, 'about')).lower())[:60].strip('-')
        name, n = f"{wiki.MESSAGES}/{field(message, 'said_on')}-{about or 'message'}", 2
        path = f'{name}.md'
        while wiki.key(path) in taken or (WORKSPACE / path).exists():
            path, n = f'{name}-{n}.md', n + 1
        taken.add(wiki.key(path))
        planned.append((message, path, text))
    return planned


def write(r, message, path, text, led=()):
    """Writes one copy: the note, then the text. led names the records it led to."""
    words, why = words_of(r), trim(text_of(field(message, 'why')))
    note = {'said_by': field(message, 'said_by'), 'said_on': field(message, 'said_on'), 'original': field(message, 'where'),
            'why': '; '.join([*led, *([why] if why else [])]), 'attachments': '; '.join(map(text_of, each(field(message, 'attachments'))))}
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


def forget_texts(messages):
    """Deletes the texts the agent wrote for messages now copied, or that led to nothing."""
    for message in messages:
        given = text_of(field(message, 'text')).replace('\\', '/')
        if is_text_given(given):
            (WORKSPACE / given).unlink(missing_ok=True)
