"""backup: makes the backup of the day in the place the PO chose, or replaces it, and deletes the backups of
this workspace that are no longer kept.

    backup
    backup own <folder>        records that a folder of the workspace holds the PO's own files, then makes it
    backup exported <folder>   records that it holds exported mail, chat messages or tickets, then makes it

The place is backup_folder in settings.json, a full path or one from the workspace; the command never
creates it. A backup is one file, po-kit-backup-<identifier of the workspace>-<day>.zip, the day being
the PO's. The identifier is in state/workspace-id.json, which the first backup writes. The file holds:

  files/...        the present state of every file the history tracks or would track
  history.bundle   the history, which git clones
  backup.json      what a restore reads: format, that of this list; workspace, the identifier; made_at;
                   kit, its version; commit and branch, the last commit; changes, how many commits the
                   history holds; history, whether it is in the file; contents, for each file its sha256
                   and, for one of the workspace, when it was last modified, in seconds; left_out, the
                   paths whose content is not in it, being a link, a folder with a history of its own, or
                   raw/messages, as said below;
                   message_folders, what the kit remembers of the folders of exported messages

What the folders named in connections.json hold is left out, those of the notes and the calendar aside:
the mail, the chat messages and the tickets exported there are other people's. A folder it named once,
in an earlier commit or when a command of the launcher ran, counts too, and so does one named by a full
path before the workspace moved. The kit never guesses: when a folder named is not in the workspace, as far
as it knows, and one of the workspace has its last name, it makes no backup until the PO said whose files
that one holds, once. What is said of a folder wins over what is said of one above it. When any commit of the
history holds an exported file, the history is left out.

The messages the kit copied among the raw sources, in raw/messages, are in the backups once the PO was told so
(installquestions), from the day after. Until then every copy of the workspace leaves them out, and the history that holds one.

What the installer put in a skills folder inside the workspace is left out: another computer has its own.

The file is written beside its final name, read back and checked, then put in place in one move. Only
then are the older ones sorted out: kept are those of the last 14 days, the last of each month until it
is 12 months old, and always the latest.

The launcher runs it too, after each verified save and each writing of the day page. When the last good
backup was made, and why one failed, is kept in state/backup-status.json.
"""
from datetime import date, timedelta
import functools
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import uuid
import zipfile
import zlib

import backup_names
from commands.installquestions import told_of_the_copies
from commands.wiki import FOLDERS, MESSAGES, has_mark, is_copied_message, is_kits
from machine import RECORD, is_in, put_in_place, read_record, skills_folder
from register import (MESSAGE_FOLDERS, WORKSPACE, Stop, field, folders_remembered, git, is_iso_date, is_practice, keep_folders, message_folders, parse_day, read_json,
                      record_backup, say, stop, text_of, write_json)

FORMAT = 1
LIST = 'backup.json'
HISTORY = 'history.bundle'
# The history a backup holds: the last commit, every branch and every tag.
REFS = ('HEAD', '--branches', '--tags')
# Where a workspace keeps its own files: a folder that holds one of them is no folder of messages.
OWN_FOLDERS = ('register', 'inbox', 'state', 'views', 'tools')
# The folders the kit makes in a workspace: one that has the name of an outside folder is never asked about.
KIT_FOLDERS = (*OWN_FOLDERS, *(f'register/{kind}' for kind in ('benefits', 'commitments', 'decisions', 'risks', 'subjects')), 'inbox/done',
               'outbox', 'outbox/tracker', 'templates', *(f'views/{kind}' for kind in ('intake', 'steering', 'weekly')),
               *(f'tools/{part}' for part in ('commands', 'definitions', 'labels', 'morning', 'moves', 'templates', 'weekly', 'weekly/labels')))

# How many seconds the folders named are waited for, all together: a share whose server is off takes 20 or more to say so.
PATIENCE = 10
# The folders looked at, each with the thread that looks, what it finds and since when, and where each leads: None without an answer in time.
LOOKING, LED = {}, {}


