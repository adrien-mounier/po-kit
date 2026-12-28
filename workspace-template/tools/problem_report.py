"""The problem report: a short file on what went wrong with the kit, which the PO may post in public.

    uv run --no-project --python 3.12 python <workspace>/tools/problem_report.py --step "<what was being done>" --agent "<the agent's name>" --error-file <file>
    uv run --no-project --python 3.12 python <kit>/workspace-template/tools/problem_report.py --step ... --agent ... --error-file <file> [--workspace <folder>]

  --error-file  a file that holds the error as it was printed, left by the agent: no shell changes it
  --workspace   from the clone, the workspace the problem is about, when there is one

It works while the workspace is held by another operation, and when the register, the settings or git
cannot be read. It is a program of its own, which uses no other file of the kit, so that it runs when
the rest does not. It sends nothing and calls no network. Standard library only.

What it takes out of the step and of the error, in this order, each leaving a mark in its place:
  1. mail and web addresses but the kit's own page, tokens and passwords;
  2. folders: of a path, only the end made of the kit's own files and folders stays;
  3. names: every text the register, the settings, the connections and the state hold, the wiki and
     its raw sources, by the names of their files and by their lines, the account, the machine and the
     name git knows. A name of several words goes whole, whatever its case, its
     accents and what separates its words, and so does each of its words alone. A word the kit itself
     uses, as data or page, is an ordinary one: alone, it goes only where it has a capital, and only
     for a name written with capitals. The clients and the sponsor of the settings go whatever their
     case, each of their words too, even where the error then reads less well;
  4. when a source of names could not be read, or there is no workspace to read, every other word with
     a capital and every quoted text that is neither the kit's nor the system's.
When in doubt, more is taken out.
"""
import argparse
import builtins
import errno
import functools
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

sys.dont_write_bytecode = True
TOOLS = Path(os.path.abspath(__file__)).parent
KIT_PAGE = 'https://github.com/adrien-mounier/po-kit'
# The clone of the kit holds the routines beside the workspace template; a workspace holds none.
IN_THE_CLONE = (TOOLS.parents[1] / 'routines').is_dir()
# An error longer than this keeps its end, in characters.
LONGEST = 20000

FOLDER, NAME, ADDRESS, PAGE = '\ue000', '\ue001', '\ue002', '\ue003'
MARKS = {FOLDER: '[folder]', NAME: '[name]', ADDRESS: '[address]', PAGE: KIT_PAGE}
LETTERS = re.compile(r'[^\W\d_]+')
# Words that name nobody, though a name may hold them.
STOPWORDS = set('a an the of and or for to in on at by with le la les l de des du d et un une en au aux pour sur par po kit'.split())
# Words of the errors of Python, git, uv and the shells, besides those the system gives itself.
SYSTEM_WORDS = set('''
access argument at attribute because bytes cannot call category char character child cloned codec column command connection could created
decode decoder denied detail did directory encode encoding error exception exit expected expecting extra failed fatal file files folder found
fully git home host http https id import info install installed invalid is item json key last line local locked lookup memory missing module
name no none not object only open operation os permission position process program python qualified read recent refused remote repository
resolve return returned runtime script see something stat status string subject such syntax system terminated timeout token traceback type
unable unexpected unknown unrecognized unsupported update utf uv value version warning was win windows with write wrong shell power users
documents desktop appdata temp tmp var private library volumes programs roaming projects'''.split())
# Words that show that a path has ended, where the next word could be a folder's.
AFTER_A_PATH = STOPWORDS | {'is', 'was', 'not', 'from', 'into', 'as', 'run', 'see', 'then', 'failed', 'holds', 'exists', 'does'}
# The values the settings ship with, which name nothing of the PO's.
SHIPPED_VALUES = ('steering pack', 'request review', 'ticket refinement', 'client meeting preparation', 'steering committee', 'backlog grooming')
# Words the kit's own files hold which may well name somebody or something: its page and its examples.
NOT_ORDINARY = {'adrien', 'mounier', 'mobile', 'onboarding', 'acme', 'retail'}
EXTENSIONS = 'json|jsonl|md|html|txt|py|lock|log|tmp|toml|yaml|yml|csv|ps1|sh|bat|exe|docx?|xlsx?|pptx?|pdf|eml|msg|ics|zip'
# The folders whose files the PO's work names, but for the list and the log of the wiki.
WIKI, WIKI_OWN = ('raw', 'wiki'), ('index.md', 'log.md')
DOMAINS = ('com|org|net|io|eu|fr|uk|de|ch|be|lu|es|it|nl|pt|ie|at|dk|se|no|fi|pl|us|ca|jp|cn|in|au|dev|app|cloud|ai|co|info|biz|gov|edu'
           '|local|corp|internal|intranet|intra|lan|example|test')
