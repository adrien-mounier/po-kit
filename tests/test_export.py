"""export: the digest of the register that the weekly synthesis is written from. Ported from
export.tests.ps1."""
import unittest

from helpers import (applied, po, read_json, record_operation, set_proposal, snapshot, update_operation, workspace_with_subject,
                     workspace_with_week, write_file, write_json)
from test_view import read_view, register_state

TUESDAY = '2026-03-10T09:15:00+01:00'


def exported(test, workspace, since, now=TUESDAY):
    """What export prints for the period that starts on a day; the test fails unless it succeeds."""
    run = po(workspace, 'export', since, '-Now', now)
    test.assertEqual(0, run.returncode, f'exit code of export since {since}, with output: {run.stdout}')
    return run.stdout


def week_export(test):
    """What export prints for the week of workspace_with_week, since 2026-03-10."""
    return exported(test, workspace_with_week(test), '2026-03-10')


def section(export, heading):
    """The lines an export holds under a heading, the empty ones left out."""
    under, found = False, []
    for line in export.splitlines():
        if line.startswith('## '):
            under = line == f'## {heading}'
        elif under and line:
            found.append(line)
    return '\n'.join(found)


def set_sponsor_language(workspace, language):
    settings = read_json(workspace / 'settings.json')
    settings['languages']['sponsor'] = language
    write_json(workspace / 'settings.json', settings)


