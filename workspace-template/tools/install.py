"""Installs the PO Kit on this machine, or updates it. One command, run from a clone of the kit:

    python <kit>/workspace-template/tools/install.py -Workspace <folder> -SkillsFolder <folder>

  -Workspace     where the PO's workspace lives. A new or empty folder becomes a workspace: the
                 kit's template, under version control, with a first commit.
  -SkillsFolder  the folder where the agent of this machine looks for its skills.

On Windows, install.ps1 at the root of the kit starts it with the same arguments.

Run again, it replaces what the kit owns with the kit's current version, and nothing else:
  in the workspace       tools/, the rules, AGENTS.md, and the companion file that imports them,
                         .gitattributes, and in .gitignore the kit's lines it lacks, every other
                         line kept; committed together
  in the skills folder   one folder per routine of the kit, named after it, and the reference
                         files the routines share, named po-kit-<name>.md
The register, the inbox, the views, the state, the settings and the connections are the PO's: an
update never touches them. The workspace records the kit version in tools/kit-version.txt. A folder
of the skills folder is the kit's when the installer left its mark in it: one that carries the name
of a routine without that mark stops the installation, and stays as it is.

The kit needs uv, which starts its Python tools, and git, which saves the workspace: without either,
the installer stops before it writes anything, and it never installs them itself.

The last steps run the installed register tool once, then one Python tool of the workspace,
harmlessly. On Windows, when the machine's execution policy refuses the register tool, the
installation stops and the PO asks their IT team: the installer never changes or bypasses the
policy. This file ships in every workspace with the rest of tools/; it is run from the clone of the
kit, never from a workspace. Standard library only.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from register import crashed
KIT = Path(os.path.abspath(__file__)).parents[2]
TEMPLATE = KIT / 'workspace-template'
# What the kit owns in a workspace: tools/, the Markdown files at the top of the template (the
# rules, AGENTS.md, and their companion file) and .gitignore.
KIT_OWNED = ['tools', *sorted(path.name for path in TEMPLATE.glob('*.md')), '.gitignore']
# The mark the installer leaves in each routine folder it installs.
MARK = 'installed-by-po-kit.txt'
USAGE = '  powershell -NoProfile -File install.ps1 -Workspace <folder> -SkillsFolder <folder>'


def say(*lines, end='\n'):
    """Prints lines as the installer in Windows PowerShell did: a reason ends with a line feed, and
    the report of an installation with the system's own line end."""
    sys.stdout.write(''.join(line + end for line in lines))


def stop(*lines):
    """Says why the installation cannot go on, and ends it with a failure code."""
    say(*lines)
    sys.exit(1)


def given_arguments():
    """The arguments of the run. The forwarding shim install.ps1 hands them over whole, as JSON in
    PO_KIT_ARGS: passed on its command line, an empty one would be lost."""
    given = os.environ.pop('PO_KIT_ARGS', None)
    return json.loads(given) if given is not None else sys.argv[1:]


def locations(args):
    """The workspace and the skills folder, named in any case, or shortened, or given in this order,
    as Windows PowerShell has always bound them."""
    found = {'workspace': '', 'skillsfolder': ''}
    given = iter(args)
    loose = []
    for word in given:
        name = word[1:].casefold() if word.startswith('-') and len(word) > 1 else ''
        named = [key for key in found if key.startswith(name)] if name else []
        if len(named) == 1:
            found[named[0]] = next(given, '')
        else:
            loose.append(word)
    for key in found:
        if not found[key] and loose:
            found[key] = loose.pop(0)
    return found['workspace'], found['skillsfolder']


def lines_of(data):
    """The lines of what a file or a program holds, as Windows reads them: UTF-8, a byte order mark
    left out; a line ends at a carriage return, a line feed or both, and the last line end opens no
    line."""
    lines = re.split('\r\n|\r|\n', data.decode('utf-8', 'replace').lstrip('\ufeff'))
    return lines[:-1] if lines[-1] == '' else lines


def git(*args):
    """Runs git in the workspace, and stops the installation when git fails."""
    if subprocess.run(['git', '-C', WORKSPACE, *args]).returncode:
        stop(f'git {args[0]} failed. Run this installer again once the cause above is fixed.')


