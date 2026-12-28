"""restore: puts the workspace back as one of its backups holds it, after the PO's yes.

    restore                          lists the backups, the latest first
    restore <backup>                 says what the PO goes back to and what is lost, and writes nothing;
                                     the backup is a name of the list, or a full path
    restore <backup> <fingerprint>   restores it, with the fingerprint that the preview printed: refused
                                     when the workspace or the backup changed since

The workspace of the backup is rebuilt aside, in .git/po-kit-restore, brought to the present kit and
checked (tools/restore.py). The present state is then saved as a backup of its own kind, which the days
kept never count, in the backup place or beside the workspace. Only then are the files that differ
replaced, one move each, then the branches and tags, in one move; the history they leave stays in the
workspace, under refs/po-kit/before-restore. What a backup leaves out, as exported messages, copied ones
while the PO was not told that backups hold them, and what .gitignore names, stays as it is.

Before the first file is replaced, every file to replace is copied beside the rebuilt workspace, and
journal.json there says what to put back: a failure puts it back at once. A run that was killed leaves the
journal: any other command is then refused (tools/operation_lock.py), and the next restore puts the
workspace back and says so. Deleting the journal is what makes a restore done.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import unicodedata

import backup_names
from backup_names import NAME
from machine import git, installation, is_link, put_in_place, remove
from operation_lock import JOURNAL, follow_parent
from register import WORKSPACE, Stop, field, given_path, read_json, say, stop, write_text
import restore
from restore import backup, head_of, many, refs_of, set_head
import waiting

GIT = WORKSPACE / '.git'
STAGE = (WORKSPACE / JOURNAL).parent
IDENTIFIER = 'state/workspace-id.json'
# Where the history that a restore left is kept, by its day and time, those of the backup made before it.
ASIDE = 'refs/po-kit/before-restore/'
# The page that morning writes again: a change to it alone is no work of the PO's.
DAY_PAGE = 'views/morning.html'
STILL_HALFWAY = ('Everything needed to put it back is kept in .git/po-kit-restore: delete nothing there. Correct the cause, as a file open in another '
                 'program, then run restore again: it goes on putting the workspace back.')


def sha256(path):
    with open(path, 'rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def same_name(name):
    """A key that two names share when Windows or a Mac takes them for one file."""
    return unicodedata.normalize('NFC', name).casefold()


# --- The backups ----------------------------------------------------------------------------------

def places(r):
    """The folders that hold backups: the PO's place, when it can be reached, and the folder beside the
    workspace, where a restore saves the present state when there is no such place."""
    return list(dict.fromkeys([backup.place_or_beside(r.settings)[0], WORKSPACE.parent]))


def show_list(r):
    looked = places(r)
    given = field(r.settings, 'backup_folder')
    if given and backup.place_or_beside(r.settings)[1]:
        say(f'The backup place cannot be used: {given}. It is backup_folder in settings.json.')
    elif not given:
        say('No backup place is set. It is backup_folder in settings.json.')
    found = [copy for folder in looked for copy in restore.listed(folder)]
    own = field(read_json(WORKSPACE / IDENTIFIER), 'id') if (WORKSPACE / IDENTIFIER).exists() else None
    for heading, copies in (('The backups of this workspace, the latest first:', [copy for copy in found if copy[0]['workspace'] == own]),
                            ('Backups of another workspace:', [copy for copy in found if copy[0]['workspace'] != own])):
        if copies:
            say(heading, *(restore.line_of(*copy) for copy in copies))
    say('To see what one gives back and what is lost: restore <backup>' if found else
        f'No backup was found in {" nor in ".join(map(str, looked))}. One kept elsewhere is given by its full path: restore <backup>')


def chosen(r, given):
    for path in [*(folder / given for folder in places(r)), Path(given_path(str(WORKSPACE), given))]:
        if path.is_file():
            return restore.Backup(path)
    stop(f'There is no backup {given}. Nothing was changed. Run restore alone for the list.')


# --- The present state ----------------------------------------------------------------------------

class Present:
    """The workspace as it stands: files, those a restore replaces, each with its fingerprint; its history;
    and fingerprint, that of all this and of the backup to restore."""
    def __init__(self, r, copy):
        self.exported = backup.exported_test(r.connections, copy.connections)
        self.installed = backup.installed_test()
        # Copied messages the backup lacks would be taken for deleted, and those no backup may hold yet are not in the
        # one made before the restore: either way the workspace has the only ones.
        self.untold, self.copies_missing = backup.untold_test(r.today), backup.MESSAGES in copy.about.get('left_out', [])
        # Its identifier is by what its backups are told from another workspace's: it keeps its own, but when
        # the backup is the one made before a restore done here, which gives back what was there.
        named = NAME.fullmatch(copy.path.name)
        undone = named and named['to'] and git(WORKSPACE, 'rev-parse', '-q', '--verify', f'{ASIDE}{named["day"]}-{named["time"]}/HEAD', check=False)
        self.keeps_identifier = (WORKSPACE / IDENTIFIER).exists() and undone != copy.about['commit']
        self.root = os.path.realpath(WORKSPACE)
        self.behind = {}
        names, self.messages, _ = backup.workspace_files(self.exported)
        self.copies = any(backup.is_copied_message(name) and self.kept(name) for name in names)
        self.files = {name: sha256(WORKSPACE / name) for name in names if not self.kept(name)}
        self.head, self.refs, self.commit = head_of(WORKSPACE), refs_of(WORKSPACE), git(WORKSPACE, 'rev-parse', 'HEAD')
        everything = json.dumps([copy.fingerprint, self.head, self.commit, self.refs, self.files], sort_keys=True)
        self.fingerprint = hashlib.sha256(everything.encode('utf-8')).hexdigest()[:12]

    def kept(self, name):
        """Whether a restore leaves this path as it is: an exported message, a copied one, what the installer put there, the
        lock that this run holds, the workspace's own identifier, or what lies behind a link, out of it."""
        parent = name.rpartition('/')[0]
        if parent not in self.behind:
            self.behind[parent] = same_name(os.path.realpath(WORKSPACE / parent)) != same_name(os.path.normpath(os.path.join(self.root, parent)))
        return (self.behind[parent] or name == 'state/operation.lock' or name == IDENTIFIER and self.keeps_identifier
                or self.exported(name) or self.installed(name)
                or backup.is_copied_message(name) and (self.copies_missing or self.untold(name) and (WORKSPACE / name).exists()))

    def unsaved(self, copy):
        """The files that differ from the last commit and from the backup: what no history holds."""
        changed = backup.zero_ended('diff', '--name-only', '-z', 'HEAD') + backup.zero_ended('ls-files', '-z', '--others', '--exclude-standard')
        return sorted(name for name in changed if name in self.files and name != DAY_PAGE and self.files[name] != copy.contents.get(f'files/{name}'))


