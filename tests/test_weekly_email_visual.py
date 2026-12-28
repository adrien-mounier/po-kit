"""The one-slide visual of the weekly: the only part of the kit that needs packages beyond the
standard library. Without them it names what it lacks and fails; nothing else depends on it.

With them, it is started as the weekly routine starts it, through uv, which brings the packages at
run time: so it runs wherever the tests run, in the cloud, on Windows and on a Mac.
"""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

from helpers import KIT, KIT_ROOT

RENDERER = KIT / 'workspace-template' / 'tools' / 'weekly' / 'email_visual.py'
EXAMPLE = KIT_ROOT / 'tests' / 'fixtures' / 'weekly' / 'email-slide-input.json'
PACKAGES = {'pypdfium2': 'pypdfium2', 'pptx': 'python-pptx', 'reportlab': 'reportlab'}
HAS_PACKAGES = all(importlib.util.find_spec(module) for module in PACKAGES)
# The start the weekly routine gives it.
WITH_PACKAGES = ['uv', 'run', '--no-project', '--python', '3.12', '--with', 'reportlab', '--with', 'python-pptx', '--with', 'pypdfium2', 'python']


def render(output, start=(sys.executable,), example=EXAMPLE):
    return subprocess.run([*start, str(RENDERER), str(example), str(output / 'slide')],
                          capture_output=True, encoding='utf-8', errors='replace')


class EmailVisual(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-slide-')
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)

    def chunks(self, png):
        """The compressed picture of a PNG, piece by piece."""
        at = 8
        while at < len(png):
            size = int.from_bytes(png[at:at + 4], 'big')
            if png[at + 4:at + 8] == b'IDAT':
                yield png[at + 8:at + 8 + size]
            at += size + 12

    @unittest.skipIf(HAS_PACKAGES, 'the packages of the visual are installed here')
    def test_without_its_packages_it_names_them_and_fails(self):
        result = render(self.output)
        self.assertNotEqual(result.returncode, 0)
        for package in PACKAGES.values():
            self.assertIn(package, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_with_its_packages_it_writes_one_slide_from_the_example_input_in_arial_signed_by_the_kit(self):
        result = render(self.output, WITH_PACKAGES)
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual((written['pages'], written['slides']), (1, 1))
        png = (self.output / 'slide.png').read_bytes()
        self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
        width, height = int.from_bytes(png[16:20], 'big'), int.from_bytes(png[20:24], 'big')
        self.assertEqual((width, height), (1800, 1013))
        self.assertGreater(len(set(zlib.decompress(b''.join(self.chunks(png))))), 20, 'the image is drawn, not blank')
        self.assertTrue((self.output / 'slide.pptx').is_file())
        pdf = (self.output / 'slide.pdf').read_bytes()
        # Arial and Arial bold, embedded from where the system keeps them.
        self.assertEqual({b'ArialMT', b'Arial-BoldMT'}, set(re.findall(rb'/FontName /[A-Z]{6}\+([\w-]+)', pdf)), 'the fonts of the PDF')
        self.assertEqual([b'PO Kit'], re.findall(rb'/Author \(([^)]*)\)', pdf), 'the author of the PDF: the kit, never a company')

    def test_a_title_that_would_run_over_the_subtitle_is_refused(self):
        long = self.output / 'long.json'
        long.write_text(json.dumps({**json.loads(EXAMPLE.read_text(encoding='utf-8')), 'title': 'A title far too long for one line ' * 4}), encoding='utf-8')
        result = render(self.output, WITH_PACKAGES, long)
        self.assertNotEqual(0, result.returncode)
        self.assertIn('Shorten the title', result.stderr)


if __name__ == '__main__':
    unittest.main()