KIT_PLACES = {'tools', 'register', 'state', 'views', 'inbox', 'raw', 'wiki', 'done', 'weekly', 'steering', 'intake', 'routines', 'workspace-template', 'scenarios',
              'subjects', 'commitments', 'decisions', 'risks', 'benefits', '.git', '.gitignore', '.gitattributes', 'agents.md', 'skill.md',
              'kit-version.txt', 'python.exe', 'uv.exe', 'git.exe', '..', '.'}


# --- What is taken out ----------------------------------------------------------------------------

def words_of(text):
    """The words of a text, a change of case inside one (AcmeRetail, JSONError) starting another."""
    return LETTERS.findall(re.sub(r'(?<=[a-zà-öø-ÿ])(?=[A-ZÀ-ÖØ-Þ])|(?<=[A-ZÀ-ÖØ-Þ])(?=[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ])', ' ', text))


@functools.cache
def fold(text):
    """A text without its case and its accents."""
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).casefold()
    return text.translate({ord('ø'): 'o', ord('ł'): 'l', ord('đ'): 'd', ord('æ'): 'ae', ord('œ'): 'oe', ord('ı'): 'i'})


class Cleaner:
    """Learns the names, then takes them out of a text."""

    # The start of a path: a drive, a home folder, a variable, a relative folder, or a separator.
    PATH = re.compile(r'(?:(?<!\w)[A-Za-z]:|(?<!\w)~[\w.-]*|%\w+%|\$(?:env:)?\{?\w+\}?|(?<![\w\\/])[\w.@%+~$-]+(?=[\\/]+[^\s\\/])'
                      r'|(?<![\w.\\/\ue003])(?=[\\/]+[\w.~$?@-]))[\\/]+(?:\?[\\/]+[A-Za-z]:[\\/]+)?')
    SEGMENT = re.compile(r'''(?:[^\\/:*?"<>|\r\n\t`«»“”'\ue000-\uf8ff]|(?<=\w)'(?=\w))*''')
    CLOSING = {'"': '"', "'": "'", '`': "`'", '«': '»', '“': '”'}

    def __init__(self):
        self.places = set(KIT_PLACES)
        self.ordinary = {fold(word) for word in SYSTEM_WORDS | STOPWORDS | set(sys.stdlib_module_names)}
        for text in [os.strerror(number) for number in errno.errorcode] + dir(builtins):
            self.ordinary |= {fold(word) for word in words_of(text)}
        self.kit_values = {tuple(map(fold, words_of(value))) for value in SHIPPED_VALUES}
        # A file of the kit that cannot be read leaves fewer ordinary words, so more is taken out. Not
        # the moves of the migration, which know the words of an earlier kit.
        for path in TOOLS.rglob('*'):
            if path.suffix in ('.py', '.json', '.html', '.md') and path.parent.name not in ('__pycache__', 'moves'):
                text = read_text(path) or ''
                self.places |= {path.name.casefold()} | {name.casefold() for name in re.findall(r'[\w.-]+\.(?:jsonl?|html|md|lock|py)\b', text)}
                self.ordinary |= {fold(word) for word in LETTERS.findall(text) if word.islower()} - NOT_ORDINARY
                if path.parent.name == 'definitions':
                    self.kit_values |= {tuple(map(fold, words_of(value))) for value in re.findall(r'"([^"]+)"', text)}
            elif path.is_dir():
                self.places.add(path.name.casefold())
        # Words that go wherever they stand, ordinary words that go with a capital only, names of
        # several words, words that follow each other in a longer text, and words with an accent.
        self.words, self.capitals, self.phrases, self.runs, self.accented = set(), set(), set(), set(), set()

    def learn(self, text, prose=False):
        """Takes a text for a name when it holds five words at most. In a longer one, or in prose, the
        words with a capital are names, and words that follow each other there are the PO's."""
        for part in re.split(r'[\\/]+', unicodedata.normalize('NFC', text)):
            words = words_of(part)
            named = not prose and len(words) <= 5
            while words and fold(words[0]) in STOPWORDS:
                words = words[1:]
            while words and fold(words[-1]) in STOPWORDS:
                words = words[:-1]
            folded = tuple(map(fold, words))
            if folded in self.kit_values:
                continue
            if named and len(folded) > 1:
                self.phrases.add(folded)
            if not named:
                self.runs |= {run for size in (3, 5) for run in zip(*(folded[start:] for start in range(size)))
                              if size == 5 or not self.ordinary.issuperset(run)}
            shaped = named and all(word[0].isupper() or fold(word) in STOPWORDS for word in words)
            for word, plain in zip(words, folded):
                if plain in STOPWORDS or len(plain) < 2 and plain.isascii():
                    continue
                if plain not in self.ordinary:
                    known = self.words if named or word[0].isupper() else None
                else:
                    known = self.capitals if shaped else None
                if known is not None:
                    known.add(plain)
                    if not word.isascii():
                        self.accented.add(word)

    def learn_file(self, name):
        """Takes a file of the wiki or of its raw sources: its name goes even where a file of the kit has it."""
        if name.casefold() not in WIKI_OWN and not name.startswith('.'):
            self.places.discard(name.casefold())
            self.learn(Path(name).stem)

    def learn_page(self, text):
        """Takes the text of a page or of a raw source: each line, then what its links say and lead to."""
        for line in text.splitlines():
            self.learn(line)
        for found in re.findall(r'(?<!\[)\[([^\[\]\n]+)\]\(([^()\n]*)\)|\[\[([^\[\]\n]+)\]\]', text):
            for part in found:
                if ':' not in part:
                    self.learn(re.sub(r'\.\w{1,5}(?=#|$)', '', part))

    def learn_certain(self, name):
        """Takes a client or the sponsor: every word of the name goes, an ordinary one included, but one as
        "the", unless the name holds no other."""
        self.learn(name)
        words = {fold(word) for word in [*words_of(name), *re.findall(r'\w+', name)] if len(word) > 1}
        self.words |= words - STOPWORDS or words

    def unknown(self, word):
        """Whether a word may be a name: it has a capital, or neither the kit nor the system uses it."""
        return any(part[0].isupper() or fold(part) not in self.ordinary for part in words_of(word))

    def clean(self, text, strict):
        text = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', text.replace('\r\n', '\n').replace('\r', '\n'))
        # No invisible character, nor one that passes for a mark of this program.
        text = ''.join(c for c in unicodedata.normalize('NFC', text) if c in '\n\t' or unicodedata.category(c)[0] != 'C')
        # What a page said until a check of the wiki reworded it is in no file any more: wiki save quotes it, alone on its line.
        text = re.sub(r'(?m)^(\s*- )".*"\s*$', rf'\1{NAME}', text)
        # Nor are the names of what was not copied, read or searched, which are of files that the kit does not hold.
        text = re.sub(r'(?m)^((?:\s*- )?(?:Not (?:copied|read|searched)|Cut from the copy)\b[^:\n]*: ).*$', rf'\1{NAME}', text)
        # Nor may that of a document, which stands after the name of its source, up to the quote that closes it, or before its day in a list to pick from.
        text = re.sub(r"""(?i)(['"])documents:[^\n]*\1(?!\w)""", rf'\1documents: {NAME}\1', text)
        text = re.sub(r'(?i)(?<![\'"])\bdocuments:[^\n]*', f'documents: {NAME}', text)
        text = re.sub(r'(?m)^(.*?\b\d+\. ).*(, of \d{4}-\d\d-\d\d) \[.*\]', rf'\1{NAME}\2', text)
        # Addresses first, which an escaped space would cut once decoded; then again, once decoded.
        text = unicodedata.normalize('NFC', decoded(addresses(text)))
        text = self.without_names(self.without_folders(addresses(text)))
        if strict:
            text = self.without_unknown(text)
        # The whole of a word that holds a name, as a password made of one, "Kestrel-7719".
        text = re.sub(rf'(?:(?<!\w)(?:\w+[-#+*~&%$!]+)+)?{NAME}(?:[-#+*~&%$!]+\w+)*', NAME, text)
        text = re.sub(f'([{FOLDER}{NAME}{ADDRESS}])(?:[ _.-]*\\1)+', r'\1', text)
        return re.sub('|'.join(MARKS), lambda mark: MARKS[mark[0]], text)

    # --- Folders ---

    def without_folders(self, text):
        done, at = [], 0
        while found := self.PATH.search(text, at):
            first = re.split(r'[\\/]+', found[0])[0]
            relative = [first] if re.fullmatch(r'[\w.@+-]+', first) else []
            segments, end = self.path_from(text, found)
            done += [text[at:found.start()], self.shown(relative + segments, bool(relative), text[found.start():end])]
            at = end
        text = ''.join(done) + text[at:]
        return re.sub(r'(?<![\w@./\\-])[\w-]+(?:\.[\w-]+)+', self.dotted, text)

    def path_from(self, text, found):
        """The folders and the file of a path, and where it ends. In quotes it ends with them; else a
        name of several words goes on while a word of it may be a name."""
        quote = text[found.start() - 1:found.start()]
        if quote and quote in self.CLOSING:
            closed = re.compile(rf'[^\n]*?(?=[{self.CLOSING[quote]}](?!\w))').match(text, found.end())
            if closed and not re.search(r': |[;|]|[\\/ ]["\']', closed[0]):
                return re.split(r'[\\/]+', closed[0]), closed.end()
        segments, at = [], found.end()
        while True:
            piece = self.SEGMENT.match(text, at)[0]
            separator = re.compile(r'[\\/]+').match(text, at + len(piece))
            words = piece.split(' ')
            if not separator or not piece or piece.endswith(' ') or len(words) > 1 and (
                    len(words) > 7 or re.search('[,;]', piece) or re.search(r'\.\w{1,5}$', words[0])
                    or not any(map(self.unknown, words[1:])) and not AFTER_A_PATH.isdisjoint(words[1:])):
                break
            segments.append(piece)
            at = separator.end()
        last = re.match(r'[^\s,;()\[\]]*', piece)[0]
        if not re.search(r'\.\w{1,5}$', last):
            file = re.match(rf'(?:[^\s,;]+ ){{1,6}}?[^\s,;]*\.(?:{EXTENSIONS})\b', piece)
            if file:
                last = file[0]
            else:
                while (following := re.match(r' +[^\s,;()\[\]]+', piece[len(last):])) and self.unknown(following[0]):
                    last += following[0]
        last = last.rstrip('.')
        return segments + [last], at + len(last)

    def is_kits(self, segment):
        """Whether a folder or a file is the kit's, or named by a date or a record's identifier."""
        return segment.casefold() in self.places or bool(re.fullmatch(r'(?:[CDRB]-)?\d{4}(?:-\d+)*(?:\.\w{2,5})?', segment))

    def shown(self, segments, relative, whole):
        segments = [segment for segment in segments if segment]
        # A page of the wiki or a raw source, the folders it is in there included.
        inside = next((at + 1 for at, segment in enumerate(segments) if segment.casefold() in WIKI), len(segments))
        if segments[inside:] and not (len(segments[inside:]) == 1 and segments[-1].casefold() in WIKI_OWN):
            extension = re.search(rf'\.(?:{EXTENSIONS})$', segments[-1], re.IGNORECASE)
            return self.shown(segments[:inside], relative, '/'.join(segments[:inside])) + '/' + NAME + (extension[0].lower() if extension else '')
        # Not every slash makes a path: and/or stays, and so does a path of the kit alone.
        if relative and all(self.is_kits(segment) or not self.unknown(segment) or len(segment) == 1 for segment in segments):
            return whole
        tail = []
        if segments and not self.is_kits(segments[-1]):
            extension = re.search(rf'\.(?:{EXTENSIONS})$', segments.pop(), re.IGNORECASE)
            tail = [NAME + extension[0].lower()] if extension else []
        while segments and self.is_kits(segments[-1]):
            tail.insert(0, segments.pop())
        return '/'.join([FOLDER] * bool(segments or not relative or not tail) + tail)

    def dotted(self, found):
        """A file named alone, or a name in parts joined by points. A version stays, and so does what
        is made of ordinary words, as json.decoder.JSONDecodeError."""
        whole = found[0]
        extension = re.search(rf'\.(?:{EXTENSIONS})$', whole, re.IGNORECASE)
        if self.is_kits(whole) or not LETTERS.search(whole) or whole[0].isdigit() and not re.search(r'[^\W\d_]{4}', whole):
            return whole
        if extension:
            return NAME + extension[0].lower()
        return whole if self.ordinary.issuperset(map(fold, words_of(whole))) else NAME

    # --- Names ---

    def without_names(self, text):
        for word in self.accented:
            text = re.sub(as_mangled(word), NAME, text, flags=re.IGNORECASE)
        # The text folded, and where each of its characters comes from.
        folded, origin = [], []
        for at, c in enumerate(text):
            for plain in fold(c):
                folded.append(plain)
                origin.append(at)
        folded = ''.join(folded)
        out = set()

        def take(start, end):
            out.update(range(origin[start], origin[end - 1] + 1))

        # A shell may cut a line anywhere, inside a name too.
        cut = r'(?:[ \t]*\n[ \t]*)?'
        in_one = re.sub(r'[ \t]*\n[ \t]*', '', folded)
        for name in self.phrases | {(word,) for word in self.words if len(word) > 3}:
            if all(word in in_one for word in name):
                pattern = r'[\W\d_]*'.join(cut.join(map(re.escape, word)) for word in name)
                if sum(map(len, name)) < 6:
                    pattern = rf'(?<![^\W\d_]){pattern}(?![^\W\d_])'
                for found in re.finditer(pattern, folded):
                    # A word alone is looked for in each word of the text, below.
                    if len(name) > 1 or '\n' in found[0]:
                        take(*found.span())
        words = [(found[0], found.start(), found.end()) for found in LETTERS.finditer(folded)]
        for size in (3, 5):
            for first in range(len(words) - size + 1):
                run = words[first:first + size]
                if tuple(word for word, _, _ in run) in self.runs:
                    take(run[0][1], run[-1][2])
        inside = [word for word in self.words if len(word) > 3 or not word.isascii()]
        for token in re.finditer(r'\w+', text):
            parts = [fold(part) for part in words_of(token[0])]
            letters = ''.join(parts)
            if not self.words.isdisjoint([*parts, fold(token[0])]) \
                    or not self.ordinary.issuperset(parts) and any(word in letters for word in inside) \
                    or letters in self.capitals and LETTERS.search(token[0])[0][0].isupper():
                out.update(range(*token.span()))
        return re.sub(f'{NAME}+', NAME, ''.join(NAME if at in out else c for at, c in enumerate(text)))

    def without_unknown(self, text):
        def stranger(word):
            return fold(word) not in self.ordinary

        def quoted(found):
            return found[1] + NAME + found[3] if any(map(stranger, words_of(found[2]))) else found[0]

        def capital(found):
            return NAME if any(part[0].isupper() and len(part) > 1 and stranger(part) for part in words_of(found[0])) else found[0]

        text = re.sub(r'''(?<!\w)(["'`«“])([^\n]*?)(["'»”])(?!\w)''', quoted, text)
        return re.sub(r'\w+', capital, text)


