"""wiki: saves the wiki and its raw sources in the history of the workspace, and says what does not hold together.

    wiki save    saves raw/ and wiki/, and only them, then says what wiki check finds. A fault there never stops
                 the save; a raw source changed or deleted since it was saved does, and nothing is saved.
    wiki check   writes nothing, and says: the links that lead nowhere, the pages missing from the list, the pages
                 no other page links to, two pages whose names hold the same words, the pages without a raw source, the
                 raw sources that neither a page nor the log names, which are items left halfway, the
                 decisions whose page is not there, does not cite them or does not say what replaced them, the
                 dates a page repeats from a record it cites, and the raw sources changed or deleted since they were
                 saved. It ends with a failure code for these last only.
                 It says too whether the PO's rules keep the remarks about people, and when the weekly check, which the agent makes when the PO asks, is due: a week after the last entry
                 "check" of the log, or after its first entry when it has none.
    wiki forget  shows what the PO takes back, by the request state/forget.json, and writes nothing; followed by the
                 fingerprint it printed, takes it out of the raw sources for good (tools/forget.py).
    wiki older   says how many notes filed before the wiki are left to take in, and gives the next ones; followed by the
                 folder of an older wiki, copies its text among the raw sources and gives its first ones (tools/older.py).

The first two say what the pages lost since the last save, which is where a merge or a check of the wiki goes wrong: a raw
source that a page named and none names any more, and, when a page is gone or a check was made, each statement that no
page makes in the same words. These last are no fault, for the agent may have worded them better: it looks at each.

It reads the form that po-kit-wiki.md shows, and lets pass what it is not sure of: the agent would repair what is
right. It judges no meaning, which is the agent's part.

A raw source is compared with the last commit: what the kit itself takes out of one, in a commit, is no change. Nor is a
remark about a person that its mark replaces in a file of raw/older/, which was copied before anyone read it.
The two folders are the kit's by the mark each holds, .po-kit, which goes with them in the history and the
backups. One of the same name without it is the PO's: nothing is written there, and the wiki waits until it is
renamed. wiki save then makes the kit's own, as the installer does in a workspace that lacks them.
"""
from datetime import date, timedelta
import os
from pathlib import Path
import posixpath
import re
import subprocess
import unicodedata
from urllib.parse import unquote

from machine import git as git_in, put_in_place, remove
from register import WORKSPACE, Stop, field, git, is_iso_date, read_all_text, say, stop, text_of, trim, write_text

MARK = '.po-kit'
MARKED = "The PO Kit made this folder. Leave this file: without it, the kit takes the folder for somebody else's.\n"
# The two folders and what each starts with: the template holds the same.
FOLDERS = {'raw': {}, 'wiki': {'index.md': '# The pages of the wiki\n', 'log.md': '# The log of the wiki\n'}}
# Where the messages copied among the raw sources are: that folder is how the kit tells one from a note of the PO's.
MESSAGES = 'raw/messages'
# Where the older wikis are copied: what is left of them waits for the PO's word, and is no item left halfway.
OLDER = 'raw/older'
LIST, LOG, OVERVIEW = 'wiki/index.md', 'wiki/log.md', 'wiki/overview.md'
# The words of a page's name that say nothing of what it is about, in English and in French.
SMALL_WORDS = set('a an and by for from in of on the to with au aux d de des du en et l la le les ou par pour sur un une'.split())
# What the PO asked to forget, while it is not done.
REQUEST = 'state/forget.json'
# What the commit that does it is called, by which copies.py knows a message the PO had forgotten.
FORGET = 'Forget what the PO took back'
# The mark of a remark about a person that the PO's rules keep, on a page or in the note of a copy, then also that of one
# left out, as the labels of each language write them.
PRIVATE = re.compile(r'\[(?:private|privé)\s?: [^\[\]\n]+\]', re.I)
LEFT_OUT = re.compile(r'\[(?:cut: a remark about a person|coupé : une remarque sur une personne)\]', re.I)
REMARK = re.compile(f'{PRIVATE.pattern}|{LEFT_OUT.pattern}', re.I)
# The PO's own rules, which the kit does not write.
RULES = 'workspace-context.md'
# A hidden file is no raw source and no page: the mark, a Mac's .DS_Store, the settings of Obsidian.
NOT_HIDDEN = (':(exclude,glob)**/.*', ':(exclude,glob)**/.*/**')


