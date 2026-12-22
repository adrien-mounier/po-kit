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
                   paths whose content is not in it, being a link or a folder with a history of its own;
                   message_folders, what the kit remembers of the folders of exported messages

What the folders named in connections.json hold is left out, those of the notes and the calendar aside:
the mail, the chat messages and the tickets exported there are other people's. A folder it named once,
in an earlier commit or when a command of the launcher ran, counts too, and so does one named by a full
path before the workspace moved. The kit never guesses: when a folder named is not in the workspace, as far
as it knows, and one of the workspace has its name, it makes no backup until the PO said whose files that
one holds, once. When any commit of the history holds an exported file, the history is left out.

What the installer put in a skills folder inside the workspace is left out: another computer has its own.

The file is written beside its final name, read back and checked, then put in place in one move. Only
then are the older ones sorted out: kept are those of the last 14 days, the last of each month until it
is 12 months old, and always the latest.

The launcher runs it too, after each verified save and each writing of the day page. When the last good
backup was made, and why one failed, is kept in state/backup-status.json.
"""
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
import uuid
import zipfile
import zlib

import backup_names
from machine import RECORD, put_in_place, read_record, skills_folder
from register import (MESSAGE_FOLDERS, WORKSPACE, Stop, field, folders_remembered, git, is_iso_date, keep_folders, message_folders, parse_day, read_json,
                      record_backup, say, stop, text_of, write_json)

FORMAT = 1
LIST = 'backup.json'
HISTORY = 'history.bundle'
# The history a backup holds: the last commit, every branch and every tag.
REFS = ('HEAD', '--branches', '--tags')
# Where a workspace keeps its own files: a folder that holds one of them is no folder of messages.
OWN_FOLDERS = ('register', 'inbox', 'state', 'views', 'tools')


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


def spellings(path):
    """The ways a path is known: as it is written, and where its links lead. Compared whatever its
    case, its slashes and the way its accents are stored."""
    return {unicodedata.normalize('NFC', os.path.abspath(found)).replace('\\', '/').casefold().rstrip('/')
            for found in (path, os.path.realpath(path))}


def within(paths, folder):
    return any(path == outer or path.startswith(outer + '/') for path in paths for outer in folder)


def folder_spellings(folder):
    """The spellings of a folder as the connections name it."""
    return spellings(os.path.join(WORKSPACE, folder.strip().replace('\\', '/')))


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
    tails = {path[len(outer):] for place in places for path in spellings(os.path.join(place, folder.strip().replace('\\', '/')))
             for outer in spellings(place) if path.startswith(outer + '/')}
    return [{here + tail for here in spellings(WORKSPACE)} for tail in sorted(tails)]


def in_doubt(folder, places, settled):
    """The folders of this workspace that may be one named elsewhere: they have its name, hold a file or did in
    the history, and nothing says whose. settled are the folders that something was said of."""
    if within(folder_spellings(folder), spellings(WORKSPACE)) or now_at(folder, places):
        return []
    path, found, once = Path(os.path.abspath(WORKSPACE / folder.strip().replace('\\', '/'))), [], None
    for outer in reversed(path.parents):
        tail = path.relative_to(outer).as_posix()
        here = spellings(WORKSPACE / tail)
        if any(within(here, folder) for folder in settled) or any(within(spellings(WORKSPACE / name), here) for name in OWN_FOLDERS):
            continue
        if once is None:
            once = [spellings(WORKSPACE / name) for name in history_files()]
        if any(file.is_file() for file in (WORKSPACE / tail).rglob('*')) or any(within(file, here) for file in once):
            found.append(tail)
    return found


def exported_test(connections, *others):
    """The test that says whether a path of the workspace, there now or once, is an exported message.
    others are connections of another time, as those of a backup, which count as an earlier commit's."""
    own_files = [spellings(WORKSPACE / name) for name in OWN_FOLDERS]
    folders = []
    for source, named in message_folders(connections):
        folder = folder_spellings(named)
        if any(within(own, folder) for own in own_files):
            stop(f"connections.json says {source} is read from the folder '{named}', which holds the workspace's own files: exported messages "
                 'could not be told from them, nor left out. No backup was made. Give the exported files a folder of their own.')
        folders.append(folder)
    # What was named once: a source since read another way leaves its files behind. The launcher keeps the
    # folders it saw; an earlier commit, in the history or in one a restore set aside, may name others.
    held = remembered()
    earlier, places, own = held['folders'], held['places'], [spellings(WORKSPACE / folder) for folder in held['own']]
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
    # ponytail: one that held the workspace's own files, a slip since corrected, tells nothing apart and is passed over.
    folders += [folder for named in earlier for folder in [folder_spellings(named), *now_at(named, places)]
                if not any(within(one, folder) for one in own_files) and not any(folder & one for one in own)]
    for named in earlier:
        for tail in in_doubt(named, places, [*folders, *own]):
            stop(f"The kit cannot tell whose files the folder '{tail}' of this workspace holds: it has the name of '{named}', which connections.json gives, "
                 "or once gave, for exported mail, chat messages or tickets. No backup was made, and the ones already there are as they were. Ask the PO, "
                 f'then run: backup own "{tail}" when they are the PO\'s own files, or: backup exported "{tail}" when they are these messages, which no '
                 'backup holds. The answer is kept.')
    return under(folders)