def preview(r, copy, present):
    say(f'You go back to {copy.when(r.settings)}.')
    commit = copy.about['commit']
    if known := restore.knows(WORKSPACE, commit):
        lost, back = (int(git(WORKSPACE, 'rev-list', '--count', between)) for between in (f'{commit}..HEAD', f'HEAD..{commit}'))
        say(f'{many(lost, "change")} saved since then {"disappears" if lost == 1 else "disappear"}.' if lost else 'No saved change disappears.')
        if back:
            say(f'{many(back, "change")} that this workspace no longer has {"comes" if back == 1 else "come"} back.')
    else:
        say('This backup comes from a history that this workspace does not know, as that of another workspace: '
            f'all the present one holds disappears, {many(int(git(WORKSPACE, "rev-list", "--count", "HEAD")), "saved change")}.')
    unsaved = present.unsaved(copy)
    if unsaved:
        say(f'{many(len(unsaved), "file")} changed since then and never saved in the history {"disappears" if len(unsaved) == 1 else "disappear"} too: '
            + ', '.join(unsaved[:10]) + (f' and {len(unsaved) - 10} more' if len(unsaved) > 10 else ''))
    if not copy.about['history']:
        say('This backup holds the files and not the history, in which exported or copied messages had been saved. '
            + ('This workspace still has that history: it goes back to that day with the files.' if known else 'The history starts again from this backup.'))
    place, why = backup.place_or_beside(r.settings)
    say(f'{why} The present state is saved first, as a backup beside the workspace, in {place}: restoring that one undoes this restore.' if why else
        f'The present state is saved first, as a backup in {place}: restoring that one undoes this restore.')
    if any(present.exported(name) or present.untold(name) for name in backup.history_files()):
        say('That backup cannot hold the present history, in which exported or copied messages were saved. This workspace keeps that history, set aside, '
            'and finds it again when that backup is restored here; on another computer it would be lost.')
    if present.messages:
        say(f'The exported mail, chat messages and tickets stay as they are, {many(present.messages, "file")}.')
    if present.copies_missing:
        say(restore.COPIES_MISSING)
    if present.copies:
        say(f'The messages copied in {backup.MESSAGES} in this workspace stay as they are.')
    named = copy.path.name if copy.path.parent in places(r) else f'"{copy.path.as_posix()}"'
    say('Nothing was changed. Once the PO said yes to what is lost, run:', f'  restore {named} {present.fingerprint}')