# --- The two folders ------------------------------------------------------------------------------

def is_kits(workspace, folder):
    """Whether the kit made this folder: it holds the mark, or did when it was last saved."""
    return (workspace / folder / MARK).exists() or bool(git_in(workspace, 'ls-files', '--', f'{folder}/{MARK}'))


def lacking_and_taken(workspace):
    """The folders the kit did not make yet, then what is there under one of their names, whatever its case."""
    lacking = [folder for folder in FOLDERS if not is_kits(workspace, folder)]
    return lacking, sorted(entry.name for entry in os.scandir(workspace) if entry.name.casefold() in lacking)


def give_folders(workspace):
    """Makes the folders the workspace lacks, each whole or not at all, and none while something of the PO's has the
    name of one. Gives those it made, then the names taken."""
    lacking, taken = lacking_and_taken(workspace)
    if taken:
        return [], taken
    for folder in lacking:
        aside = workspace / '.git' / 'po-kit-wiki'
        remove(aside)
        aside.mkdir()
        for name, text in {MARK: MARKED, **FOLDERS[folder]}.items():
            write_text(aside / name, text)
        put_in_place(aside, workspace / folder)
    return lacking, []


def waiting(taken):
    """What to tell the PO when something of theirs has the name of one of the folders."""
    return (f'The wiki waits: this workspace already had {" and ".join(taken)}, which the kit did not make and leaves as it is. '
            'Write nothing there. Tell the PO: once they have renamed it, run wiki save, which makes the folders of the wiki.')


# --- The remarks about people ---------------------------------------------------------------------

def remarks_kept():
    """Whether the PO's rules lift the ban on remarks about a person's performance or career: they hold the line of the labels
    that does, whole, on a line of its own. Any other wording leaves the ban."""
    import views

    def plain(line):
        return key(re.sub(r'^\s*(?:[-*+]\s+)?', '', line)).replace('\u2019', "'").strip()
    rules = {plain(text_of(field(field(views.read_json(file.path), 'remarks'), 'rule'))) for file in views.label_files()} - {''}
    path = WORKSPACE / RULES
    return path.is_file() and any(plain(line) in rules for line in read_all_text(path).splitlines())


def holds_remark(value):
    """Whether a value, a group or a list holds the mark of a remark about a person, kept or left out: it is for the PO alone,
    and enters neither the register nor a text."""
    if isinstance(value, (dict, list)):
        return any(map(holds_remark, value.values() if isinstance(value, dict) else value))
    return isinstance(value, str) and bool(REMARK.search(value))


def remarks_added(names):
    """The pages among these files that hold marked remarks, when they hold more of them than at the last save."""
    names = [name for name in names if name.casefold().endswith('.md')]
    now = {name: len(PRIVATE.findall(read_all_text(WORKSPACE / name))) for name in names if (WORKSPACE / name).is_file()}
    if sum(now.values()) <= sum(len(PRIVATE.findall(text_before(name, 'HEAD'))) for name in names):
        return []
    return [name for name, held in now.items() if held]


# --- The save -------------------------------------------------------------------------------------

def listed(*args):
    """What git lists with -z: each name as it is."""
    return [name for name in ''.join(git(*args)).split('\0') if name]


def commit(message, folders, *but):
    """Commits these folders and nothing else: what is staged elsewhere stays so."""
    try:
        # -f: a file that git is told to ignore is a raw source like any other.
        git('add', '-A', '-f', '--', *folders, *but)
        if not listed('diff', '--cached', '--name-only', '-z', 'HEAD', '--', *folders, *but):
            return  # A folder that was gone is made again as the history has it: git refuses an empty commit.
        git('commit', '--only', '-q', '-m', message, '--', *folders, *but)
    except Stop as failed:
        git('reset', '-q', '--', *folders)
        stop(*failed.lines, 'Nothing was saved in the history. What was written is still in raw/ and wiki/: correct the cause, then run wiki save again.')


