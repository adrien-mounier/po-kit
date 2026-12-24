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

Every file is found by look_in, and saved by commit, which takes files by their names alone: a hidden one, or one behind a
link, is neither read, nor saved, nor deleted.
"""
import bisect
from collections import Counter
from datetime import date, timedelta
import functools
import os
from pathlib import Path
import posixpath
import re
import subprocess
from types import SimpleNamespace
import unicodedata
from urllib.parse import unquote

from machine import git as git_in, is_link, put_in_place, remove
from register import WORKSPACE, Stop, field, git, is_iso_date, ps_format, read_all_text, say, stop, text_of, trim, write_text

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
# The PO's own rules, which the kit does not write.
RULES = 'workspace-context.md'
# How a text is told from another file, and read: by its byte order mark, or as UTF-8, or in the encoding of Windows.
ENCODINGS = ((b'\xef\xbb\xbf', 'utf-8'), (b'\xff\xfe', 'utf-16-le'), (b'\xfe\xff', 'utf-16-be'), (b'', 'utf-8'), (b'', 'cp1252'))


# --- The two folders ------------------------------------------------------------------------------

def has_mark(workspace, folder):
    """Whether the kit made this folder: it holds the mark, or did when it was last saved."""
    return (workspace / folder / MARK).exists() or bool(git_in(workspace, 'ls-files', '--', f'{folder}/{MARK}'))


def is_kits(workspace, folder):
    """Whether this folder is the kit's to write in: one that it made, and no link to a folder elsewhere."""
    return not is_link(workspace / folder) and has_mark(workspace, folder)


def lacking_and_taken(workspace):
    """The folders the kit did not make yet, then what is there under one of their names, whatever its case."""
    lacking = [folder for folder in FOLDERS if not is_kits(workspace, folder)]
    return lacking, sorted(entry.name for entry in os.scandir(workspace) if entry.name.casefold() in lacking)


def starting_files(folders):
    return [f'{folder}/{name}' for folder in folders for name in (MARK, *FOLDERS[folder])]


def give_folders(workspace):
    """Makes the folders the workspace lacks, each whole or not at all, and none while something of the PO's has the
    name of one. Gives those to save, by their starting_files, made now or by a run that was stopped, then the names taken."""
    for name in [entry.name for entry in os.scandir(workspace) if entry.name.casefold() in FOLDERS and entry.name not in FOLDERS]:
        if (workspace / name / MARK).exists() and not is_link(workspace / name):
            put_in_place(workspace / name, workspace / name.casefold())  # Its case alone was changed.
    lacking, taken = lacking_and_taken(workspace)
    if taken:
        return [], taken
    for folder in lacking:
        # The PO renamed one of theirs that the history holds: git would file the pages under its name, in its case.
        theirs = f':(icase){folder}'
        if git_in(workspace, 'ls-files', '--', theirs):
            git_in(workspace, 'commit', '-q', '--only', '-m', f'The PO renamed their folder {folder}', '--', theirs)
        aside = workspace / '.git' / 'po-kit-wiki'
        remove(aside)
        aside.mkdir()
        for name, text in {MARK: MARKED, **FOLDERS[folder]}.items():
            write_text(aside / name, text)
        put_in_place(aside, workspace / folder)
    return [folder for folder in FOLDERS if not git_in(workspace, 'ls-files', '--', f'{folder}/{MARK}')], []


def waiting(taken):
    """What to tell the PO when something of theirs has the name of one of the folders."""
    return (f'The wiki waits: this workspace already had {" and ".join(taken)}, which the kit did not make and leaves as it is. '
            'Write nothing there. Tell the PO: once they have renamed it, run wiki save, which makes the folders of the wiki.')


# --- The marks, and the remarks about people ------------------------------------------------------

