"""verify: the safeguard that stops a stored view citing a record that is missing or superseded. Ported
from verify.tests.ps1."""
import re
import subprocess
import unittest

from helpers import (applied, po, record_operation, set_proposal, snapshot, subject_operation, temporary_folder,
                     workspace_with_subject, workspace_with_week, write_file)
from test_export import exported
from test_view import unsaved

STORED = 'views/weekly/2026-03-10.md'


def exported_stamp(test, workspace):
    """The stamp that export gives for the view to write from it, as lines."""
    return [line for line in exported(test, workspace, '2026-03-10', '2026-03-10T09:15:00+01:00').split('\n') if line.startswith('> ')]


def set_stored_view(workspace, lines):
    """Stores a view as the weekly synthesis routine would, and gives its path from the workspace."""
    write_file(workspace / STORED, '\r\n'.join(lines) + '\r\n')
    return STORED


def problems(output):
    """The problems verify lists, one per line."""
    return [line for line in output.split('\n') if line.startswith('- ')]


class VerifyTests(unittest.TestCase):
    def test_verify_succeeds_on_a_stored_view_that_carries_its_stamp_and_cites_in_brackets_records_that_exist_and_are_not_superseded(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        view = set_stored_view(workspace, ['# Weekly synthesis', '', *exported_stamp(self, workspace),
                                           '', '## Progress and commitments', '',
                                           'The sponsor suspended the presentation of the pilot [D-2026-005].',
                                           'The kiosks are ordered for 16 April and the branch managers are briefed on 24 March [C-2026-003, C-2026-006].',
                                           # A record that is done or closed is still a record to cite: only a superseded one is not.
                                           'The committee room is booked [C-2026-005], and the print contract is no longer a risk [R-2026-003].',
                                           'Mobile onboarding [mobile-onboarding] stays cleared [D-2026-005].'])
        before = snapshot(workspace)

        run = po(workspace, 'verify', view)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)^Verified: views/weekly/2026-03-10\.md\b', 'output')
        self.assertRegex(run.stdout, r'(?i)\b6 record\(s\)', 'records cited, each counted once')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_verify_reads_as_text_what_square_brackets_hold_that_is_no_record_identifier_a_ticket_reference_in_a_title_in_the_portfolio_view_and_in_a_synthesis(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        set_proposal(workspace, {'operations': [
            subject_operation(title='Card dispute form [REQ#4521]'),
            record_operation('commitment', title='Review the wording [REQ#4522, REQ#4523] of the form', subject='line 1', owner='the PO')]})
        applied(self, workspace, '-Today', '2026-03-10')

        # apply regenerated the portfolio view, which names the subject by its title.
        run = po(workspace, 'verify', 'views/portfolio.md')

        self.assertRegex((workspace / 'views' / 'portfolio.md').read_text(encoding='utf-8'), r'(?i)\| Card dispute form \[REQ#4521\] \[card-dispute-form-req-4521\] +\|',
                         'the subject in the portfolio view')
        self.assertEqual(0, run.returncode, f'exit code for the portfolio view, with output: {run.stdout}')

        view = set_stored_view(workspace, ['# Weekly synthesis', '', *exported_stamp(self, workspace),
                                           '', '## Progress and commitments', '',
                                           'The card dispute form [REQ#4521] is under way [card-dispute-form-req-4521].',
                                           'The PO reviews the wording [REQ#4522, REQ#4523] of the form [C-2026-007].',
                                           'Nothing else is open [x], as agreed with [the sponsor] and the branch network [branch-network] [].'])

        run = po(workspace, 'verify', view)

        self.assertEqual(0, run.returncode, f'exit code for the synthesis, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)\b2 record\(s\)', 'records cited: the subject and the commitment')

    def test_verify_fails_when_a_cited_record_is_superseded_or_is_a_numbered_identifier_that_the_register_does_not_hold_and_lists_each_identifier_concerned(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        view = set_stored_view(workspace, ['# Weekly synthesis', '', *exported_stamp(self, workspace),
                                           '', '## Progress and commitments', '',
                                           'The onboarding pilot is presented to the retail steering committee on 20 March [C-2026-001].',
                                           # A text in brackets beside them changes nothing.
                                           'The kiosks [REQ#4521] are ordered [C-2026-003, C-2026-099] for the branch network [branch-network].',
                                           'The presentation of 20 March is confirmed [C-2026-001], as the architecture board decided [D-2025-031].'])
        before = snapshot(workspace)

        run = po(workspace, 'verify', view)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)^Not verified: views/weekly/2026-03-10\.md', 'output')
        self.assertEqual(['- C-2026-001 is superseded by D-2026-005.', '- C-2026-099 is not in the register.', '- D-2025-031 is not in the register.'],
                         problems(run.stdout), 'problems listed')
        self.assertNotIn('c-2026-003', run.stdout.lower(), 'the output names a record that is cited rightly')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_verify_fails_on_a_numbered_identifier_that_is_superseded_or_missing_wherever_it_stands_between_square_brackets_beside_a_ticket_reference_after_a_semicolon_among_words(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        view = set_stored_view(workspace, ['# Weekly synthesis', '', *exported_stamp(self, workspace),
                                           '', '## Progress and commitments', '',
                                           'The onboarding pilot is presented on 20 March [C-2026-001, REQ#4521].',
                                           'The kiosks are ordered [C-2026-003; C-2026-099].',
                                           'The architecture board decided [see D-2025-031].'])

        run = po(workspace, 'verify', view)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(['- C-2026-001 is superseded by D-2026-005.', '- C-2026-099 is not in the register.', '- D-2025-031 is not in the register.'],
                         problems(run.stdout), 'problems listed')

    def test_verify_fails_when_the_stamp_is_absent_or_is_not_whole_as_the_register_tool_gives_it(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        stamp = exported_stamp(self, workspace)
        cut = [line for line in stamp if not line.startswith('> Register state:')]
        self.assertEqual(len(stamp) - 1, len(cut), 'lines of the stamp once the register state is cut')
        reworded = [line.replace('> Generated: ', '> Generated on ') for line in stamp]

        for lines in ([], cut, reworded):
            view = set_stored_view(workspace, ['# Weekly synthesis', '', *lines, '', 'The sponsor suspended the presentation of the pilot [D-2026-005].'])

            run = po(workspace, 'verify', view)

            said = ' '.join(lines)
            self.assertEqual(1, run.returncode, f"exit code with the stamp '{said}', with output: {run.stdout}")
            self.assertRegex(run.stdout, '(?im)^- The stamp is absent', f"output with the stamp '{said}'")
            self.assertEqual(1, len(problems(run.stdout)), f"problems listed with the stamp '{said}': {run.stdout}")

    def test_verify_recognises_the_stamp_of_the_views_that_the_register_tool_writes_in_english_and_in_french_before_and_after_a_collect(self):
        """Ported from verify.tests.ps1."""
        for workspace in (workspace_with_subject(self), workspace_with_week(self)):
            for language in ('en', 'fr'):
                written = po(workspace, 'view', language)
                self.assertEqual(0, written.returncode, f'exit code of view {language}, with output: {written.stdout}')

                # The path of the view is taken from the workspace, or absolute.
                path = 'views/portfolio.md' if language == 'en' else workspace / 'views' / 'portfolio.md'
                run = po(workspace, 'verify', path)

                self.assertEqual(0, run.returncode, f"exit code for the view in '{language}', with output: {run.stdout}")
                self.assertRegex(run.stdout, '(?i)^Verified: ', f"output for the view in '{language}'")

    def test_the_next_apply_saves_a_stored_weekly_synthesis_in_the_history_of_the_workspace_and_pushes_it_to_the_backup_with_the_rest(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        backup = temporary_folder(self) / 'backup'
        subprocess.run(['git', 'init', '-q', '--bare', str(backup)], check=True)
        subprocess.run(['git', '-C', str(workspace), 'remote', 'add', 'backup', str(backup)], check=True)
        set_stored_view(workspace, ['# Portfolio view', '', *exported_stamp(self, workspace), '', 'The sponsor suspended the presentation of the pilot [D-2026-005].'])
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Send the kiosk quote to the sponsor', owner='the PO')]})

        applied(self, workspace, '-Today', '2026-03-11')

        pushed = subprocess.run(['git', '--git-dir', str(backup), 'show', '--name-only', '--format=', 'refs/heads/main'],
                                capture_output=True, encoding='utf-8', check=True).stdout.splitlines()
        self.assertIn('views/weekly/2026-03-10.md', pushed, 'the last commit of the backup lacks the weekly synthesis')
        self.assertEqual([], unsaved(workspace, 'views'), 'views left out of the commit')

    def test_verify_without_a_view_or_with_a_path_that_holds_no_file_is_refused(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)

        for arguments in ((), ('views/weekly/2026-03-17.md',), ('views/weekly',)):
            run = po(workspace, 'verify', *arguments)

            self.assertEqual(1, run.returncode, f'exit code of verify {arguments}, with output: {run.stdout}')
            self.assertRegex(run.stdout, '(?i)verify takes the path of a stored view', f'output of verify {arguments}')
            if arguments:
                self.assertRegex(run.stdout, f"(?i)no file at '{re.escape(arguments[0])}'", f'path named by verify {arguments}')

    def test_verify_refuses_to_run_when_the_register_differs_from_its_last_commit_its_verdict_is_on_a_committed_register(self):
        """Ported from verify.tests.ps1."""
        workspace = workspace_with_week(self)
        record = workspace / 'register' / 'commitments' / '2026' / 'C-2026-001.json'
        write_file(record, record.read_text(encoding='utf-8').replace('"superseded"', '"open"'))
        view = set_stored_view(workspace, ['# Weekly synthesis', '', *exported_stamp(self, workspace_with_week(self)), '', 'The pilot is presented on 20 March [C-2026-001].'])

        run = po(workspace, 'verify', view)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The register differs from its last commit', 'output')
        self.assertRegex(run.stdout, r'(?i)- modified: register/commitments/2026/C-2026-001\.json', 'file listed')


if __name__ == '__main__':
    unittest.main()