def save():
    """Saves the two folders, and gives the commit they were in before."""
    since = ''.join(git('rev-parse', 'HEAD'))
    made, taken = give_folders(WORKSPACE)
    if taken:
        stop('Nothing was saved.', waiting(taken))
    if made:
        commit('Make the folders of the wiki', made)
        say(f'Made: {" and ".join(made)}.')
    refused = rewritten()
    if refused:
        stop('Nothing was saved.', *(f'- {line}' for line in refused), *how_to_put_back(), 'Then run wiki save again.')
    changed = not_saved()
    if not any(changed.values()):
        say('Nothing new to save.')
        return since
    marked = [] if remarks_kept() else remarks_added([name[3:] for name in changed['wiki']])
    if marked:
        stop(f"Nothing was saved. The PO's rules do not keep remarks about a person's performance or career, and there is a new one in {', '.join(marked)}. "
             'Take it out of the page and, when its raw source is not saved yet, put there in its place the mark that rule 4 of AGENTS.md gives, then run wiki save again.')
    cut = [name[3:] for name in changed['raw'] if 'M' in name[:2]]  # rewritten lets no other change pass.
    sources, pages = map(len, changed.values())
    commit(f'Save the wiki: {sources} raw source(s), {pages} file(s) of the wiki', [folder for folder, names in changed.items() if names], *NOT_HIDDEN)
    say(f'Saved: {sources} raw source(s) and {pages} file(s) of the wiki.',
        *(f'Cut from {name}: a remark about a person. Tell the PO that one was left out, never what it said; the history still holds it.' for name in cut))
    return since


def not_saved():
    """What changed in each of the two folders since they were saved."""
    # Beside a path left out, git lists the folders it ignores too, as state/daily-review elsewhere, and a hidden one.
    return {folder: [name for name in listed('status', '--porcelain', '--untracked-files=all', '--ignored=matching', '--no-renames', '-z', '--', folder, *NOT_HIDDEN)
                     if name[3:].startswith(f'{folder}/') and '/.' not in name[3:]] for folder in FOLDERS}


def rewritten():
    """The raw sources changed or deleted since they were saved, one line each, but for the remarks cut from an older wiki."""
    found = listed('diff', '--name-status', '--no-renames', '-z', 'HEAD', '--', 'raw', *NOT_HIDDEN)
    return [f'{name} was {"deleted" if happened == "D" else "changed"} since it was saved.'
            for happened, name in zip(found[::2], found[1::2]) if happened != 'A' and not (happened == 'M' and is_remark_cut(name))]


def is_remark_cut(name):
    """Whether all that changed in a file of an older wiki is that the mark of a remark left out took the place of some words."""
    def plain(data):
        """Whatever its line ends and its last one, which an editor may write its own way; every other byte counts."""
        return data.removeprefix(b'\xef\xbb\xbf').replace(b'\r\n', b'\n').rstrip(b'\n').decode('utf-8', 'surrogateescape')

    if not name.startswith(f'{OLDER}/'):
        return False
    whole = plain(subprocess.run(['git', '-C', str(WORKSPACE), 'show', f'HEAD:{name}'], stdout=subprocess.PIPE, check=True).stdout)
    first, *rest = LEFT_OUT.split(plain((WORKSPACE / name).read_bytes()))
    if not rest or not whole.startswith(first):
        return False
    # Step by step, and by no pattern: one with many marks in a list would take for ever to refuse.
    at = len(first)
    for part in rest[:-1]:
        found = whole.find(part, at + 1)
        if found < 0:
            return False
        at = found + len(part)
    return whole.endswith(rest[-1]) and len(whole) - len(rest[-1]) > at


def how_to_put_back():
    from commands.backup import quoted
    return ('A raw source is never rewritten. When a change holds something to keep, copy it first into a raw source of its own, under a new name. '
            'Then put them back as they were saved:', f'  git -C {quoted(WORKSPACE.as_posix())} checkout HEAD -- raw')


# --- What does not hold together ------------------------------------------------------------------

def files_of(folder):
    """The files of a folder that are not hidden, by their path in the workspace."""
    found = []
    for where, folders, files in os.walk(WORKSPACE / folder):
        folders[:] = [name for name in folders if not name.startswith('.')]
        found += [Path(where, name).relative_to(WORKSPACE).as_posix() for name in files if not name.startswith('.')]
    return sorted(found)


def key(text):
    """A path or a text, to be compared whatever its case, its slashes and the way its accents are stored."""
    return unicodedata.normalize('NFC', text).replace('\\', '/').casefold()


def is_copied_message(name):
    """Whether a path of the workspace is a mail, a chat message or a ticket copied among the raw sources."""
    return key(name).startswith(f'{MESSAGES}/')


