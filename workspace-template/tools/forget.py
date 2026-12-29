"""wiki forget: takes out of the raw sources, and proves gone from the wiki, what the PO takes back.

    wiki forget                shows what would go, word for word, and every other place that says it; writes nothing
    wiki forget <fingerprint>  does it, once the PO said yes to what was shown: refused when that changed since

The agent leaves the request in state/forget.json, which no history and no backup holds:

    { "words": ["<how it is written>", "<another way>"],
      "remove": [ { "file": "raw/<name>", "passage": "<as it stands there>" }, { "file": "raw/<name>", "whole": true } ] }

It alone deletes a raw source, or cuts a passage out of one, which nothing makes again: a file goes whole only by
"whole", a passage must be in its file once, and the rest of the file stays byte for byte. The notes of inbox/, those
filed before the wiki among them, are treated as raw sources.

The words are then looked for in the wiki and its sources, the inbox, the state, the views and the register. No
fingerprint is given while a raw source or a note says it and is not in the request. Nothing is removed while a page,
the list, the log or a file of the agent's own still says it: the agent corrects these by hand after the PO's yes, so
that one commit takes both. The records are named, never touched, and so are the old notes in the documentation/ of the
PO's project folders, which are the PO's to change. A hidden file, or one behind a link, is named as not searched, and stays.
A failure puts every file back.

What was removed is quoted by the first form only: no refusal, no commit, not the log, nor what the second form
prints, repeats it.
"""
import hashlib
import json
import os
import posixpath
import re
import threading
import time
from pathlib import Path
from urllib.parse import unquote

from commands.backup import exported_test
from wiki_folders import (FORGET, LOG, REQUEST, Files, assert_folders, commit, files_of, how_to_put_back, is_copied_message, key, listed, look_in, not_saved,
                          page_text, report, rewritten, text_in)
from machine import is_link, put_in_place, remove
from notes import texts
from records import every_record
from register import WORKSPACE, Stop, field, read_json, say, stop, text_of
from views import get_labels
import waiting

# The files of the state that the agent writes itself: it corrects them by hand, as it does the pages.
OWN = {f'state/{name}' for name in ('proposal.json', 'capture-draft.json', 'questions.json', 'morning.json', 'steering.json', 'backlog-changes.json',
                                    'committees.json', 'backlog-alerts.json', 'backlog-order.json', 'invitation-draft.json', 'problem-error.txt', 'problem-report.md')}
# The working files of a daily, told as one, and the lock this run holds, which Windows lets nobody read.
WORKING, LOCK = 'state/daily-review/', 'state/operation.lock'
# A file that goes whole is shown up to this many lines.
SHOWN = 40
# How long the project folders are waited for, all together, in seconds: one may be on a share that no longer answers.
PATIENCE = 20


# --- The request ----------------------------------------------------------------------------------

def request():
    """The words and the entries of the request. No refusal quotes it."""
    try:
        given = read_json(WORKSPACE / REQUEST)
    except FileNotFoundError:
        stop(f'{REQUEST} is not there: write in it what the PO takes back, as the routine po-kit-forget-information says. Nothing was removed.')
    except (OSError, ValueError):
        stop(f'{REQUEST} cannot be read: it must hold JSON, saved as UTF-8. Nothing was removed.')
    words, entries = field(given, 'words'), field(given, 'remove')
    if not isinstance(words, list) or not words or not all(isinstance(word, str) and re.search(r'[^\W_]', word) for word in words):
        stop(f'"words" of {REQUEST} must list at least one way it is written, in letters or figures. Nothing was removed.')
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        stop(f'"remove" of {REQUEST} must be a list, empty when no raw source says it. Nothing was removed.')
    return words, entries


def spans_of(text, passage):
    """Where a passage stands in a text, whatever the breaks between its words. One that fills its lines takes them whole, the
    mark of a list with them; within a line, it takes one of the two spaces around it."""
    found = []
    for match in re.finditer(r'\s+'.join(map(re.escape, passage.split())), text):
        start, end = match.span()
        line, after = text.rfind('\n', 0, start) + 1, re.compile(r'[ \t]*(?:\r?\n|\Z)').match(text, end)
        if after and re.fullmatch(r'[ \t>]*(?:[-*+]|\d+[.)])?[ \t]*', text[line:start]):
            start, end = line, after.end()
        elif start and text[start - 1] in ' \t' and (after or text[end] in ' \t'):
            start -= 1
        found.append((start, end))
    return found


def without(text, spans):
    kept, at = '', 0
    for start, end in sorted(spans):
        kept, at = kept + text[at:max(start, at)], max(end, at)
    return kept + text[at:]