class ExportTests(unittest.TestCase):
    def test_export_lists_the_active_subjects_each_with_its_horizon_its_clearance_and_its_client_banks(self):
        """Ported from export.tests.ps1."""
        self.assertEqual('\n'.join([
            '- Branch kiosks pilot [branch-kiosks-pilot] | subject | reported | horizon: next | clearance: out of frame | banks: all',
            '- Mobile onboarding [mobile-onboarding] | subject | fact | horizon: now | clearance: cleared by the sponsor on 2026-02-20 | banks: all',
        ]), section(week_export(self), 'Active subjects'), 'active subjects')

    def test_export_lists_what_changed_since_the_date_given_that_date_included_each_record_recorded_since_and_each_field_corrected_since_with_its_previous_and_its_new_value(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_week(self)
        self.assertEqual('\n'.join([
            '- Order the kiosks [C-2026-003] | commitment | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-02 | status: open | owner: the tech lead | due date: 2026-04-16 | changed 2026-03-10: due_date: 2026-04-02 -> 2026-04-16',
            '- Book the committee room [C-2026-005] | commitment | fact | subject: mobile-onboarding | date of fact: 2026-03-02 | status: done | owner: the PO | due date: 2026-03-06 | changed 2026-03-10: status: open -> done',
            '- Brief the branch managers [C-2026-006] | commitment | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-09 | status: open | owner: the PO | due date: 2026-03-24 | recorded 2026-03-10',
            '- Suspend the presentation of the pilot [D-2026-005] | decision | fact | subject: mobile-onboarding | date of fact: 2026-03-09 | status: taken | decided by: the sponsor | recorded 2026-03-10',
            '- Customers keep asking for paper [R-2026-004] | risk | fact | subject: mobile-onboarding | date of fact: 2026-03-02 | status: open | severity: watch | changed 2026-03-10: subject',
        ]), section(exported(self, workspace, '2026-03-10'), 'Changes since 2026-03-10'), 'changes since the day of the second apply')

        self.assertEqual('None.', section(exported(self, workspace, '2026-03-11'), 'Changes since 2026-03-11'), 'changes since the day after')

        # Since the day of the first apply, every record the export lists was recorded or changed.
        changes = section(exported(self, workspace, '2026-03-03'), 'Changes since 2026-03-03').split('\n')
        self.assertEqual(15, len(changes), 'records changed since the first apply, in: ' + '\n'.join(changes))
        self.assertIn('- Order the kiosks [C-2026-003] | commitment | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-02 | status: open | owner: the tech lead | due date: 2026-04-16 | recorded 2026-03-03 | changed 2026-03-10: due_date: 2026-04-02 -> 2026-04-16',
                      changes, 'the record recorded then corrected')

    def test_export_lists_the_open_commitments_with_owner_and_due_date_and_says_so_when_either_is_missing(self):
        """Ported from export.tests.ps1."""
        self.assertEqual('\n'.join([
            '- Send the onboarding figures to the sponsor [C-2026-002] | commitment | reported | subject: mobile-onboarding | date of fact: 2026-03-02 | status: open | owner: missing | due date: missing',
            '- Order the kiosks [C-2026-003] | commitment | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-02 | status: open | owner: the tech lead | due date: 2026-04-16',
            # Still open on a subject that is closed: someone still owes it.
            '- Archive the paper statement templates [C-2026-004] | commitment | fact | subject: paper-statements (closed) | date of fact: 2026-03-02 | status: open | owner: the PO | due date: missing',
            '- Brief the branch managers [C-2026-006] | commitment | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-09 | status: open | owner: the PO | due date: 2026-03-24',
        ]), section(week_export(self), 'Open commitments'), 'open commitments')

    def test_export_lists_the_pending_decisions_grouped_by_the_person_awaited_whatever_the_case_of_the_name_and_says_so_when_the_person_or_the_date_is_missing(self):
        """Ported from export.tests.ps1."""
        self.assertEqual('\n'.join([
            '### Awaited from: missing',
            '- Keep or drop the paper option at onboarding [D-2026-004] | decision | fact | subject: mobile-onboarding | date of fact: 2026-03-02 | status: pending | needed from: missing | needed by: 2026-04-30',
            '### Awaited from: the sponsor',
            '- Choose the pilot branches [D-2026-001] | decision | fact | subject: mobile-onboarding | date of fact: 2026-03-02 | status: pending | needed from: the sponsor | needed by: 2026-03-27',
            '- Name the kiosk supplier [D-2026-003] | decision | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-02 | status: pending | needed from: The sponsor | needed by: missing',
            '### Awaited from: the tech lead',
            '- Fund the kiosk maintenance [D-2026-002] | decision | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-02 | status: pending | needed from: the tech lead | needed by: missing',
        ]), section(week_export(self), 'Pending decisions'), 'pending decisions')

    def test_export_says_how_each_source_is_covered_its_mode_whether_the_last_collect_read_it_and_how_far_it_was_last_read(self):
        """Ported from export.tests.ps1."""
        self.assertEqual('\n'.join([
            '- notes | mode: folder | covered: yes | read up to 2026-03-10T08:12:00+01:00 by the collect of 2026-03-10T08:30:00+01:00: 2 item(s)',
            '- mail | mode: folder | covered: no | read up to 2026-03-03T08:20:00+01:00 by the collect of 2026-03-03T08:30:00+01:00: 14 item(s)',
            '- tracker | mode: off | covered: no | never read',
            '- chat | mode: off | covered: no | never read',
        ]), section(week_export(self), 'Coverage per source'), 'coverage after two collects')

        self.assertEqual('\n'.join([
            '- notes | mode: folder | covered: no | never read',
            '- mail | mode: off | covered: no | never read',
            '- tracker | mode: off | covered: no | never read',
            '- chat | mode: off | covered: no | never read',
        ]), section(exported(self, workspace_with_subject(self), '2026-03-02'), 'Coverage per source'), 'coverage before any collect')

    def test_export_says_of_a_source_that_the_last_collect_stopped_at_the_cap_so_that_the_synthesis_can_say_it_was_read_only_in_part(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'collected_at': '2026-03-10T08:30:00+01:00', 'sources_read': [
            {'source': 'notes', 'cutoff': '2026-03-10T08:30:00+01:00', 'items': 1},
            {'source': 'mail', 'cutoff': '2026-03-09T16:45:00+01:00', 'items': 50, 'cap_reached': True}]})
        applied(self, workspace, '-Today', '2026-03-10')

        export = exported(self, workspace, '2026-03-10')

        self.assertEqual('\n'.join([
            '- notes | mode: folder | covered: yes | read up to 2026-03-10T08:30:00+01:00 by the collect of 2026-03-10T08:30:00+01:00: 1 item(s)',
            '- mail | mode: off | covered: yes | read up to 2026-03-09T16:45:00+01:00 by the collect of 2026-03-10T08:30:00+01:00: 50 item(s), cap reached: the rest waits for the next collect',
            '- tracker | mode: off | covered: no | never read',
            '- chat | mode: off | covered: no | never read',
        ]), section(export, 'Coverage per source'), 'coverage after a collect that stopped at the cap')

    def test_export_ends_with_the_portfolio_view_as_view_writes_it_under_its_stamp_in_the_language_of_the_sponsor(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_week(self)

        for language, now in (('fr', 'Maintenant'), ('en', 'Now')):
            set_sponsor_language(workspace, language)
            export = exported(self, workspace, '2026-03-10')
            view = po(workspace, 'view', language, '-Now', TUESDAY)
            self.assertEqual(0, view.returncode, f'exit code of view {language}, with output: {view.stdout}')

            # The view: its title, its stamp, then every subject under its horizon.
            written = read_view(workspace).replace('\r\n', '\n')
            horizons = written[written.index(f'## {now}\n'):]
            self.assertRegex(horizons, r'(?i)\| Mobile onboarding \[mobile-onboarding\] +\| ', f"the view written in '{language}'")
            self.assertTrue(export.endswith(f'\n## Portfolio view\n\n{horizons}'), f"the export does not end with the portfolio view in '{language}':\n{export}")

    def test_export_counts_the_records_attached_to_each_objective_of_the_settings(self):
        """Ported from export.tests.ps1."""
        # Three records name the objective 3: one is closed. The record that names the objective 5 is a
        # commitment still open on a closed subject.
        self.assertEqual('\n'.join([
            '- Objective 1, Halve the time to open an account: 3 record(s)',
            '- Objective 3, Bring the branch network on board: 1 record(s)',
            '- Objective 5, Retire the paper statements: 1 record(s)',
        ]), section(week_export(self), 'Records per objective'), 'records per objective')

    def test_a_record_that_is_superseded_or_closed_and_a_closed_subject_are_listed_in_no_section_and_their_identifiers_are_cited_nowhere_in_the_export(self):
        """Ported from export.tests.ps1."""
        # Since the first apply, so that the export says all it can of every record.
        export = exported(self, workspace_with_week(self), '2026-03-03')

        for text in ('C-2026-001', 'Present the onboarding pilot', 'R-2026-003', 'The print contract', '[paper-statements]', 'Paper statements'):
            self.assertNotIn(text, export, f"'{text}' appears in the export")
        # The record that supersedes, and the record that left the closed subject, are listed.
        self.assertRegex(export, r'(?im)^- Suspend the presentation of the pilot \[D-2026-005\] ', 'the decision that supersedes the commitment')
        self.assertRegex(export, r'(?im)^- Customers keep asking for paper \[R-2026-004\] ', 'the risk that left the closed subject')

    def test_a_commitment_a_decision_or_a_risk_still_open_on_a_closed_subject_is_listed_and_its_line_says_that_its_subject_is_closed_what_is_done_taken_or_closed_on_that_subject_stays_out(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment', title='Hand the onboarding guide over to the branch network', owner='the PO'),
            record_operation('commitment', title='Book the committee room', status='done'),
            record_operation('decision', title='Choose who maintains the onboarding guide', needed_from='the sponsor'),
            record_operation('decision', title='Stop the pilot', status='taken', decided_by='the sponsor'),
            record_operation('risk', title='Nobody maintains the onboarding guide'),
            record_operation('risk', title='The pilot branches are not staffed', status='closed'),
            update_operation('mobile-onboarding', status='closed')]})
        applied(self, workspace, '-Today', '2026-03-10')

        export = exported(self, workspace, '2026-03-10')

        said = 'fact | subject: mobile-onboarding (closed) | date of fact: 2026-03-02'
        self.assertEqual(f'- Hand the onboarding guide over to the branch network [C-2026-001] | commitment | {said} | status: open | owner: the PO | due date: missing',
                         section(export, 'Open commitments'), 'open commitments')
        self.assertEqual(f'### Awaited from: the sponsor\n- Choose who maintains the onboarding guide [D-2026-001] | decision | {said} | status: pending | needed from: the sponsor | needed by: missing',
                         section(export, 'Pending decisions'), 'pending decisions')
        self.assertEqual(f'- Nobody maintains the onboarding guide [R-2026-001] | risk | {said} | status: open | severity: watch', section(export, 'Open risks'), 'open risks')
        self.assertEqual('None.', section(export, 'Active subjects'), 'active subjects')
        for text in ('C-2026-002', 'Book the committee room', 'D-2026-002', 'Stop the pilot', 'R-2026-002', 'not staffed', '[mobile-onboarding]', 'Mobile onboarding'):
            self.assertNotIn(text, export, f"'{text}' appears in the export")

    def test_export_includes_the_stamp_of_the_view_to_write_from_it_as_view_writes_it_in_the_language_of_the_sponsor(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_week(self)
        english = (f'> Generated: {TUESDAY}.\n> Register state: {register_state(workspace)}.\n'
                   '> Last collect: 2026-03-10T08:30:00+01:00.\n> Sources not covered by the last collect: mail, tracker, chat.')
        week = week_export(self)
        self.assertEqual(english, section(week, 'Stamp'), 'stamp when the sponsor reads English')

        set_sponsor_language(workspace, 'fr')
        export = exported(self, workspace, '2026-03-10')
        view = po(workspace, 'view', 'fr', '-Now', TUESDAY)
        self.assertEqual(0, view.returncode, f'exit code of view fr, with output: {view.stdout}')
        french = '\n'.join(line for line in read_view(workspace).splitlines() if line.startswith('> '))
        self.assertRegex(french, '(?i)registre : ', 'the stamp of the French portfolio view')
        self.assertEqual(french, section(export, 'Stamp'), 'stamp when the sponsor reads French')
        # Only the stamp is in the language: the export is read by the agent, as the preview is.
        self.assertEqual(section(week, 'Open commitments'), section(export, 'Open commitments'), 'open commitments when the sponsor reads French')

    def test_export_writes_nothing_in_the_workspace_and_prints_the_same_for_the_same_register_state_and_the_same_dates(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_week(self)
        before = snapshot(workspace)

        export = exported(self, workspace, '2026-03-10')

        self.assertRegex(export, '(?i)^# Export of the register since 2026-03-10\n', 'first line of the export')
        # week_export runs the same command on another workspace that holds the same register.
        self.assertEqual(week_export(self), export, 'the export printed a second time')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_export_without_the_date_its_period_starts_on_with_a_date_that_is_not_an_iso_date_or_for_a_sponsor_whose_language_has_no_labels_is_refused(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_week(self)
        before = snapshot(workspace)
        refusals = [
            ((), None, r'export takes the date its period starts on, as an ISO date \(yyyy-mm-dd\)'),
            (('10/03/2026',), None, r"as an ISO date \(yyyy-mm-dd\), not '10/03/2026'"),
            (('fr',), None, r"as an ISO date \(yyyy-mm-dd\), not 'fr'"),
            (('2026-03-10',), 'de', r"Unsupported language 'de'.*Languages: en, fr\..*languages\.sponsor for export"),
        ]
        for arguments, sponsor, reason in refusals:
            if sponsor:
                set_sponsor_language(workspace, sponsor)
                before = snapshot(workspace)
            run = po(workspace, 'export', *arguments, '-Now', TUESDAY)

            self.assertEqual(1, run.returncode, f'exit code of export {arguments}, with output: {run.stdout}')
            self.assertRegex(run.stdout, '(?i)' + reason, f'output of export {arguments}')
            self.assertNotIn('## ', run.stdout, f'export {arguments} printed a section')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_export_refuses_to_run_when_the_register_differs_from_its_last_commit_as_its_stamp_names_a_committed_register(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_week(self)
        record = workspace / 'register' / 'commitments' / '2026' / 'C-2026-001.json'
        write_file(record, record.read_text(encoding='utf-8').replace('"superseded"', '"open"'))

        run = po(workspace, 'export', '2026-03-10', '-Now', TUESDAY)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The register differs from its last commit', 'output')
        self.assertRegex(run.stdout, r'(?i)- modified: register/commitments/2026/C-2026-001\.json', 'file listed')
        self.assertNotIn('## ', run.stdout, 'export printed a section')

    def test_export_shows_the_next_date_of_a_subject_only_once_it_is_confirmed_as_the_portfolio_view_does_among_the_changes_too(self):
        """Ported from export.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', next_step='Present the target journey', next_date='2026-04-01')]})
        applied(self, workspace, '-Today', '2026-03-10')

        export = exported(self, workspace, '2026-03-10', '2026-03-10T09:15:00+01:00')

        self.assertRegex(export, r'(?i)changed 2026-03-10: next_step: \(none\) -> Present the target journey', 'the change of the next step')
        self.assertNotIn('2026-04-01', export, 'the date that is not confirmed appears in the export')

        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', next_date_confirmed=True)]})
        applied(self, workspace, '-Today', '2026-03-11')

        export = po(workspace, 'export', '2026-03-10', '-Now', '2026-03-11T09:15:00+01:00').stdout

        self.assertRegex(export, r'(?i)changed 2026-03-10: next_date: \(none\) -> 2026-04-01', 'the change of the next date, once confirmed')

    def test_export_lists_the_open_risks_with_their_severity_the_urgent_ones_first(self):
        """Ported from export.tests.ps1."""
        self.assertEqual('\n'.join([
            '- The kiosk supplier may withdraw [R-2026-002] | risk | fact | subject: branch-kiosks-pilot | date of fact: 2026-03-02 | status: open | severity: urgent | owner: the tech lead',
            '- The pilot branches are not staffed [R-2026-001] | risk | hypothesis | subject: mobile-onboarding | date of fact: 2026-03-02 | status: open | severity: watch',
            '- Customers keep asking for paper [R-2026-004] | risk | fact | subject: mobile-onboarding | date of fact: 2026-03-02 | status: open | severity: watch',
        ]), section(week_export(self), 'Open risks'), 'open risks')


if __name__ == '__main__':
    unittest.main()