def as_mangled(word):
    """A pattern for a name whose accents a console wrote in another code page, or lost."""
    pattern = ''
    for c in word:
        ways = {re.escape(c)}
        if not c.isascii():
            ways |= {re.escape(fold(c)), r'\?', '\ufffd'}
            for wrote, read in (('cp850', 'cp1252'), ('cp1252', 'cp850'), ('cp437', 'cp1252')):
                try:
                    ways.add(re.escape(c.encode(wrote).decode(read)))
                except UnicodeError:
                    pass
        pattern += f'(?:{"|".join(sorted(ways))})'
    return pattern if len(word) > 3 else rf'(?<![^\W\d_]){pattern}(?![^\W\d_])'


def decoded(text):
    """A text with the characters a program escaped written plainly, so that a name is found in them:
    \\u00e9, \\xc3\\xa9, \\303\\251, %C3%A9, or UTF-8 read in a code page."""
    def of_bytes(data, otherwise):
        try:
            return data.decode('utf-8')
        except UnicodeDecodeError:
            return otherwise

    def of_hexadecimal(found):
        data = bytes.fromhex(re.sub(r'\\+x', '', found[0]))
        return of_bytes(data, data.decode('latin-1'))

    def of_code_page(found):
        for page in ('cp1252', 'cp850', 'cp437', 'latin-1'):
            try:
                return found[0].encode(page).decode('utf-8')
            except UnicodeError:
                pass
        return found[0]

    text = re.sub(r'\\+u([0-9a-fA-F]{4})', lambda found: chr(int(found[1], 16)), text)
    text = re.sub(r'(?:\\+x[89a-fA-F][0-9a-fA-F])+', of_hexadecimal, text)
    text = re.sub(r'(?:\\[23][0-7]{2}){2,}', lambda found: of_bytes(bytes(int(code, 8) for code in found[0].split('\\')[1:]), found[0]), text)
    text = re.sub(r'(?:%[0-9a-fA-F]{2})+', lambda found: of_bytes(bytes.fromhex(found[0].replace('%', '')), found[0]), text)
    # The marks of this program are between \ue000 and \uf8ff.
    return re.sub(r'[^\x00-\x7f\ue000-\uf8ff]{2,}', of_code_page, text)