def what_goes(entries, sources):
    """What the request removes, by file: its spans, or None for a file whole. Refused as a whole when one entry is not exact."""
    there, goes, problems = {key(name): name for name in sources}, {}, []
    for number, entry in enumerate(entries, 1):
        named, passage, whole = entry.get('file'), entry.get('passage'), entry.get('whole')
        wrong = None
        if not isinstance(named, str) or not (set(entry) == {'file', 'whole'} and whole is True
                                              or set(entry) == {'file', 'passage'} and isinstance(passage, str) and passage.strip()):
            problems.append(f'- Entry {number} of "remove" takes "file", then either "passage", the text to cut, or "whole": true, and nothing else.')
            continue
        name = there.get(key(posixpath.normpath(key(named))))
        if not name or is_link(WORKSPACE / name):
            wrong = 'there is no such file in raw/ or inbox/. The pages of the wiki are corrected by hand.'
        elif name in goes and (whole or goes[name] is None):
            wrong = 'another entry is about the same file, which goes whole.'
        elif whole:
            goes[name] = None
        elif not (held := text_in(name)):
            wrong = 'its file is no text, and can only go whole.'
        elif len(spans := spans_of(held[1], passage)) != 1:
            wrong = (f'its passage is in the file {len(spans)} times: give more of the text around it.' if spans else
                     'its passage is not in the file: copy it exactly as it stands there.')
        else:
            goes[name] = goes.get(name, []) + spans
        if wrong:
            problems.append(f'- Entry {number} of "remove": {wrong}')
    problems += [f'- Nothing would be left of {name}: ask for it whole.' for name, spans in goes.items()
                 if spans and not re.search(r'[^\W_]', without(text_in(name)[1], spans))]
    if problems:
        stop('Nothing was removed. Correct the request:', *problems)
    return goes


def fingerprint(goes):
    exact = [[name, hashlib.sha256((WORKSPACE / name).read_bytes()).hexdigest(), spans] for name, spans in sorted(goes.items())]
    return hashlib.sha256(json.dumps(exact).encode('utf-8')).hexdigest()[:12]


# --- Where else it is said ------------------------------------------------------------------------

def pattern_of(phrase):
    """A phrase whatever its case, its line breaks, its marks and the dashes of a file name."""
    return re.compile(r'(?<![^\W_])' + r'[\W_]+'.join(map(re.escape, re.findall(r'[^\W_]+', key(phrase)))) + r'(?![^\W_])')


def written(name):
    """The text of a file of the state or of a view; of a JSON file, the texts it holds, their accents and line breaks written plainly."""
    text = page_text(name)
    if not name.endswith(('.json', '.jsonl')):
        return text
    try:
        return '\n'.join(held for part in (text.splitlines() if name.endswith('.jsonl') else [text]) for held in texts(json.loads(part or 'null')))
    except (ValueError, RecursionError):
        return text


class Search:
    """Where the words of the request will still be said once it is done, and where a file that goes is named."""
    def __init__(self, words, goes, sources, exported):
        self.goes, self.files = goes, Files([*sources, *files_of('wiki')])
        self.words, self.known = [pattern_of(word) for word in words], [False] * len(words)
        self.sources, self.not_read = [], []
        looks = [look_in(folder) for folder in ('raw', 'wiki', 'inbox')]
        self.hidden, self.links = [name for look in looks for name in look.hidden], [name for look in looks for name in look.links]
        for name in sources:
            held = text_in(name)
            text, spans = held[1] if held else '', goes.get(name, ())
            self.lines(name, text)  # A word that only what goes says is known too.
            if spans is None:
                continue
            for start, end in spans:
                text = text[:start] + re.sub(r'[^\n]', ' ', text[start:end]) + text[end:]
            self.sources += self.lines(name, text)
            if not held:
                self.not_read.append(name)
        self.by_hand = [place for name in files_of('wiki') for place in self.lines(name, page_text(name), linked=True)]
        self.others = []
        for name in [name for folder in ('state', 'views', 'outbox') for name in files_of(folder)] + ['workspace-context.md']:
            if name in (REQUEST, LOCK) or exported(name) or not (WORKSPACE / name).exists() or not self.tells(written(name)):
                continue
            if name in OWN:
                self.by_hand.append(name)
            else:
                self.others.append(WORKING if name.startswith(WORKING) else name)
        self.others = list(dict.fromkeys(self.others))
        self.waits, self.lines_that_wait = waiting.says(self.tells)
        self.records, self.histories = [], []
        for record in every_record():
            # The page of a decision, and the copy of a message that a source names, say nothing of what is in them.
            now = {name: value for name, value in record.items() if name.casefold() not in ('history', 'page')}
            if self.tells('\n'.join(text for text in texts(now) if not is_copied_message(text))):
                self.records.append(text_of(field(record, 'id')))
            elif self.tells('\n'.join(text for text in texts(field(record, 'history')) if not is_copied_message(text))):
                self.histories.append(text_of(field(record, 'id')))

    def said(self, text):
        """Where a text says it, each place by its position."""
        text, at = key(text), []
        for number, word in enumerate(self.words):
            found = [match.start() for match in word.finditer(text)]
            self.known[number] |= bool(found)
            at += found
        return at

    def names_what_goes(self, text):
        text = key(unquote(text))
        return any(spans is None and self.files.is_named(name, text) for name, spans in self.goes.items())

    def tells(self, text):
        return bool(self.said(text)) or self.names_what_goes(text)

    def lines(self, name, text, linked=False):
        """The place where a file says it, by its lines and its name, in a list; an empty one when it does not."""
        lines = {key(text).count('\n', 0, at) + 1 for at in self.said(text)}
        if linked:
            lines |= {number for number, line in enumerate(text.split('\n'), 1) if self.names_what_goes(line)}
        found = ['its name'] * bool(self.said(name)) + [f'line {number}' for number in sorted(lines)]
        return [f'{name}: {", ".join(found)}'] if found else []