def links_of(text):
    """What the links of a page lead to, each with whether it stands in double square brackets, as Obsidian writes one,
    or between round ones, as Markdown does. What is written as code is no link, nor are words that name no file; an
    address is not looked at."""
    text = re.sub(r'(?ms)^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*$', '', text)
    text = re.sub(r'(`+)(?!`)[^\n]*?(?<!`)\1(?!`)', '', text)
    found = []
    for target in re.findall(r'\]\(((?:[^()\n]|\([^()\n]*\))*)\)', text):
        target = target.strip()
        if target.startswith('<'):
            target = target[1:].partition('>')[0]
        else:
            target = re.sub(r"""\s+("[^"]*"|'[^']*')$""", '', target)
            if re.search(r'\s', target) and not re.search(r'\.\w{1,5}(#|$)', target):
                continue
        found.append((re.sub(r'\\([_()\[\]])', r'\1', target).partition('#')[0], False))
    found += [(target.strip(), True) for target in re.findall(r'\[\[([^\[\]|#\n]+)(?:[#|][^\[\]\n]*)?\]\]', text)]
    return [(target, bracketed) for target, bracketed in dict.fromkeys(found) if target and not re.match(r'[A-Za-z][\w+.-]*:|//', target)]


class Files:
    """The files of the two folders, and where a link leads among them."""
    def __init__(self, names):
        self.by_path, self.by_last = {key(name): name for name in names}, {}
        for name in names:
            self.by_last.setdefault(key(posixpath.basename(name)), []).append(name)

    def leads(self, page, target, bracketed):
        """Whether a link of a page leads somewhere, then the file of the two folders it means, or None."""
        named = [name.replace('\\', '/') for name in (target, unquote(target))]
        if bracketed:
            # By its name alone, wherever it is; a record of the register may be cited so too.
            meant = next((found[0] for name in named for end in ('', '.md') if (found := self.by_last.get(key(posixpath.basename(name) + end)))), None)
            return bool(meant) or any(path.stem == target for path in (WORKSPACE / 'register').rglob('*.json')), meant
        for path in (posixpath.normpath(posixpath.join(posixpath.dirname(page), name)) for name in named):
            for end in ('', '.md'):
                if key(path + end) in self.by_path:
                    return True, self.by_path[key(path + end)]
            if (WORKSPACE / path).exists():
                return True, None
        # One written from the workspace leads nowhere, but says which file it means: one slip makes one fault.
        return False, next((self.by_path[key(name)] for name in named if key(name) in self.by_path), None)

    def written_in(self, name, text):
        """Whether a text, given by its key, holds the name of a file: its last name, or its path when another file has that name."""
        last = key(posixpath.basename(name))
        named = last if len(self.by_last[last]) == 1 else key(name)
        return named in text and bool(re.search(rf'(?<![\w-]){re.escape(named)}(?![\w-])', text))


