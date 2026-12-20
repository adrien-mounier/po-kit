"""The portfolio view: every active subject under its horizon, with its clearance, under a stamp.
Ported from view.tests.ps1."""
import re
import subprocess
import unittest

from helpers import (KIT, applied, new_workspace, po, read_json, set_collect_proposal, set_proposal, snapshot,
                     subject_operation, workspace_with_subject, write_file, write_json)

MORNING = '2026-03-02T09:15:00+01:00'


def workspace_with_subjects(test, *subjects):
    """A workspace whose register holds these subjects of Example Bank, recorded on 2 March 2026. Each
    one is given as the fields subject_operation replaces or adds."""
    workspace = new_workspace(test)
    set_proposal(workspace, {'operations': [subject_operation(**fields) for fields in subjects]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def git(workspace, *args):
    return subprocess.run(['git', '-C', str(workspace), *args], capture_output=True, encoding='utf-8', check=True).stdout


def register_state(workspace):
    """The register state as the history of the workspace names the register of its last commit."""
    return git(workspace, 'rev-parse', 'HEAD:register').strip()[:12]


def unsaved(workspace, *paths):
    """What git status says is left out of the last commit, under the paths given or everywhere, the
    day page aside: through the launcher, a save ends by writing the day page again, after its commit."""
    return [line for line in git(workspace, 'status', '--porcelain', '--untracked-files=all', '--', *paths).splitlines()
            if not line.endswith('views/morning.html')]


def committed(workspace):
    """The files the last commit of the workspace holds."""
    return git(workspace, 'show', '--name-only', '--format=', 'HEAD').splitlines()


def read_view(workspace):
    return (workspace / 'views' / 'portfolio.md').read_text(encoding='utf-8')


def rows(view, heading):
    """The subjects a view shows under a heading: one line per subject, its cells joined by ' | '.
    Nothing when the heading is absent or has no table."""
    under, found = False, []
    for line in view.splitlines():
        if line.startswith('#'):
            under = line == f'## {heading}'
        elif under and line.startswith('|'):
            found.append(' | '.join(cell.strip() for cell in line.strip('|').split('|')))
    # A table opens with its header and the line under it.
    return '\n'.join(found[2:])


def headings(view):
    return ' '.join(line for line in view.splitlines() if line.startswith('## '))


def stamp(test, workspace, title='Portfolio view', now='Now'):
    """The stamp of the portfolio view: the lines between its title and its first horizon."""
    lines = read_view(workspace).splitlines()
    test.assertEqual(f'# {title}', lines[0], 'first line of the view')
    first = lines.index(f'## {now}')
    test.assertEqual('', lines[1] + lines[first - 1], 'lines around the stamp')
    return '\n'.join(lines[2:first - 1])


def set_default_language(workspace, language):
    """Sets the default language of the workspace, as the PO would in the settings."""
    settings = read_json(workspace / 'settings.json')
    settings['languages']['default'] = language
    write_json(workspace / 'settings.json', settings)


def label_names(labels, under=''):
    """Every label of a language, named by its place in the file, with the places it keeps for values."""
    for name, value in labels.items():
        if isinstance(value, dict):
            yield from label_names(value, f'{under}{name}.')
        else:
            yield under + name + ''.join(sorted(re.findall(r'\{\d\}', value)))


class ViewTests(unittest.TestCase):
    def test_view_writes_the_portfolio_view_an_active_subject_under_its_horizon_with_its_kind_its_clearance_and_its_next_step(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(kind='contribution', clearance='pending', next_step='Draft the target journey'))

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertRegex(view, r'^# Portfolio view\n', 'title of the view')
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Contribution | Pending |  | Draft the target journey', rows(view, 'Now'), 'subjects under Now')
        self.assertRegex(run.stdout, r'(?i)views\\portfolio\.md', 'output')
        self.assertNotEqual(0xEF, (workspace / 'views' / 'portfolio.md').read_bytes()[0], 'the view opens with a byte order mark')

    def test_every_subject_is_under_its_own_horizon_the_horizons_come_as_now_next_later_and_one_without_subject_says_so(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(title='Card dispute handling', horizon='later'),
                                            dict(title='Mobile onboarding', horizon='now'), dict(title='Branch appointment booking', horizon='now'))

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertEqual('## Now ## Next ## Later', headings(view), 'horizons of the view')
        self.assertEqual('Branch appointment booking [branch-appointment-booking] | Product | None |  | \n'
                         'Mobile onboarding [mobile-onboarding] | Product | None |  | ', rows(view, 'Now'), 'subjects under Now')
        self.assertEqual('', rows(view, 'Next'), 'subjects under Next')
        self.assertRegex(view, r'(?i)## Next\r?\n\r?\nNo subject\.\r?\n\r?\n## Later', 'what the view says under Next')
        self.assertEqual('Card dispute handling [card-dispute-handling] | Product | None |  | ', rows(view, 'Later'), 'subjects under Later')

    def test_a_closed_subject_does_not_appear_in_the_portfolio_view_it_leaves_the_view_at_the_apply_that_closes_it(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(title='Paper statements'), dict(title='Mobile onboarding'))
        self.assertIn('paper-statements', read_view(workspace), 'the view before the subject is closed')
        set_proposal(workspace, {'operations': [{'op': 'update', 'id': 'paper-statements', 'interpreted': True, 'fields': {'status': 'closed'},
                                                 'source': {'where': 'conversation with the PO', 'read_on': '2026-03-03'}}]})

        run = po(workspace, 'apply', '-Now', '2026-03-03T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Product | None |  | ', rows(view, 'Now'), 'subjects under Now')
        self.assertNotRegex(view, '(?i)Paper statements|paper-statements', 'the closed subject appears in the view')

    def test_a_cleared_subject_says_who_cleared_it_and_when_and_a_subject_out_of_frame_is_shown_as_such_unlike_a_pending_or_a_cleared_one(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(title='Mobile onboarding', clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20'),
                                            dict(title='Branch kiosks pilot', clearance='out of frame'),
                                            # Who cleared a subject is shown when it is cleared, and only then.
                                            dict(title='Card dispute handling', clearance='pending', cleared_by='the tech lead', cleared_on='2026-01-10'))

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        shown = rows(read_view(workspace), 'Now').split('\n')
        self.assertEqual('Branch kiosks pilot [branch-kiosks-pilot] | Product | **Out of frame** |  | ', shown[0], 'the subject out of frame')
        self.assertEqual('Card dispute handling [card-dispute-handling] | Product | Pending |  | ', shown[1], 'the pending subject')
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Product | Cleared by the sponsor on 2026-02-20 |  | ', shown[2], 'the cleared subject')

    def test_the_next_date_of_a_subject_appears_only_when_it_is_marked_confirmed(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(
            self, dict(title='Mobile onboarding', next_step='Present the target journey to the committee', next_date='2026-03-16', next_date_confirmed=True),
            dict(title='Card dispute handling', next_step='Agree a date with the tech lead', next_date='2026-04-01'))

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        shown = rows(view, 'Now').split('\n')
        self.assertEqual('Card dispute handling [card-dispute-handling] | Product | None |  | Agree a date with the tech lead', shown[0], 'the subject whose date is not confirmed')
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Product | None | 2026-03-16 | Present the target journey to the committee', shown[1], 'the subject whose date is confirmed')
        self.assertNotIn('2026-04-01', view, 'the date that is not confirmed appears in the view')

    def test_what_a_subject_says_stays_in_its_cell_a_bar_or_a_line_break_does_not_break_the_table(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(next_step='Choose: web | app\nthen brief the tech lead'))

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(read_view(workspace), r'(?i)\| Choose: web \\\| app then brief the tech lead \|\r?\n', 'the next step in the view')

    def test_the_view_opens_with_a_stamp_when_it_was_generated_the_register_state_as_the_workspace_history_names_it_and_that_no_collect_has_run_yet(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(f'> Generated: {MORNING}.\n> Register state: {register_state(workspace)}.\n> No collect has run yet: no source is covered.',
                         stamp(self, workspace), 'stamp')

    def test_the_stamp_names_the_last_collect_and_the_sources_it_did_not_cover_whether_the_collect_said_so_or_left_them_unread(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collect_proposal(workspace, '2026-03-02T08:30:00+01:00', ['notes', 'mail'], ['tracker'])
        applied(self, workspace, '-Today', '2026-03-02')

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(stamp(self, workspace), r'(?i)\n> Last collect: 2026-03-02T08:30:00\+01:00\.\n> Sources not covered by the last collect: tracker, chat\.$',
                         'stamp after the first collect')

        # The next collect reads the notes only and says nothing of the rest: the mail an earlier
        # collect read is not covered by this one.
        set_collect_proposal(workspace, '2026-03-03T08:30:00+01:00', ['notes'])
        applied(self, workspace, '-Today', '2026-03-03')

        run = po(workspace, 'view', '-Now', '2026-03-03T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(stamp(self, workspace), r'(?i)\n> Last collect: 2026-03-03T08:30:00\+01:00\.\n> Sources not covered by the last collect: mail, tracker, chat\.$',
                         'stamp after the second collect')

    def test_after_a_collect_that_read_every_source_the_stamp_says_that_none_is_left_uncovered(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collect_proposal(workspace, '2026-03-02T08:30:00+01:00', ['notes', 'mail', 'tracker', 'chat'])
        applied(self, workspace, '-Today', '2026-03-02')

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(stamp(self, workspace), r'(?i)\n> Sources not covered by the last collect: none\.$', 'stamp')

    def test_a_run_given_a_date_as_today_stamps_its_view_on_that_date_and_a_moment_given_as_now_without_its_utc_offset_is_refused(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)

        run = po(workspace, 'view', '-Today', '2026-03-05')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(stamp(self, workspace), r'(?i)^> Generated: 2026-03-05T\d\d:\d\d:\d\d(?:\.\d{1,7})?[+-]\d\d:\d\d\.\n', 'stamp of a run given a date as today')

        before = snapshot(workspace)
        run = po(workspace, 'view', '-Now', '2026-03-02T09:15:00')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r"(?i)must be a date and time with its UTC offset \(as 2026-03-02T08:30:00\+01:00\), not '2026-03-02T09:15:00'", 'output')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_view_fr_writes_every_label_in_french_and_leaves_what_the_subject_says_as_it_is(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(kind='service', horizon='next', clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20',
                                                       next_step='Present the target journey', next_date='2026-03-16', next_date_confirmed=True))

        run = po(workspace, 'view', 'fr', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertEqual(f"> Génération : {MORNING}.\n> État du registre : {register_state(workspace)}.\n"
                         "> Aucune collecte n'a encore eu lieu : aucune source n'est couverte.",
                         stamp(self, workspace, 'Vue portefeuille', 'Maintenant'), 'stamp')
        self.assertEqual('## Maintenant ## Ensuite ## Plus tard', headings(view), 'horizons of the view')
        self.assertRegex(view, r'(?i)## Maintenant\r?\n\r?\nAucun sujet\.\r?\n', 'what the view says under Now')
        self.assertRegex(view, r'(?i)\| Sujet +\| Nature +\| Feu vert +\| Prochaine date \| Prochaine étape \|', 'header of the table')
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Service | Accordé par the sponsor le 2026-02-20 | 2026-03-16 | Present the target journey',
                         rows(view, 'Ensuite'), 'subjects under Next')

    def test_a_french_view_says_of_each_subject_its_kind_and_its_clearance_in_french_and_names_the_sources_the_last_collect_did_not_cover(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(title='Mobile onboarding', kind='product', clearance='pending'),
                                            dict(title='Branch kiosks pilot', kind='contribution', clearance='out of frame'), dict(title='Card dispute handling'))
        set_collect_proposal(workspace, '2026-03-02T08:30:00+01:00', ['notes', 'mail', 'tracker', 'chat'])
        applied(self, workspace, '-Today', '2026-03-02')

        run = po(workspace, 'view', 'fr', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        shown = rows(read_view(workspace), 'Maintenant').split('\n')
        self.assertEqual('Branch kiosks pilot [branch-kiosks-pilot] | Contribution | **Hors cadre** |  | ', shown[0], 'the subject out of frame')
        self.assertEqual('Card dispute handling [card-dispute-handling] | Produit | Aucun |  | ', shown[1], 'the subject without clearance')
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Produit | En attente |  | ', shown[2], 'the pending subject')
        self.assertRegex(stamp(self, workspace, 'Vue portefeuille', 'Maintenant'),
                         r'(?i)\n> Dernière collecte : 2026-03-02T08:30:00\+01:00\.\n> Sources non couvertes par la dernière collecte : aucune\.$', 'stamp')

    def test_view_without_a_language_writes_the_view_in_the_default_language_of_the_settings(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_default_language(workspace, 'fr')

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(read_view(workspace), r'(?i)^# Vue portefeuille\r?\n', 'title of the view in the default language')

        run = po(workspace, 'view', 'en', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(read_view(workspace), r'(?i)^# Portfolio view\r?\n', 'title of the view in the language asked')

    def test_view_in_a_language_the_kit_has_no_labels_for_is_refused_with_the_languages_it_has_and_writes_nothing(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)
        before = snapshot(workspace)

        for language in ('de', '..\\labels\\fr'):
            run = po(workspace, 'view', language, '-Now', MORNING)

            self.assertEqual(1, run.returncode, f'exit code for {language}, with output: {run.stdout}')
            self.assertRegex(run.stdout, f"(?i)Unsupported language '{re.escape(language)}'", f'output for {language}')
            self.assertRegex(run.stdout, r'(?i)Languages: en, fr\.', f'languages listed for {language}')
            self.assertEqual(before, snapshot(workspace), f'files of the workspace for {language}')

    def test_apply_regenerates_the_portfolio_view_for_the_register_it_leaves_in_the_same_commit_as_the_records_it_wrote(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [subject_operation(title='Branch appointment booking', horizon='next')]})

        run = po(workspace, 'apply', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Product | None |  | ', rows(view, 'Now'), 'subjects under Now')
        self.assertEqual('Branch appointment booking [branch-appointment-booking] | Product | None |  | ', rows(view, 'Next'), 'subjects under Next')
        self.assertRegex(stamp(self, workspace), f'(?i)^> Generated: {re.escape(MORNING)}\\.\\n> Register state: {register_state(workspace)}\\.\\n', 'stamp')
        files = committed(workspace)
        self.assertIn('register/subjects/branch-appointment-booking.json', files, 'the last commit lacks the record')
        self.assertIn('views/portfolio.md', files, 'the last commit lacks the portfolio view')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')
        self.assertRegex(run.stdout, r'(?i)views\\portfolio\.md', 'output')

    def test_apply_writes_the_portfolio_view_in_the_default_language_of_the_settings(self):
        """Ported from view.tests.ps1."""
        workspace = new_workspace(self)
        set_default_language(workspace, 'fr')
        set_proposal(workspace, {'operations': [subject_operation()]})

        run = po(workspace, 'apply', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertRegex(view, r'(?i)^# Vue portefeuille\r?\n', 'title of the view')
        self.assertEqual('Mobile onboarding [mobile-onboarding] | Produit | Aucun |  | ', rows(view, 'Maintenant'), 'subjects under Now')

    def test_apply_is_refused_before_anything_is_written_when_the_kit_has_no_labels_for_the_default_language_of_the_settings(self):
        """Ported from view.tests.ps1."""
        workspace = new_workspace(self)
        set_default_language(workspace, 'de')
        write_file(workspace / 'inbox' / 'steering committee.md', 'The sponsor of Example Bank asks for a date.')
        set_proposal(workspace, {'collected_at': '2026-03-02T08:30:00+01:00', 'notes_processed': ['steering committee.md'], 'operations': [subject_operation()]})
        before = snapshot(workspace)

        run = po(workspace, 'apply', '-Now', MORNING)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, "(?i)Unsupported language 'de'", 'output')
        self.assertRegex(run.stdout, r'(?i)languages\.default', 'where the output says the language is set')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_generated_twice_from_the_same_register_state_the_view_is_the_same_apart_from_the_time_it_was_generated(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subjects(self, dict(title='Mobile onboarding', clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20'),
                                            dict(title='Card dispute handling', horizon='later'))
        set_collect_proposal(workspace, '2026-03-02T08:30:00+01:00', ['notes'], ['mail'])
        applied(self, workspace, '-Now', MORNING)
        first = read_view(workspace)

        # At the same moment the view is the very one apply committed.
        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual([], unsaved(workspace), 'changes to the view apply committed')

        run = po(workspace, 'view', '-Now', '2026-03-02T17:40:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        second = read_view(workspace)
        self.assertNotEqual(first, second, 'the view does not say it was generated later')
        self.assertEqual(first, second.replace('2026-03-02T17:40:00+01:00', MORNING), 'the view generated later, its time of generation set aside')

    def test_view_refuses_to_run_when_the_register_differs_from_its_last_commit_as_its_stamp_names_a_committed_register(self):
        """Ported from view.tests.ps1."""
        workspace = workspace_with_subject(self)
        record = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        write_file(record, record.read_text(encoding='utf-8').replace('"now"', '"later"'))
        before = snapshot(workspace)

        run = po(workspace, 'view', '-Now', MORNING)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The register differs from its last commit', 'output')
        self.assertRegex(run.stdout, r'(?i)- modified: register/subjects/mobile-onboarding\.json', 'file listed')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_every_language_of_the_kit_carries_the_same_labels_none_empty_each_with_the_same_places_for_values(self):
        """Ported from view.tests.ps1."""
        files = sorted((KIT / 'workspace-template' / 'tools' / 'labels').glob('*.json'))
        self.assertEqual('en fr', ' '.join(file.stem for file in files), 'languages of the kit')
        english = '\n'.join(sorted(label_names(read_json(files[0]))))
        self.assertRegex(english, r'(?im)^stamp\.generated\{0\}$', 'labels of en')
        self.assertEqual(english, '\n'.join(sorted(label_names(read_json(files[1])))), 'labels of fr')
        for file in files:
            self.assertNotRegex(file.read_text(encoding='utf-8'), r'":\s*""', f'{file.name} holds an empty label')
            self.assertNotEqual(0xEF, file.read_bytes()[0], f'{file.name} opens with a byte order mark')


if __name__ == '__main__':
    unittest.main()