def notes_of_project_folders(listed, exported):
    """The PO's project folders, each with the files of its documentation/, by their path, as text_in gives them, and whether all
    could be read in time. They are only read."""
    def look(folder, notes, ended):
        try:
            os.listdir(folder)
            for where, _, files in os.walk(folder / 'documentation', onerror=ended.append):
                for path in (Path(where, name) for name in files):
                    if path.is_file() and not is_link(path) and not exported(path.as_posix()):
                        notes.append((path.as_posix(), text_in(path)))
            if all(isinstance(lost, FileNotFoundError) for lost in ended):  # It has no documentation/.
                ended[:] = [None]
        except Exception as failed:
            ended.append(failed)

    entries = listed if isinstance(listed, list) else [listed]
    looking = []
    for folder in dict.fromkeys(Path(os.path.abspath(WORKSPACE / field(entry, 'folder'))) for entry in entries if entry):
        notes, ended = [], []
        # Left behind when the program ends.
        thread = threading.Thread(target=look, args=(folder, notes, ended), daemon=True)
        thread.start()
        looking.append((folder, notes, ended, thread))
    found, until = [], time.monotonic() + PATIENCE
    for folder, notes, ended, thread in looking:
        thread.join(max(0, until - time.monotonic()))
        whole = not thread.is_alive() and ended == [None]
        found.append((folder, sorted(notes, key=lambda note: note[0]), whole))
    return found


def in_project_folders(listed, found, exported):
    """Where the old notes of the PO's project folders say it, and what was not searched there, one line each."""
    places = []
    for folder, read, whole in notes_of_project_folders(listed, exported):
        places += [place for name, held in read for place in found.lines(name, held[1] if held else '')]
        if unread := sum(held is None for _, held in read):
            places.append(f'{folder.as_posix()}/documentation: {unread} file(s) not searched, being no text')
        if not whole:
            places.append(f'{folder.as_posix()}: it did not answer, so it was not searched' + (' to its end' if read else ''))
    return places


# --- The command ----------------------------------------------------------------------------------

def forget(r, given=None):
    assert_folders()
    if changed := rewritten():
        stop('Nothing was removed.', *(f'- {line}' for line in changed), *how_to_put_back(), 'Then run wiki forget again.')
    words, entries = request()
    exported = exported_test(r.connections)
    sources = [name for folder in ('raw', 'inbox') for name in files_of(folder) if not exported(name)]
    goes = what_goes(entries, sources)
    found, code = Search(words, goes, sources, exported), fingerprint(goes)
    if found.sources:
        stop('Nothing was removed: a raw source or a note says it too. Add each to "remove", or give narrower "words" when it says something else there. '
             'One whose name says it can only go whole: save first, under another name, what the PO keeps of it.', *(f'- {place}' for place in found.sources))
    if given is None:
        return show(words, goes, found, code, in_project_folders(field(r.settings, 'project_folders'), found, exported))
    if given.casefold() != code:
        stop('Nothing was removed: what would go is not what that fingerprint stands for. Run wiki forget, show the PO what it gives, and wait for their yes.')
    if found.by_hand:
        stop('Nothing was removed yet: these still say it, or name a file that goes. Correct each by hand, then run the same command again.',
             *(f'- {place}' for place in found.by_hand))
    waiting.forget(found.tells)
    take_out(r, goes)
    whole = sum(spans is None for spans in goes.values())
    say(f'Removed for good: {whole} file(s) whole, and passages of {len(goes) - whole}. A search finds it no more in the wiki, its sources and your notes.')
    report()
    say('Tell the PO, in plain words, and give neither what it was nor the wordings you searched for: it is gone from the wiki and from its sources; the history of this workspace and '
        'the backups made before now still hold it, and restoring one of them brings it back.')
    say(*what_stays(found))