def own_folders():
    """Where this workspace keeps its own files: a folder raw or wiki that the kit did not make may hold messages."""
    kits = [folder for folder in FOLDERS if is_kits(WORKSPACE, folder)]
    return (*OWN_FOLDERS, *kits, *([MESSAGES] if 'raw' in kits else []))


class Unsettled(Stop):
    """No backup until the PO said whose files a folder holds."""
    def __init__(self, asks_about, *lines):
        super().__init__(*lines)
        self.asks_about = asks_about


class Fingerprint:
    """Writes to a file and keeps the fingerprint of what went through."""
    def __init__(self, target):
        self.target, self.sha256 = target, hashlib.sha256()

    def write(self, data):
        self.sha256.update(data)
        return self.target.write(data)


def copied(source, target):
    """Copies a file into another, and gives the fingerprint of what was written."""
    marked = Fingerprint(target)
    shutil.copyfileobj(source, marked)
    return marked.sha256.hexdigest()


def identifier():
    """The workspace's own identifier, made once. It is one of its files: a restore brings it back."""
    # ponytail: a folder copied by hand into a second workspace keeps it, and the two then share their
    # backups in one place. Delete state/workspace-id.json in one of them if it ever happens.
    path = WORKSPACE / 'state' / 'workspace-id.json'
    if not path.exists():
        write_json(path, {'id': uuid.uuid4().hex})
    found = field(read_json(path), 'id')
    if not isinstance(found, str) or not re.fullmatch('[0-9a-f]{32}', found):
        stop('state/workspace-id.json no longer holds the identifier of this workspace, by which its backups are told from others. '
             'No backup was made. Put the file back as the last commit holds it.')
    return found


def zero_ended(*args):
    """What git lists with -z: each path as it is, whatever its letters."""
    done = subprocess.run(['git', '-C', str(WORKSPACE), *args], stdout=subprocess.PIPE)
    if done.returncode:
        stop('git could not list the files of the workspace or of its history. No backup was made.')
    return [path for path in dict.fromkeys(done.stdout.decode('utf-8', 'surrogateescape').split('\0')) if path]


def written(path):
    """A path as it is written, to be compared whatever its case, its slashes and the way its accents are stored."""
    return unicodedata.normalize('NFC', os.path.abspath(path)).replace('\\', '/').casefold().rstrip('/')


def spellings(path):
    """The ways a path is known: as it is written, and where its links lead."""
    full = os.path.abspath(path)
    leads = LED[full] if full in LED else os.path.realpath(path)
    return {written(path)} | ({written(leads)} if leads else set())


def look_at(folders, places=(), patience=PATIENCE):
    """Finds where the folders named lead, seen from the workspace and from the places it has been in, all at the
    same time: shares that do not answer are waited for once, together, then known as they are written. Gives
    whether each answered."""
    def look(path, found):
        found.append(os.path.realpath(path))

    paths = {os.path.abspath(path) for place in (WORKSPACE, *places) for path in (place, *(named_from(place, folder) for folder in folders))}
    for path in paths - LOOKING.keys():
        found = []
        # Left behind when the program ends.
        thread = threading.Thread(target=look, args=(path, found), daemon=True)
        LOOKING[path] = thread, found, time.monotonic()
        thread.start()
    for path in paths:
        thread, found, since = LOOKING[path]
        thread.join(max(0, since + patience - time.monotonic()))
        LED[path] = found[0] if found else None
    return all(LED[path] for path in paths)


def within(paths, folder):
    return any(path == outer or path.startswith(outer + '/') for path in paths for outer in folder)


def as_full(path):
    """A full path of a Windows machine, as "C:/Exports", kept a full path on a Mac, which takes it for a name in
    the current folder."""
    if os.name == 'nt' or not re.match(r'[A-Za-z]:[\\/]|\\\\', path):
        return path
    return '/' + path.replace('\\', '/').lstrip('/')