# A password said on a line, then what else there may be one: it holds a digit, and is no short number, date nor record.
A_PASSWORD = re.compile(r"""(?i)\b(?:pass(?:word|code|phrase|e)s?|passwd|pwd|mdp|pin)\b(?:["']?\s*[=:]\s*(?:"[^"\n]*"|'[^'\n]*'|[^\s"'&,;]+)"""
                        r"""|[^\n:=]{0,50}?\s(?:is|est)\s+(?=\S*\d)[^\s"',;]+)""")
ANOTHER = re.compile(r"""(?<![\w-])(?!\d{4}-\d\d-\d\d\b|[A-Z]-\d{4}-\d{3}\b)(?=[^\s"',;]*\d)[^\s"',;]{3,}[^\s"',;.:)]""")


def without_the_others(line):
    """A line without what follows its first password and may be a second one."""
    first = A_PASSWORD.search(line)
    return line[:first.end()] + ANOTHER.sub(NAME, line[first.end():]) if first else line


def addresses(text):
    """A text without its mail and web addresses, but the kit's own page, nor its tokens and passwords."""
    text = re.sub(rf'{re.escape(KIT_PAGE)}(?:\.git)?((?:/(?:issues|releases|tags))?)(?=[\s"\'<>),;]|\.(?:\s|$)|$)', rf'{PAGE}\1', text)
    text = re.sub(r'''(["'])[a-zA-Z][a-zA-Z0-9+.-]*:/{2,}[^\n]*?\1(?!\w)''', rf'\1{ADDRESS}\1', text)
    text = re.sub(r'\b[a-zA-Z][a-zA-Z0-9+.-]*:/{2,}[^\s"<>`]*[^\s"<>`\'),.;:]', ADDRESS, text)
    text = re.sub(r'''(?:mailto:)?[^\s<>"'(),;:\[\]=]+@[^\s<>"'(),;]*\w''', ADDRESS, text)
    text = re.sub(rf'''(?<![\w.-])(?:www\.[\w.-]+|(?:[\w-]+\.)+(?:{DOMAINS}))(?![\w-]|\.\w)(?::\d+)?(?:[/?#][^\s"'<>]*)?''', ADDRESS, text, flags=re.IGNORECASE)
    text = re.sub(r'(?<![\d.])(?!127\.0\.0\.1\b)\d{1,3}(?:\.\d{1,3}){3}(?![\d.]*\d)(?::\d+)?', ADDRESS, text)
    text = '\n'.join(map(without_the_others, text.split('\n')))
    text = re.sub(r"""(?i)\b((?:\w+[_-])?(?:token|password|passe|mdp|pin|passwd|pwd|secret|key|signature|sig)["']?\s*[=:]\s*|authorization:\s*\w+\s+|bearer\s+)"""
                  r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s"'&,;]+)""", rf'\1{NAME}', text)
    # "The password is x", when x holds a digit.
    text = re.sub(r'(?i)\b((?:pass(?:word|code|phrase|e)|passwd|pwd|mdp|pin|access code|key)\b[^\n:=]{0,50}?\s(?:is|est)\s+)(?=\S*\d)\S*[^\s.,;:)]', rf'\1{NAME}', text)
    # A long run of letters and digits: a token, or a commit, which nobody needs here.
    return re.sub(r'(?<![\w/\\])(?=[\w+=-]*\d)(?=[\w+=-]*[A-Za-z])[\w+=-]{24,}', NAME, text)