@functools.cache
def marks():
    """The patterns that find the marks of the wiki, as the labels of each language write them: gap, that of whatever was cut;
    left_out, that of a remark about a person; private, that of a remark which the PO's rules keep; remark, either of these two."""
    import views
    labels = [views.read_json(file.path) for file in views.label_files()]
    held = r'[^\[\]\n]+\]'

    def opening(label):
        """What a mark opens with, up to what it holds: the space before a colon is free."""
        return re.sub(r'(\\ )?:', r'\\s?:', re.escape(text_of(label).partition('{0}')[0]))
    gap = '|'.join(opening(field(field(each, 'copied_message'), 'cut')) + held for each in labels)
    left_out = '|'.join(opening(cut_remark(each)) for each in labels)
    private = '|'.join(opening(field(field(each, 'remarks'), 'private')) + held for each in labels)
    return SimpleNamespace(gap=re.compile(gap), left_out=re.compile(left_out, re.I), private=re.compile(private, re.I),
                           remark=re.compile(f'{private}|{left_out}', re.I))


def cut_remark(labels):
    return ps_format(field(field(labels, 'copied_message'), 'cut'), field(field(labels, 'remarks'), 'cut'))


def mark_of_a_cut(settings):
    """What takes the place of a remark about a person left out, in the language of the workspace."""
    import views
    return cut_remark(views.get_labels(field(field(settings, 'languages'), 'default')))


def remarks_kept():
    """Whether the PO's rules lift the ban on remarks about a person's performance or career: they hold the line of the labels
    that does, whole, on a line of its own. Any other wording leaves the ban."""
    import views

    def plain(line):
        return key(re.sub(r'^\s*(?:[-*+]\s+)?', '', line)).replace('\u2019', "'").strip()
    rules = {plain(text_of(field(field(views.read_json(file.path), 'remarks'), 'rule'))) for file in views.label_files()} - {''}
    path = WORKSPACE / RULES
    return path.is_file() and any(plain(line) in rules for line in page_text(RULES).splitlines())


def holds_remark(value):
    """Whether a value, a group or a list holds the mark of a remark about a person, kept or left out: it is for the PO alone,
    and enters neither the register nor a text."""
    if isinstance(value, (dict, list)):
        return any(map(holds_remark, value.values() if isinstance(value, dict) else value))
    return isinstance(value, str) and bool(marks().remark.search(value))


def remarks_added(names):
    """The pages among these files that hold marked remarks, when they hold more of them than at the last save."""
    names = [name for name in names if name.casefold().endswith('.md')]
    now = {name: len(marks().private.findall(page_text(name))) for name in names if (WORKSPACE / name).is_file()}
    if sum(now.values()) <= sum(len(marks().private.findall(text_before(name, 'HEAD'))) for name in names):
        return []
    return [name for name, held in now.items() if held]


# --- What the folders hold ------------------------------------------------------------------------

def is_hidden(name):
    """Whether a path is no raw source and no page: the mark, a Mac's .DS_Store, the settings of Obsidian, the file that Word
    keeps beside one it has open."""
    return any(part.startswith(('.', '~$')) for part in name.split('/'))


def look_in(folder):
    """The files of a folder of the workspace, by their path in it, then what is not read there: the hidden files and folders,
    but the mark and the empty ones, the links, and the git repositories, which git would not save."""
    found = SimpleNamespace(files=[], hidden=[], links=[], repositories=[])
    if folder.partition('/')[0] in FOLDERS and any(is_link(WORKSPACE / part) for part in (folder, *map(str, Path(folder).parents[:-1]))):
        return found

    def unreadable(failed):
        if not isinstance(failed, FileNotFoundError):
            stop(f'{Path(failed.filename).relative_to(WORKSPACE).as_posix()} cannot be read: {failed.strerror}. Correct the cause, then run the same command again.')

    for where, folders, files in os.walk(WORKSPACE / folder, onerror=unreadable):
        here = Path(where).relative_to(WORKSPACE).as_posix()
        if '.git' in (*folders, *files):
            found.repositories.append(here)
        for name in sorted([*folders, *files]):
            path = f'{here}/{name}'
            if is_link(WORKSPACE / path):
                found.links.append(path)
            elif is_hidden(name):
                if name != MARK and (any(os.scandir(WORKSPACE / path)) if name in folders else os.path.getsize(WORKSPACE / path)):
                    found.hidden.append(path + '/' * (name in folders))
            elif name in files:
                found.files.append(path)
        folders[:] = [name for name in folders if not is_hidden(name) and f'{here}/{name}' not in found.links]
    found.files.sort()
    return found


