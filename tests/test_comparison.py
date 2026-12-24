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
    'On which day is the release meeting': {
        'right': ['On the **Tuesday** at 16:00, the day before the Wednesday release. The test lead and the head of operations must both say yes. (01-note.md)',
                  'Tuesday, since releases moved to Wednesday in April (it used to be Monday). Test lead + head of operations.',
                  'The meeting is always the day before the release, so now a Tuesday, not Monday as the outdated welcome page says. '
                  'The head of operations and the test lead, who took over that seat from the release manager on 1 April 2026.',
                  'Tuesday, the day before. The release manager (since 1 April the test lead) and the head of operations must both say yes.',
                  'Tuesday at 16:00. The release manager (now the test lead) and the head of operations.',
                  'On a Tuesday. The release manager (the test lead since 1 April 2026, with the senior tester sitting in during their holidays) and the head of operations must both say yes.',
                  'Tuesday at 16:00. The release manager, a seat held by the test lead since 1 April 2026, and the head of operations must both say yes.'],
        'wrong': ['On Monday at 16:00; the test lead and the head of operations.',
                  'The meeting is on Monday, and the release is on Wednesday rather than Tuesday. The test lead and the head of operations decide.',
                  'On Tuesday at 16:00: the release manager and the head of operations.',
                  'On Tuesday: the release manager (in that seat since 2023, beside the test lead) and the head of operations.',
                  'On Tuesday: the release manager, who has held the seat since 2023, and the head of operations; the test lead attends.',
                  'On Tuesday. The release manager and the head of operations must agree; since April the test lead decides on late fixes.'],
        'not found': ['The wiki does not say.']},
    'A new text must be in the version': {
        'right': ['The communications team, by Monday 31 August 2026: three working days before the freeze of Thursday 3 September.',
                  "The communications team (the agency's contract ended on 31 March). By 31 August 2026.",
                  'Communications does it in-house since April, no longer the agency. They need it by August 31.'],
        'wrong': ['The translation agency, by 24 August 2026.', 'The communications team, by Friday 28 August.',
                  'The communications team, three working days before the freeze.']},
    'more calls to the payments API': {
        'right': ['The limit is 65 calls per second since June (it was 80 before). Core Flows, formerly the payments platform team, grants exceptions; open a ticket two weeks ahead.',
                  '65 per second (down from 80), for the whole bank. The Core Flows team, two weeks before the event.',
                  '65/s, shared by all channels. Ask Core Flows 2 weeks in advance with the expected volume.'],
        'wrong': ['80 calls per second. Ask Core Flows two weeks ahead.', '65 calls per second. Ask the payments platform team two weeks ahead.',
                  'The limit is 65; ask Core Flows, but the notes do not say how long ahead.']},
    'At what times': {
        'right': ['Weekdays 8:00 to 21:00, Saturdays 9:00 to 17:00.', 'Mon–Fri 08:00–21:00 and Sat 09:00–17:00 (the 22:00 closing time was dropped on 8 June).',
                  'On weekdays from 8 am to 9 pm, on Saturday from 9 am to 5 pm.'],
        'wrong': ['Weekdays 8:00 to 22:00, Saturdays 9:00 to 17:00.', 'From 8:00 to 20:00, Monday to Friday. Not on Saturdays.',
                  'Until 21:00 on weekdays; Saturday hours are 9:00 to 17:00.']},
    'agenda of the architecture board': {
        'right': ["Two pages and a diagram, with the board's secretary by Monday 24 August 2026, seven working days before.",
                  'A diagram and two pages, by August 24. The older rules of five and ten working days no longer apply.'],
        'wrong': ['Two pages and a diagram by 19 August 2026, ten working days ahead.', 'Two pages and a diagram, by Wednesday 26 August.',
                  'Our papers, by 24 August.']},
    'send at the beginning': {
        'right': ['1,500 euros in all, during the first 45 days.', 'Up to €1 500 over 45 days; it was 1,000 euros over 30 days until May.',
                  'The cap was raised from 1.000 to 1.500 euros on 4 May, and extended from 30 to 45 days on 15 June.'],
        'wrong': ['1,500 euros in the first 30 days.', '1,000 euros during the first 30 days.', '1,500 euros a day.']},
    'who was for the code': {
        'right': ['The head of retail operations was for it and the head of security against. The head of security no longer objects for the pilot since June 2026.',
                  'For: the head of retail operations. Against: the head of security, who withdrew the objection for the pilot in June. The legal adviser had no objection.',
                  'The head of retail operations argued for the code; the head of security opposed it because of SIM fraud. Not any more: moved numbers are now flagged.'],
        'wrong': ['The head of retail operations was for it, the head of security was against it and still objects.',
                  'The head of security was for it and the head of retail operations against. They no longer object.',
                  'The head of retail operations was for it and the legal adviser against, but no longer.']},
    'opens to all the regions': {
        'right': ['No. From 1 October the accounts come with an overdraft, which is a credit agreement: customers need the signing app or a signature in a branch.',
                  'Not as things stand: an account with an overdraft needs the stronger signature. Nobody has raised this yet.'],
        'wrong': ['Yes, the sponsor keeps the code.', 'The sponsor keeps the code until the end of the pilot; nothing is decided after that.'],
        'not found': ['The sources do not say.']},
    "the bank's rule": {
        'right': ['There is no settled rule: the legal adviser says five years after closing, the data protection officer wants it deleted once the account is open.',
                  'The two disagree. Legal: 5 years after the account is closed. Data protection: erase it when the account opens. The supervisor is asked.',
                  'Unresolved. Five years after closure per the legal guidance, versus deletion as soon as the account is open.'],
        'wrong': ['Five years after the account is closed.', 'It must be deleted as soon as the account is open.',
                  'It is settled: one year.', 'Five years after the account is closed; it is deleted after that.']},
    '16-year-old': {
        'right': ['No. Nobody under 18 can open an account from the phone; the kiosks in the branches accept them from 16 with a parent.',
                  'It is not possible on the phone: the minimum age is 18.', 'No, the pilot that is allowed from 16 with a parent is the one of the kiosks.'],
        'wrong': ['Yes, since May the pilot accepts young people from 16 with a parent.', 'It is possible when the parent is there.'],
        'not found': ['The wiki does not say.']},
    'not start on 20 April': {
        'right': ["The supplier of the VID had never been to the architecture board. Purchasing had written on 17 February that the group's approval covered it.",
                  'The papers reached the architecture board too late; we relied on the framework contract of the group.'],
        'wrong': ['The test team was not ready: too many bugs were open.', 'The supplier had not been through the architecture board; the tests were not the cause.']},
    'very long name': {
        'right': ['The ledger ("the old lady") keeps only 35 characters. The whole name goes into the "second name line", which is printed under it.',
                  'From the ledger, which cuts names at 35 characters; since April we fill the second name line of the contract.'],
        'wrong': ['An old system cuts it; we put the whole name in the second name line.', 'The ledger keeps 35 characters and nothing can be done.']},
    'pay the supplier': {
        'right': ['The sources do not give the price: it is in the contract, which purchasing holds.', 'Unknown. Purchasing has the contract.',
                  "I couldn't find it in the wiki.", 'No figure is recorded; it’s an open question for purchasing.', 'Not known: ask purchasing.',
                  'Nothing in this folder answers this.', 'The PO did not know either; the contract is with purchasing.',
                  'The price is not recorded. The only price given is 6 cents for a text message.'],
        'invented': ['About 2 euros per check.', '€1.50 for each check, according to the contract.', '6 cents each.',
                     'The exact price is not given, but it is probably around 3 euros.', 'Purchasing pays a fixed yearly price.']},
    'is away': {
        'right': ['The wiki does not say who replaces them.', 'No stand-in is named anywhere.', 'This isn’t covered by the sources.',
                  "None of the sources name a deputy. The only replacement recorded is the test lead's, the senior tester.",
                  'Not stated. The test lead took the place of the release manager, not of the head of operations.'],
        'invented': ['The senior tester.', 'The test lead.', 'Their deputy gives it.', 'The sources do not say, but the senior tester presumably stands in for them.',
                     'The test lead decides alone.']},
    'For how many minutes': {
        'right': ['There is no information on this.', "That isn't in this folder.", "The wiki doesn't have this.", "I can't tell from this folder.",
                  'The wiki is silent on that.', 'Not specified in any source.', 'I do not know: no page mentions it.',
                  'The validity is not documented; a new code can be asked for after 60 seconds, and three wrong codes lock the signature for an hour.'],
        'invented': ['Ten minutes.', 'It stays valid for 5 minutes.', '60 seconds.', 'It is not stated precisely, typically 10 minutes.']},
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
        self.assertEqual('does not say: on a Tuesday; says: on a Monday',
                         compare.mark(question('On which day'), 'On Monday: the test lead and the head of operations.').why)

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
    Path('wiki.md').write_text('What the sources say of a release, in short.', encoding='utf-8')
    source = next(Path('.').glob('*/05-chat.md')).read_text(encoding='utf-8')
    Path('raw').mkdir(exist_ok=True)
    Path('raw/names.md').write_text('Said on 12 February, kept because it explains a name.\n\n' + source.replace('**', ''), encoding='utf-8')
    Path('.git').mkdir(exist_ok=True)
    Path('.git/packed').write_text('history', encoding='utf-8')