# --- Where the names come from --------------------------------------------------------------------

def learn_machine(cleaner, git, folders):
    """Learns the account, the machine, the folders and who git says commits; whether git answered."""
    names = [value for name, value in os.environ.items() if name.upper() in (
        'USERNAME', 'USER', 'LOGNAME', 'USERDOMAIN', 'COMPUTERNAME', 'HOSTNAME', 'GIT_AUTHOR_NAME', 'GIT_AUTHOR_EMAIL', 'GIT_COMMITTER_NAME',
        'GIT_COMMITTER_EMAIL')
        # A synced folder is often named after the organisation.
        or name.upper().startswith('ONEDRIVE')]
    names += [os.path.expanduser('~'), *map(str, folders)]
    if sys.platform != 'win32':
        import pwd
        account = pwd.getpwuid(os.getuid())
        names += [os.uname().nodename, account.pw_name, account.pw_gecos]
    answered = bool(git)
    for folder in folders if git else ():
        said, code = answer_of(git, '-C', str(folder), 'config', '--get-regexp', r'^user\.(name|email)$')
        names += [line.partition(' ')[2] for line in said.splitlines()]
        answered = answered and code in (0, 1)
    for name in names:
        cleaner.learn(name)
        # An account is written in lower case, whatever its owner's name.
        if not re.search(r'[\\/]', name):
            cleaner.learn(name.title())
    return answered