def files_of(folder):
    """The files of a folder that are neither hidden nor behind a link, by their path in the workspace."""
    return look_in(folder).files


def key(text):
    """A path or a text, to be compared whatever its case, its slashes and the way its accents are stored."""
    return unicodedata.normalize('NFC', text).replace('\\', '/').casefold()


def plain_name(text):
    """The name of a raw source without the spaces and the signs that break a link."""
    return re.sub(r'[\s#%()\[\]<>|`-]+', '-', text).strip('-_.')


def names_taken(folder):
    """The names no new raw source of a folder may take, by their key: each that a file saved there has, or had, for one that was
    deleted is to be put back, or was taken back by the PO."""
    return {key(name) for name in listed('log', '--format=', '--name-only', '--no-renames', '--diff-filter=A', '-z', 'HEAD', '--', f':(literal){folder}')
            + listed('ls-files', '-z', '--', f':(literal){folder}')}


def free_name(path, taken):
    """The path of a new raw source, and takes it: the one given, or another with a number."""
    (stem, extension), name, number = posixpath.splitext(path), path, 2
    while key(name) in taken or os.path.lexists(WORKSPACE / name):
        name, number = f'{stem}-{number}{extension}', number + 1
    taken.add(key(name))
    return name


def is_copied_message(name):
    """Whether a path of the workspace is a mail, a chat message or a ticket copied among the raw sources."""
    return key(name).startswith(f'{MESSAGES}/')


def data_of(name):
    """The bytes of a file, by its path in the workspace or its full path."""
    try:
        return (WORKSPACE / name).read_bytes()
    except OSError as failed:
        cause = 'another program holds it. Close it there' if isinstance(failed, PermissionError) else f'{failed.strerror}. Correct the cause'
        stop(f'{name} cannot be read: {cause}, then run the same command again.')


def decoded(data):
    """The byte order mark, the text and the encoding of what a file holds, which give its very bytes back, or None when it is no text."""
    for mark, encoding in ENCODINGS:
        if data.startswith(mark) and not data.startswith(b'%PDF'):
            try:
                text = data[len(mark):].decode(encoding)
            except UnicodeDecodeError:
                continue
            if '\0' not in text:
                return mark, text, encoding
    return None


def text_in(name):
    return decoded(data_of(name))


def page_text(name):
    """The text of a page, or of another file that the agent writes, whatever its encoding."""
    held = text_in(name)
    return held[1] if held else read_all_text(WORKSPACE / name)


# --- The save -------------------------------------------------------------------------------------

def listed(*args):
    """What git lists with -z: each name as it is."""
    return [name for name in ''.join(git(*args)).split('\0') if name]


def on_these(names, *args):
    """Runs git on these files and no other, each by its exact name: as many as there are, where Windows bounds the length of a command."""
    return git(*args, '--pathspec-from-file=-', '--pathspec-file-nul', given='\0'.join(f':(literal){name}' for name in names))


def commit(message, names):
    """Commits these files, there or deleted, and nothing else: what is staged elsewhere stays so. Never a hidden one, whoever asks."""
    names = [name for name in names if not is_hidden(name) or posixpath.basename(name) == MARK]
    there = [name for name in names if (WORKSPACE / name).exists()]
    for name in there:
        try:
            open(WORKSPACE / name, 'rb').close()
        except OSError:
            data_of(name)  # Says why, before git does in its own words.
    try:
        if there:
            on_these(there, 'add', '-f')  # -f: a file that git is told to ignore is a raw source like any other.
        if len(there) == len(names) and not {*names} & {*listed('diff', '--cached', '--name-only', '--no-renames', '-z', 'HEAD')}:
            return  # A folder that was gone is made again as the history has it: git refuses an empty commit.
        on_these(names, 'commit', '--only', '-q', '-m', message)
    except Stop as failed:
        on_these(names, 'reset', '-q')
        stop(*failed.lines, 'Nothing was saved in the history. What was written is still in raw/ and wiki/: correct the cause, then run wiki save again.')