# --- The restore ----------------------------------------------------------------------------------

def kit_of():
    """The clone of the kit this workspace was installed from, as the installation record gives it."""
    try:
        return installation(WORKSPACE).kit
    except Stop as stopped:
        stop('The clone of the kit this workspace was installed from cannot be found, and a restore needs its installer.', *stopped.lines)


def kit_version(workspace):
    path = workspace / 'tools' / 'kit-version.txt'
    return path.read_text(encoding='utf-8').strip() if path.exists() else ''


def on_disk(path):
    with open(path, 'r+b') as file:
        os.fsync(file.fileno())


def move(source, target):
    """One move, over the file that is there, read-only or not. A file that another program holds is tried
    again for a moment."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_dir() and not is_link(target):
        os.rmdir(target)  # Emptied of its files, or refused.
    elif target.exists():
        os.chmod(target, stat.S_IWRITE | stat.S_IMODE(target.stat().st_mode))
    put_in_place(source, target)


def drop_empty_folders(names):
    """Removes the folders that these files, moved away, leave empty."""
    for folder in sorted({parent for name in names for parent in Path(name).parents if parent.name}, key=lambda folder: -len(folder.parts)):
        try:
            os.rmdir(WORKSPACE / folder)
        except OSError:
            pass  # It holds something, or is gone.


def set_refs(refs, aside=None):
    """Puts every branch and tag as given, in one move. aside, a name under ASIDE, keeps those that change
    and the last commit."""
    now = refs_of(WORKSPACE)
    changes = [f'update {name} {found}' for name, found in refs.items() if now.get(name) != found] + [f'delete {name}' for name in now if name not in refs]
    if aside:
        changes += [f'update {aside}/{name.removeprefix("refs/")} {found}' for name, found in now.items() if refs.get(name) != found]
        changes.append(f'update {aside}/HEAD {git(WORKSPACE, "rev-parse", "HEAD")}')
    git(WORKSPACE, 'update-ref', '--stdin', given=''.join(f'{line}\n' for line in changes))


def put_back():
    """Puts the workspace back as the journal says it was. Stopped and run again, it goes on."""
    journal = json.loads((WORKSPACE / JOURNAL).read_text(encoding='utf-8'))
    for number, (name, found) in enumerate(journal['new'].items()):
        if (WORKSPACE / name).is_file() and sha256(WORKSPACE / name) == found:
            move(WORKSPACE / name, STAGE / 'undone' / str(number))
    for name in journal['old']:
        kept, path = STAGE / 'old' / name, WORKSPACE / name
        # One never replaced, as a file that another program holds, is left alone.
        if kept.exists() and not (path.is_file() and sha256(path) == sha256(kept)):
            move(kept, path)
    drop_empty_folders(journal['new'])
    set_refs(journal['refs'])
    if head_of(WORKSPACE) != journal['head']:
        set_head(WORKSPACE, journal['head'])
    if (STAGE / 'index').exists():
        shutil.copyfile(STAGE / 'index', GIT / 'index')
    for name in git(WORKSPACE, 'for-each-ref', '--format=%(refname)', journal['aside']).splitlines():
        git(WORKSPACE, 'update-ref', '-d', name)
    os.remove(WORKSPACE / JOURNAL)


def replace(present, new, saved, aside):
    """Puts the rebuilt workspace in place of the present one, all of it or nothing. saved is what the
    backup made just before holds."""
    held = {name.removeprefix('files/'): entry['sha256'] for name, entry in saved.items() if name.startswith('files/')}
    files = {name: found for name, found in held.items() if not present.kept(name)}
    # The first backup of a workspace names it: that file alone may be new since the preview.
    if any(files.get(name) != present.files.get(name) for name in {*files, *present.files} - {IDENTIFIER}):
        stop('The workspace changed while the restore was prepared. Nothing was restored. Restore again once nobody works in it.')
    theirs = {path.relative_to(new).as_posix(): path for path in new.rglob('*') if path.is_file() and path.relative_to(new).parts[0] != '.git'}
    theirs = {name: sha256(path) for name, path in theirs.items() if not present.kept(name)}
    gone = [name for name in files if name not in theirs]
    changed = [name for name, found in theirs.items() if files.get(name) != found]
    known = {same_name(name) for name in files}
    in_the_way = [name for name in changed if same_name(name) not in known and os.path.lexists(WORKSPACE / name)
                  and (is_link(WORKSPACE / name) or not (WORKSPACE / name).is_dir())]
    if in_the_way:
        stop('These files of the backup would replace files that this workspace keeps out of its backups, so that the one made before the restore does not hold them. '
             'Nothing was restored. Move them out of the workspace, then restore again:', *(f'- {name}' for name in in_the_way))

    # Everything needed to put the present state back is on the disk before anything is replaced.
    old = [name for name in [*gone, *changed] if name in files]
    for name in old:
        target = STAGE / 'old' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(WORKSPACE / name, target)
        on_disk(target)
        shutil.copystat(WORKSPACE / name, target)
        if sha256(target) != files[name]:
            stop(f'{name} changed while the restore was prepared. Nothing was restored. Restore again once nobody works in the workspace.')
    for name in changed:
        on_disk(new / name)
    if (GIT / 'index').exists():
        shutil.copyfile(GIT / 'index', STAGE / 'index')
        on_disk(STAGE / 'index')
    refs, head, commit = refs_of(new), head_of(new), git(new, 'rev-parse', 'HEAD')
    git(WORKSPACE, '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', 'fetch', '-q', '--no-tags', '--no-write-fetch-head', '--stdin', str(new),
        given=''.join(f'{name}\n' for name in ['HEAD', *refs]))
    if (new / '.git' / 'objects' / 'info' / 'alternates').exists():
        # A history that is the present one, gone back: its other branches stay.
        refs = {**present.refs, **refs}
    write_text(STAGE / 'journal.tmp', json.dumps({'new': {name: theirs[name] for name in changed if name not in files}, 'old': old,
                                                  'refs': present.refs, 'head': present.head, 'aside': aside}, ensure_ascii=False))
    on_disk(STAGE / 'journal.tmp')
    try:
        os.replace(STAGE / 'journal.tmp', WORKSPACE / JOURNAL)
        for number, name in enumerate(gone):
            move(WORKSPACE / name, STAGE / 'gone' / str(number))
        for name in changed:
            move(new / name, WORKSPACE / name)
        set_refs(refs, aside)
        set_head(WORKSPACE, head)
        git(WORKSPACE, 'read-tree', 'HEAD')
        if git(WORKSPACE, 'rev-parse', 'HEAD') != commit or any(sha256(WORKSPACE / name) != theirs[name] for name in changed):
            raise OSError('what was put in place is not what was rebuilt')
    except BaseException as error:
        try:
            if (WORKSPACE / JOURNAL).exists():
                put_back()
        except Exception as failed:
            stop(f'The restore failed: {error}.', f'The workspace could not be put back whole: {failed}.', STILL_HALFWAY)
        if not isinstance(error, Exception):
            raise
        stop(f'The restore failed: {error}. The workspace was put back as it was.', 'Correct the cause, as a file open in another program, then restore again.')
    os.remove(WORKSPACE / JOURNAL)
    drop_empty_folders(gone)


def clear():
    """Removes what a restore prepared, but never what is needed to put the workspace back."""
    if not (WORKSPACE / JOURNAL).exists():
        remove(STAGE)


def carry_out(r, copy, present):
    kit = kit_of()
    clear()
    STAGE.mkdir()
    try:
        new, failed = restore.rebuilt(copy, STAGE, kit, r.now, WORKSPACE)
        if kit_version(new) != kit_version(WORKSPACE):
            stop(f'The kit on this computer is at {kit_version(new)}, and this workspace at {kit_version(WORKSPACE) or "an earlier version"}. Nothing was changed. '
                 'Run the installer on this workspace, then restore again.')
        before = field(r.settings, 'backup_folder')
        (place, why), day, time = backup.place_or_beside(r.settings), r.now[:10], r.now[11:19].replace(':', '')

        def name_of(own):
            name = backup_names.before_restore(own, day, time, copy.moment.at)
            if (place / name).exists():
                stop(f'{place / name} is there already.')
            return name
        try:
            kept, about, _ = backup.save(r, place, name_of)
        except Stop as stopped:
            stop('The present state could not be saved first, so nothing was restored:', *stopped.lines)
        replace(present, new, about['contents'], f'{ASIDE}{day}-{time}')
        # The lines that wait are those of the backup: a newer one is not asked for again.
        remove(waiting.FILE)
        waiting.keep_as_pending()
    finally:
        try:
            clear()
        except OSError:
            pass  # The next restore clears it.
    say(f'Restored: the workspace is as it was on {copy.when(r.settings)}.',
        f'{why} The state before is saved beside the workspace: {kept}' if why else f'The state before is saved: {kept}',
        f'To undo this restore: restore "{kept.as_posix()}"')
    if failed:
        say("As before the restore it undoes, the register does not pass the kit's check, which says:", *failed)
    say(*restore.not_here(WORKSPACE))
    now = field(read_json(WORKSPACE / 'settings.json'), 'backup_folder')
    if (now or '') != (before or ''):
        say(f'The settings are those of the backup, and the backup place with them: it was {before or "none"}, it is now {now or "none"}. '
            'Ask the PO which one to keep, and write it as backup_folder in settings.json.')
    if git(WORKSPACE, 'remote'):
        say('This workspace is also pushed to a remote, which still holds what the PO went back on: it will refuse the next push until someone settles it by hand.')
    say("The day page is that of the backup: run morning to write today's.")


def run(r):
    # Killed with the launcher, so that nothing goes on once the lock is free.
    follow_parent()
    if (WORKSPACE / JOURNAL).exists():
        try:
            put_back()
        except Exception as error:
            stop(f'The last restore stopped halfway, and the workspace could not be put back whole: {error}.', STILL_HALFWAY)
        clear()
        say('The last restore stopped halfway, as when the computer goes off. The workspace was put back as it was before that restore.')
        if r.arguments:
            stop('Nothing else was done. Show the PO again what a restore gives back and loses: restore <backup>')
    if len(r.arguments) > 2:
        stop('Usage: restore [<backup> [<fingerprint>]]')
    if not r.arguments:
        return show_list(r)
    copy = chosen(r, r.arguments[0])
    try:
        present = Present(r, copy)
    except PermissionError as error:
        stop(f'{error.filename or "A file of the workspace"} cannot be read: another program holds it. Nothing was changed. Close it there, then run this again.')
    except Stop as stopped:
        stop('Nothing was restored, and the workspace is as it was. A restore saves the present state first, as a backup, which cannot be made yet:', *stopped.lines,
             'Once it is settled, show the PO again what the restore gives back and loses: restore <backup>')
    if len(r.arguments) == 1:
        return preview(r, copy, present)
    if r.arguments[1].casefold() != present.fingerprint:
        stop('The workspace or the backup changed since the preview, or no preview gave this fingerprint. Nothing was changed. '
             'Show the PO again what a restore gives back and loses: restore <backup>')
    carry_out(r, copy, present)