def under(folders):
    """The test that says whether a path of the workspace is one of these, each given by its spellings, or in one."""
    parents = {}

    def is_under(name):
        parent, _, last = name.rpartition('/')
        if parent not in parents:
            parents[parent] = spellings(WORKSPACE / parent)
        last = unicodedata.normalize('NFC', last).casefold()
        paths = {f'{path}/{last}' for path in parents[parent]}
        return any(within(paths, folder) for folder in folders)
    return is_under


def installed_test():
    """The test that says whether a path of the workspace is what the installer put in the skills folder, when
    that is in the workspace: the routines and the installation record are this machine's, in no backup."""
    # The workspace's .git/info/exclude names them too; a file saved in the history before it did is still listed.
    skills = skills_folder(WORKSPACE)
    record = read_record(skills) if skills else None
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
    exported = exported_test(r.connections)
    own = identifier()
    files, messages, left_out = workspace_files(exported)
    version = WORKSPACE / 'tools' / 'kit-version.txt'
    about = {'format': FORMAT, 'workspace': own, 'made_at': r.now, 'kit': version.read_text(encoding='utf-8').strip() if version.exists() else '',
             'commit': git('rev-parse', 'HEAD')[0], 'branch': ''.join(git('branch', '--show-current')),
             'changes': int(git('rev-list', '--count', 'HEAD')[0]), 'history': not any(map(exported, history_files())), 'left_out': left_out,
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


def settle(whose, folder):
    """Keeps what the PO said of a folder of the workspace."""
    path, root = Path(os.path.abspath(WORKSPACE / folder.strip().replace('\\', '/'))), Path(os.path.abspath(WORKSPACE))
    if root not in path.parents:
        stop(f"'{folder}' is no folder of this workspace. Give it from the workspace, as \"exports/mail\". Nothing was done.")
    named, here = path.relative_to(root), spellings(path)
    if whose == 'exported' and any(within(spellings(WORKSPACE / name), here) for name in OWN_FOLDERS):
        stop(f"'{folder}' holds the workspace's own files: exported messages need a folder of their own. Nothing was done.")
    held = remembered()
    own = [one for one in held['own'] if not here & spellings(WORKSPACE / one)]
    if whose == 'own':
        keep_folders({**held, 'own': [*own, named.as_posix()]})
    else:
        keep_folders({**held, 'own': own, 'folders': [*held['folders'], named.as_posix()]})


def run(r):
    if r.arguments:
        if len(r.arguments) != 2 or r.arguments[0] not in ('own', 'exported'):
            stop('backup takes no argument, or own or exported and a folder of the workspace. Nothing was done.')
        settle(*r.arguments)
    try:
        make_backup(r)
    except Exception as error:
        # No place set is no failure: the PO has yet to choose one, or wants none.
        if text_of(field(r.settings, 'backup_folder')).strip():
            record_backup(r.now, ' '.join(error.lines) if isinstance(error, Stop) else str(error) or type(error).__name__)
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
        say('The history is left out too: a file of these exports was saved in it. The backup holds the workspace as it is now, not how it came there.')
    for name in about['left_out']:
        say(f'Left out: {name}, a link or a folder with a history of its own. Its content is not in the backup.')
    try:
        deleted = sort_out(place, about['workspace'], parse_day(r.today))
        if deleted:
            say(f'{deleted} older backup(s) of this workspace deleted, past the days and months kept.')
    except OSError as error:
        say(f'The older backups could not all be sorted out: {error}. The next backup tries again.')