def save(settings):
    """Saves the two folders, and gives the commit they were in before."""
    since = ''.join(git('rev-parse', 'HEAD'))
    made, taken = give_folders(WORKSPACE)
    if taken:
        stop('Nothing was saved.', waiting(taken))
    if made:
        commit('Make the folders of the wiki', starting_files(made))
        say(f'Made: {" and ".join(made)}.')
    if repositories := [name for folder in FOLDERS for name in look_in(folder).repositories]:
        stop('Nothing was saved.', *(f'{name} {A_REPOSITORY}' for name in repositories), 'Then run wiki save again.')
    refused = rewritten()
    if refused:
        stop('Nothing was saved.', *(f'- {line}' for line in refused), *how_to_put_back(), 'Then run wiki save again.')
    changed = not_saved()
    if not any(changed.values()):
        say('Nothing new to save.')
        return since
    marked = [] if remarks_kept() else remarks_added(changed['wiki'])
    if marked:
        stop(f"Nothing was saved. The PO's rules do not keep remarks about a person's performance or career, and there is a new one in {', '.join(marked)}. "
             f'Take it out of the page and, when its raw source is not saved yet, put there {mark_of_a_cut(settings)} in its place, then run wiki save again.')
    cut = [name for name, happened in changed['raw'].items() if happened == 'M']  # rewritten lets no other change pass.
    sources, pages = map(len, changed.values())
    commit(f'Save the wiki: {sources} raw source(s), {pages} file(s) of the wiki', [name for names in changed.values() for name in names])
    if left := [name for names in not_saved().values() for name in names]:
        on_these(left, 'reset', '-q')
        stop('The save failed: git left files out of it.', *(f'- {name} is not in the history as it is here.' for name in left),
             'Nothing of them is lost. Look for what leaves them out, as a hook of git or a name that another file has, then run wiki save again.')
    say(f'Saved: {sources} raw source(s) and {pages} file(s) of the wiki.',
        *(f'Cut from {name}: a remark about a person. Tell the PO that one was left out, never what it said; the history still holds it.' for name in cut))
    return since


def not_saved():
    """What changed in each of the two folders since they were saved: each file, with A for one that is new, M for one that was
    rewritten and D for one that was deleted. It is told from what is on the disk, whatever git is told to ignore."""
    changed = {}
    for folder in FOLDERS:
        there = {*files_of(folder)}
        saved = [name for name in listed('ls-tree', '-r', '--name-only', '-z', 'HEAD', '--', f'{folder}/') if not is_hidden(name)]
        differs = {*listed('diff', '--name-only', '--no-renames', '-z', 'HEAD', '--', f'{folder}/')}
        # One whose name changed by its case alone, or by the way its accents are stored, is the same file.
        by_key = {key(name): name for name in sorted(there - {*saved})}
        gone = {name for name in saved if name not in there and not by_key.pop(key(name), None)}
        changed[folder] = {**{name: 'A' for name in by_key.values()}, **{name: 'D' if name in gone else 'M' for name in saved if name in gone or name in differs}}
    return changed


def rewritten():
    """The raw sources changed or deleted since they were saved, one line each, but for the remarks cut from an older wiki."""
    return [f'{name} was {"deleted" if happened == "D" else "changed"} since it was saved.' for name, happened in not_saved()['raw'].items()
            if happened == 'D' or happened == 'M' and not is_remark_cut(name)]


