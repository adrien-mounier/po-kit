"""The one-slide visual of the weekly: the only part of the kit that needs packages beyond the
standard library. Without them it names what it lacks and fails; nothing else depends on it.

The case with the packages runs only where they are installed, as on the build machine:
    uv run --no-project --with reportlab --with python-pptx --with pymupdf python -m unittest discover -s tests -p test_weekly_email_visual.py
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import KIT_ROOT

RENDERER = KIT_ROOT / 'workspace-template' / 'tools' / 'weekly' / 'email_visual.py'
EXAMPLE = KIT_ROOT / 'tests' / 'fixtures' / 'weekly' / 'email-slide-input.json'
PACKAGES = {'pymupdf': 'pymupdf', 'pptx': 'python-pptx', 'reportlab': 'reportlab'}
HAS_PACKAGES = all(importlib.util.find_spec(module) for module in PACKAGES)


def render(output):
    return subprocess.run([sys.executable, str(RENDERER), str(EXAMPLE), str(output / 'slide')],
                          capture_output=True, encoding='utf-8', errors='replace')


class EmailVisual(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-slide-')
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)

    @unittest.skipIf(HAS_PACKAGES, 'the packages of the visual are installed here')
    def test_without_its_packages_it_names_them_and_fails(self):
        result = render(self.output)
        self.assertNotEqual(result.returncode, 0)
        for package in PACKAGES.values():
            self.assertIn(package, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(list(self.output.iterdir()), [])

    @unittest.skipUnless(HAS_PACKAGES, 'the packages of the visual are not installed here')
    def test_with_its_packages_it_writes_one_slide_from_the_example_input(self):
        result = render(self.output)
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual((written['pages'], written['slides']), (1, 1))
        png = (self.output / 'slide.png').read_bytes()
        self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
        width, height = int.from_bytes(png[16:20], 'big'), int.from_bytes(png[20:24], 'big')
        self.assertEqual((width, height), (1800, 1013))
        for suffix in ('.pdf', '.pptx'):
            self.assertTrue((self.output / ('slide' + suffix)).is_file())


if __name__ == '__main__':
    unittest.main()