def named_from(place, folder):
    """The path of a folder as the connections name it, from a place the workspace is or was in."""
    return os.path.join(place, as_full(folder.strip()).replace('\\', '/'))


def folder_spellings(folder):
    """The spellings of a folder as the connections name it."""
    return spellings(named_from(WORKSPACE, folder))


def remembered():
    """What the kit remembers of the folders of messages: folders, places and own."""
    try:
        return folders_remembered()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        stop(f'The list of the folders of exported messages cannot be read, so they could not be left out: {MESSAGE_FOLDERS}. No backup was made. '
             'Correct it: {"folders": [...]}, with every folder that connections.json has named for the mail, the chat or the tickets.')


def now_at(folder, places):
    """The spellings of the folders of this workspace that a folder is, when it was named while the workspace
    was in one of the places, by a full path or through the folder above."""
    # ponytail: an outside folder that lies where the workspace once was is taken for one of it, and left out if it
    # exists here too; "backup own" gives it back.
    tails = {path[len(outer):] for place in places for path in spellings(named_from(place, folder))
             for outer in spellings(place) if path.startswith(outer + '/')}
    return [{here + tail for here in spellings(WORKSPACE)} for tail in sorted(tails)]


def folders_held():
    """Every folder of the workspace that holds a file a backup takes, now or by the history."""
    installed = installed_test()
    names = zero_ended('ls-files', '-z', '--cached', '--others', '--exclude-standard') + history_files()
    return sorted({parent.as_posix() for name in names if not installed(name) for parent in PurePosixPath(name).parents if parent.name})


def namesakes(folder, places, held):
    """The folders of this workspace, among those held, that may be one named elsewhere: they have its name, and
    are none of the kit's. None when the one named is a folder of this workspace, as far as the kit knows."""
    if within(folder_spellings(folder), spellings(WORKSPACE)) or now_at(folder, places):
        return []
    last = written(named_from(WORKSPACE, folder)).rpartition('/')[2]
    kits = {written(WORKSPACE / name) for name in (*KIT_FOLDERS, *own_folders())}
    return [one for one in held() if (path := written(WORKSPACE / one)).rpartition('/')[2] == last and path not in kits]


def quoted(name):
    """A folder as a line to paste gives it, the same in every shell but for a name that needs both kinds of
    quotes, given for the shell of this machine. PowerShell also takes the curly quotes for quotes."""
    if not re.search('[$`!"\u201c-\u201e]', name):
        return f'"{name}"'
    return "'" + (re.sub("(['\u2018-\u201b])", r'\1\1', name) if os.name == 'nt' else name.replace("'", "'\\''")) + "'"


