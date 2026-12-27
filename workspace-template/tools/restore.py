"""Rebuilds the workspace of a backup aside, for the launcher's command restore, and, run from a clone of
the kit, brings a workspace back on a computer that has none:

    uv run --no-project --python 3.12 python <kit>/workspace-template/tools/restore.py -Workspace <folder> -SkillsFolder <folder> <place>
    ... <backup>                 says what comes back, and writes nothing
    ... <backup> <fingerprint>   brings it back, with the fingerprint that the line above printed

  -Workspace, -SkillsFolder   as for the installer; the workspace is a new or empty folder
  <place>                     the folder that holds the backups: they are listed with their dates
  <backup>                    one of them, by its full path

A backup is a file from outside. Each of its files must be the one its list gives, by its fingerprint,
and lie in its own folder. Nothing it holds is run: its history comes in without hooks nor settings, and
the kit's tools replace those it carries before any is started. It is rebuilt in a folder of its own,
brought to the present kit by the installer and its migration, and must pass the register's check; only
then does it become the workspace. Standard library only.
"""
import argparse
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import unicodedata
import zipfile
import zlib

sys.dont_write_bytecode = True
from backup_names import NAME
import booked
from cloud_folders import synced_by
from machine import NOTHING_RUN, git, is_in, put_in_place, remove
import migration
from register import (Stop, crashed, field, is_iso_date, is_number, json_text, keep_folders, load_command, print_utf8, read_json, read_timestamp, say, stop, workspace_moment,
                      write_host, write_text)

backup = load_command('backup')
COPIES_MISSING = f'This backup does not hold the messages copied in {backup.MESSAGES}: backups hold them only from the day after the PO is told so.'
KIT = Path(os.path.abspath(__file__)).parents[2]
# The file that marks the folder where a workspace is rebuilt on a new computer: only such a folder is removed.
MADE_HERE = 'made-by-po-kit-restore.txt'


def in_words(day, time=''):
    """A day, and a time of four digits or more, as the PO reads them."""
    day = date.fromisoformat(day)
    return f'{day:%A} {day.day} {day:%B} {day.year}' + (f', {time[:2]}:{time[2:4]}' if time else '')


def many(number, one):
    return f'{number} {one}' + ('' if number == 1 else 's')


def refs_of(folder):
    """Every branch and tag of a history, with what it points to."""
    return dict(line.split(' ') for line in git(folder, 'for-each-ref', '--format=%(refname) %(objectname)', 'refs/heads', 'refs/tags').splitlines())


def head_of(folder):
    """The branch the history is on, as refs/heads/main, or its commit when it is on none."""
    return git(folder, 'symbolic-ref', '-q', 'HEAD', check=False) or git(folder, 'rev-parse', 'HEAD')


def set_head(folder, head):
    """Puts the history on a branch or a commit."""
    git(folder, *(('symbolic-ref', 'HEAD', head) if head.startswith('refs/') else ('update-ref', '--no-deref', 'HEAD', head)))


def knows(folder, commit):
    return git(folder, 'cat-file', '-e', f'{commit}^{{commit}}', check=False) is not None


# --- The backup, a file from outside --------------------------------------------------------------

def listed(folder):
    """The backups of a folder, told by their names alone, so that a cloud folder downloads none, the latest first."""
    found = [(match, Path(entry.path)) for entry in os.scandir(folder) if (match := NAME.fullmatch(entry.name)) and entry.is_file()
             and is_iso_date(match['day']) and is_iso_date(match['to'] or match['day'])]
    return sorted(found, key=lambda copy: (copy[0]['day'], copy[0]['time'] or '~'), reverse=True)


def line_of(match, path):
    before = (f', before the restore of {in_words(match["to"], match["at"])}' if match['to'] else
              f', before the update to version {match["version"]}' if match['version'] else '')
    return f'- {in_words(match["day"], match["time"] or "")}{before}: {path.name}'