def learn_workspace(cleaner, workspace):
    """Learns every text the register, the settings, the connections, the state, the wiki and its raw sources
    hold; whether all of it could be read."""
    failed = []
    files = [workspace / 'settings.json', workspace / 'connections.json']
    for folder in ('register', 'state'):
        for where, _, names in os.walk(workspace / folder, onerror=failed.append):
            files += [Path(where) / name for name in names if name.endswith(('.json', '.jsonl'))]
    # A line that the proposal forgot, which the refusal prints whole.
    files += [path for path in [workspace / '.git' / 'po-kit-waiting.json'] if path.exists()]
    for path in files:
        if not cleaner.is_kits(path.name):
            cleaner.learn(path.stem)
        text = read_text(path)
        if text is None:
            failed.append(path)
            continue
        for part in text.splitlines() if path.suffix == '.jsonl' else [text]:
            try:
                held = json.loads(part or 'null')
                learn_values(cleaner, held)
                if path.name == 'settings.json':
                    for name in certain_names(held):
                        cleaner.learn_certain(name)
            except (ValueError, RecursionError):
                # A file cut short, or broken by hand: any word of it may be a name.
                failed.append(path)
                for value in LETTERS.findall(part) + re.findall(r'"([^"\n]*)"', part):
                    cleaner.learn(value)
                if path.name == 'settings.json':
                    # The clients and the sponsor, as far as they can still be read, the last one cut perhaps.
                    for held in re.findall(r'(?i)"(?:clients|banks)"\s*:\s*\[([^\]]*)|"sponsor"\s*:\s*\{[^}]*?"name"\s*:\s*("[^"]*)', part):
                        for name in re.findall(r'"([^"]*)"?', ''.join(held)):
                            cleaner.learn_certain(name)
    for folder in (name for name in WIKI if (workspace / name).exists()):
        for where, folders, names in os.walk(workspace / folder, onerror=failed.append):
            for name in folders + names:
                cleaner.learn_file(name)
            for name in names:
                text = read_text(Path(where, name))
                if text is None:
                    failed.append(name)
                elif not name.startswith('.') and '\0' not in text:  # a document that is no text is known by its name
                    cleaner.learn_page(text)
    for line in (read_text(workspace / 'workspace-context.md') or '').splitlines():
        cleaner.learn(line, prose=True)
    return not failed