def survey(since='HEAD'):
    """How many pages and raw sources there are, what does not hold together, one line each, then the raw sources left halfway.
    What the pages lost is counted from the commit given."""
    sources, wiki = files_of('raw'), files_of('wiki')
    files = Files(sources + wiki)
    texts = {name: read_all_text(WORKSPACE / name) for name in wiki if name.casefold().endswith('.md')}
    pages = [name for name in texts if name not in (LIST, LOG)]
    keys = {name: key(unquote(text)) for name, text in texts.items()}
    lost, meant = {}, {}
    for name, text in texts.items():
        led = [(target, *files.leads(name, target, bracketed)) for target, bracketed in links_of(text)]
        lost[name], meant[name] = [target for target, there, _ in led if not there], {file for _, _, file in led if file}

    def names(one, other):
        return other in meant[one] or files.written_in(other, keys[one])

    # The log tells what was, and is only added to: a page it links to may have been renamed since.
    faults = [f'{name} links to {target}, which is not there.' for name in texts if name != LOG for target in lost[name]]
    if pages and LIST not in texts:
        faults.append(f'{LIST}, the list of the pages, is not there.')
    elif pages:
        faults += [f'{name} is missing from the list, {LIST}.' for name in pages if not names(LIST, name)]
    # The overview stands above the other pages: none has to lead to it, and it may rest on them alone.
    below = [name for name in pages if name != OVERVIEW]
    faults += [f'{name}: no other page links to it.' for name in below if len(pages) > 1 and not any(names(other, name) for other in pages if other != name)]
    faults += [f'{name} names no raw source.' for name in below if not is_worked_out(texts[name]) and not rests_on_a_source(keys[name], meant[name])]

    same = {}
    for name in below:
        words = frozenset(word.rstrip('s') for word in re.findall(r'\w+', key(posixpath.basename(name)[:-3]).replace('_', ' ')) if word not in SMALL_WORDS)
        same.setdefault(words, []).append(name)
    faults += [f'{" and ".join(pair)} are two pages on the same thing, by their names: make them one, with every statement of both.'
               for words, pair in same.items() if words and len(pair) > 1]

    # A record that names one says only that what moves in it is saved. An attachment is named by the message it came with.
    named_by = list(keys.values())
    messages = [key(read_all_text(WORKSPACE / name)) for name in sources if name.casefold().endswith('.md')]
    halfway = [name for name in sources if not name.startswith(f'{OLDER}/') and not any(name in found for found in meant.values())
               and not any(files.written_in(name, text) for text in (named_by if name.casefold().endswith('.md') else named_by + messages))]
    faults += [f'{name} is named neither by a page nor by the log: an item left halfway. Finish it, or say in {LOG}, by its name, that nothing in it lasts.' for name in halfway]

    # The log may name a source that the pages lost: only an entry added since then says that this was meant.
    before, log_before = [key(unquote(text)) for text in pages_before(since).values()], key(unquote(text_before(LOG, since)))
    faults += [f'{name}: a page named it at the last save, and none does any more. Put back what it says, with its link, or say in {LOG}, by its name, that nothing in it lasts.'
               for name in sources if name not in halfway and any(files.written_in(name, text) for text in before)
               and not any(names(page, name) for page in pages)
               and keys.get(LOG, '').count(key(posixpath.basename(name))) <= log_before.count(key(posixpath.basename(name)))]
    faults += repeated_dates({name: text for name, text in texts.items() if name != LOG}, files)
    faults += faults_of_decisions(texts, files, names)
    if (WORKSPACE / REQUEST).exists():
        faults.append(f'{REQUEST} is still there: the PO asked to forget something. Finish it, by the routine wiki, or delete that file if they said no.')
    return len(pages), len(sources), faults, halfway


DAY = r'\d{4}-\d{2}-\d{2}'
# A link to a raw source, or its bare path: the date in it is the source's.
OF_A_SOURCE = re.compile(r'\[[^\[\]\n]*\]\([^()\n]*\b(?:raw|inbox|documentation)/(?:[^()\n]|\([^()\n]*\))*\)|\S*\braw/\S*')
DECIDED = re.compile(r'\b(decided|agreed|approved|décidée?s?|convenue?s?|approuvée?s?|validée?s?)\b', re.I)
DAY_OF_IT = re.compile(r'\bdate (of|de) (the |la )?d[ée]cision\b|\bdecision date\b|\bd[ée]cision (of|on|from|du)( the)?\s*$', re.I)
LIMIT = re.compile(r"\b(by|before|until|due|avant|pour|d['’]ici|au plus tard)( (on|the|le|au))?\s*$", re.I)


RECORD = re.compile(r'(?<![\w-])[CD]-\d{4}-\d{3,}(?![\w-])')


def repeated_dates(texts, files):
    """The dates that a page repeats in the paragraph or the list item that cites their record, one line each: when an open
    commitment is due, or a pending decision needed. They move, and the record keeps them. The date a text opens with, that
    of a source and the day something was decided stay. A line of the list cites the records its page cites, and ends with
    the date of that page."""
    from records import every_record
    moves = {field(record, 'id'): text_of(field(record, name)) for record in every_record()
             for status, name in (('open', 'due_date'), ('pending', 'needed_by')) if field(record, 'status') == status and field(record, name)}
    texts = {page: OF_A_SOURCE.sub('', unicodedata.normalize('NFC', text)) for page, text in texts.items()}
    faults = []
    for page, text in texts.items():
        for block in re.split(r'\n\s*\n|\n(?=\s*(?:[-*+|]|#+|\d+[.)])\s)', text):
            block = re.sub(rf'^\W*(?:date\b[^\n]*|{DAY}\W*[:,–—])', '', block, flags=re.I)
            cites = RECORD.findall(block)
            if page == LIST:
                led = [texts.get(files.leads(page, *link)[1], '') for link in links_of(block)]
                cites += [cited for text in led for cited in RECORD.findall(text)]
                ends = re.search(rf'({DAY})\W*$', block)
                if ends and any(re.search(rf'(?im)^\W*date\b[^\n]*?{ends[1]}', text) for text in led):
                    block = block[:ends.start()]
            for cited in dict.fromkeys(cites):
                found = next(filter(None, (written_date(moves[cited], sentence) for sentence in re.split(r'(?<=[.;])\s', block))), None) if cited in moves else None
                if found:
                    faults.append(f'{page} repeats a date that {cited} holds, "{found}": take it out of the page, the record keeps it.')
    return list(dict.fromkeys(faults))


