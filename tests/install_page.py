"""Installs the kit with the commands of the install page, INSTALL.md, taken from the page as it is written:

    python tests/install_page.py [--from-nothing]

  --from-nothing   for the cloud alone: a machine without uv, which the page's own line installs. Any uv the
                   machine carries is taken off the path first, and the run says so.

It plays the PO's agent on a new computer: it runs, in one session of the shell of this system (Windows PowerShell,
or a Mac's), the lines of steps 1, 4, 5 and 6, then a first command of the launcher. Its places are in the home folder:
"PO Kit", "PO workspace", and the skills folder that the page gives for Claude Code. In place of the kit's address,
git reads this repository, and the kit stays at the commit under test, never put on a release. Git itself is not
installed: a cloud machine has it already, and the run says so.

The page keeps its commands in blocks: "powershell" for Windows, "sh" for a Mac or Git Bash, "shell" for both. Standard
library only, on any Python 3.9 or later, since a machine without uv runs it with its own.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
KIT = Path(os.path.abspath(__file__)).parents[1]
ADDRESS = 'https://github.com/adrien-mounier/po-kit'
WINDOWS = os.name == 'nt'


def commands(windows=WINDOWS):
    """The commands of the page for a system, in its order."""
    page = (KIT / 'INSTALL.md').read_text(encoding='utf-8')
    blocks = re.findall(r'(?ms)^ *```(\w+)\n(.*?)^ *```$', page)
    return [line.strip() for kind, block in blocks if kind in ('shell', 'powershell' if windows else 'sh') for line in block.splitlines()]


def command(*parts, windows=WINDOWS):
    """The one command of the page that holds all these parts."""
    found = [line for line in commands(windows) if all(part in line for part in parts)]
    if len(found) != 1:
        raise SystemExit(f'The install page has {len(found)} commands with {" and ".join(parts)}: one is expected.')
    return found[0]


def steps(home, install_uv, release=None, windows=WINDOWS):
    """The commands an agent runs from the page on a new computer, in order, their places filled in."""
    places = {'<home>': home, '<kit>': f'{home}/PO Kit', '<workspace>': f'{home}/PO workspace', '<skills>': f'{home}/.claude/skills', '<language>': 'en',
              '<release>': release or ''}
    chosen = [] if windows else [command('xcode-select -p', windows=windows)]
    if install_uv:
        chosen += [command('https://astral.sh/uv/install', windows=windows), command('.local', '$env:Path' if windows else 'export PATH', windows=windows)]
    chosen += [command(part, windows=windows) for part in ('git --version', 'uv --version', 'git clone', 'tag --list')]
    chosen += [command('checkout', windows=windows)] if release else []
    chosen += [command('install.py', '-Workspace', windows=windows), command('po.py', 'check', windows=windows)]
    for place, folder in places.items():
        chosen = [line.replace(place, folder) for line in chosen]
    unknown = [line for line in chosen if re.search(r'<[a-z][^<>]*>', line)]
    if unknown:
        raise SystemExit(f'A place of the install page is not known here: {unknown}')
    return chosen


def without_uv(env):
    """The environment of the machine, its path without the folders that hold a uv."""
    path = env['PATH']
    while found := shutil.which('uv', path=path):
        folder = os.path.dirname(found)
        print(f'This machine has a uv already, in {folder}: that folder is taken off the path.')
        path = os.pathsep.join(place for place in path.split(os.pathsep) if os.path.normcase(place.rstrip('\\/')) != os.path.normcase(folder))
    return dict(env, PATH=path)


def run(lines, env):
    """Runs the lines in one session of the system's shell, which stops at the first that fails."""
    with tempfile.TemporaryDirectory(prefix='po-kit-install-page-') as folder:
        script = Path(folder, 'page.ps1' if WINDOWS else 'page.sh')
        if WINDOWS:
            quote = "'"
            text = '$global:LASTEXITCODE = 0\n' + ''.join(
                f"Write-Host '> {line.replace(quote, quote * 2)}'\n{line}\nif (-not $? -or $LASTEXITCODE) {{ exit 1 }}\n" for line in lines)
            shell = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script)]
        else:
            text = 'set -ex\n' + '\n'.join(lines) + '\n'
            # A Mac's own shell; on another system, the one there is.
            shell = [shutil.which('zsh') or shutil.which('bash'), str(script)]
        # Windows PowerShell reads a file without a mark in the machine's own code page.
        script.write_text(text, encoding='utf-8-sig' if WINDOWS else 'utf-8')
        return subprocess.run(shell, env=env, cwd=folder).returncode


def main(args):
    sys.stdout.reconfigure(line_buffering=True)
    from_nothing = '--from-nothing' in args
    env = dict(os.environ, GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0=f'url.{KIT.as_posix()}.insteadOf', GIT_CONFIG_VALUE_0=ADDRESS)
    if from_nothing:
        # It installs a program for the account that runs it: never on somebody's own machine.
        if env.get('GITHUB_ACTIONS') != 'true':
            raise SystemExit('--from-nothing installs uv for this account: it runs in the cloud only. Nothing was done.')
        env = without_uv(env)
    print(f"Git is on this machine already, in {shutil.which('git')}: the page's own way to install it is not tried here.")
    code = run(steps(Path.home().as_posix(), from_nothing), env)
    print('A command of the install page failed: see above.' if code else 'The kit is installed with the commands of the install page.')
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
