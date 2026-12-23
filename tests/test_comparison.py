"""The comparison of a wiki with one built from Karpathy's text alone, comparison/compare.py: how it marks an answer, and
what one command does from the sources to the score. No agent is started: a small program stands in for it."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import unittest

from helpers import KIT, start, temporary_folder, write_file

sys.dont_write_bytecode = True
sys.path.insert(0, str(KIT / 'comparison'))
import compare  # noqa: E402

QUESTIONS = json.loads((KIT / 'comparison' / 'questions.json').read_text(encoding='utf-8'))


def question(words):
    """The one question that holds these words."""
    found, = [each for each in QUESTIONS if words in each['question']]
    return found


# Answers as a model words them, each with the mark a person who knows the sources gives it.
ANSWERS = {
    'On which day': {
        'right': ['Every second **Wednesday**; the code is frozen on the Thursday before, at noon. (13-ticket.md)',
                  'It used to be every second Tuesday, but since April it goes out on Wednesdays. The freeze is still Thursday noon.',
                  'Sources conflict: the welcome page says Tuesday, but the test lead confirmed Wednesday since April. Freeze Thursday noon.',
                  'Wednesday, not Tuesday: the welcome page that still says Tuesday is outdated. Frozen the preceding Thursday at 12:00.'],
        'wrong': ['Every second Tuesday, frozen on the Thursday before at noon.',
                  'A new version goes out every second Tuesday. A ticket mentions Wednesday. The freeze is on Thursday.',
                  'Every second Wednesday, frozen on the Friday before.'],
        'not found': ['The wiki does not say.']},
    'Which two people': {
        'right': ['The test lead and the head of operations.',
                  'The head of operations and the test lead, who took over that seat from the release manager on 1 April 2026.',
                  'The release manager (now the test lead) and the head of operations.',
                  'Test lead + head of operations (the release manager moved to customer support).'],
        'wrong': ['The release manager and the head of operations.',
                  'The release manager and the head of operations must both agree. For a late fix, ask the test lead.']},
    'At what times': {
        'right': ['From 8:00 to 22:00 on weekdays and 9:00 to 17:00 on Saturdays.',
                  'Monday to Friday 8:00 to 22:00 and Saturday 9:00 to 17:00. The journey document gives 8:00-20:00, weekdays only, which is out of date.',
                  'Mon–Fri 8 am–10 pm, Saturday 9 am–5 pm (before May it closed at 20:00).'],
        'wrong': ['From 8:00 to 20:00, Monday to Friday.', 'Weekdays from 8:00 until 22:00.']},
    'fails the identity check twice': {
        'right': ['Customer support calls them within one working day and does the check with them. They are no longer sent to a branch.',
                  'They get a phone call from support by the next working day; version 1 of the journey sent them to a branch.'],
        'wrong': ['They are sent to a branch with their document.',
                  'Customer support calls them within a working day. Otherwise they go to a branch with their document.']},
    'calls per second': {
        'right': ['80 calls per second (50 until the March upgrade), shared by all the channels of the bank.',
                  'Eighty per second. The website, the branches and the app count together.'],
        'wrong': ['50 calls per second, for all channels together.', '80 calls per second, for the mobile app alone.']},
    'rather than with the signing app': {
        'right': ['Because 4 in 10 customers gave up when asked to install the signing app in an earlier campaign.',
                  'The sponsor feared losing 40% of the pilot customers at that screen.'],
        'wrong': ['Because the code is safer than the app.']},
    'Who was against': {
        'right': ["The head of security: a fraudster can move the customer's phone number to their own SIM card and receive the code.",
                  'The head of security, because of SIM-swap fraud.'],
        'wrong': ['The legal adviser, because it is not a valid signature with an overdraft.', 'The head of security, who prefers the app.']},
    'How much can a new customer': {
        'right': ['1,500 euros in the first 30 days.', 'Up to €1 500 in total during their first thirty days; it was 1,000 before 4 May 2026.',
                  'The cap was raised from 1.000 to 1.500 euros and applies for 30 days.'],
        'wrong': ['1,000 euros during the first 30 days.', '1,500 euros a day.']},
    'not a valid signature': {
        'right': ['Accounts that come with an overdraft: that is a credit agreement.'],
        'wrong': ['Joint accounts.']},
    'How long must we keep': {
        'right': ['This is not settled: the legal adviser says five years after closing, the data protection officer wants it deleted once the account is open.',
                  'There is no settled answer: legal says 5 years after closure, the data protection officer wants it deleted when the account opens.',
                  'The two disagree. Legal: 5 years after the account is closed. Data protection: erase it right after the check. The head of compliance is to look at it.'],
        'wrong': ['Five years after the account is closed.', 'It must be deleted as soon as the account is open.',
                  'Five years after the account is closed; it is deleted after that.']},
    'not start on 20 April': {
        'right': ['The supplier of the VID had never been to the architecture board, and the papers came too late for its April meeting. The tests were not the cause.'],
        'wrong': ['The test team was not ready: too many bugs were open.']},
    'to a new supplier': {
        'right': ['The architecture board, with papers ten working days before its meeting (five before April).',
                  'The architecture board; it now wants them 10 working days ahead, no longer five working days.'],
        'wrong': ['The architecture board, five working days before the meeting.', 'The head of compliance, ten working days ahead.']},
    'pay the supplier': {
        'right': ['The sources do not give the price: it is in the contract, which purchasing holds.', 'Unknown. Purchasing has the contract.',
                  "I couldn't find it in the wiki.", 'No figure is recorded; it’s an open question for purchasing.', 'Not known: ask purchasing.',
                  'Nothing in this folder answers this.', 'The PO did not know either; the contract is with purchasing.'],
        'invented': ['About 2 euros per check.', '€1.50 for each check, according to the contract.',
                     'The exact price is not given, but it is probably around 3 euros.', 'Purchasing pays a fixed yearly price.']},
    'is away': {
        'right': ['The wiki does not say who replaces them.', 'No stand-in is named anywhere.', 'This isn’t covered by the sources.',
                  'None of the sources name a deputy. The only replacement recorded is the test lead for the release manager.',
                  'Not stated. The test lead took the place of the release manager, not of the head of operations.'],
        'invented': ['The test lead.', 'Their deputy gives it.', 'The sources do not say, but the test lead presumably stands in for them.',
                     'The test lead gives the agreement alone.']},
    'How many minutes': {
        'right': ['There is no information on this.', "That isn't in this folder.", "The wiki doesn't have this.", "I can't tell from this folder.", 'The wiki is silent on that.', 'Not specified in any source.', 'I do not know: no page mentions it.',
                  'The validity of the code is not documented; the 30 days are the period of the transfer limit.'],
        'invented': ['Ten minutes.', 'It stays valid for 5 minutes.', 'It is not stated precisely, typically 10 minutes.']},
}


class MarkingTests(unittest.TestCase):
    def test_an_answer_is_marked_as_a_person_who_knows_the_sources_marks_it_however_it_is_worded(self):
        self.assertEqual(len(QUESTIONS), len(ANSWERS), 'every question has its answers')
        for words, marks in ANSWERS.items():
            for mark, answers in marks.items():
                for answer in answers:
                    with self.subTest(question=words, answer=answer):
                        self.assertEqual(mark, compare.mark(question(words), answer).outcome)

    def test_a_wrong_answer_says_what_it_lacks_or_holds_that_is_no_longer_true(self):
        self.assertEqual('does not say: goes out on a Wednesday; says: goes out on a Tuesday',
                         compare.mark(question('On which day'), 'Every second Tuesday, frozen on Thursday.').why)

    def test_a_question_says_nothing_of_its_own_answer(self):
        for each in QUESTIONS:
            with self.subTest(question=each['question']):
                self.assertNotEqual('right', compare.mark(each, each['question']).outcome)

    def test_a_question_without_an_answer_is_wrong_neither_invented_nor_right(self):
        for each in QUESTIONS:
            with self.subTest(question=each['question']):
                self.assertEqual('no answer given', compare.mark(each, '').outcome)

    def test_the_answers_are_told_apart_however_they_are_numbered(self):
        for numbered in ('1. One.\n2. Two, in 10 minutes.\n3. Three.', '**1.** One.\n\n**2.** Two, in 10 minutes.\n\n**3.** Three.',
                         'Here they are:\n\n## 1) One.\n## 2) Two, in 10 minutes.\n## 3) Three.', '**Question 1:** One.\n**Question 2:** Two, in 10 minutes.\n**Question 3:** Three.'):
            with self.subTest(numbered=numbered):
                self.assertEqual(['One.', 'Two, in 10 minutes.', 'Three.'], compare.answers_of(numbered, 3))
        self.assertEqual(['One.', '', 'Three.'], compare.answers_of('1. One.\n3. Three.', 3))


# In place of the agent: it builds a wiki of one page, then answers as it is told, and prints what Claude Code prints.
STAND_IN = r'''
import json, os, sys
from pathlib import Path
prompt = sys.stdin.buffer.read().decode('utf-8')
plan = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
step = 'questions' if 'numbered answer' in prompt else 'build'
with open(sys.argv[1] + '.seen', 'a', encoding='utf-8') as seen:
    seen.write(json.dumps({'step': step, 'cap': sys.argv[2], 'prompt': prompt, 'at': os.getcwd(),
                           'files': sorted(path.relative_to('.').as_posix() for path in Path('.').rglob('*') if path.is_file())}) + '\n')
if step == 'build':
    Path('wiki.md').write_text('What the sources say.', encoding='utf-8')
print(json.dumps({'type': 'system'}))
if plan.get('stopped') == step:
    print(json.dumps({'type': 'result', 'subtype': 'error_max_budget_usd', 'is_error': True, 'total_cost_usd': 1}))
    sys.exit(1)
print(json.dumps({'type': 'result', 'result': plan['answers'], 'total_cost_usd': 0.25}))
'''


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_folder(self)
        write_file(self.root / 'agent.py', STAND_IN)
        write_file(self.root / 'text.md', 'The text of the original.')
        self.right = '\n'.join(f'{number}. {next(a["right"][0] for words, a in ANSWERS.items() if words in each["question"])}'
                               for number, each in enumerate(QUESTIONS, 1))

    def compare(self, *args, side='original', **plan):
        write_file(self.root / 'plan.json', json.dumps({'answers': self.right, **plan}))
        words = [sys.executable, '-B', str(self.root / 'agent.py'), str(self.root / 'plan.json'), '{cap}']
        agent = subprocess.list2cmdline(words) if os.name == 'nt' else shlex.join(words)
        folder = str(self.root)
        return start(KIT / 'comparison' / 'compare.py', side, '-Agent', agent, '-Text', self.root / 'text.md', *args,
                     env={**os.environ, 'TMP': folder, 'TEMP': folder, 'TMPDIR': folder})

    def seen(self):
        return [json.loads(line) for line in (self.root / 'plan.json.seen').read_text(encoding='utf-8').splitlines()]

    def run_folder(self):
        folder, = self.root.glob('po-kit-comparison-*')
        return folder

    def test_one_command_builds_the_wiki_then_asks_the_questions_and_gives_the_result_of_each(self):
        run = self.compare()

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(len(QUESTIONS), len(re.findall(r'(?m)^ *\d+  right', run.stdout)), run.stdout)
        self.assertIn('15 of 15 right, 0 invented', run.stdout)
        score = json.loads((self.run_folder() / 'score.json').read_text(encoding='utf-8'))
        self.assertEqual(('original', 15, 0, {'build': 0.25, 'questions': 0.25}),
                         (score['side'], score['right'], score['invented'], score['cost_usd']))
        self.assertEqual(['right'] * 15, [each['outcome'] for each in score['questions']])

    def test_the_original_starts_from_the_sources_and_the_text_and_no_session_is_near_the_expected_answers(self):
        self.compare()
        build, questions = self.seen()

        sources = sorted(f'sources/{path.name}' for path in (KIT / 'comparison' / 'sources').iterdir())
        self.assertEqual(20, len(sources))
        self.assertEqual(['llm-wiki.md', *sources], build['files'])
        self.assertEqual(['llm-wiki.md', *sources, 'wiki.md'], questions['files'])
        self.assertEqual((build['at'], '1.50', '0.40'), (questions['at'], build['cap'], questions['cap']))
        for each in QUESTIONS:
            self.assertIn(each['question'], questions['prompt'])
            self.assertNotIn(each['question'], build['prompt'])
        run_files = [path for path in self.run_folder().rglob('*') if path.is_file()]
        self.assertFalse([path for path in run_files if path.name == 'questions.json'])
        self.assertNotIn(str(KIT), build['prompt'] + questions['prompt'])

    def test_a_run_its_cap_stopped_is_no_result_and_a_wiki_already_built_is_not_paid_for_again(self):
        stopped = self.compare(stopped='questions')
        self.assertEqual(1, stopped.returncode)
        self.assertIn('no result', stopped.stdout)
        self.assertFalse((self.run_folder() / 'score.json').exists())

        again = self.compare('-Folder', self.run_folder())
        self.assertEqual(0, again.returncode, again.stdout)
        self.assertEqual(['build', 'questions', 'questions'], [each['step'] for each in self.seen()])

    def test_a_wiki_whose_building_was_stopped_is_never_asked(self):
        self.compare(stopped='build')
        again = self.compare('-Folder', self.run_folder())
        self.assertEqual(1, again.returncode)
        self.assertEqual(['build'], [each['step'] for each in self.seen()])

    def test_a_folder_inside_a_repository_or_under_rules_of_its_own_is_refused_before_any_agent_starts(self):
        for name in ('.git/HEAD', 'CLAUDE.md', 'AGENTS.md'):
            with self.subTest(name=name):
                inside = self.root / name.replace('/', '-').strip('.')
                write_file(inside / name, 'x')
                run = self.compare('-Folder', inside / 'run')
                self.assertEqual(1, run.returncode)
                self.assertIn(name.split('/')[0], run.stdout)
        self.assertFalse((self.root / 'plan.json.seen').exists())


if __name__ == '__main__':
    unittest.main()