def exported_test(connections, *others):
    """The test that says whether a path of the workspace, there now or once, is an exported message.
    others are connections of another time, as those of a backup, which count as an earlier commit's."""
    # What was named once: a source since read another way leaves its files behind. The launcher keeps the
    # folders it saw; an earlier commit, in the history or in one a restore set aside, may name others.
    held = remembered()
    earlier, places = held['folders'], [as_full(place) for place in held['places']]
    others = list(others)
    for line in git('rev-list', '--objects', '--full-history', *REFS, '--glob=refs/po-kit/before-restore/*', '--', 'connections.json'):
        blob, _, path = line.partition(' ')
        if path != 'connections.json':
            continue
        try:
            others.append(json.loads('\n'.join(git('cat-file', 'blob', blob)).lstrip('\ufeff')))
        except ValueError:
            continue
    for connected in (connections, *others):
        earlier += [folder for _, folder in message_folders(connected)]
    earlier = dict.fromkeys(earlier)
    held_now = functools.cache(folders_held)
    if not look_at(earlier, places) and any(not within([written(os.path.realpath(WORKSPACE / one))], spellings(WORKSPACE)) for one in held_now()):
        # A link of the workspace leads out of it, perhaps to the one that has not answered: only its answer tells.
        look_at(earlier, places, threading.TIMEOUT_MAX / 2)
    own_files, own = [spellings(WORKSPACE / name) for name in own_folders()], [spellings(WORKSPACE / folder) for folder in held['own']]
    folders = []
    for source, named in message_folders(connections):
        folder = folder_spellings(named)
        if any(within(own, folder) for own in own_files):
            stop(f"connections.json says {source} is read from the folder '{named}', which holds the workspace's own files: exported messages "
                 'could not be told from them, nor left out. No backup was made. Give the exported files a folder of their own.')
        folders.append(folder)
    # ponytail: one that held the workspace's own files, a slip since corrected, tells nothing apart and is passed over.
    folders += [folder for named in earlier for folder in [folder_spellings(named), *now_at(named, places)]
                if not any(within(one, folder) for one in own_files) and not any(folder & one for one in own)]
    exported = under(folders, own)
    for named in earlier:
        for tail in namesakes(named, places, held_now):
            # What was said of a folder above settles it only when it is left out: the PO's word on the whole was
            # not on a part that has the name of a folder of messages.
            if exported(f'{tail}/any file') or any(spellings(WORKSPACE / tail) & one for one in own):
                continue
            raise Unsettled(
                tail, f"The kit cannot tell whose files the folder '{tail}' of this workspace holds: it has the name of '{named}', which connections.json gives, "
                "or once gave, for exported mail, chat messages or tickets. No backup was made, and the ones already there are as they were. Ask the PO, "
                f"then run: backup own {quoted(tail)} when they are the PO's own files, or: backup exported {quoted(tail)} when they are these messages, which no "
                'backup holds. The answer is kept.')
    return exported


def nearest(paths, folders):
    """How far above a path, given by its spellings, is the nearest of these folders: infinitely when it is in none."""
    return min((path.count('/') - outer.count('/') for folder in folders for outer in folder for path in paths if within([path], [outer])), default=math.inf)


def under(folders, others=()):
    """The test that says whether a path of the workspace is one of these folders, each given by its spellings,
    or in one, and in none of the others that is nearer: what is said of a folder wins over what is said of one
    above it."""
    parents = {}

    def is_under(name):
        parent, _, last = name.rpartition('/')
        if parent not in parents:
            parents[parent] = spellings(WORKSPACE / parent)
        last = unicodedata.normalize('NFC', last).casefold()
        paths = {f'{path}/{last}' for path in parents[parent]}
        found = nearest(paths, folders)
        return found < math.inf and found <= nearest(paths, others)
    return is_under


def untold_test(today):
    """The test that says whether a path of the workspace is a copied message that no backup may hold yet: the PO has
    not been told that backups hold them, or only today. A raw that the kit did not make holds none."""
    told = told_of_the_copies(WORKSPACE)
    return (lambda name: False) if told and told < today or not has_mark(WORKSPACE, 'raw') else is_copied_message


def installation_record():
    skills = skills_folder(WORKSPACE)
    return read_record(skills) if skills else None


def installed_test():
    """The test that says whether a path of the workspace is what the installer put in the skills folder, when
    that is in the workspace: the routines and the installation record are this machine's, in no backup."""
    # The workspace's .git/info/exclude names them too; a file saved in the history before it did is still listed.
    record = installation_record()
    return under([spellings(record.skills / name) for name in (RECORD, *record.installed)] if record else [])


def history_files():
    """Every file that any commit of the history ever held."""
    return zero_ended('-c', 'log.showRoot=true', '-c', 'log.diffMerges=separate', 'log', '-z', '--format=', '--name-only', '--no-renames',
                      '-m', '--diff-filter=A', *REFS)