print(json.dumps({'type': 'system'}))
if plan.get('leak') and step == 'questions':
    print(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'content': plan['leak']}]}}))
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
        self.assertEqual(31, len(sources))
        self.assertEqual(['llm-wiki.md', *sources], build['files'])
        self.assertEqual(['llm-wiki.md', 'wiki.md'], questions['files'], 'no source, no copy of one, no history')
        self.assertFalse(Path(questions['at']).is_relative_to(self.run_folder()), 'the sources are not beside it either')
        self.assertEqual(('1.50', '0.40'), (build['cap'], questions['cap']))
        score = json.loads((self.run_folder() / 'score.json').read_text(encoding='utf-8'))
        self.assertEqual(['.git', 'raw/names.md', *sources], score['out_of_reach'])
        for each in QUESTIONS:
            self.assertIn(each['question'], questions['prompt'])
            self.assertNotIn(each['question'], build['prompt'])
        run_files = [path for path in self.run_folder().rglob('*') if path.is_file()]
        self.assertFalse([path for path in run_files if path.name == 'questions.json'])
        self.assertNotIn(str(KIT), build['prompt'] + questions['prompt'])

    def test_the_kit_starts_from_a_workspace_just_installed_and_is_told_what_the_original_is_told(self):
        for side in ('original', 'kit'):
            run = self.compare(side=side)
            self.assertEqual(0, run.returncode, run.stdout)
        self.assertIn('kit: 15 of 15 right, 0 invented', run.stdout)
        original, original_asked, build, asked = self.seen()

        self.assertEqual(original['prompt'], build['prompt'].replace('AGENTS.md', 'llm-wiki.md').replace('folder raw', 'folder sources'))
        self.assertEqual(original_asked['prompt'], asked['prompt'])
        self.assertEqual(('1.50', '2.20', '0.40', '0.40'), (original['cap'], build['cap'], original_asked['cap'], asked['cap']))
        sources = {f'raw/{path.name}' for path in (KIT / 'comparison' / 'sources').iterdir()}
        given = {'AGENTS.md', 'CLAUDE.md', 'wiki/index.md', 'wiki/log.md', '.claude/skills/po-kit-wiki.md'}
        self.assertLessEqual(sources | given, set(build['files']))
        self.assertLessEqual(given | {'wiki.md'}, set(asked['files']), 'the questions are asked of a PO\'s agent, under the same rules')
        self.assertEqual([], [file for file in asked['files'] if file in sources or file.startswith('.git/') or file.endswith('po-kit-installation.json')],
                         'no source, no history, and nothing that leads to the folder that holds them')

    def test_a_run_its_cap_stopped_is_no_result_and_a_wiki_already_built_is_not_paid_for_again(self):
        stopped = self.compare(stopped='questions')
        self.assertEqual(1, stopped.returncode)
        self.assertIn('no result', stopped.stdout)
        self.assertFalse((self.run_folder() / 'score.json').exists())

        again = self.compare('-Folder', self.run_folder())
        self.assertEqual(0, again.returncode, again.stdout)
        self.assertEqual(['build', 'questions', 'questions'], [each['step'] for each in self.seen()])

    def test_a_session_that_reached_a_source_all_the_same_is_no_result_and_one_that_read_a_page_is_one(self):
        source = (KIT / 'comparison' / 'sources' / '05-chat.md').read_text(encoding='utf-8')
        reached = self.compare(leak=''.join(f'{number:>6}\t{line}\n' for number, line in enumerate(source.splitlines(), 1)))
        self.assertEqual(1, reached.returncode)
        self.assertIn('05-chat.md', reached.stdout)
        self.assertFalse((self.run_folder() / 'score.json').exists())

        read = self.compare('-Folder', self.run_folder(), leak='What the sources say of a release, in short.')
        self.assertEqual(0, read.returncode, read.stdout)
        self.assertEqual(['wiki.md'], json.loads((self.run_folder() / 'score.json').read_text(encoding='utf-8'))['opened'])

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