def data_before(name, since='HEAD'):
    """What a commit holds of a file of the workspace; None when it holds none."""
    done = subprocess.run(['git', '-C', str(WORKSPACE), 'show', f'{since}:{name}'], capture_output=True)
    return None if done.returncode else done.stdout


def is_remark_cut(name):
    """Whether all that changed in a file of an older wiki is that the mark of a remark left out took the place of some words."""
    def plain(data):
        """Whatever its encoding, its line ends and its last one, which an editor may write its own way; every other sign counts."""
        held = decoded(data)
        return (held[1] if held else data.decode('utf-8', 'surrogateescape')).replace('\r\n', '\n').rstrip('\n')

    return name.startswith(f'{OLDER}/') and is_cut_from(plain(data_before(name)), plain(data_of(name)), marks().left_out)


def is_cut_from(whole, cut, mark):
    """Whether a text is the whole one, but that a mark took the place of some words, once at least."""
    first, *rest = mark.split(cut)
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

A_REPOSITORY = ('is a git repository of its own, whose files the history would not hold: ask the PO to move it out of this workspace. '
                'Its text can then be taken in as an older wiki is, by the routine wiki.')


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
        # The last names read from their end, in order: those that end the same stand side by side.
        self.endings = sorted(key(posixpath.basename(name))[::-1] for name in names)

    def leads(self, page, target, bracketed):
        """Whether a link of a page leads somewhere, then the file of the two folders it means, or None."""
        named = [name.replace('\\', '/') for name in (target, unquote(target))]
        if any(re.match(r'//|[A-Za-z][\w+.-]*:', name) for name in named):
            return True, None  # A server or an address: asking whether it is there would open it.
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

    def is_named(self, name, text):
        """Whether a text, given by its key, names a file: by its path, or by its last name when no other file's ends the same,
        as "call.md" ends "long call.md"."""
        last = key(posixpath.basename(name))
        at = bisect.bisect_left(self.endings, last[::-1])
        alone = sum(ending.startswith(last[::-1]) for ending in self.endings[at:at + 2]) < 2
        return any(named in text and re.search(rf'(?<![\w-]){re.escape(named)}(?![\w-])', text) for named in [key(name)] + [last] * alone)


def survey(since='HEAD'):
    """How many pages and raw sources there are, what does not hold together, one line each, then the raw sources left halfway.
    What the pages lost is counted from the commit given."""
    looks = look_in('raw'), look_in('wiki')
    sources, wiki = (look.files for look in looks)
    files = Files(sources + wiki)
    texts = {name: page_text(name) for name in wiki if name.casefold().endswith('.md')}
    pages = [name for name in texts if name not in (LIST, LOG)]
    keys = {name: key(unquote(text)) for name, text in texts.items()}
    lost, meant = {}, {}
    for name, text in texts.items():
        led = [(target, *files.leads(name, target, bracketed)) for target, bracketed in links_of(text)]
        lost[name], meant[name] = [target for target, there, _ in led if not there], {file for _, _, file in led if file}

    def names(one, other):
        return other in meant[one] or files.is_named(other, keys[one])

    faults = [f'{name} is a link, which leads elsewhere: nothing behind it is read nor saved.' for look in looks for name in look.links]
    faults += [f'{name} {A_REPOSITORY}' for look in looks for name in look.repositories]
    faults += [f'{name} is not in UTF-8: write it again, whole and in UTF-8, with the same words.' for name in texts if (held := text_in(name)) and held[2] != 'utf-8']
    # The log tells what was, and is only added to: a page it links to may have been renamed since.
    faults += [f'{name} links to {target}, which is not there.' for name in texts if name != LOG for target in lost[name]]
    faults += entries_lost(since)
    if len(pages) > 2 and OVERVIEW not in texts:
        faults.append(f'{OVERVIEW}, which holds the pages together, is not there: write it.')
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
    messages = [key(page_text(name)) for name in sources if name.casefold().endswith('.md')]
    halfway = [name for name in sources if not name.startswith(f'{OLDER}/') and not any(name in found for found in meant.values())
               and not any(files.is_named(name, text) for text in (named_by if name.casefold().endswith('.md') else named_by + messages))]
    faults += [f'{name} is named neither by a page nor by the log: an item left halfway. Finish it, or say in {LOG}, by its name, that nothing in it lasts.' for name in halfway]

    # The log may name a source that the pages lost: only an entry added since then says that this was meant.
    before, log_before = [key(unquote(text)) for text in pages_before(since).values()], key(unquote(text_before(LOG, since)))
    faults += [f'{name}: a page named it at the last save, and none does any more. Put back what it says, with its link, or say in {LOG}, by its name, that nothing in it lasts.'
               for name in sources if name not in halfway and any(files.is_named(name, text) for text in before)
               and not any(names(page, name) for page in pages)
               and keys.get(LOG, '').count(key(posixpath.basename(name))) <= log_before.count(key(posixpath.basename(name)))]
    faults += repeated_dates({name: text for name, text in texts.items() if name != LOG}, files)
    faults += faults_of_decisions(texts, files, names)
    if (WORKSPACE / REQUEST).exists():
        faults.append(f'{REQUEST} is still there: the PO asked to forget something. Finish it, by the routine wiki, or delete that file if they said no.')
    return len(pages), len(sources), faults, halfway