def looked_for(settings):
    """The folder the PO chose, or None, then why it cannot be used and what to do. It is never created:
    one that is not there is a disk unplugged, a share or a cloud folder that is away, and a folder made
    in its stead would look like a backup."""
    given = field(settings, 'backup_folder')
    if not isinstance(given, str) or not given.strip():
        return None, 'No backup place is set.', 'Ask the PO for a folder and write it as backup_folder in settings.json.'
    place = Path(os.path.abspath(os.path.join(WORKSPACE, given.strip().replace('\\', '/'))))
    if within(spellings(place), spellings(WORKSPACE)):
        return (None, f'The backup place, {place}, is in the workspace itself, and would be lost with it.',
                'Ask the PO for a folder elsewhere and write it as backup_folder in settings.json.')
    if not place.is_dir():
        return (None, f'The backup place cannot be reached: {place} is not there, or is no folder.',
                'The kit does not create it. It is backup_folder in settings.json.')
    record = installation_record()
    if record and is_in(place, record.kit):
        return (None, f"The backup place, {place}, is in the kit's own folder, which is deleted when the kit is removed.",
                'Ask the PO for a folder elsewhere and write it as backup_folder in settings.json.')
    real = Path(os.path.realpath(place))
    if any(is_practice(around) for around in (real, *real.parents)):
        return (None, f'The backup place, {place}, is in the example, a practice workspace that is deleted whole when the PO is done with it.',
                'Ask the PO for a folder elsewhere and write it as backup_folder in settings.json.')
    return place, '', ''


def backup_place(settings):
    place, why, what_to_do = looked_for(settings)
    if not place:
        stop(f'{why} No backup was made. {what_to_do}')
    return place


def place_or_beside(settings):
    """Where the state before a restore or an update is saved: in the backup place, or beside the
    workspace, with the reason, when there is none that can be used."""
    place, why, _ = looked_for(settings)
    return place or WORKSPACE.parent, why