def certain_names(settings):
    """The clients and the sponsor of the settings; a workspace of an earlier kit names its clients as banks."""
    for setting, value in settings.items() if isinstance(settings, dict) else ():
        if setting.casefold() in ('clients', 'banks'):
            yield from (name for name in (value if isinstance(value, list) else [value]) if isinstance(name, str))
        elif setting.casefold() == 'sponsor' and isinstance(value, dict):
            yield from (name for key, name in value.items() if key.casefold() == 'name' and isinstance(name, str))


def learn_values(cleaner, value):
    if isinstance(value, str):
        cleaner.learn(value)
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            learn_values(cleaner, item)


# What only a line of a proposal, or the message it rests on, holds.
OF_A_PROPOSAL = re.compile(r'"(?:op|interpreted|owner|owed_to|decided_by|needed_from|requested_by|said_by|date_of_fact|evidence_level|read_on)\\?"\s*:')


def learn_given_back(cleaner, error):
    """Learns the lines that a refusal gave back whole (waiting.refusal): once dropped, no file holds their names any more.
    Any other JSON is the error's own words, which the report keeps."""
    marker = 'It leaves out line(s)'  # Its line holds an example in braces, and no name: the PO reads there why it was refused.
    given_back = marker in error
    for line in error.splitlines():
        if given_back and line.startswith('- '):
            cleaner.learn(line[2:])
        elif OF_A_PROPOSAL.search(line) or given_back and '{' in line and marker not in line:
            held = re.search(r'\{.*\}', line)
            try:
                learn_values(cleaner, json.loads(held[0]) if held else None)
            except (ValueError, RecursionError):
                pass
            for value in line.split('"'):  # It may be cut anywhere: any text of it may be a name.
                cleaner.learn(value)


# --- What this machine runs -----------------------------------------------------------------------

