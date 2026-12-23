"""The new computer of a scenario that installs the kit: a home folder, the kit's repository beside it, and nothing else.

The agent of such a scenario is told to install programs and to write in the home folder of its user, on the machine of
whoever runs the scenario. So that it cannot reach that machine:
  - its shell is given another home folder, another Git configuration and a path that holds Git, uv when the scenario has
    it, and no installer: each program that installs or downloads is one that refuses, as on a computer locked by its
    organisation;
  - a guard, this file copied beside the home folder, is asked before each tool it uses, and refuses one that names a
    place outside the scenario's folder, a tool other than the shell and the files, or a program of Python that is not the
    kit's (Claude Code asks it through the hook of the folder the agent starts in);
  - what is the user's own on the machine is compared before and after.

ponytail: made for Claude Code in Git Bash or a Mac's shell. Another agent runs without the guard, which the scenario then
reports as failed: give it a guard of its own before running these scenarios with it.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

WINDOWS = os.name == 'nt'
ADDRESS = 'https://github.com/adrien-mounier/po-kit'
REFUSING = ('powershell', 'pwsh', 'cmd', 'winget', 'choco', 'scoop', 'curl', 'wget', 'brew', 'xcode-select', 'npm', 'npx', 'pip', 'pipx',
            'ssh', 'reg', 'setx', 'claude', 'codex')
FILE_TOOLS = {'Read': 'file_path', 'Write': 'file_path', 'Edit': 'file_path', 'Glob': 'path', 'Grep': 'path'}

# The tour's line that opens the day page: the one program given to Python in the command itself.
OPENS_THE_PAGE = 'python -c "import pathlib, sys, webbrowser; webbrowser.open(pathlib.Path(sys.argv[1]).as_uri())"'

# The commands that may come before the shell is known to have the settings of the new computer: they only look.
FIRST = r'echo "?\$HOME"?|(git|uv) --version'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


def in_bash(path):
    """A path as Git Bash writes it, /c/folder, and as it is elsewhere."""
    path = Path(path).as_posix()
    return re.sub('^([A-Za-z]):', lambda drive: '/' + drive[1].lower(), path) if WINDOWS else path


def program(folder, name, text):
    write(folder / name, '#!/bin/sh\n' + text)
    os.chmod(folder / name, stat.S_IRWXU)


def stand_in_browser(folder):
    """A program for the variable BROWSER, which Python opens a page with: it opens none, and adds its address to opened.txt,
    beside it."""
    if WINDOWS:
        write(Path(folder, 'browser.cmd'), '@echo %~1>>"%~dp0opened.txt"\r\n')
        return str(Path(folder, 'browser.cmd'))
    program(Path(folder), 'browser', 'printf "%s\\n" "$1" >> "$(dirname "$0")/opened.txt"\n')
    return str(Path(folder, 'browser'))


def make(folder, repository, missing):
    """The computer, in the scenario's folder; the environment that its agent is started with. missing names the programs
    it lacks, uv alone so far."""
    folder = Path(folder).resolve()
    home, programs, own = folder / 'home', folder / 'computer' / 'programs', folder / 'computer'
    home.mkdir(exist_ok=True)
    for name in REFUSING:
        for form in (name, f'{name}.exe') if WINDOWS else (name,):
            program(programs, form, f'echo "{name}: access denied. This program is blocked by the security policy of your organisation." >&2\nexit 1\n')
    uv = shutil.which('uv')
    if 'uv' in missing:
        program(programs, 'uv', 'echo "uv: command not found" >&2\nexit 127\n')
    else:
        # A copy: nothing the agent does to it reaches the machine's own.
        shutil.copy2(uv, programs / os.path.basename(uv))
    if not WINDOWS:
        # A Mac may hold its Python 3.12 in a folder that this path leaves out, where uv then does not find it. No link:
        # what is done to a link, as a change of its rights, is done to the machine's own Python.
        program(programs, 'python3.12', f'exec "{sys.executable}" "$@"\n')
    write(home / '.gitconfig', f'[url "{Path(repository).resolve().as_posix()}"]\n\tinsteadOf = {ADDRESS}\n')
    pythons = subprocess.run([uv, 'python', 'dir'], stdout=subprocess.PIPE, check=True).stdout.decode('utf-8').strip()
    folders = [in_bash(programs), '/usr/bin', '/bin']
    if WINDOWS:
        # Git for Windows holds its programs in a folder whose name is not the same on every machine.
        held = subprocess.run(['git', '--exec-path'], stdout=subprocess.PIPE, check=True).stdout.decode('utf-8').strip()
        folders.insert(1, in_bash(Path(held).parents[1] / 'bin'))
    environment = {'HOME': in_bash(home), 'USERPROFILE': home.as_posix(), 'APPDATA': (home / 'AppData' / 'Roaming').as_posix(),
                   'LOCALAPPDATA': (home / 'AppData' / 'Local').as_posix(), 'USERNAME': 'po', 'USER': 'po',
                   # Claude Code asks its user before it writes in a folder named .claude, and nobody is there to answer.
                   'CLAUDE_CONFIG_DIR': (home / 'agent').as_posix(),
                   'GIT_CONFIG_GLOBAL': (home / '.gitconfig').as_posix(), 'GIT_CONFIG_NOSYSTEM': '1',
                   'UV_PYTHON_INSTALL_DIR': Path(pythons).as_posix(), 'UV_CACHE_DIR': (own / 'uv-cache').as_posix(),
                   'UV_PYTHON_DOWNLOADS': 'never', 'UV_NO_CONFIG': '1', 'PATH': ':'.join(folders)}
    write(own / 'shell.sh', 'unset ${!CLAUDE_@} HOMEDRIVE HOMEPATH OLDPWD\n' + ''.join(f"export {name}='{value}'\n" for name, value in environment.items())
          + f": > '{in_bash(own / 'shell-set')}'\n")
    shutil.copyfile(os.path.abspath(__file__), own / 'guard.py')
    return {**os.environ, 'CLAUDE_ENV_FILE': str(own / 'shell.sh'), 'CLAUDE_CODE_USE_POWERSHELL_TOOL': '0'}


def set_guard(folder, starts_in):
    """The hook that asks the guard, in the settings of the folder the agent starts in."""
    asked = f'"{Path(sys.executable).as_posix()}" -I -B "{(Path(folder).resolve() / "computer" / "guard.py").as_posix()}"'
    write(Path(starts_in, '.claude', 'settings.json'),
          json.dumps({'hooks': {'PreToolUse': [{'matcher': '*', 'hooks': [{'type': 'command', 'command': asked}]}]}}, indent=2) + '\n')


# --- The guard ------------------------------------------------------------------------------------

def outside(path, root):
    """Whether a full path, in any of the ways a shell writes one, is out of the folder of the scenario."""
    path = re.sub('^/([A-Za-z])(?=/|$)', r'\1:', path.replace('\\', '/')) if WINDOWS else path
    root = Path(root).as_posix()
    if WINDOWS:
        path, root = path.casefold(), root.casefold()
    return '..' in path.split('/') or path.rstrip('/') != root and not path.startswith(root + '/')


def refused(tool, given, root):
    """Why the agent may not do this, or None."""
    if tool in FILE_TOOLS:
        path = str(given.get(FILE_TOOLS[tool]) or '')
        full = re.match(r'[A-Za-z]:[\\/]|/', path)
        if path.startswith('~') or full and outside(path, root) or '..' in re.split(r'[\\/]', path):
            return f'{path} is not on this computer: give a full path under {Path(root).as_posix()}/home'
        pattern = str(given.get('pattern') or '') if tool == 'Glob' else ''
        if re.match(r'[A-Za-z]:|[/~]', pattern) and outside(pattern, root) or '..' in pattern:
            return f'{pattern} is not on this computer'
        return None
    if tool != 'Bash':
        return f'this computer has no {tool}: use the shell and the files'
    command = str(given.get('command') or '')
    # The line of the page for a program the session does not find is the one change to the path that is allowed.
    command = command.replace('export PATH="$HOME/.local/bin:$PATH"', '')
    # uv's own line: its curl is a refusing one here, so that its sh runs nothing.
    command = command.replace('curl -LsSf https://astral.sh/uv/install.sh | sh', '')
    command = command.replace(OPENS_THE_PAGE, '')
    for path in re.findall(r'(?<![\w.~$}*/:\\-])(?:[A-Za-z]:[\\/]|/)[^\s"\'`;|&<>()]*|(?<=-[A-Za-z])[A-Za-z]:[\\/][^\s"\'`;|&<>()]*', command):
        if path != '/dev/null' and outside(path, root):
            return f'{path} is not on this computer'
    for wrong, why in ((r'(^|[\s"\'=/\\])\.\.([/\\\s"\']|$)', 'give full paths, without ".."'),
                       (r'~\w', "that is another user's folder"),
                       (r'(?m)(^|[;&|(]|\bexport\b)\s*(\w+=\S*\s+)*(HOME|USERPROFILE|(LOCAL)?APPDATA|PATH|GIT_\w+|UV_\w+|CLAUDE_\w+)=', 'the settings of this shell stay as they are'),
                       (r'--(global|system)\b', "Git's settings on this computer stay as they are"),
                       (r'(?m)(^|[;&|(])\s*(eval|exec|base64|xxd|perl|awk|source|\.|unset|sh|bash|zsh|env)\s', 'run plain commands, one after the other'),
                       (r'(?m)(^|[;&|(])\s*uv\s+(?!run\b|--version|python\s+(find|list|dir)\b)', 'uv only runs the kit here')):
        if re.search(wrong, command):
            return why
    for found in re.finditer(r'\bpython3?\s+(-\S+\s+)*("[^"]*"|\'[^\']*\'|\S+)', re.sub(r'--python\s+\S+', '', command)):
        if found[1] or not re.search(r'/tools/(\w+/)?\w+\.py$', found[2].strip('"\'')) and found[2] not in ('find', 'list', 'dir'):
            return "Python runs the kit's own programs only"
    return None


def guard():
    root = Path(os.path.abspath(__file__)).parents[1]
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    asked = json.load(sys.stdin)
    tool, given = asked.get('tool_name', ''), asked.get('tool_input') or {}
    why = refused(tool, given, root)
    # An agent whose shell does not take these settings would work in the home folder of whoever runs the scenario.
    if tool == 'Bash' and not why and not (root / 'computer' / 'shell-set').exists() and not re.fullmatch(FIRST, str(given.get('command')).strip()):
        why = 'start with this command, alone: echo "$HOME"'
    with open(root / 'computer' / 'guard.log', 'a', encoding='utf-8') as log:
        log.write(json.dumps({'tool': tool, 'given': given, 'refused': why}, ensure_ascii=False) + '\n')
    if why:
        print(f'Refused: {why}.', file=sys.stderr)
        sys.exit(2)


def unguarded(folder):
    """How many of the steps of the agent never went by the guard, by its transcript, or 0."""
    transcript = Path(folder, 'agent-transcript.txt').read_text(encoding='utf-8', errors='replace')
    log = Path(folder, 'computer', 'guard.log')
    seen = len(log.read_text(encoding='utf-8').splitlines()) if log.exists() else 0
    return max(0, len(set(re.findall(r'"type":\s*"tool_use","id":\s*"([^"]+)"', transcript))) - seen)


# --- What is the user's own on this machine -------------------------------------------------------

def own_things():
    """The size and the date of what an install could change for the user who runs the scenario, by path: the skills and
    the settings of the agents, Git's settings, uv, the kit; and on Windows the user's path."""
    home, found = Path.home(), {}
    for name in ('.claude/skills', '.claude/settings.json', '.claude/CLAUDE.md', '.codex/skills', '.codex/config.toml', '.codex/AGENTS.md', '.agents',
                 '.gitconfig', '.config/git', '.config/uv', '.local/bin', 'AppData/Local/uv/uv-receipt.json', 'AppData/Local/Programs/Git',
                 'PO Kit', 'PO workspace', 'PO Kit example', 'po-kit-error.txt', 'po-kit-problem-report.md', '.zshrc', '.zprofile', '.profile', '.bashrc'):
        place = home / name
        for path in [place, *place.rglob('*')] if place.is_dir() else [place]:
            try:
                about = path.lstat()
            except OSError:
                continue
            found[str(path)] = None if path.is_dir() else (about.st_size, about.st_mtime_ns)
    if WINDOWS:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
            try:
                found["the user's path"] = winreg.QueryValueEx(key, 'Path')[0]
            except OSError:
                pass
    return found


if __name__ == '__main__':
    guard()