def show(words, goes, found, code, projects):
    if not any(found.known):
        stop(f'Nothing here says it as "words" of {REQUEST} writes it: look for how it is written, and correct them. Nothing was removed.')
    say('Nothing is removed yet. This goes for good:' if goes else 'Nothing is removed yet. No raw source and no note says it.')
    for name, spans in sorted(goes.items()):
        text = (text_in(name) or ('', '(no text to show)'))[1]
        say(f'- {name}, ' + ('the whole file:' if spans is None else 'cut from it, the rest stays:'))
        for part in [text] if spans is None else [text[start:end] for start, end in sorted(spans)]:
            lines = part.strip('\r\n').splitlines()
            say(*(f'    {line}' for line in lines[:SHOWN]), *([f'    ... and {len(lines) - SHOWN} more lines: open it.'] if len(lines) > SHOWN else []))
    if found.by_hand:
        say("To correct by hand after the PO's yes, and not before:", *(f'- {place}' for place in found.by_hand))
    if found.waits:
        say('The list the kit keeps of the lines that wait for the PO says it too: such a line goes from it with the rest.', *(f'- {name}' for name in found.lines_that_wait))
    if unknown := [word for word, known in zip(words, found.known) if not known]:
        say(f'Written so nowhere: {"; ".join(unknown)}')
    if projects:
        say("In the PO's project folders, which are the PO's to change: tell them, and write nothing there.", *(f'- {place}' for place in projects))
    say(*what_stays(found),
        'Show the PO what goes, and from where, and ask for their yes. End your turn there: what they said before they saw it is not that yes.',
        'After their yes, correct by hand what is listed above, then run, through the launcher:', f'  wiki forget {code}', f'If they say no, delete {REQUEST}.',
        f'Tell the PO too, before their yes: only these wordings were looked for, {"; ".join(words)}. The same thing told in other words may remain.')


def what_stays(found):
    """What still says it and is not touched, one line each, for the agent to tell."""
    return [line for names, line in (
        (found.records, 'Records of the register that still say it: {}. Nothing is deleted there: tell the PO which, and offer to correct them.'),
        (found.histories, 'Corrected already, but the history these records keep still says it: {}.'),
        (found.others, 'Also still said in: {}. A view is written again once its records are corrected; tell the PO of any other.'),
        (found.not_read, 'Not searched, being no text: {}. Open those that may say it.'),
        (found.hidden, 'Not searched, being hidden: {}. No wiki save keeps them; tell the PO of one that may say it.'),
        (found.links, 'Not searched, being links that lead elsewhere: {}. Tell the PO.')) if names for line in [line.format(', '.join(names))]]


def take_out(r, goes):
    """Cuts, deletes, writes the log and commits, all or nothing."""
    before = {name: (WORKSPACE / name).read_bytes() if (WORKSPACE / name).exists() else None for name in [*goes, LOG]}
    # What is kept is written aside, then moved in place: no file is ever half written.
    aside = WORKSPACE / '.git' / 'po-kit-forget'

    def put(name, data):
        aside.write_bytes(data)
        put_in_place(aside, WORKSPACE / name)
    try:
        for name, spans in goes.items():
            if spans is None:
                remove(WORKSPACE / name)
            else:
                mark, text, encoding = text_in(name)
                put(name, mark + without(text, spans).encode(encoding))
        labels = get_labels(text_of(field(field(r.settings, 'languages'), 'default')))
        entry = f'## [{r.today}] forget | {text_of(field(field(labels, "wiki"), "forgotten"))}'
        put(LOG, (before[LOG] or b'').rstrip() + f'\n\n{entry}\n'.encode('utf-8'))
        notes = [name for name in goes if name.startswith('inbox/') and listed('ls-files', '-z', '--', f':(literal){name}')]
        commit(FORGET, [*(name for names in not_saved().values() for name in names), *notes])
    except BaseException as failed:
        for name, data in before.items():
            if data is None:
                remove(WORKSPACE / name)
            elif not (WORKSPACE / name).exists() or (WORKSPACE / name).read_bytes() != data:
                put(name, data)
        if not isinstance(failed, (Stop, OSError)):
            raise
        stop(failed.lines[0] if isinstance(failed, Stop) else f'{type(failed).__name__}: {failed.strerror}.',
             'Nothing was removed: every file is as it was. Correct the cause, as a file open in another program, then run the same command again.')
    finally:
        remove(aside)
    remove(WORKSPACE / REQUEST)