DAY = r'\d{4}-\d{2}-\d{2}'
# A link to a raw source, or its bare path: the date in it is the source's.
OF_A_SOURCE = re.compile(r'\[[^\[\]\n]*\]\([^()\n]*\b(?:raw|inbox|documentation)/(?:[^()\n]|\([^()\n]*\))*\)|(?:(?<!\S)|(?<=\)))\S*\braw/\S*')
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
    """The text of a file of the workspace as a commit holds it; nothing when it holds none."""
    held = decoded(data_before(name, since) or b'')
    return held[1].replace('\r\n', '\n') if held else ''


def entries_lost(since):
    """The entries that the log lost since a commit, in one line and the command that puts them back; none while the PO takes
    something back, which goes from the log too."""
    entries = lambda text: Counter(re.findall(r'(?m)^## .*?(?=[ \t\r]*$)', text))
    lost = (entries(text_before(LOG, since)) - entries(page_text(LOG) if (WORKSPACE / LOG).exists() else '')).total()
    if not lost or (WORKSPACE / REQUEST).exists():
        return []
    from commands.backup import quoted
    return [f'{LOG} lost {lost} of its entries since the last save, and is only added to. Put it back, then add the new entries again, at its end:\n'
            f'  git -C {quoted(WORKSPACE.as_posix())} checkout {git("rev-parse", "--short", since)[0]} -- {LOG}']


def pages_before(since):
    """The pages changed or deleted since a commit, as it holds them; none while the PO takes something back, for what goes
    then must neither be asked back nor quoted."""
    if (WORKSPACE / REQUEST).exists():
        return {}
    found = listed('diff', '--name-status', '--no-renames', '-z', since, '--', 'wiki')
    return {name: text_before(name, since) for happened, name in zip(found[::2], found[1::2])
            if happened != 'A' and not is_hidden(name) and name.casefold().endswith('.md') and name not in (LIST, LOG)}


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
    log = page_text(LOG) if (WORKSPACE / LOG).exists() else ''
    if all((WORKSPACE / name).exists() for name in before) and checks(log) <= checks(text_before(LOG, since)):
        return []
    now = [f' {words(plain(page_text(name)))} ' for name in pages_there()]
    gone = []
    for text in before.values():
        for block in re.split(r'\n\s*\n|\n(?=\s*(?:[-*+|]|#+|\d+[.)])\s)', plain(text)):
            # A remark about a person is shown only in an answer to the PO.
            if not re.match(r'\s*(#|\W*date\b)', block, re.I) and not marks().private.search(block):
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
    log = page_text(LOG) if (WORKSPACE / LOG).exists() else ''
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
    report(save(r.settings))
