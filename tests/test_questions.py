"""The agent's open questions: the list the agent keeps in state/questions.json of what it could not settle,
each with the record or subject it concerns and its recommended answer. The morning page counts them under
To sort, each with its age, and morning prints them for the briefing. Ported from questions.tests.ps1."""
from html import unescape
import re
import unittest

from helpers import applied, new_workspace, po, record_operation, set_proposal, subject_operation, write_json

# Monday 9 March 2026.
MORNING = '2026-03-09T07:12:00+01:00'


def questions_workspace(test):
    """A workspace of Example Bank: the subject mobile-onboarding, the commitment C-2026-001 the tech lead
    owes the PO, and C-2026-002, superseded by the decision D-2026-001."""
    workspace = new_workspace(test)
    set_proposal(workspace, {'operations': [
        subject_operation(),
        record_operation('commitment', title='Write the security file', subject='line 1', owed_to='the PO'),
        record_operation('commitment', title='Present the paper form', subject='line 1', owner='the PO')]})
    applied(test, workspace, '-Today', '2026-03-02')
    set_proposal(workspace, {'operations': [record_operation('decision', title='Drop the paper form', status='taken', decided_by='the sponsor',
                                                             supersedes='C-2026-002')]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def set_questions(workspace, *questions):
    write_json(workspace / 'state' / 'questions.json', {'questions': list(questions)})


def morning(test, workspace):
    run = po(workspace, 'morning', '-Now', MORNING)
    test.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
    return run


def read_page(workspace):
    return (workspace / 'views' / 'morning.html').read_text(encoding='utf-8')


def to_sort(test, workspace):
    """The block To sort of the morning page."""
    found = re.search(r'(?s)<section class="block pg" id="sort".*?</section>', read_page(workspace))
    test.assertIsNotNone(found, 'the block To sort of the morning page')
    return found[0]


def text(html):
    """What a piece of the page reads as: its tags as spaces, its spaces run together."""
    return unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', html)).strip())


class QuestionsTests(unittest.TestCase):
    def test_the_open_questions_are_counted_under_to_sort_the_oldest_first_each_a_line_with_its_age_in_working_days_its_recommended_answer_what_it_concerns_and_a_button_to_answer_it(self):
        """Ported from questions.tests.ps1."""
        workspace = questions_workspace(self)
        set_questions(workspace,
                      {'about': 'C-2026-001', 'question': 'Who writes the security file?', 'recommended': 'The architect.', 'added': '2026-03-09'},
                      {'about': 'mobile-onboarding', 'question': 'Is the selfie check still in the pilot [mobile-onboarding]?',
                       'recommended': 'Yes: keep it.', 'added': '2026-03-04'},
                      {'question': 'Which subject does the card dispute mail belong to?', 'recommended': 'None: leave it unclassified.', 'added': '2026-03-06'})

        run = morning(self, workspace)

        sort = to_sort(self, workspace)
        self.assertRegex(text(re.sub('(?s)</h2>.*$', '', sort)), r'(?i)To sort 3: 3 open question\(s\)', 'the count of To sort')
        rows = [text(row) for row in re.findall(r'(?s)<li class="row prow">.*?</li>', sort)]
        self.assertEqual(['3 working day(s) Is the selfie check still in the pilot [mobile-onboarding]? recommended: Yes: keep it. mobile-onboarding Answer',
                          '1 working day(s) Which subject does the card dispute mail belong to? recommended: None: leave it unclassified. Answer',
                          'New Who writes the security file? recommended: The architect. C-2026-001 Answer'], rows,
                         'lines of To sort: the oldest question, a question about no record, a question of today')
        self.assertRegex(sort, r'(?i)data-ask="Ask me your open question: Who writes the security file\?"', 'the request of the button')
        self.assertRegex(run.stdout, r'(?im)^To sort 3: 3 open question\(s\), Inbox notes: .*$', 'the count printed')
        self.assertRegex(run.stdout, r'(?im)^Open question on \[mobile-onboarding\], open 3 working day\(s\): Is the selfie check still in the pilot '
                                     r'\[mobile-onboarding\]\? Recommended: Yes: keep it\.$', 'a question printed for the briefing')
        self.assertRegex(run.stdout, r'(?im)^Open question, open 1 working day\(s\): Which subject does the card dispute mail belong to\? '
                                     r'Recommended: None: leave it unclassified\.$', 'a question about no record printed')
        self.assertRegex(run.stdout, r'(?im)^Open question on \[C-2026-001\], new today: Who writes the security file\? Recommended: The architect\.$',
                         'a question of today printed')

    def test_a_question_open_five_working_days_or_more_is_printed_with_the_request_to_ask_once_whether_to_drop_it_until_the_agent_has_asked(self):
        """Ported from questions.tests.ps1."""
        workspace = questions_workspace(self)
        set_questions(workspace,
                      {'about': 'C-2026-001', 'question': 'Who writes the security file?', 'recommended': 'The architect.', 'added': '2026-03-02'},
                      {'about': 'C-2026-001', 'question': 'Is the security file due in April?', 'recommended': 'Yes.', 'added': '2026-03-03'},
                      {'about': 'mobile-onboarding', 'question': 'Is the selfie check still in the pilot?', 'recommended': 'Yes.', 'added': '2026-02-27',
                       'drop_asked': True})

        run = morning(self, workspace)

        self.assertRegex(run.stdout, r'(?im)^Open question on \[C-2026-001\], open 5 working day\(s\): Who writes the security file\? '
                                     r'Recommended: The architect\. Ask once whether to drop it\.$', 'five working days')
        self.assertRegex(run.stdout, r'(?im)^Open question on \[C-2026-001\], open 4 working day\(s\): Is the security file due in April\? '
                                     r'Recommended: Yes\.$', 'four working days')
        self.assertRegex(run.stdout, r'(?im)^Open question on \[mobile-onboarding\], open 6 working day\(s\): Is the selfie check still in the pilot\? '
                                     r'Recommended: Yes\.$', 'already asked whether to drop it')

    def test_a_file_of_questions_that_cites_a_record_missing_or_superseded_or_a_question_without_its_text_its_recommended_answer_or_the_date_it_was_added_is_refused_to_sort_says_so_in_red_and_morning_prints_why(self):
        """Ported from questions.tests.ps1."""
        workspace = questions_workspace(self)
        set_questions(workspace,
                      {'about': 'C-2026-099', 'question': 'Who writes it?', 'recommended': 'The architect.', 'added': '2026-03-09'},
                      {'about': 'mobile-onboarding', 'question': 'Still presenting [C-2026-002]?', 'recommended': 'No.', 'added': '2026-03-09'},
                      {'about': 'mobile-onboarding', 'question': 'Who owns the pilot?', 'added': 'Monday'})

        run = morning(self, workspace)

        sort = to_sort(self, workspace)
        # The warning moves from the count of To sort to its source limits, which the count leads to.
        self.assertRegex(sort, '(?i)<a class="coverage-link" href="#source-limits-sort">', 'the count of To sort')
        self.assertRegex(read_page(workspace), '(?is)id="source-limits-sort">.*?<span class="warn"><svg class="i" aria-hidden="true">'
                                               '<use href="#i-warn"/></svg> open questions could not be read</span>', 'what To sort says')
        self.assertNotRegex(sort, '(?i)Who writes it', 'a question of the refused file is shown')
        self.assertRegex(run.stdout, r'(?im)^Not verified: state\\questions\.json\..*\n- C-2026-099 is not in the register\.\n'
                                     r'- C-2026-002 is superseded by D-2026-001\.\n- Question 3 lacks: recommended, added\.$', 'what morning prints')
        self.assertRegex(run.stdout, '(?im)^To sort ', 'the count of To sort printed')
        self.assertNotRegex(run.stdout, '(?im)^Open question', 'a question of the refused file printed')

    def test_without_open_questions_to_sort_says_nothing_of_them(self):
        """Ported from questions.tests.ps1."""
        workspace = questions_workspace(self)
        set_questions(workspace)

        run = po(workspace, 'morning', '-Now', MORNING)

        self.assertRegex(run.stdout, '(?im)^To sort none, Inbox notes: .*$', 'the count printed')


if __name__ == '__main__':
    unittest.main()