def leaves_its_folder(name):
    """Whether a path of a backup leads out of the folder it is written in, or into a history, whose hooks
    and settings git would run; on Windows, also a name that is no file's there, as a drive or a device."""
    for part in name.split('/'):
        # Windows drops the dots and spaces that end a name, and a Mac the characters that do not show.
        plain = ''.join(c for c in part if unicodedata.category(c) != 'Cf').rstrip('. ').casefold()
        if not plain or plain == '.git' or re.fullmatch(r'git~[0-9]+', plain) or '\\' in part:
            return True
        if os.name == 'nt' and (part[-1] in '. ' or re.search(r'[\x00-\x1f<>:"|?*]', part) or PureWindowsPath(part).is_reserved()):
            return True
    return False


class Backup:
    """A backup read whole and found sound, or refused. about is its list, and fingerprint that of the
    list, which holds the fingerprint of everything else; files are the workspace's, each with its entry."""
    def __init__(self, path):
        self.path = Path(path)
        try:
            with zipfile.ZipFile(self.path) as archive:
                data = archive.read(backup.LIST)
                self.about = about = json.loads(data)
                if is_number(about['format']) and about['format'] > backup.FORMAT:
                    stop(f'This backup was made by a newer version of the kit than this one: {self.path}. Nothing was changed. '
                         'Update the kit, then restore it.')
                self.fingerprint = hashlib.sha256(data).hexdigest()
                self.contents = {name: entry['sha256'] for name, entry in about['contents'].items()}
                self.files = {name.removeprefix('files/'): name for name in self.contents if name.startswith('files/')}
                self.moment = read_timestamp(about['made_at'])
                entries = archive.infolist()
                if (about['format'] != backup.FORMAT or not self.moment or not isinstance(about['history'], bool)
                        or not isinstance(about['branch'], str) or type(about['changes']) is not int
                        or not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', about['commit'])
                        or sorted(entry.filename for entry in entries) != sorted([*self.contents, backup.LIST])
                        or set(self.contents) != {*self.files.values(), *([backup.HISTORY] if about['history'] else [])}):
                    raise ValueError('its files are not those of its list')
                for name in self.files:
                    if leaves_its_folder(name):
                        raise ValueError(f'the path of one of its files leaves its folder, or has no place in a workspace: {name}')
                for entry in entries:
                    if stat.S_ISLNK(entry.external_attr >> 16):
                        raise ValueError(f'it holds a link, {entry.filename}')
                    if entry.filename != backup.LIST and self.sha256(archive, entry.filename) != self.contents[entry.filename]:
                        raise ValueError(f'{entry.filename} is not as it was saved')
                self.connections = self.read(archive, 'connections.json')
                self.message_folders = {name: [str(folder) for folder in folders] for name, folders in about.get('message_folders', {'folders': []}).items()
                                        if name in ('folders', 'places', 'own')}
        # A file that is no backup, or was cut or changed, fails in many ways: each is a refusal.
        except (OSError, zipfile.BadZipFile, zlib.error, EOFError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
            stop(f'This backup cannot be used, {self.path}: {error}. Nothing was changed. Choose another one.')

    @staticmethod
    def sha256(archive, name):
        with archive.open(name) as file:
            return hashlib.file_digest(file, 'sha256').hexdigest()

    def read(self, archive, name):
        return json.loads(archive.read(self.files[name]).decode('utf-8-sig')) if name in self.files else None

    def when(self, settings=None):
        """When it was made, in words, in the PO's time zone when their settings are given."""
        at = workspace_moment(settings, self.moment).at if settings else self.moment.at
        return in_words(f'{at:%Y-%m-%d}', f'{at:%H%M}')

    @property
    def undoes(self):
        """Whether it was made before a restore or an update: it gives back what was there, even what the check refuses."""
        named = NAME.fullmatch(self.path.name)
        return bool(named and (named['to'] or named['version']))


# --- The workspace of a backup, rebuilt aside -----------------------------------------------------

def rebuilt(copy, stage, kit, now, present=None):
    """Rebuilds the workspace of a backup in the folder stage, at the present kit, and gives its folder,
    with what the register's check said when it did not pass, for a backup that undoes a restore: any
    other is then refused. present is the workspace it will replace: its git settings, which say who
    saves, are this machine's, and its history stands for that of a backup that holds none."""
    try:
        new = unpacked(copy, stage, present)
        at_present_format(new)
    except (OSError, ValueError, zipfile.BadZipFile, zlib.error) as error:
        stop(f'The workspace of this backup could not be rebuilt: {error}. Nothing was changed.')
    installed = start(kit / 'workspace-template' / 'tools' / 'install.py', '-Workspace', new, '-SkillsFolder', stage / 'skills')
    if installed.returncode:
        stop('The workspace of this backup could not be brought to the present kit. Nothing was changed. The installer said:', *lines_of(installed))

    # What a history followed before the kit's .gitignore named it, as the names a search found, does not come back.
    git(new, 'clean', '-q', '-f', '-d', '-X', '--', 'state')

    # The check writes its report, a view: the backup's own stays.
    report = new / 'views' / 'check-report.md'
    before = report.read_bytes() if report.exists() else None
    checked = start(new / 'tools' / 'register.py', 'check', '-Now', now)
    if before is not None:
        report.write_bytes(before)
    else:
        report.unlink(missing_ok=True)
    if checked.returncode and not copy.undoes:
        stop("The register of this backup does not pass the kit's check. Nothing was changed. Choose another backup. The check said:", *lines_of(checked))
    # The calendar and the tracker went on without these lists of what the agent did there: bookings then writes nothing for the plan
    # that comes back, and no yes the PO gave before to an invitation or to a change to the tracker holds any more.
    connections = read_json(new / 'connections.json')
    for name, source in (('bookings', 'calendar'), ('invitations', 'calendar'), ('backlog-log', 'tracker')):
        if field(field(connections, source), 'mode') in ('connector', 'folder') or name != 'bookings' and booked.kept(new, name):
            write_text(new / 'state' / f'{name}.json', json_text({**booked.kept(new, name), 'restored_at': now}) + '\n')
    keep_the_word_on_the_calendar(new, present)
    return new, lines_of(checked) if checked.returncode else []


def keep_the_word_on_the_calendar(new, present):
    """A yes to write in the calendar never comes back with a backup: what the PO last said holds, that of the workspace replaced. On a
    new computer there is none, and they are asked again. A no stays a no."""
    connections, held = read_json(new / 'connections.json'), booked.kept(new)
    calendar, last, said = field(connections, 'calendar'), None, {}
    if field(calendar, 'mode') != 'connector':
        return
    if present:
        try:
            last, said = field(field(read_json(present / 'connections.json'), 'calendar'), 'writes'), booked.kept(present).get('permission', {})
        except (OSError, ValueError):
            pass  # The workspace it replaces is broken: they are asked again.
    before = held.get('permission', {})
    said = said or (before if before.get('answer') == 'no' else {})
    writes = last if isinstance(last, bool) else False if said.get('answer') == 'no' else None
    if writes != field(calendar, 'writes'):
        calendar.pop('writes', None)
        calendar.update({} if writes is None else {'writes': writes})
        write_text(new / 'connections.json', json_text(connections) + '\n')
    if said != before:
        write_text(new / 'state' / 'bookings.json', json_text({**held, 'permission': said}) + '\n')


def unpacked(copy, stage, present):
    new = stage / 'new'
    with zipfile.ZipFile(copy.path) as archive:
        for name, entry in copy.files.items():
            target = new / name
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                # Refused when it is there already: two names that this system takes for one file.
                with archive.open(entry) as source, open(target, 'xb') as written:
                    if backup.copied(source, written) != copy.contents[entry]:
                        raise OSError(f'{copy.path} changed while it was read')
            except FileNotFoundError:
                if os.name == 'nt' and len(str(target)) >= 248:
                    stop(f'The path of {name} is too long for Windows once the restore adds its own folder. Nothing was changed. '
                         'Move the workspace to a folder with a shorter path, run the installer on it there, then restore again.')
                raise
            modified = copy.about['contents'][entry].get('modified')
            if type(modified) is int:
                os.utime(target, (modified, modified))
        git(stage, 'init', '-q', 'new')
        if present:
            shutil.copyfile(present / '.git' / 'config', new / '.git' / 'config')
        else:
            keep_folders(copy.message_folders, new)
        git(new, 'config', 'core.autocrlf', 'false')
        if copy.about['history']:
            with archive.open(backup.HISTORY) as source, open(stage / backup.HISTORY, 'wb') as written:
                shutil.copyfileobj(source, written)

    commit, branch = copy.about['commit'], f'refs/heads/{copy.about["branch"]}'
    if copy.about['history']:
        git(new, '-c', 'fetch.fsckObjects=true', 'fetch', '-q', '--no-tags', '--update-head-ok', str(stage / backup.HISTORY),
            'HEAD', '+refs/heads/*:refs/heads/*', '+refs/tags/*:refs/tags/*')
        set_head(new, branch if refs_of(new).get(branch) == commit else commit)
        git(new, 'read-tree', 'HEAD')
    elif present and knows(present, commit):
        write_text(new / '.git' / 'objects' / 'info' / 'alternates', (present / '.git' / 'objects').as_posix() + '\n')
        named = git(new, 'check-ref-format', branch, check=False) is not None
        if named:
            git(new, 'update-ref', branch, commit)
        set_head(new, branch if named else commit)
        git(new, 'read-tree', 'HEAD')
    else:
        save(new, f'The workspace of the backup of {copy.about["made_at"][:10]}', '-A')
    return new


def at_present_format(new):
    """Refuses a workspace of a later format, and readies an earlier one for the migration, which moves
    saved files only. What the PO had not saved is saved, the register aside, whose unsaved change the
    migration refuses. An exported message the history holds is not in the backup: its absence is no change."""
    version = field(read_json(new / 'settings.json'), 'format_version')
    if is_number(version) and version > migration.FORMAT:
        stop('The workspace of this backup has the shape of a newer version of the kit than this one. Nothing was changed. '
             'Update the kit, then restore it.')
    if not is_number(version) or version < migration.FORMAT:
        save(new, 'What the backup held unsaved', '--ignore-removal', '--', '.', ':(exclude)register')


def save(new, message, *what):
    """Commits files of the workspace being rebuilt, in the kit's own name, when one changed."""
    git(new, 'add', *what)
    if git(new, 'diff', '--cached', '--quiet', check=False) is None:
        git(new, '-c', 'user.name=PO Kit', '-c', 'user.email=po-kit@localhost', 'commit', '-q', '-m', message)


def start(program, *args):
    return subprocess.run([sys.executable, '-B', str(program), *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding='utf-8', errors='replace', env=dict(os.environ, **NOTHING_RUN))


def lines_of(done):
    return [f'  {line}' for line in done.stdout.splitlines() if line.strip()]


def not_here(workspace):
    """What the settings and the connections of a workspace name and this computer has not: the backup
    place, and the folders of exported files; and that its calendar may hold something else than its plan."""
    connections = read_json(workspace / 'connections.json')
    named = [('The backup place', 'backup_folder in settings.json', field(read_json(workspace / 'settings.json'), 'backup_folder'))]
    named += [(f'The folder {source} is read from', 'connections.json', field(connection, 'folder'))
              for source, connection in (connections or {}).items() if field(connection, 'mode') == 'folder']
    return [f'{what} is not there: {folder}. Ask the PO where it is now. It is given in {where}.'
            for what, where, folder in named if isinstance(folder, str) and folder.strip()
            and not (workspace / folder.strip().replace('\\', '/')).is_dir()] + (
        ['Nothing in the calendar was changed. Read it again into the calendar snapshot, then run bookings: it says where it differs from the plan of that day.',
         'Tell the PO that the kit no longer knows the invitations sent since that backup: before one is made again, you look for it in their calendar, and they say yes again.']
        if field(field(connections, 'calendar'), 'mode') == 'connector' else []) + (
        ['Tell the PO that the kit no longer knows the changes to the tracker applied since that backup: before one is made again, you read in the tracker whether it is '
         'done, and they say yes again.']
        if field(field(connections, 'tracker'), 'mode') in ('connector', 'folder') else [])


# --- On a new computer ----------------------------------------------------------------------------

def bring_back(given):
    target, source = Path(os.path.abspath(given.Workspace)), Path(os.path.abspath(given.backup))
    if (target / 'tools' / 'po.py').exists():
        stop(f'{target} is a workspace already. Nothing was changed. To put it back as a backup holds it, use its own launcher:',
             f'  uv run --no-project --python 3.12 python "{target.as_posix()}/tools/po.py" restore "{source.as_posix()}"')
    if target.exists() and (not target.is_dir() or os.listdir(target)):
        stop(f'{target} holds files. Nothing was changed. Give a new or empty folder for the workspace.')
    if synced := synced_by(target):
        stop(f'{target} is in a folder synced to {synced[0]}: {synced[1]}. Nothing was changed. The synchronisation can damage the history of a workspace. '
             'Give a folder outside it for the workspace.')
    if is_in(target, KIT):
        stop(f"{target} is in the kit's own folder, {KIT}, which is deleted when the kit is removed. Nothing was changed. Give a folder outside it for the workspace.")
    if source.is_dir():
        found = listed(source)
        if not found:
            stop(f'No backup was found in {source}.')
        say(f'The backups in {source}, the latest first:', *(line_of(*copy) for copy in found),
            'To see what one gives back, give its full path in place of the folder.')
        return 0

    copy = Backup(source)
    fingerprint = hashlib.sha256(f'{copy.fingerprint} {target}'.encode('utf-8')).hexdigest()[:12]
    if not given.fingerprint:
        say(f'You get your workspace back as it was on {copy.when()}, in {target}.',
            f'{many(len(copy.files), "file")}' + (f', and the history: {many(copy.about["changes"], "change")}.' if copy.about['history'] else
                                                 '. The backup holds no history, in which exported or copied messages had been saved: it starts again from this backup.'),
            *([COPIES_MISSING] if backup.MESSAGES in copy.about.get('left_out', []) else []),
            'Nothing was written. Once the PO said yes, run the same command again with this fingerprint at its end:', f'  {fingerprint}')
        return 0
    if given.fingerprint.casefold() != fingerprint:
        stop('This is not the fingerprint of this backup and this folder. Nothing was changed. Run the command without it first, and show the PO what it says.')

    stage = target.with_name(f'{target.name}.po-kit-restore')
    if stage.exists():
        if not (stage / MADE_HERE).exists():
            stop(f'{stage} is in the way: the workspace is rebuilt there first, and the kit did not make it. Nothing was changed. Move it, then run this again.')
        remove(stage)
    stage.mkdir(parents=True)
    try:
        write_text(stage / MADE_HERE, 'A restore of the PO Kit rebuilds a workspace here, and removes this folder at its end.\n')
        new, failed = rebuilt(copy, stage, KIT, datetime.now().astimezone().replace(microsecond=0).isoformat())
        if target.exists():
            os.rmdir(target)
        put_in_place(new, target)
    finally:
        try:
            remove(stage)
        except OSError:
            pass  # The next restore clears it.
    installed = start(KIT / 'workspace-template' / 'tools' / 'install.py', '-Workspace', target, '-SkillsFolder', os.path.abspath(given.SkillsFolder))
    if installed.returncode:
        stop(f'The workspace is back, whole, in {target}, but its routines could not be installed. The installer said:', *lines_of(installed),
             'Correct the cause, then run the installer on this workspace. Do not restore again.')
    say(f'Your workspace is back as it was on {copy.when()}.', *lines_of(installed))
    if failed:
        say("Its register does not pass the kit's check, which said:", *failed)
    say(*not_here(target))
    return 0


def main():
    print_utf8()
    parser = argparse.ArgumentParser(description='Brings a workspace back from a backup, on a computer that has none.')
    parser.add_argument('-Workspace', required=True)
    parser.add_argument('-SkillsFolder', required=True)
    parser.add_argument('backup')
    parser.add_argument('fingerprint', nargs='?', default='')
    try:
        return bring_back(parser.parse_args())
    except Stop as stopped:
        write_host(*stopped.lines)
        return 1
    except Exception as error:
        return crashed(error)


if __name__ == '__main__':
    sys.exit(main())
