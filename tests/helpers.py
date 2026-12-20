"""Shared by the Python tests, as helpers.ps1 is by the PowerShell ones. Standard library only.

Run every Python test of the kit, from its root:

    uv run --no-project python -m unittest discover -s tests

A test file is any tests/test_*.py. Adding one needs no change anywhere.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent


def new_workspace(test):
    """A fresh workspace for one test: the kit's template, under version control, with one first
    commit. It is removed when the test ends."""
    temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-')
    test.addCleanup(temporary.cleanup)
    workspace = Path(temporary.name) / 'workspace'
    shutil.copytree(KIT_ROOT / 'workspace-template', workspace)
    for args in (['init', '-q', '-b', 'main'], ['config', 'user.name', 'PO Kit tests'],
                 ['config', 'user.email', 'tests@example.com'], ['config', 'core.autocrlf', 'false'],
                 ['add', '-A'], ['commit', '-q', '-m', 'Empty workspace']):
        subprocess.run(['git', '-C', str(workspace), *args], check=True)
    return workspace