def write_archive(path, about, files):
    """Writes the backup, each file and the history fingerprinted as they go in, and the list last."""
    contents = {}
    with open(path, 'wb') as written:
        with zipfile.ZipFile(written, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                try:
                    with open(WORKSPACE / name, 'rb') as source, archive.open(f'files/{name}', 'w', force_zip64=True) as target:
                        contents[f'files/{name}'] = {'sha256': copied(source, target), 'modified': int(os.fstat(source.fileno()).st_mtime)}
                except PermissionError:
                    stop(f'{name} cannot be read: another program holds it. Close it there, then run this again. '
                         'No backup was made, and the ones already there are as they were.')
            if about['history']:
                with archive.open(HISTORY, 'w', force_zip64=True) as target:
                    with subprocess.Popen(['git', '-C', str(WORKSPACE), 'bundle', 'create', '-q', '-', *REFS], stdout=subprocess.PIPE) as bundle:
                        contents[HISTORY] = {'sha256': copied(bundle.stdout, target)}
                if bundle.returncode:
                    stop('git could not copy the history of the workspace. No backup was made.')
            archive.writestr(LIST, json.dumps({**about, 'contents': contents}, ensure_ascii=False, indent=2))
        written.flush()
        os.fsync(written.fileno())
    return contents


def read_back(path, contents):
    """Reads the backup again from the place: every file it lists, whole, and no other."""
    def sha256(archive, name):
        # Closed whatever happens: Windows would keep the file, which could then not be removed.
        with archive.open(name) as file:
            return hashlib.file_digest(file, 'sha256').hexdigest()

    with zipfile.ZipFile(path) as archive:
        if (sorted(archive.namelist()) != sorted([*contents, LIST]) or json.loads(archive.read(LIST))['contents'] != contents
                or any(sha256(archive, name) != entry['sha256'] for name, entry in contents.items())):
            raise zipfile.BadZipFile('what was read back is not what was written')


def sort_out(place, own, today):
    """Deletes the backups of this workspace that are no longer kept, told by their names alone, so that
    a cloud folder downloads none of them. Any other file, one named nearly so included, is not touched."""
    found, killed = {}, []
    for entry in os.scandir(place):
        named = backup_names.NAME.fullmatch(entry.name.removesuffix('.partial'))
        of_a_day = named and named['workspace'] == own and not named['to'] and not named['version'] and is_iso_date(named['day'])
        if of_a_day and entry.is_file(follow_symlinks=False):
            if entry.name.endswith('.partial'):
                # What a run that was killed left: no other run writes one under the operation lock.
                killed.append(entry.path)
            else:
                found[date.fromisoformat(named['day'])] = entry.path
    last_of_month = {(day.year, day.month): day for day in sorted(found)}
    # The latest is always among the last 14 days, as the one just made is today's.
    kept = [day for day in found if day > today - timedelta(14)]
    kept += [day for (year, month), day in last_of_month.items() if (today.year - year) * 12 + today.month - month <= 12]
    old = [path for day, path in found.items() if day not in kept]
    for path in old + killed:
        os.remove(path)
    return len(old)


def workspace_files(exported):
    """What a backup of the workspace holds: its files, how many exported messages it leaves out, and
    the links and folders with a history of their own, whose content it leaves out."""
    files, messages, left_out = [], 0, []
    installed = installed_test()
    for name in zero_ended('ls-files', '-z', '--cached', '--others', '--exclude-standard'):
        path = WORKSPACE / name
        if exported(name.rstrip('/')):
            messages += 1
        elif installed(name):
            continue
        elif path.is_symlink() or path.is_dir():
            left_out.append(name.rstrip('/'))
        elif path.exists():
            files.append(name)
    return files, messages, left_out


def save(r, place, name_of):
    """Makes one backup of the workspace in the place, under the name that name_of gives for its
    identifier: whole, read back, or absent. Gives its path, its list and how many exported messages it
    leaves out."""
    exported, untold = exported_test(r.connections), untold_test(r.today)
    own = identifier()
    files, messages, left_out = workspace_files(exported)
    if any(map(untold, files)):
        files, left_out = [name for name in files if not untold(name)], [*left_out, MESSAGES]
    version = WORKSPACE / 'tools' / 'kit-version.txt'
    about = {'format': FORMAT, 'workspace': own, 'made_at': r.now, 'kit': version.read_text(encoding='utf-8').strip() if version.exists() else '',
             'commit': git('rev-parse', 'HEAD')[0], 'branch': ''.join(git('branch', '--show-current')),
             'changes': int(git('rev-list', '--count', 'HEAD')[0]), 'history': not any(exported(name) or untold(name) for name in history_files()), 'left_out': left_out,
             'message_folders': remembered()}
    final = place / name_of(own)
    partial = place / f'{final.name}.partial'
    try:
        contents = write_archive(partial, about, files)
        read_back(partial, contents)
        put_in_place(partial, final)
    except (OSError, zipfile.BadZipFile, zlib.error) as error:
        stop(f'The backup could not be written: {error}. No backup was made, and the ones already there are as they were.')
    finally:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass  # The next backup clears it.
    return final, {**about, 'contents': contents}, messages


def settle(whose, folder, connections):
    """Keeps what the PO said of a folder of the workspace."""
    path, root = Path(os.path.abspath(WORKSPACE / folder.strip().replace('\\', '/'))), Path(os.path.abspath(WORKSPACE))
    if root not in path.parents:
        stop(f"'{folder}' is no folder of this workspace. Give it from the workspace, as \"exports/mail\". Nothing was done.")
    named, here = path.relative_to(root).as_posix(), spellings(path)
    if not path.exists() and not any(within([written(WORKSPACE / name)], here) for name in history_files()):
        stop(f"There is no folder '{folder}' in this workspace. Give its name as it is there. Nothing was done.")
    if whose == 'exported' and any(within(spellings(WORKSPACE / name), here) for name in own_folders()):
        stop(f"'{folder}' holds the workspace's own files: exported messages need a folder of their own. Nothing was done.")
    held = remembered()
    look_at([*held['folders'], *(one for _, one in message_folders(connections))])
    for source, one in message_folders(connections):
        if whose == 'own' and here & folder_spellings(one):
            stop(f"connections.json names '{one}' for {source}, so what it holds is left out as exported messages. When these are the PO's own files, correct "
                 'connections.json first, then run this again. Nothing was done.')
    own = [one for one in held['own'] if not here & spellings(WORKSPACE / one)]
    if whose == 'own':
        keep_folders({**held, 'own': [*own, named]})
        say(f"The answer is kept: '{named}' holds the PO's own files.")
        return
    said, known = [spellings(WORKSPACE / one) for one in held['own']], [folder_spellings(one) for one in held['folders']]
    was_own = nearest(here, said) < math.inf and nearest(here, said) <= nearest(here, known)
    keep_folders({**held, 'own': own, 'folders': [*held['folders'], named]})
    say(f"The answer is kept: '{named}' holds exported messages.")
    if was_own:
        say(f"The backups of earlier days still hold whatever '{named}' held when it was said to be the PO's own. Tell the PO, who alone may delete them.")
    inside = [one for one in own if within(spellings(WORKSPACE / one), here)]
    if inside:
        say(f'{", ".join(inside)} stays in the backups: the PO said that it holds their own files. When it holds messages too, say so of it.')


def drop_answers(connections):
    """Forgets that a folder holds the PO's own files once the connections name it: messages come in it from then
    on, and stay there when the source is read another way."""
    held, named = remembered(), [folder for _, folder in message_folders(connections)]
    look_at([*held['folders'], *named], held['places'])
    named = [folder_spellings(folder) for folder in named]
    own = [one for one in held['own'] if not any(spellings(WORKSPACE / one) & folder for folder in named)]
    if own != held['own']:
        keep_folders({**held, 'own': own})


def run(r):
    if r.arguments:
        if len(r.arguments) != 2 or r.arguments[0] not in ('own', 'exported'):
            stop('backup takes no argument, or own or exported and a folder of the workspace. Nothing was done.')
        settle(*r.arguments, r.connections)
    try:
        drop_answers(r.connections)
        make_backup(r)
    except Exception as error:
        # No place set is no failure: the PO has yet to choose one, or wants none.
        if text_of(field(r.settings, 'backup_folder')).strip():
            record_backup(r.now, ' '.join(error.lines) if isinstance(error, Stop) else str(error) or type(error).__name__,
                          getattr(error, 'asks_about', None))
        raise
    record_backup(r.now)


def make_backup(r):
    place = backup_place(r.settings)
    final, about, messages = save(r, place, lambda own: backup_names.of_the_day(own, r.today))
    say(f'Backup made: {final}')
    say(f'It holds {sum(name != HISTORY for name in about["contents"])} file(s) of the workspace'
        + (f' and its history, {about["changes"]} change(s).' if about['history'] else '.'))
    if messages:
        say(f"Left out: {messages} file(s) of the exported mail, chat messages and tickets, which are other people's.")
    if not about['history']:
        say('The history is left out too: exported or copied messages were saved in it. The backup holds the workspace as it is now, not how it came there.')
    for name in about['left_out']:
        if name == MESSAGES:
            told = told_of_the_copies(WORKSPACE)
            say(f'Left out until {"tomorrow, as the PO was told today" if told else "the PO has been told that backups hold them"}: '
                f'the messages copied in {MESSAGES}, which stay in this workspace.'
                + ('' if told else ' Tell the PO so. When they are here with you, run installquestions, which gives the words that tell them; '
                   'the next daily does it otherwise.'))
            continue
        say(f'Left out: {name}, a link or a folder with a history of its own. Its content is not in the backup.')
    try:
        deleted = sort_out(place, about['workspace'], parse_day(r.today))
        if deleted:
            say(f'{deleted} older backup(s) of this workspace deleted, past the days and months kept.')
    except OSError as error:
        say(f'The older backups could not all be sorted out: {error}. The next backup tries again.')
