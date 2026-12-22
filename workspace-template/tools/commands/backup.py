"""backup: makes the backup of the day in the place the PO chose, or replaces it, and deletes the backups of
this workspace that are no longer kept.

    backup

The place is backup_folder in settings.json, a full path or one from the workspace; the command never
creates it. A backup is one file, po-kit-backup-<identifier of the workspace>-<day>.zip, the day being
the PO's. The identifier is in state/workspace-id.json, which the first backup writes. The file holds:

  files/...        the present state of every file the history tracks or would track
  history.bundle   the history, which git clones
  backup.json      what a restore reads: format, that of this list; workspace, the identifier; made_at;
                   kit, its version; commit and branch, the last commit; changes, how many commits the
                   history holds; history, whether it is in the file; contents, for each file its sha256
                   and, for one of the workspace, when it was last modified, in seconds; left_out, the
                   paths whose content is not in it, being a link or a folder with a history of its own

What the folders named in connections.json hold is left out, those of the notes and the calendar aside:
the mail, the chat messages and the tickets exported there are other people's. A folder it named in an
earlier commit counts too. When any commit of the history holds such a file, the history is left out.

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
import time
import unicodedata
import uuid
import zipfile
import zlib

from register import WORKSPACE, Stop, field, git, is_iso_date, parse_day, read_json, record_backup, say, stop, text_of, write_json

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


def message_folders(connections):
    """The folders that connections name for the mail, the chat messages and the tickets, whatever the
    mode of the source now, as (source, folder named, its spellings)."""
    found = []
    for source, connection in connections.items() if isinstance(connections, dict) else ():
        folder = field(connection, 'folder')
        if source.casefold() not in ('notes', 'calendar') and isinstance(folder, str) and folder.strip():
            found.append((source, folder, spellings(os.path.join(WORKSPACE, folder.strip().replace('\\', '/')))))
    return found


def exported_test(connections, *others):
    """The test that says whether a path of the workspace, there now or once, is an exported message.
    others are connections of another time, as those of a backup, which count as an earlier commit's."""
    own_files = [spellings(WORKSPACE / name) for name in OWN_FOLDERS]
    folders = []
    for source, named, folder in message_folders(connections):
        if any(within(own, folder) for own in own_files):
            stop(f"connections.json says {source} is read from the folder '{named}', which holds the workspace's own files: exported messages "
                 'could not be told from them, nor left out. No backup was made. Give the exported files a folder of their own.')
        folders.append(folder)
    # What an earlier commit named: a source since read another way leaves its files behind.
    others = list(others)
    for line in git('rev-list', '--objects', '--full-history', *REFS, '--', 'connections.json'):
        blob, _, path = line.partition(' ')
        if path != 'connections.json':
            continue
        try:
            others.append(json.loads('\n'.join(git('cat-file', 'blob', blob)).lstrip('\ufeff')))
        except ValueError:
            continue
    for earlier in others:
        # ponytail: one that held the workspace's own files, a slip since corrected, tells nothing apart and is passed over.
        folders += [folder for _, _, folder in message_folders(earlier) if not any(within(own, folder) for own in own_files)]
    parents = {}

    def exported(name):
        parent, _, last = name.rpartition('/')
        if parent not in parents:
            parents[parent] = spellings(WORKSPACE / parent)
        last = unicodedata.normalize('NFC', last).casefold()
        paths = {f'{path}/{last}' for path in parents[parent]}
        return any(within(paths, folder) for folder in folders)
    return exported


def history_files():
    """Every file that any commit of the history ever held."""
    return zero_ended('-c', 'log.showRoot=true', '-c', 'log.diffMerges=separate', 'log', '-z', '--format=', '--name-only', '--no-renames',
                      '-m', '--diff-filter=A', *REFS)


def backup_place(settings):
    """The folder the PO chose. It is never created: one that is not there is a disk unplugged, a share
    or a cloud folder that is away, and a folder made in its stead would look like a backup."""
    given = field(settings, 'backup_folder')
    if not isinstance(given, str) or not given.strip():
        stop('No backup place is set. No backup was made. Ask the PO for a folder and write it as backup_folder in settings.json.')
    place = Path(os.path.abspath(os.path.join(WORKSPACE, given.strip().replace('\\', '/'))))
    if within(spellings(place), spellings(WORKSPACE)):
        stop(f'The backup place, {place}, is in the workspace itself, and would be lost with it. No backup was made. '
             'Ask the PO for a folder elsewhere and write it as backup_folder in settings.json.')
    if not place.is_dir():
        stop(f'The backup place cannot be reached: {place} is not there, or is no folder. No backup was made. The kit does not create it. '
             'It is backup_folder in settings.json.')
    return place


def write_archive(path, about, files):
    """Writes the backup, each file and the history fingerprinted as they go in, and the list last."""
    contents = {}
    with open(path, 'wb') as written:
        with zipfile.ZipFile(written, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                with open(WORKSPACE / name, 'rb') as source, archive.open(f'files/{name}', 'w', force_zip64=True) as target:
                    contents[f'files/{name}'] = {'sha256': copied(source, target), 'modified': int(os.fstat(source.fileno()).st_mtime)}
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
    with zipfile.ZipFile(path) as archive:
        if (sorted(archive.namelist()) != sorted([*contents, LIST]) or json.loads(archive.read(LIST))['contents'] != contents
                or any(hashlib.file_digest(archive.open(name), 'sha256').hexdigest() != entry['sha256'] for name, entry in contents.items())):
            raise zipfile.BadZipFile('what was read back is not what was written')


def put_in_place(partial, final):
    """One move. A cloud folder's own program, or an antivirus, may hold a new file for a moment."""
    for left in range(9, -1, -1):
        try:
            return os.replace(partial, final)
        except PermissionError:
            if not left:
                raise
            time.sleep(0.3)


def sort_out(place, own, today):
    """Deletes the backups of this workspace that are no longer kept, told by their names alone, so that
    a cloud folder downloads none of them. Any other file, one named nearly so included, is not touched."""
    found, killed = {}, []
    for entry in os.scandir(place):
        named = re.fullmatch(f'po-kit-backup-{own}-([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})\\.zip(\\.partial)?', entry.name)
        if named and is_iso_date(named[1]) and entry.is_file(follow_symlinks=False):
            if named[2]:
                # What a run that was killed left: no other run writes one under the operation lock.
                killed.append(entry.path)
            else:
                found[date.fromisoformat(named[1])] = entry.path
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
    for name in zero_ended('ls-files', '-z', '--cached', '--others', '--exclude-standard'):
        path = WORKSPACE / name
        if exported(name.rstrip('/')):
            messages += 1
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
             'changes': int(git('rev-list', '--count', 'HEAD')[0]), 'history': not any(map(exported, history_files())), 'left_out': left_out}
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


def run(r):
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
    final, about, messages = save(r, place, lambda own: f'po-kit-backup-{own}-{r.today}.zip')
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
