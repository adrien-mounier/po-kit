"""The side-by-side run, tests/side_by_side.py: the old kit and the kit as it stands walk the same
journey through every fictional workspace, and every difference no row of side-by-side.tsv lists
fails the run.

With every test run: a difference planted in a copy of the kit fails the run, and a row of the
table lets it pass. The whole journey is the cloud's job side-by-side, in shards:
PO_KIT_SIDE_BY_SIDE=<shard>/<shards> walks one shard of the fictional workspaces with the old kit and
the kit as it stands, on Windows, from a clone that holds the fixed point; the first shard also walks
two installs of the kit as it stands, which must walk alike."""
import os
import re
import shutil
import unittest

from helpers import IDENTITY, KIT_ROOT, git, old_kit, temporary_folder
import side_by_side as harness

SHARD = os.environ.get('PO_KIT_SIDE_BY_SIDE')


def planted_kit(test):
    """A copy of the kit as it stands whose check counts its errors in another word: 'errors' for
    'error(s)', in what check and apply print."""
    folder = temporary_folder(test) / 'planted kit'
    for part in ('workspace-template', 'routines', 'scenarios'):
        shutil.copytree(KIT_ROOT / part, folder / part, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(KIT_ROOT / 'install.ps1', folder)
    records = folder / 'workspace-template' / 'tools' / 'records.py'
    text = records.read_bytes()
    test.assertIn(b"error(s), {count['warning']}", text, 'the sentence to plant the difference in')
    records.write_bytes(text.replace(b"error(s), {count['warning']}", b"errors, {count['warning']}"))
    for args in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'A kit with a planted difference']):
        git(folder, *args, env=dict(os.environ, **IDENTITY))
    return harness.kit(folder)


class HarnessTests(unittest.TestCase):
    """The first steps of the template's journey, with the kit as it stands on one side, and on the
    other a copy whose check prints one word otherwise."""

    def test_a_difference_planted_in_one_kit_fails_the_run_at_the_step_that_shows_it(self):
        differences, steps, _ = harness.side_by_side(harness.kit(KIT_ROOT), planted_kit(self), ['template'], limit=3)

        self.assertEqual(3, steps, 'steps walked: the install, preview, then check')
        self.assertEqual([('step 3, check', 'what was printed')], [(d.step, d.what) for d in differences], 'the difference found')
        self.assertRegex(differences[0].old, r'^Check: 0 error\(s\), 1 warning\(s\)\.', 'what the kit as it stands printed')
        self.assertRegex(differences[0].new, r'^Check: 0 errors, 1 warning\(s\)\.', 'what the planted kit printed')

    def test_a_row_of_the_table_lets_the_difference_it_lists_pass(self):
        row = harness.Row('printed', re.compile(r'(?<=Check: 0 )errors?(?:\(s\))?'), 'the planted word')

        differences, _, _ = harness.side_by_side(harness.kit(KIT_ROOT), planted_kit(self), ['template'], rows=[*harness.read_table(), row], limit=3)

        self.assertEqual('', '\n'.join(map(str, differences)), 'differences left once the table lists the planted one')


@unittest.skipUnless(SHARD, 'the side-by-side run is the cloud job side-by-side: set PO_KIT_SIDE_BY_SIDE=1/1 to run it here')
class SideBySideTests(unittest.TestCase):
    """The whole journey. One shard of the fictional workspaces each: PO_KIT_SIDE_BY_SIDE=2/8 runs the
    second of eight; the first shard also walks two installs of the kit as it stands."""

    def setUp(self):
        self.number, self.count = map(int, SHARD.split('/'))

    def test_two_installs_of_the_kit_as_it_stands_walk_the_whole_journey_alike(self):
        if self.number != 1:
            self.skipTest('walked by the first shard')
        kit = harness.kit(KIT_ROOT)

        differences, steps, files = harness.side_by_side(kit, kit, ['template', 'steering-pack'], workers=2)

        self.assertEqual('', '\n'.join(map(str, differences)), 'differences between two installs of one kit')
        self.assertGreater(steps, 100, "steps walked: the template's journey alone takes more")

    def test_the_old_kit_and_the_kit_as_it_stands_walk_every_fictional_workspace_alike(self):
        names = harness.workspaces()[self.number - 1::self.count]

        differences, steps, files = harness.side_by_side(harness.kit(old_kit(), old=True), harness.kit(KIT_ROOT), names, workers=3)

        print(f'\n{len(names)} workspace(s), {steps} steps, {files} files compared.')
        self.assertEqual('', '\n'.join(map(str, differences)), 'differences no row of side-by-side.tsv lists')


if __name__ == '__main__':
    unittest.main()
