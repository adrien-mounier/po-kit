"""Installs the PO Kit on this machine, or updates it. One command, run from a clone of the kit:

    uv run --no-project --python 3.12 python <kit>/workspace-template/tools/install.py -Workspace <folder> -SkillsFolder <folder> [-Language en|fr]

  -Workspace     where the PO's workspace lives. A new or empty folder becomes a workspace: the
                 kit's template, under version control, with a first commit. One in a folder synced
                 to a cloud is refused; the update of a workspace that is there ends with a warning.
                 One in this clone is refused too, since the clone goes when the kit is removed.
  -SkillsFolder  the folder where the agent of this machine looks for its skills.
  -Language      the language of a new workspace, its weekly synthesis included: en, the default, or
                 fr. Its settings hold it, with the time zone of the computer; an update changes neither.

For a new PO who only looks around, it makes a practice workspace, and removes it once they said yes:

    ... install.py -Practice <folder> -SkillsFolder <folder> [-Language en|fr]
    ... install.py -RemovePractice <folder>

A practice workspace holds one fictional note and a small wiki, dated from today, and a mark in its .git.
There is one at a time, in a new or empty folder apart from the PO's own workspace, with the routines beside it. It is
never updated. -RemovePractice deletes that folder whole, and refuses any other: one without the mark, a
link to one, the PO's own workspace, one that holds something of theirs (practice.py).

Run again, it replaces what the kit owns with the kit's current version, and nothing else:
  in the workspace       tools/, the rules, AGENTS.md, and the companion file that imports them,
                         .gitattributes, and in .gitignore the kit's lines it lacks, every other
                         line kept; and, when it lacks them, the folders of the wiki, raw/ and
                         wiki/, empty; committed together
  in the skills folder   one folder per routine of the kit, named after it, and the reference
                         files the routines share, named po-kit-<name>.md; one the installer put
                         there and the kit no longer ships is removed
The register, the inbox, the wiki and its raw sources, the views, the state, the settings and the
connections are the PO's: an update never touches them, but once. A workspace made by an earlier kit, its settings older than
format 2, has its data moved to the shape of this kit by the migration (migration.py): only when the
register and the files it writes have no unsaved change, all or nothing, in a commit of its own after the update's, with a
summary of what it moved; when it fails, the update is undone too. The workspace records the kit version in tools/kit-version.txt. A folder
of the skills folder is the kit's when the installer left its mark in it: one that carries the name
of a routine without that mark stops the installation, and stays as it is.

Each run ends by writing the installation record, po-kit-installation.json, in the skills folder: where
the workspace, the clone of the kit and the skills folder are on this machine, the version of the kit
installed, and what the installer put in the skills folder, the only names a later update may remove
from it. A practice workspace stands there under practice_workspace, never under workspace, which is the
PO's own and is left out while they have none. A run killed on the way leaves the record as it was, and a new run finishes the work. A
routine reads it beside the references to find the workspace. From the workspace, git's own settings
of that folder give the skills folder that holds the record: git config po-kit.skills-folder. The
history holds neither, even when the skills folder is in the workspace: .git/info/exclude then names
what the installer puts there.

The kit needs uv, which starts its Python tools, and git, which saves the workspace: without either,
or with a git that does not answer, the installer stops before it writes anything, and it never
installs them itself. Where git knows no name to commit with, the workspace gets a neutral one, for
itself alone.

The last step runs one Python tool of the workspace once, harmlessly. This file ships in every
workspace with the rest of tools/; it is run from the clone of the kit, never from a workspace.
Standard library only.
"""
from datetime import date
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
from cloud_folders import synced_by
from wiki_folders import give_folders, starting_files, waiting
from machine import ASIDE, RECORD, is_in, is_link, put_in_place, read_record, remove, write_record
import migration
from operation_lock import HALFWAY, JOURNAL, follow_parent
import practice
from problem_report import answer_of, git_program
from register import Stop, crashed, is_practice, remember_message_folders, text_lines, write_text
from time_zone import machine_zone
KIT = Path(os.path.abspath(__file__)).parents[2]
TEMPLATE = KIT / 'workspace-template'
# What the kit owns in a workspace: tools/, the Markdown files at the top of the template (the
# rules, AGENTS.md, and their companion file) and .gitignore.
KIT_OWNED = ['tools', *sorted(path.name for path in TEMPLATE.glob('*.md')), '.gitignore']
# The mark the installer leaves in each routine folder it installs.
MARK = 'installed-by-po-kit.txt'
# Who commits in a workspace on a machine where git knows nobody.
NEUTRAL = {'user.name': 'PO Kit', 'user.email': 'po-kit@localhost'}
USAGE = '  uv run --no-project --python 3.12 python workspace-template/tools/install.py -Workspace <folder> -SkillsFolder <folder> [-Language en|fr]'
START = f'  uv run --no-project --python 3.12 python "{(TEMPLATE / "tools" / "install.py").as_posix()}"'