def written_date(day, sentence, decided=False):
    """How a sentence writes this day, given as 2026-04-20: so, or in words, in English or in French. None when it does not,
    when it names another year, or when it may tell what was decided that day; with decided, when it does not tell so."""
    from views import MONTH_NAMES
    if not re.fullmatch(DAY, day):
        return None
    year, month, number = day.split('-')
    names = '|'.join(rf'{re.escape(forms[int(month) - 1].rstrip("."))}\b\.?' for language in MONTH_NAMES.values() for forms in language)
    forms = (day, rf'{int(number)}(?:st|nd|rd|th|er)?\s+(?:of\s+)?(?:{names})(?:,?\s+{year}|(?!,?\s+\d{{4}}))',
             rf'(?:{names})\s+{int(number)}(?:st|nd|rd|th)?,?\s+{year}')
    for found in re.finditer(rf'(?<![\w.-])(?:{"|".join(forms)})(?![\w-])', sentence, re.I):
        tells = bool(DECIDED.search(sentence))
        if (tells or DAY_OF_IT.search(sentence[:found.start()])) if decided else (not tells or LIMIT.search(sentence[:found.start()])):
            return found[0].rstrip('.')
    return None


# --- The page of a decision -----------------------------------------------------------------------
# A decision that several people discussed names in "page" the page that tells its story, which is written once apply gave
# the decision its identifier. The record alone holds its day and its status.

def page_of(record):
    """The page a decision names, by its path in the workspace; an empty text when it names none."""
    return trim(text_of(field(record, 'page')))


def can_be_a_page(name):
    return re.fullmatch(r'wiki/[^/\\]+\.md', name) is not None and key(name) not in (LIST, LOG, OVERVIEW)


def was_forgotten(page):
    """Whether a page that is not there went, or is going, because the PO took back what it said."""
    return ((WORKSPACE / REQUEST).exists() or not listed('ls-files', '-z', '--', f':(literal){page}')
            and ''.join(git('log', '-1', '--format=%s', '--', f':(literal){page}')) == FORGET)


def is_page_gone(record, today):
    """Whether the page of a decision is not there and should be: the day a decision names one, it may still be to write."""
    page = page_of(record)
    return (bool(page) and not (WORKSPACE / page).is_file() and not was_forgotten(page)
            and (text_of(field(record, 'date_updated')) < today or bool(git('log', '-1', '--format=%h', '--', f':(literal){page}'))))


def page_to_write(record):
    """What the agent is told of the page of a record just written, and of the page of the decision it replaced; None without one."""
    from records import find_record
    page, cited = page_of(record), f"[{text_of(field(record, 'id'))}]"
    old = page_of(field(find_record(text_of(field(record, 'supersedes'))), 'record'))
    said = (f'Write {page} now, or extend it: the page of a decision several people discussed. It cites {cited}, which alone holds its day and its status, '
            'and gives the options, the reason for the choice and what each person argued, as they said it and with its source. Of who gave no position, it '
            'says at most that no source gives one. Link it with the page on its topic, both ways: po-kit-wiki.md, beside the routines.') if page else ''
    if old:
        said += f' Say on {old} that {cited} replaced its decision' + (', and link the two pages.' if page else '.')
    return said.strip() or None