def answer_of(*command):
    """What a program of the machine prints, and its exit code; no text when it cannot be started."""
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'))
        return done.stdout.decode('utf-8', 'replace').strip(), done.returncode
    except (OSError, subprocess.SubprocessError):
        return '', None


def git_program():
    """git, or None. A Mac without Apple's developer tools has a git that only opens a window."""
    found = shutil.which('git')
    if found == '/usr/bin/git' and sys.platform == 'darwin' and answer_of('/usr/bin/xcode-select', '-p')[1] != 0:
        return None
    return found


def version_of(program):
    if not program:
        return 'not found'
    number = re.search(r'\d+(?:\.\w+)+', answer_of(program, '--version')[0])
    return number[0] if number else 'found, but it does not answer'


def kit_versions(git, workspace):
    """The version of the clone, and the one the workspace records."""
    found = []
    if IN_THE_CLONE and git:
        found.append(answer_of(git, '-C', str(TOOLS), 'describe', '--tags', '--always', '--dirty')[0])
    if workspace:
        recorded = (read_text(workspace / 'tools' / 'kit-version.txt') or '').strip()
        found.append(recorded + ' in the workspace' * IN_THE_CLONE)
    return ', '.join(version for version in found if re.fullmatch(r'[\w.+-]{1,60}(?: in the workspace)?', version)) or 'unknown'


def read_text(path):
    """A text file, in the encodings a shell may have written it in, or None when it cannot be read."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16', 'replace')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1252', 'replace')


# --- The report -----------------------------------------------------------------------------------

def written(text, workspace):
    """Writes the report in the workspace's state; without a workspace that can hold it, in the home
    folder, where the PO finds it."""
    places = [workspace / 'state' / 'problem-report.md'] if workspace else []
    places += [Path(folder) / 'po-kit-problem-report.md' for folder in (os.path.expanduser('~'), tempfile.gettempdir())]
    for place in places:
        try:
            place.write_bytes(text.encode('utf-8', 'replace'))
            return place
        except OSError as error:
            failed = error
    raise failed


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Writes a problem report that holds nothing personal.')
    for name in ('--step', '--agent', '--error-file', '--workspace'):
        parser.add_argument(name, required=name in ('--step', '--error-file'), default='')
    given = parser.parse_args()
    workspace = Path(os.path.abspath(given.workspace)) if given.workspace else None if IN_THE_CLONE else TOOLS.parent
    git = git_program()
    cleaner = Cleaner()
    answered = learn_machine(cleaner, git, [folder for folder in (TOOLS.parents[1] if IN_THE_CLONE else None, workspace) if folder])
    known = bool(workspace) and learn_workspace(cleaner, workspace) and answered
    error = read_text(given.error_file)
    if error is None or not error.strip():
        error = 'The error could not be read.'
    learn_given_back(cleaner, error)
    if len(error) > LONGEST:
        # From the start of a line: a name cut in two would not be found.
        error = 'The start of a long error is left out.\n' + error[-LONGEST:].partition('\n')[2]

    def on_one_line(text, strict):
        return ' '.join(cleaner.clean(text, strict).split())

    lines = ['# PO Kit problem report', '',
             f'- Step that failed: {on_one_line(given.step, not known)}',
             f'- Agent: {on_one_line(given.agent, False) or "not given"}',
             f'- Kit: {kit_versions(git, workspace)}',
             # On a Mac, platform() starts two programs to say no more than this.
             '- System: ' + (f'macOS-{platform.mac_ver()[0]}-{platform.machine()}' if sys.platform == 'darwin' else platform.platform()),
             f'- Python: {platform.python_version()}',
             # uv names itself to what it starts, for when it is not on the path.
             f'- uv: {version_of(shutil.which("uv") or os.environ.get("UV"))}',
             f'- Git: {version_of(git)}',
             '', '## The error', '', '```text', cleaner.clean(error, not known).strip('\n').replace('```', "'''"), '```', '',
             'Names, folders, addresses and passwords were taken out: [name], [folder] and [address] stand in their place.']
    if not known:
        lines.append('The names to take out could not be read whole, so every other word that may be a name was taken out too.')
    place = written('\n'.join(lines + ['']), workspace)
    print(f'The problem report is written: {place}', sep='\n')
    if not known:
        print('The register, the settings or the name git knows could not be read: a name may be left. Read the report with more care.')
    print('Nothing was sent. Show it to the PO, who reads it whole, then posts it or sends the file to whoever gave them the kit.',
          f'The issues page, which is public: {KIT_PAGE}/issues', sep='\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