def say(*lines, end='\n'):
    """Prints lines as the installer in Windows PowerShell did: a reason ends with a line feed, and
    the report of an installation with the system's own line end."""
    sys.stdout.write(''.join(line + end for line in lines))


def stop(*lines):
    """Says why the installation cannot go on, and ends it with a failure code."""
    say(*lines)
    sys.exit(1)


def arguments(args):
    """The workspace, the skills folder and the language, named in any case, or shortened, or given in
    this order, as Windows PowerShell has always bound them; then the practice workspace to make and the
    one to remove, by their whole names only, None when they are not named."""
    found = {'workspace': '', 'skillsfolder': '', 'language': ''}
    asked = {'practice': None, 'removepractice': None}
    given = iter(args)
    loose = []
    for word in given:
        name = word[1:].casefold() if word.startswith('-') and len(word) > 1 else ''
        named = [key for key in found if key.startswith(name)] if name else []
        if name in asked:
            asked[name] = next(given, '')
        elif len(named) == 1:
            found[named[0]] = next(given, '')
        elif name:
            stop(f"The installer has no option '{word}'. Nothing was done.", USAGE)
        else:
            loose.append(word)
    for key in found:
        if not found[key] and loose:
            found[key] = loose.pop(0)
    return *found.values(), *asked.values()


def lines_of(data):
    """The lines of what a file or a program holds, as Windows reads them: UTF-8, a byte order mark
    left out; a line ends at a carriage return, a line feed or both, and the last line end opens no
    line."""
    return text_lines(data.decode('utf-8', 'replace').lstrip('\ufeff'))


def git(*args, given=None, index=None):
    """Runs git in the workspace, on its own index or on another, and stops the installation when git fails."""
    if subprocess.run(['git', '-C', WORKSPACE, *args], input=given, env=dict(os.environ, GIT_INDEX_FILE=index) if index else None).returncode:
        stop(f'git {args[0]} failed. Run this installer again once the cause above is fixed.')


def copy_replacing(source, target, mark=''):
    """Puts a file or a folder of the kit in place of the one installed before. The old one goes
    whole, so that a file the kit no longer ships does not linger. A folder is made aside, with the mark
    it carries, then moved in: an installer killed at any moment leaves the old one or the new one whole,
    which its next run replaces."""
    roots = {os.path.abspath(WORKSPACE): os.path.join('.git', ASIDE), os.path.abspath(SKILLS): ASIDE}
    allowed = [root for root in roots if os.path.abspath(target).upper().startswith(root.rstrip('\\/').upper() + os.sep)]
    if not allowed:
        stop('Replacement target is outside the declared workspace and skills folder.')
    if os.path.lexists(target) and is_link(target):
        stop('A kit replacement target is a link or junction. Inspect it before updating.')
    if not os.path.isdir(source):
        remove(target)
        shutil.copy2(source, target)
        return
    # The skills folder may be in the workspace: the nearer root holds the folder made aside.
    root = max(allowed, key=len)
    aside = os.path.join(root, roots[root])
    new, old = os.path.join(aside, 'new'), os.path.join(aside, 'old')
    remove(aside)
    os.makedirs(aside)
    shutil.copytree(source, new)
    if mark:
        write_text(os.path.join(new, MARK), mark)
    # ponytail: killed between these two moves, nothing stands there: the old folder is in the one aside.
    if os.path.lexists(target):
        try:
            os.replace(target, old)
        except OSError:
            # Windows moves no folder that another program watches or reads in.
            remove(target)
    try:
        put_in_place(new, target)
    except OSError:
        if os.path.lexists(old):
            put_in_place(old, target)
        raise
    remove(aside)