def faults_of_decisions(texts, files, names):
    """What does not hold between the decisions and their pages, one line each. names says whether a page names another."""
    from records import every_record
    decisions = {text_of(field(record, 'id')): record for record in every_record() if field(record, 'type') == 'decision'}
    pages = {cited: files.by_path.get(key(page_of(record))) for cited, record in decisions.items()}
    faults = []
    for cited, record in decisions.items():
        page = pages[cited]
        if not page:
            if page_of(record) and not was_forgotten(page_of(record)):
                faults.append(f'{page_of(record)}, the page of the decision {cited}, is not there: write it, or put it back under that name.')
            continue
        if cited not in RECORD.findall(texts[page]):
            faults.append(f'{page} is the page of the decision {cited} and does not cite it: its day and its status are in that record alone, [{cited}].')
        if field(record, 'status') != 'pending':
            # Its line of the list ends with the date of the page.
            line = ' '.join(re.sub(rf'{DAY}\W*$', '', line) for line in texts.get(LIST, '').split('\n')
                            if any(files.leads(LIST, *link)[1] == page for link in links_of(line)))
            for name, held in ((page, texts[page]), (LIST, line)):
                sentences = re.split(r'\n|(?<=[.;])\s', OF_A_SOURCE.sub('', unicodedata.normalize('NFC', held)))
                found = next(filter(None, (written_date(text_of(field(record, 'date_of_fact')), re.sub(rf'^\W*{DAY}\W*[:,–—]', '', sentence), decided=True)
                                           for sentence in sentences)), None)
                if found:
                    faults.append(f'{name} repeats a date that {cited} holds, "{found}": take it out of the page, the record keeps it.')
        if re.search(r'(?im)^\W*(status|statut)\b\W*([:|]|$)', texts[page]):
            faults.append(f'{page} repeats the status of {cited}: take it out of the page, the record keeps it.')
    for new, record in decisions.items():
        old = text_of(field(record, 'supersedes'))
        for here, other in ((pages.get(old), new), (pages[new], old)):
            if old in decisions and here and other not in RECORD.findall(texts[here]) and not (pages[other] and names(here, pages[other])):
                faults.append(f'{here}: {new} replaced {old}, and this page does not say so: say it there, '
                              + (f'with a link to {pages[other]}.' if pages[other] else f'citing [{other}].'))
    return faults


def text_before(name, since):
    """A file of the workspace as a commit holds it; nothing when it holds none."""
    return '\n'.join(git('show', f'{since}:{name}')) if git('ls-tree', '--name-only', since, '--', name) else ''


def pages_before(since):
    """The pages changed or deleted since a commit, as it holds them; none while the PO takes something back, for what goes
    then must neither be asked back nor quoted."""
    if (WORKSPACE / REQUEST).exists():
        return {}
    found = listed('diff', '--name-status', '--no-renames', '-z', since, '--', 'wiki', *NOT_HIDDEN)
    return {name: text_before(name, since) for happened, name in zip(found[::2], found[1::2])
            if happened != 'A' and name.casefold().endswith('.md') and name not in (LIST, LOG)}


def statements_gone(since):
    """The statements of the pages of a commit that no page makes in the same words now, when a page is gone or a check of the
    wiki entered the log since: two pages made one, or a repair, may lose one that nobody asked to take out."""
    def checks(log):
        return len(re.findall(rf'(?mi)^## \[{DAY}\] *check\b', log))

    def words(text):
        return ' '.join(re.findall(r'\w+', key(text)))

    def plain(text):
        """A text without its links to the raw sources, and with the words alone of its other links."""
        return re.sub(r'\s*\([\s,;]*\)', '', re.sub(r'\[([^\[\]\n]*)\]\([^()\n]*\)', r'\1', OF_A_SOURCE.sub('', text)))

    before = pages_before(since)
    log = read_all_text(WORKSPACE / LOG) if (WORKSPACE / LOG).exists() else ''
    if all((WORKSPACE / name).exists() for name in before) and checks(log) <= checks(text_before(LOG, since)):
        return []
    now = [f' {words(plain(read_all_text(WORKSPACE / name)))} ' for name in pages_there()]
    gone = []
    for text in before.values():
        for block in re.split(r'\n\s*\n|\n(?=\s*(?:[-*+|]|#+|\d+[.)])\s)', plain(text)):
            # A remark about a person is shown only in an answer to the PO.
            if not re.match(r'\s*(#|\W*date\b)', block, re.I) and not PRIVATE.search(block):
                gone += [' '.join(sentence.split()).strip('-*. ') for sentence in re.split(r'(?<=[.!?])\s+', block)
                         if len(words(sentence).split()) > 3 and not any(f' {words(sentence)} ' in page for page in now)]
    return list(dict.fromkeys(gone))


def tell_the_po(since):
    """The last line of a save, when all it saved holds together: until then the faults are, for the agent to correct them first."""
    pages, _, faults, _ = survey(since)
    if pages and not faults and not statements_gone(since):
        say('Tell the PO in one line what the wiki now says, and nothing of files, the list or the log.')


