"""The migration's move of the clearance: a subject out of frame, an employer's phrase, reads missing gate."""
import sys
import unittest

from helpers import git, subject_record, succeeded
from test_migration import fixture_workspace, updated

sys.dont_write_bytecode = True


class MissingGateMigrationTests(unittest.TestCase):
    def test_updating_the_fixture_moves_its_subject_out_of_frame_to_missing_gate_names_it_in_the_summary_keeps_its_history_as_written_and_check_passes(self):
        workspace = fixture_workspace(self)

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('  1 subject out of frame is now missing gate: Branch kiosks pilot [branch-kiosks-pilot]', run.stdout)
        subject = subject_record(workspace, 'branch-kiosks-pilot')
        self.assertEqual('missing gate', subject['clearance'])
        self.assertEqual([('clearance', 'pending', 'out of frame')], [(e['field'], e['previous'], e['new']) for e in subject['history']],
                         'the history as it was written')
        self.assertEqual('2026-03-04', subject['date_updated'], 'the date updated')
        self.assertIn('register/subjects/branch-kiosks-pilot.json', git(workspace, 'show', '--name-only', '--format=', 'HEAD').split())
        succeeded(self, workspace, 'check', '-Today', '2026-03-05')


if __name__ == '__main__':
    unittest.main()