def keep_out_of_the_history(names, before):
    """With the skills folder in the workspace, what the installer puts there is this machine's, not the
    PO's: git ignores it, by the workspace's own .git/info/exclude, so that no save, no backup and no
    restore holds it. The PO's own skills there are theirs, as any file. before, the names of the last
    run: one the kit no longer ships is the PO's to use."""
    inside = set()
    for workspace, skills in ((WORKSPACE, SKILLS), (os.path.realpath(WORKSPACE), os.path.realpath(SKILLS))):
        if Path(skills).is_relative_to(workspace):
            inside.add(Path(skills).relative_to(workspace))

    def lines(them):
        return [re.sub(r'([\\*?\[])', r'\\\1', f'/{(folder / name).as_posix()}').encode('utf-8') for folder in sorted(inside) for name in sorted(them)]
    path = Path(WORKSPACE, '.git', 'info', 'exclude')
    held = path.read_bytes().splitlines() if path.exists() else []
    kept = [line for line in held if line not in {*lines(before), *lines(names)}] + lines(names)
    if kept != held:
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b''.join(line + b'\n' for line in kept))


def name_who_commits():
    """The workspace is saved by commits, and git refuses to commit when it does not know who commits.
    What git lacks is then set, neutral, in the settings of the workspace's own repository: never in
    the machine's. A name git would make up from the account and the machine is not one it knows: it
    changes with the network, and git may refuse it at a later save."""
    if all(subprocess.run(['git', '-C', WORKSPACE, '-c', 'user.useConfigOnly=true', 'var', who], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0 for who in ('GIT_AUTHOR_IDENT', 'GIT_COMMITTER_IDENT')):
        return
    for setting, neutral in NEUTRAL.items():
        if not subprocess.run(['git', '-C', WORKSPACE, 'config', setting], stdout=subprocess.PIPE).stdout.strip():
            git('config', '--local', setting, neutral)


def main():
    # What is printed reaches the agent as UTF-8, whatever the console's code page; each line is
    # out before a program the installer starts prints its own. A Python program it starts prints
    # UTF-8 too, which is how the installer reads it.
    sys.stdout.reconfigure(encoding='utf-8', newline='', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'
    if 'PO_KIT_LOCK_TOKEN' in os.environ:
        # Started by an operation of the launcher, an update or a restore: it ends with it, as its lock does.
        follow_parent()
    try:
        return install()
    except Stop as stopped:
        say(*stopped.lines)
        return 1
    except Exception as error:
        return crashed(error)


def install():
    global WORKSPACE, SKILLS
    WORKSPACE, SKILLS, language, to_practise, to_remove = arguments(sys.argv[1:])
    if to_remove is not None:
        if WORKSPACE or SKILLS or language or to_practise is not None:
            stop('-RemovePractice goes with one folder and nothing else. Nothing was removed. A folder whose name holds a space goes between quotes.')
        say(*practice.remove_workspace(to_remove), end=os.linesep)
        return 0
    if to_practise is not None:
        if WORKSPACE:
            stop(f'-Practice makes a practice workspace and nothing else: {WORKSPACE} cannot be given too. Nothing was installed. '
                 'A folder whose name holds a space goes between quotes.')
        WORKSPACE = to_practise
    if not WORKSPACE or not SKILLS:
        stop('Give both locations:', USAGE)
    # A location may be given relative to the current folder.
    WORKSPACE, SKILLS = os.path.abspath(WORKSPACE), os.path.abspath(SKILLS)
    languages = sorted(path.stem for path in (TEMPLATE / 'tools' / 'labels').glob('*.json'))
    if language and language.casefold() not in languages:
        stop(f"The kit has no language '{language}'. Nothing was installed.",
             f'Run this installer again with -Language and one of these: {", ".join(languages)}.')

    # The kit's Python tools are started through uv, and the workspace is saved by git. The
    # installer installs neither: without them, nothing is installed.
    if not shutil.which('uv'):
        stop('The kit needs uv, which starts its Python tools, and this machine has none on its path. Nothing was installed.',
             'Install uv, or ask your IT team to, then run this installer again: https://docs.astral.sh/uv/')
    if not shutil.which('git'):
        stop('The kit needs git, which saves the workspace by commits, and this machine has none on its path. Nothing was installed.',
             'Install git, or ask your IT team to, then run this installer again: https://git-scm.com/downloads')
    # A program of that name is not enough: on a Mac without Apple's developer tools, git only opens a
    # window, so git_program does not start it.
    program = git_program()
    if not program or answer_of(program, '--version')[1] != 0:
        stop('git, which saves the workspace, is on this machine and does not answer. Nothing was installed.',
             *(["On a Mac, git comes with Apple's developer tools, which are missing or do not run. To install them, run this, accept the window Apple opens, and wait for its end:",
                '  xcode-select --install', 'Then run this installer again. When Apple refuses, ask your IT team to install them.'] if sys.platform == 'darwin' else
               ['Install git again, or ask your IT team to, then run this installer again: https://git-scm.com/downloads']))

    # The kit version is the commit of this clone, or its tag when it has one.
    described = subprocess.run(['git', '-C', str(KIT), 'describe', '--tags', '--always', '--dirty'],
                               stdout=subprocess.PIPE, encoding='utf-8', errors='replace')
    version = ' '.join(described.stdout.splitlines())
    if not version:
        stop('Install from a clone of the kit made with git: its commit is the version the workspace records.')

    # A routine is a folder under routines; it becomes the skill of the same name. A folder of that
    # name that the installer did not install is somebody's own skill: it is not replaced.
    listed = sorted(os.scandir(KIT / 'routines'), key=lambda entry: entry.name.upper())
    routines = [entry for entry in listed if entry.is_dir()]
    not_the_kits = [path for path in (os.path.join(SKILLS, routine.name) for routine in routines)
                    if os.path.exists(path) and not os.path.exists(os.path.join(path, MARK))]
    if not_the_kits:
        stop('The skills folder already holds, under the name of a routine of the kit, what the kit did not install:',
             *(f'  {path}' for path in not_the_kits), 'Nothing was installed. Move or rename it, then run this installer again.')

    # --- The workspace --------------------------------------------------------------------------

    last = read_record(SKILLS)
    practice.keep_apart(WORKSPACE, SKILLS, bool(to_practise), last, version)
    held = '  Language:  as the settings hold it: an update leaves the language as it is' if language else None
    synced = synced_by(WORKSPACE)
    in_a_cloud = f'{WORKSPACE} is in a folder synced to {synced[0]}: {synced[1]}' if synced else ''
    harm = 'What is there is copied to the cloud, and the synchronisation can damage the history of the workspace.'
    if not os.path.exists(WORKSPACE) or (os.path.isdir(WORKSPACE) and not os.listdir(WORKSPACE)):
        if synced:
            stop(in_a_cloud, f'{harm} Nothing was installed.',
                 f'Choose a folder outside it, as {Path(os.path.expanduser("~")) / "PO workspace"}, then run this installer again with that location.')
        if is_in(WORKSPACE, KIT):
            stop(f"{WORKSPACE} is in the kit's own folder, {KIT}, which is deleted when the kit is removed. Nothing was installed.",
                 'Choose a folder outside it, then run this installer again with that location.')
        if to_practise:
            practice.mark(WORKSPACE, SKILLS)
        shutil.copytree(TEMPLATE, WORKSPACE, dirs_exist_ok=True)
        zone, language = machine_zone(), language.casefold() or 'en'
        settings = Path(WORKSPACE, 'settings.json')
        # Changed as text: the settings keep the layout the PO edits them in.
        text = settings.read_bytes().decode('utf-8').replace('"timezone": ""', f'"timezone": "{zone}"')
        for whose in ('default', 'sponsor'):
            text = text.replace(f'"{whose}": "en"', f'"{whose}": "{language}"')
        write_text(settings, text)
        if to_practise:
            practice.add_note(WORKSPACE, language, date.today())
            practice.add_wiki(WORKSPACE, language, date.today())
        held = f'  Language:  {language}, and ' + (f'the time zone {zone}' if zone else "the time zone of the computer's clock")
        git('init', '-q')
        # The history keeps every file exactly as it was written.
        git('config', 'core.autocrlf', 'false')
    # The register tool is in Python since the switch (#59), in PowerShell in a workspace installed before it.
    elif not os.path.exists(os.path.join(WORKSPACE, '.git')) or not any(
            os.path.exists(os.path.join(WORKSPACE, 'tools', name)) for name in ('register.py', 'register.ps1')):
        stop(f'{WORKSPACE} holds files and is not a workspace.', 'Give the location of a workspace to update it, or a new or empty folder to create one.')
    # Half of a backup and half of the present: a restore was killed there, and the next one puts it back.
    if os.path.exists(os.path.join(WORKSPACE, JOURNAL)):
        stop(HALFWAY)
    # A workspace made by an earlier kit moves to the shape of this one: worked out before anything
    # is written, so that a refusal or a failure leaves the workspace as it was.
    migrating = migration.prepare(WORKSPACE)
    name_who_commits()

    for name in KIT_OWNED[:-1]:
        copy_replacing(TEMPLATE / name, os.path.join(WORKSPACE, name))
    # The PO may add lines to .gitignore: an update keeps every line of the file and adds only the
    # kit's lines it lacks, so that what the PO keeps out of the history stays out of it.
    ignore = os.path.join(WORKSPACE, '.gitignore')
    kept = lines_of(Path(ignore).read_bytes()) if os.path.exists(ignore) else []
    missing = [line for line in lines_of((TEMPLATE / '.gitignore').read_bytes()) if line and line not in kept]
    if missing:
        start = os.linesep if kept and not Path(ignore).read_bytes().endswith(b'\n') else ''
        write_text(ignore, start + ''.join(line + os.linesep for line in missing), 'a')
    write_text(os.path.join(WORKSPACE, 'tools', 'kit-version.txt'), version + os.linesep)
    # A clone of the workspace keeps every file exactly as it was written too, whatever the settings
    # of the machine that clones it: the workspace says so itself, in a file the kit owns. The
    # template cannot hold that file, which would rule the template in the kit's own history.
    write_text(os.path.join(WORKSPACE, '.gitattributes'), '* -text\n')

    # A workspace made before the wiki gets its two folders, empty. From then on they are the PO's, as the register is.
    made, taken = give_folders(Path(WORKSPACE))

    # The first commit holds the whole new workspace. An update commits what the kit owns and only
    # that, so the history shows which version of the register tool wrote which records.
    head = subprocess.run(['git', '-C', WORKSPACE, 'rev-parse', '-q', '--verify', 'HEAD'], stdout=subprocess.PIPE)
    first = not head.stdout.strip()
    folders = starting_files(made)
    paths = ['.'] if first else KIT_OWNED + ['.gitattributes'] + folders
    git('add', '-A', '--', *(path for path in paths if path not in folders))
    if folders:
        git('add', '-f', '--', *folders)  # -f: a git told to ignore a folder raw would stop the update.
    if subprocess.run(['git', '-C', WORKSPACE, 'diff', '--cached', '--quiet', '--', *paths]).returncode:
        git('commit', '-q', '-m', f'Install PO Kit {version}' if first else f'Update PO Kit to {version}', '--', *paths)
    # The migration is a commit of its own, after the update's. When it fails, the update is undone
    # too: the new tools refuse the data in its old shape, which the old ones still read. --keep
    # leaves any other unsaved file as it is.
    if migrating:
        try:
            migration.commit(WORKSPACE, *migrating)
        except Exception as error:
            git('reset', '-q', '--keep', head.stdout.strip().decode())
            stop(f'The workspace could not be moved to the shape of the new kit: {error}. The update was undone: the workspace is as it was, with its kit.',
                 'Correct the cause, then run this installer again.')
        say(f'The workspace moved to format {migration.FORMAT}, in a commit after the update.', *(f'  {line}' for line in migrating[1]), end=os.linesep)

    # What the history followed before the kit's .gitignore named it, as the names a search found, is no longer
    # followed, and stays where it is. An index of its own leaves what the PO staged out of that commit.
    followed = subprocess.run(['git', '-C', WORKSPACE, 'ls-files', '-z', '--cached', '--ignored', '--exclude-from', str(TEMPLATE / '.gitignore')],
                              stdout=subprocess.PIPE).stdout
    if followed:
        index = os.path.join(os.path.abspath(WORKSPACE), '.git', 'po-kit-index')
        git('read-tree', 'HEAD', index=index)
        git('update-index', '-z', '--force-remove', '--stdin', given=followed, index=index)
        git('commit', '-q', '--allow-empty', '-m', 'The history no longer follows what the kit keeps out of it', index=index)
        git('update-index', '-z', '--force-remove', '--stdin', given=followed)
        os.remove(index)

    # --- The routines ---------------------------------------------------------------------------
    # Each routine replaces the folder installed before, and carries the mark of the installer.

    before = set(last.installed) if last else set()
    os.makedirs(SKILLS, exist_ok=True)
    keep_out_of_the_history({RECORD, ASIDE, *(entry.name for entry in listed)}, before)
    for routine in routines:
        copy_replacing(routine.path, os.path.join(SKILLS, routine.name),
                       f'PO Kit {version} installed this folder, and replaces it whole at every update.\r\n')
    # A file beside the routines is a reference they share; it goes beside them, under its own
    # name, which carries the kit's prefix.
    for reference in (entry for entry in listed if entry.is_file()):
        shutil.copy2(reference.path, os.path.join(SKILLS, reference.name))

    # --- What the kit no longer ships -----------------------------------------------------------
    # Only what the last run recorded that it put there: a copy the PO made of a routine carries the
    # mark too, and a note of theirs may be named as a reference is. A link is left.
    shipped = {entry.name.casefold() for entry in listed}
    retired = sorted((entry for entry in os.scandir(SKILLS) if entry.name in before and entry.name.casefold() not in shipped
                      and not is_link(entry.path) and (entry.is_file() or os.path.exists(os.path.join(entry.path, MARK)))),
                     key=lambda entry: entry.name)
    gone = any(entry.is_dir() for entry in retired)
    for entry in retired:
        remove(entry.path)

    # --- The Python tools must run here ---------------------------------------------------------
    # One harmless run of a Python tool of the workspace, with the Python this installer runs on, the
    # one the register tool runs on: the day plan's model loads and gives its usage. It reads none of
    # the PO's data and writes nothing, not even bytecode (-B).
    tool = subprocess.run([sys.executable, '-B', os.path.join(WORKSPACE, 'tools', 'morning', 'model.py'), '--help'],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if tool.returncode:
        stop('The Python tools of the kit do not run on this machine:', *lines_of(tool.stdout),
             'Correct the cause above, then run this installer again.')

    # --- The installation record ----------------------------------------------------------------
    # Written last: the version it holds is one whose installer went to its end, and "update" believes no other.

    # A practice workspace has a place of its own there, and never that of the PO's.
    own, practised = (last and last.workspace, WORKSPACE) if to_practise else (WORKSPACE, last and last.practice)
    write_record(SKILLS, SimpleNamespace(workspace=own, practice=practised if practised and is_practice(practised) else None, kit=KIT, skills=SKILLS,
                                         version=version, installed=[entry.name for entry in listed]))
    # Before the PO moves the workspace, as the warning below may ask: a full path to a folder of messages in it
    # then names the old place, and a backup must know that folder still.
    remember_message_folders(WORKSPACE)
    git('config', 'po-kit.skills-folder', Path(SKILLS).as_posix())

    say(f'PO Kit {version} is installed.', f'  {"Practice workspace" if to_practise else "Workspace"}: {WORKSPACE}', f'  Routines:  {len(routines)}, in {SKILLS}', *([held] if held else []),
        *([f'  Removed, no longer in the kit: {", ".join(entry.name for entry in retired)}'] if retired else []),
        # A conversation that is open knows the skills by the names it started with.
        *(['Skills changed their name or are gone: tell the PO to end this conversation once what is under way is done, and to open a new one for their next request.']
          if gone else []),
        'The register tool runs on this machine.', 'The Python tools run on this machine.', *([waiting(taken)] if taken else []),
        *([f'Warning: {in_a_cloud}', harm,
           'It works as before. When you can, close your agent, move the workspace to a folder outside it, then run this installer again with the new location.'] if synced else []),
        *(["It holds a fictional note and a small wiki, nothing of the PO's, and is neither backed up nor updated. Once the PO said yes, this removes it:",
           f'{START} -RemovePractice "{Path(WORKSPACE).as_posix()}"'] if to_practise else []),
        end=os.linesep)
    return 0


if __name__ == '__main__':
    sys.exit(main())