def left_halfway():
    """The raw sources that neither a page nor the log names, for the start of a daily review; none while the wiki waits."""
    return [] if lacking_and_taken(WORKSPACE)[0] else survey()[3]


def pages_there():
    """The pages of the wiki, by their path: neither its list nor its log."""
    return [name for name in files_of('wiki') if name.casefold().endswith('.md') and name not in (LIST, LOG)]


def weekly_check(today):
    """The day the weekly check of the wiki falls due, or fell; None for a wiki of two pages or none, or while it waits.
    A date still to come, or that is none, is a slip of the log, which must not put the check off."""
    if lacking_and_taken(WORKSPACE)[0] or len(pages_there()) < 3:
        return None
    log = read_all_text(WORKSPACE / LOG) if (WORKSPACE / LOG).exists() else ''
    entries = [(day, kind.casefold()) for day, kind in re.findall(rf'(?m)^## \[({DAY})\] *(\w*)', log) if is_iso_date(day) and day <= today]
    last = max((day for day, kind in entries if kind == 'check'), default=None) or min(entries, default=[None])[0]
    return (date.fromisoformat(last) + timedelta(days=7)).isoformat() if last else today


def is_worked_out(text):
    """Whether a whole page is the agent's own conclusion: words follow the date it opens with, in whatever language."""
    dated = re.search(r'(?im)^\W*date\b[^\n]*?[0-9]{4}-[0-9]{2}-[0-9]{2}([^\n]*)$', text)
    return bool(dated and re.search(r'[^\W\d_]{3}', dated[1]))


def rests_on_a_source(text, meant):
    """Whether a page, given by its key, names a raw source, there or not, or a note filed in the inbox before the wiki."""
    return bool(re.search(r'(?<![\w-])(raw|inbox|documentation)/', text)) or any(file.startswith('raw/') for file in meant)


def report(since='HEAD'):
    pages, sources, faults, _ = survey(since)
    say(f'The wiki holds {pages} page(s) and {sources} raw source(s). ' + (f'To correct, {len(faults)}:' if faults else 'Nothing to correct.'),
        *(f'- {fault}' for fault in faults))
    gone = statements_gone(since)
    if gone:
        say('No page says this in the same words any more, since the last save. Look for each: it must still stand on a page, in full and with the link '
            'to its raw source, unless a later source or the PO overtook it. Another wording is right as it is: put back only what is lost, both sides of a disagreement included.', *(f'- "{statement}"' for statement in gone))


def assert_folders():
    lacking, taken = lacking_and_taken(WORKSPACE)
    if taken:
        stop(waiting(taken))
    if lacking:
        stop('The folders of the wiki are not there: run wiki save, which makes them.')


def check(today):
    assert_folders()
    changed = rewritten()
    if changed:
        say(*(f'- {line}' for line in changed), *how_to_put_back())
    due = weekly_check(today)
    if due and due <= today:
        # First, and with the number of pages: an agent took the faults below for the whole check, and read no other page.
        pages = len(pages_there())
        say(f'The weekly check of the wiki is due, since {due}, for when the PO says "check the wiki". What follows is only what a program sees: '
            f'to find what pages contradict, you read all {pages}, side by side. Its entry in the log opens with `## [{today}] check | `.')
    report()
    from records import every_record
    if any(page_of(record) and field(record, 'status') != 'pending' for record in every_record()):
        say('Positions that disagree on the page of a decision already taken are its story, whole as it is: no contradiction, and no doubt for the PO.')
    if remarks_kept():
        say(f"Remarks about people are kept, by the PO's line in {RULES}.")
    if due and due > today:
        say(f'The next weekly check of the wiki is due on {due}.')
    return 1 if changed else 0


def run(r):
    if r.arguments == ['check']:
        return check(r.today)
    if r.arguments[:1] == ['forget'] and len(r.arguments) < 3:
        from forget import forget
        return forget(r, *r.arguments[1:])
    if r.arguments[:1] == ['older'] and len(r.arguments) < 3:
        from older import older
        return older(r, *r.arguments[1:])
    if r.arguments != ['save']:
        stop('wiki takes save, check, forget, alone or with the fingerprint it printed, or older, alone or with the folder of an older wiki. Nothing was done.')
    report(save())