def is_link(path):
    """A link or a junction: replacing what it points to would reach outside the workspace."""
    found = os.lstat(path)
    return stat.S_ISLNK(found.st_mode) or bool(getattr(found, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def copy_replacing(source, target):
    """Puts a file or a folder of the kit in place of the one installed before. The old one goes
    whole, so that a file the kit no longer ships does not linger. A copy keeps what the system
    marks on a file, as a file downloaded from the internet."""
    allowed = [os.path.abspath(folder).rstrip('\\/') + os.sep for folder in (WORKSPACE, SKILLS)]
    if not any(os.path.abspath(target).upper().startswith(folder.upper()) for folder in allowed):
        stop('Replacement target is outside the declared workspace and skills folder.')
    if os.path.lexists(target):
        if is_link(target):
            stop('A kit replacement target is a link or junction. Inspect it before updating.')
        if os.path.isdir(target):
            shutil.rmtree(target)
        else:
            os.remove(target)
    if os.path.isdir(source):
        shutil.copytree(source, target, copy_function=copy_marked)
    else:
        copy_marked(source, target)


def copy_marked(source, target):
    """A file copied with its dates and, on Windows, with the mark of a file downloaded from the
    internet, its stream Zone.Identifier, which the execution policy reads: Python's own copy keeps
    that mark from Python 3.12 only, and uv may pick an older one."""
    shutil.copy2(source, target)
    if os.name == 'nt':
        try:
            mark = Path(f'{source}:Zone.Identifier').read_bytes()
        except OSError:
            return target
        Path(f'{target}:Zone.Identifier').write_bytes(mark)
    return target


def committer_known(folder):
    """Whether git knows who commits in a folder; what git says on the way is not shown."""
    return subprocess.run(['git', '-C', folder, 'var', 'GIT_COMMITTER_IDENT'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def temporary_folder():
    """The temporary folder of the machine, as Windows gives it to every program: TMP first."""
    return (os.environ.get('TMP') if os.name == 'nt' else None) or tempfile.gettempdir()


def write_text(path, text, mode='w'):
    """UTF-8 without a byte order mark, its line ends as given."""
    with open(path, mode + 'b') as file:
        file.write(text.encode('utf-8'))


def main():
    # What is printed reaches the agent as UTF-8, whatever the console's code page; each line is
    # out before a program the installer starts prints its own. A Python program it starts prints
    # UTF-8 too, which is how the installer reads it.
    sys.stdout.reconfigure(encoding='utf-8', newline='', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8')
    os.environ['PYTHONIOENCODING'] = 'utf-8'
    try:
        return install()
    except Exception as error:
        return crashed(error)


def install():
    global WORKSPACE, SKILLS
    WORKSPACE, SKILLS = locations(given_arguments())
    if not WORKSPACE or not SKILLS:
        stop('Give both locations:', USAGE)
    # A location may be given relative to the current folder.
    WORKSPACE, SKILLS = os.path.abspath(WORKSPACE), os.path.abspath(SKILLS)

    # The kit's Python tools are started through uv, and the workspace is saved by git. The
    # installer installs neither: without them, nothing is installed.
    if not shutil.which('uv'):
        stop('The kit needs uv, which starts its Python tools, and this machine has none on its path. Nothing was installed.',
             'Install uv, or ask your IT team to, then run this installer again: https://docs.astral.sh/uv/')
    if not shutil.which('git'):
        stop('The kit needs git, which saves the workspace by commits, and this machine has none on its path. Nothing was installed.',
             'Install git, or ask your IT team to, then run this installer again: https://git-scm.com/downloads')

    # The kit version is the commit of this clone, or its tag when it has one.
    described = subprocess.run(['git', '-C', str(KIT), 'describe', '--tags', '--always', '--dirty'],
                               stdout=subprocess.PIPE, encoding='utf-8', errors='replace')
    version = ' '.join(described.stdout.splitlines())
    if not version:
        stop('Install from a clone of the kit made with git: its commit is the version the workspace records.')

    # The workspace is saved by commits, and git refuses to commit when it does not know who
    # commits: asked before anything is written, of the workspace or, when it is yet to create, of
    # a folder that is in no repository, where git answers with what the machine knows and nothing
    # else, as it will in the new workspace. The clone of the kit may hold a name of its own. The
    # installer sets no name for the PO.
    asked = WORKSPACE if os.path.exists(os.path.join(WORKSPACE, '.git')) else temporary_folder()
    if not committer_known(asked):
        stop('git does not know who commits on this machine, and the workspace is saved by commits. Nothing was installed.',
             'Tell git once, with your own name and address, then run this installer again:',
             '  git config --global user.name "Your Name"', '  git config --global user.email "you@example.com"')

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

    if not os.path.exists(WORKSPACE) or (os.path.isdir(WORKSPACE) and not os.listdir(WORKSPACE)):
        shutil.copytree(TEMPLATE, WORKSPACE, dirs_exist_ok=True, copy_function=copy_marked)
        git('init', '-q')
        # The history keeps every file exactly as it was written.
        git('config', 'core.autocrlf', 'false')
    elif not os.path.exists(os.path.join(WORKSPACE, '.git')) or not os.path.exists(os.path.join(WORKSPACE, 'tools', 'register.ps1')):
        stop(f'{WORKSPACE} holds files and is not a workspace.', 'Give the location of a workspace to update it, or a new or empty folder to create one.')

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

    # The first commit holds the whole new workspace. An update commits what the kit owns and only
    # that, so the history shows which version of the register tool wrote which records.
    head = subprocess.run(['git', '-C', WORKSPACE, 'rev-parse', '-q', '--verify', 'HEAD'], stdout=subprocess.PIPE)
    first = not head.stdout.strip()
    paths = ['.'] if first else KIT_OWNED + ['.gitattributes']
    git('add', '-A', '--', *paths)
    if subprocess.run(['git', '-C', WORKSPACE, 'diff', '--cached', '--quiet', '--', *paths]).returncode:
        git('commit', '-q', '-m', f'Install PO Kit {version}' if first else f'Update PO Kit to {version}', '--', *paths)

    # --- The routines ---------------------------------------------------------------------------
    # Each routine replaces the folder installed before, and carries the mark of the installer.
    # ponytail: a routine the kit no longer ships stays in the skills folder. Keep a list of what
    # was installed if the kit ever retires a routine.

    os.makedirs(SKILLS, exist_ok=True)
    for routine in routines:
        installed = os.path.join(SKILLS, routine.name)
        copy_replacing(routine.path, installed)
        write_text(os.path.join(installed, MARK), f'PO Kit {version} installed this folder, and replaces it whole at every update.\r\n')
    # A file beside the routines is a reference they share; it goes beside them, under its own
    # name, which carries the kit's prefix.
    for reference in (entry for entry in listed if entry.is_file()):
        copy_marked(reference.path, os.path.join(SKILLS, reference.name))

    # --- The register tool must run here --------------------------------------------------------
    # What the installed register tool answers to one harmless run: preview writes nothing. On
    # Windows, the run meets the machine's own execution policy. An override handed to this
    # installer is set aside for it: the agent will not have that override, and the installer
    # neither changes nor bypasses the policy. Windows PowerShell points to this help topic when a
    # policy keeps it from running a script; the name of the topic is not translated, and line
    # wrapping may cut it.
    # ponytail: Windows only, while the register tool is started through Windows PowerShell; it
    # leaves with the switch to Python of the start (#59, phase 3).
    register = os.path.join(WORKSPACE, 'tools', 'register.ps1')
    if os.name == 'nt':
        policy = {name: value for name, value in os.environ.items() if name.upper() != 'PSEXECUTIONPOLICYPREFERENCE'}
        answer = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-File', register, 'preview'],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=policy).stdout.decode('utf-8', 'replace')
        if re.search('about_Execution_Policies', re.sub(r'\s', '', answer), re.IGNORECASE):
            stop('The execution policy of this machine refuses to run the register tool:', f'  {register}',
                 'The kit cannot work here until that script is allowed to run. Ask your IT team to allow it,',
                 'then run this installer again. The kit never changes or works around the policy.')

    # --- The Python tools must run here ---------------------------------------------------------
    # One harmless run of a Python tool of the workspace, with the Python this installer runs on:
    # the day plan's model loads and gives its usage. It reads none of the PO's data and writes
    # nothing, not even bytecode (-B).
    tool = subprocess.run([sys.executable, '-B', os.path.join(WORKSPACE, 'tools', 'morning', 'model.py'), '--help'],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if tool.returncode:
        stop('The Python tools of the kit do not run on this machine:', *lines_of(tool.stdout),
             'Correct the cause above, then run this installer again.')

    say(f'PO Kit {version} is installed.', f'  Workspace: {WORKSPACE}', f'  Routines:  {len(routines)}, in {SKILLS}',
        'The register tool runs on this machine.', 'The Python tools run on this machine.', end=os.linesep)
    return 0


if __name__ == '__main__':
    sys.exit(main())
