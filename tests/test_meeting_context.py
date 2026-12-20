"""A meeting's occurrence and its subjects on the day page and in its brief, through the register
tool on the fictional workspace of tests/morning_fixture.py: attendance is shown only as confirmed,
and a meeting imports the work of the subjects its note names, never of a shared contact's."""
from copy import deepcopy
import json
import re
import unittest

from morning_fixture import NOW, OTHER, SUBJECT, Fixture, operation, plan as fixture_plan, write


class _Class:
    """Lets the fixture be built once for the class: its cleanups run when the class ends."""

    def __init__(self, cls):
        self.addCleanup = cls.addClassCleanup


class MeetingContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = Fixture(_Class(cls))
        cls.ws = cls.fixture.ws
        f = cls.fixture
        f.proposal(operations=[
            dict(op='update', type='subject', id=SUBJECT, interpreted=True, source=dict(where='Fixture PO', read_on='2026-11-25'),
                 fields=dict(watch_list=dict(people=['Alex'], keywords=['Architecture']), horizon='now')),
            dict(op='update', type='subject', id=OTHER, interpreted=True, source=dict(where='Fixture PO', read_on='2026-11-25'), fields=dict(horizon='next')),
            operation('commitment', 'Assistant estimates', subject=OTHER, owner='Alex'),
            operation('decision', 'Loan decision'),
            operation('decision', 'Assistant decision', subject=OTHER)])
        f.reg('apply')
        cls.base = json.loads((cls.ws / 'state/morning.json').read_text(encoding='utf-8'))
        cls.tree = f.git('rev-parse', 'HEAD:register')

    def note(self, **fields):
        return dict(start='2026-11-25T11:00:00.0000000+07:00', title='Architecture review',
                    key='PO confirms attendance and board output', lacks={}, **fields)

    def occurrence(self, status='held', **fields):
        return dict(status=status, source='Fixture PO debrief', confirmed_at='2026-11-25T12:05:00+07:00', **fields)

    def page(self, notes, asked=False):
        value = deepcopy(self.base)
        value['meetings'] = notes
        write(self.ws / 'state/morning.json', value)
        if asked:
            write(self.ws / 'state/questions.json', dict(questions=[], meetings_asked=[dict(start=notes[0]['start'], title=notes[0]['title'])]))
        self.diagnostics = self.fixture.reg('morning', now='2026-11-25T18:00:00+07:00')
        page = (self.ws / 'views/morning.html').read_text(encoding='utf-8-sig')
        panel = re.search(r'<article[^>]*id="detail-(?:calendar-0|architecture)".*?</article>', page, re.S)
        self.assertIsNotNone(panel)
        self.assertEqual(self.tree, self.fixture.git('rev-parse', 'HEAD:register'))
        return panel[0], page

    def brief(self, *args):
        return self.fixture.reg('brief', *args, now='2026-11-25T18:00:00+07:00')

    def test_confirmed_subject_overrides_shared_contact_and_keeps_followthrough_open(self):
        panel, page = self.page([self.note(subject_ids=[OTHER], occurrence=self.occurrence())])
        self.assertIn('state-done">Done', panel)
        self.assertIn('Assistant estimates', panel)
        self.assertIn('Assistant decision', panel)
        self.assertNotIn('Loan decision', panel)
        self.assertNotIn('Provide the dataset', panel)
        self.assertNotIn(SUBJECT, panel)
        self.assertNotIn('weekly-links', panel)
        self.assertNotIn('Not verified', page)
        brief = self.brief('11:00')
        self.assertIn('Occurrence: held', brief)
        self.assertIn('Assistant estimates', brief)
        self.assertNotIn('Loan decision', brief)
        records = [json.loads(p.read_text(encoding='utf-8')) for p in (self.ws / 'register/commitments').rglob('*.json')]
        self.assertTrue(all(r['status'] == 'open' for r in records))
        self.assertEqual(panel, self.page([self.note(subject_ids=[OTHER], occurrence=self.occurrence())])[0])

    def test_preparation_elapsed_time_and_asked_flag_do_not_complete_meeting(self):
        panel, _ = self.page([self.note()], asked=True)
        self.assertIn('state-scheduled">Scheduled', panel)
        self.assertIn('Subject association unconfirmed', panel)
        self.assertNotIn('Provide the dataset', panel)
        self.assertNotIn('Loan decision', panel)
        self.assertIn('Subject association unconfirmed', self.brief('11:00'))

    def test_explicit_empty_multi_subject_and_correction(self):
        panel, _ = self.page([self.note(subject_ids=[])])
        self.assertNotIn('Assistant estimates', panel)
        self.assertNotIn('Provide the dataset', panel)
        panel, _ = self.page([self.note(subject_ids=[SUBJECT, OTHER])])
        self.assertIn('Assistant estimates', panel)
        self.assertIn('Provide the dataset', panel)
        panel, _ = self.page([self.note(subject_ids=[OTHER], occurrence=self.occurrence('cancelled'))])
        self.assertIn('state-cancelled">Cancelled', panel)
        self.assertNotIn('Loan decision', panel)

    def test_explicit_statuses_and_unknown_keep_distinct_meaning(self):
        for status, expected in [('not_attended', 'Not attended'), ('cancelled', 'Cancelled'), ('unknown', 'Scheduled'), ('scheduled', 'Scheduled')]:
            with self.subTest(status=status):
                panel, _ = self.page([self.note(subject_ids=[], occurrence=self.occurrence(status))])
                self.assertIn('>' + expected + '</strong>', panel)
                self.assertNotIn('state-done', panel)

    def test_invalid_scope_duplicate_note_and_future_attendance_are_rejected(self):
        valid = self.note(subject_ids=[OTHER], occurrence=self.occurrence())
        invalid = [self.note(subject_ids=['missing']), self.note(subject_ids=['C-2026-001']),
                   self.note(subject_ids=OTHER), self.note(subject_ids=None),
                   self.note(subject_ids=[OTHER, OTHER]),
                   self.note(occurrence=dict(status='held', source='Fixture', confirmed_at='2026-11-26T18:00:00+07:00')),
                   self.note(occurrence=dict(status='held', source='', confirmed_at='2026-11-25T12:05:00+07:00'))]
        for notes in [[n] for n in invalid] + [[valid, deepcopy(valid)]]:
            with self.subTest(notes=notes):
                panel, page = self.page(notes)
                self.assertIn('Not verified: state', self.diagnostics)
                self.assertTrue('refused warn' in page)
                self.assertNotIn('state-done', panel)
                self.assertNotIn('Assistant estimates', panel)

    def test_generic_weekly_does_not_import_portfolio_work_or_weekly_actions(self):
        _, page = self.page([])
        panel = re.search(r'<article[^>]*id="detail-calendar-1".*?</article>', page, re.S)[0]
        self.assertNotIn('Provide the dataset', panel)
        self.assertNotIn('Assistant estimates', panel)
        self.assertNotIn('weekly-links', panel)
        self.assertIn('Subject association unconfirmed', panel)

    def test_explicit_po_weekly_without_native_id_keeps_intentional_aggregation(self):
        path = self.ws / 'state/calendar.json'
        before = path.read_bytes()
        calendar = json.loads(before)
        calendar['meetings'][1]['kind'] = 'weekly'
        write(path, calendar)
        try:
            _, page = self.page([])
            panel = re.search(r'<article[^>]*id="detail-calendar-1".*?</article>', page, re.S)[0]
            self.assertIn('Provide the dataset', panel)
            self.assertIn('Assistant estimates', panel)
            self.assertIn('weekly-links', panel)
        finally:
            path.write_bytes(before)

    def test_z_agreed_meeting_preserves_times_and_filters_unrelated_preparation_records(self):
        plan = fixture_plan()
        block = next(b for b in plan['blocks'] if b['id'] == 'architecture')
        block['record_ids'] = ['C-2026-001']
        path = self.fixture.root / 'meeting-plan.json'
        write(path, plan)
        shown = json.loads(self.fixture.reg('dayplan', 'preview', str(path)))
        self.fixture.launch('dayplan', 'agree', str(path), '--candidate', shown['candidate_hash'],
                            '--expected-plan', shown['expected_plan'], '--source', 'Fixture PO agreement')
        before = (self.ws / 'state/day-plan.json').read_bytes()
        try:
            panel, _ = self.page([self.note(subject_ids=[OTHER], occurrence=self.occurrence())])
            self.assertIn('state-done">Done', panel)
            self.assertIn('Assistant estimates', panel)
            self.assertNotIn('Provide the dataset', panel)
            self.assertEqual(before, (self.ws / 'state/day-plan.json').read_bytes())
        finally:
            # The class's later cases show the calendar alone.
            (self.ws / 'state/day-plan.json').unlink()


if __name__ == '__main__':
    unittest.main()
