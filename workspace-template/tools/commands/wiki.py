"""wiki: saves the wiki and its raw sources in the history of the workspace, and says what does not hold together.

    wiki save    saves raw/ and wiki/, and only them, then says what wiki check finds. A fault there never stops
                 the save; a raw source changed or deleted since it was saved does, and nothing is saved.
    wiki check   writes nothing, and says: the links that lead nowhere, the pages missing from the list, the pages
                 no other page links to, the pages without a raw source, the raw sources that nothing names, which
                 are items left halfway, and the raw sources changed or deleted since they were saved. It ends
                 with a failure code for these last only.

It reads the form that po-kit-wiki.md shows, and lets pass what it is not sure of: the agent would repair what is
right. It judges no meaning, which is the agent's part.

A raw source is compared with the last commit: what the kit itself takes out of one, in a commit, is no change.
The two folders are the kit's by the mark each holds, .po-kit, which goes with them in the history and the
backups. One of the same name without it is the PO's: nothing is written there, and the wiki waits until it is
renamed. wiki save then makes the kit's own, as the installer does in a workspace that lacks them.
"""
import os
from pathlib import Path
import posixpath
import re
import unicodedata
from urllib.parse import unquote

from machine import git as git_in, put_in_place, remove
from register import WORKSPACE, Stop, git, read_all_text, say, stop, write_text

MARK = '.po-kit'
MARKED = "The PO Kit made this folder. Leave this file: without it, the kit takes the folder for somebody else's.\n"
# The two folders and what each starts with: the template holds the same.
FOLDERS = {'raw': {}, 'wiki': {'index.md': '# The pages of the wiki\n', 'log.md': '# The log of the wiki\n'}}
# Where the messages copied among the raw sources are: that folder is how the kit tells one from a note of the PO's.
MESSAGES = 'raw/messages'
LIST, LOG, OVERVIEW = 'wiki/index.md', 'wiki/log.md', 'wiki/overview.md'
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


# --- The save -------------------------------------------------------------------------------------

def listed(*args):
    """What git lists with -z: each name as it is."""
    return [name for name in ''.join(git(*args)).split('\0') if name]


def commit(message, folders, *but):
    """Commits these folders and nothing else: what is staged elsewhere stays so."""
    try:
        # -f: a file that git is told to ignore is a raw source like any other.
        git('add', '-A', '-f', '--', *folders, *but)
        git('commit', '--only', '-q', '-m', message, '--', *folders, *but)
    except Stop as failed:
        git('reset', '-q', '--', *folders)
        stop(*failed.lines, 'Nothing was saved in the history. What was written is still in raw/ and wiki/: correct the cause, then run wiki save again.')


def save():
    made, taken = give_folders(WORKSPACE)
    if taken:
        stop('Nothing was saved.', waiting(taken))
    if made:
        commit('Make the folders of the wiki', made)
        say(f'Made: {" and ".join(made)}.')
    refused = rewritten()
    if refused:
        stop('Nothing was saved.', *(f'- {line}' for line in refused), *how_to_put_back(), 'Then run wiki save again.')
    changed = {folder: listed('status', '--porcelain', '--untracked-files=all', '--ignored=matching', '--no-renames', '-z', '--', folder, *NOT_HIDDEN)
               for folder in FOLDERS}
    if not any(changed.values()):
        say('Nothing new to save.')
        return
    sources, pages = map(len, changed.values())
    commit(f'Save the wiki: {sources} raw source(s), {pages} file(s) of the wiki', [folder for folder, names in changed.items() if names], *NOT_HIDDEN)
    say(f'Saved: {sources} raw source(s) and {pages} file(s) of the wiki.')


def rewritten():
    """The raw sources changed or deleted since they were saved, one line each."""
    found = listed('diff', '--name-status', '--no-renames', '-z', 'HEAD', '--', 'raw', *NOT_HIDDEN)
    return [f'{name} was {"deleted" if happened == "D" else "changed"} since it was saved.'
            for happened, name in zip(found[::2], found[1::2]) if happened != 'A']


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


def survey():
    """How many pages and raw sources there are, then what does not hold together, one line each."""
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

    # A pending proposal is records on their way. An attachment is named by the message it came with.
    records = [path for path in (*(WORKSPACE / 'register').rglob('*.json'), WORKSPACE / 'state' / 'proposal.json') if path.is_file()]
    named_by = [*keys.values(), *(key(plainly(read_all_text(path))) for path in records)]
    messages = [key(read_all_text(WORKSPACE / name)) for name in sources if name.casefold().endswith('.md')]
    faults += [f'{name} is named by no page and no record: an item left halfway. Finish it, or say in {LOG}, by its name, that nothing in it lasts.' for name in sources
               if not any(name in found for found in meant.values())
               and not any(files.written_in(name, text) for text in (named_by if name.casefold().endswith('.md') else named_by + messages))]
    return len(pages), len(sources), faults


def is_worked_out(text):
    """Whether a whole page is the agent's own conclusion: words follow the date it opens with, in whatever language."""
    dated = re.search(r'(?im)^\W*date\b[^\n]*?[0-9]{4}-[0-9]{2}-[0-9]{2}([^\n]*)$', text)
    return bool(dated and re.search(r'[^\W\d_]{3}', dated[1]))


def rests_on_a_source(text, meant):
    """Whether a page, given by its key, names a raw source, there or not, or a note filed in the inbox before the wiki."""
    return bool(re.search(r'(?<![\w-])(raw|inbox)/', text)) or any(file.startswith('raw/') for file in meant)


def plainly(text):
    """The text of a JSON file, its letters written plainly and its backslashes one for two."""
    return re.sub(r'\\u([0-9a-fA-F]{4})', lambda found: chr(int(found[1], 16)), text).replace('\\\\', '/')


def report():
    pages, sources, faults = survey()
    say(f'The wiki holds {pages} page(s) and {sources} raw source(s). ' + (f'To correct, {len(faults)}:' if faults else 'Nothing to correct.'),
        *(f'- {fault}' for fault in faults))


def check():
    lacking, taken = lacking_and_taken(WORKSPACE)
    if taken:
        stop(waiting(taken))
    if lacking:
        stop('The folders of the wiki are not there: run wiki save, which makes them.')
    changed = rewritten()
    if changed:
        say(*(f'- {line}' for line in changed), *how_to_put_back())
    report()
    return 1 if changed else 0


def run(r):
    if r.arguments == ['check']:
        return check()
    if r.arguments != ['save']:
        stop('wiki takes one word: save, or check. Nothing was done.')
    save()
    report()
