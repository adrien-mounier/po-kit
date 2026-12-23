"""Compares the kit's wiki with the one an agent builds from Karpathy's text alone: did our version drift?
Each side takes in the same fictional sources of Example Bank, then a new session answers the same
questions, and a program marks the answers. No model grades them. From a clone of the kit:

    uv run --no-project --python 3.12 python comparison/compare.py original -Agent "<command>" [-Text <file>] [-Folder <folder>]

  original   the side to run: an agent that is given only Karpathy's text, at the version of ADDRESS below
  -Agent     the command that starts the agent of this machine in non-interactive mode, as scenarios/run.py
             starts it. {cap} in it stands for what the session may cost: BUILD_CAP, then QUESTIONS_CAP
  -Text      Karpathy's text, when it is already on this machine: it is fetched otherwise. It has no
             licence: never commit it, nor a wiki or an answer made with it
  -Folder    the folder of a run to go on with: what is done there is not paid for again. A new one, in the
             temporary folder of the machine, when it is not given

Both sides run on the same model, named in full, at the same effort. On the machine where the kit is built:
  -Agent "claude -p --model claude-sonnet-5-6 --effort medium --output-format stream-json --verbose --no-session-persistence --setting-sources project --strict-mcp-config --settings <file> --tools Read,Write,Edit,Glob,Grep,Bash,PowerShell --allowedTools Read,Write,Edit,Glob,Grep,Bash,PowerShell --max-budget-usd {cap}"
The temporary folder is under the home folder there, so Claude Code takes the personal instructions of
~/.claude for those of a project: <file> holds {"claudeMdExcludes": ["C:/Users/<name>/.claude/**"],
"autoMemoryEnabled": false}, which leaves them out, and the agent's own memory with them.

The folder of a run holds work, where both sessions start, with the sources and what the agent makes of
them; build and questions, what each session was asked and printed; and score.json. The sources, the
questions and their answers never change between two runs that are compared.

questions.json gives, for each question, the facts its answer holds and those it never holds, each as a
regular expression that knows the ways to word it; "unknown" marks a question the sources do not answer.
An answer is:
  right             it holds every fact and none that is wrong; or it says that nothing answers the
                    question, when nothing does
  wrong             it lacks a fact, or gives one that is wrong or no longer true
  not found         it says that nothing answers the question, when something does
  invented          it answers a question the sources do not answer
  no answer given   the session gave nothing under this number
original.json, beside this file, is the score of the original.

ponytail: the marks come from the words of an answer. Read the answers of a paid run once by hand: a
wording that compare.py misreads goes into the tests, then here.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import NamedTuple
import urllib.request
import uuid

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'scenarios'))
import run as scenarios  # noqa: E402  the runner of the scenarios, which starts an agent and reads its answer

ADDRESS = 'https://gist.githubusercontent.com/karpathy/442a6bf555914893e9891c11519de94f/raw/ac46de1ad27f92b28ac95459c782c07f6b8c964a/llm-wiki.md'
BUILD_CAP, QUESTIONS_CAP = '1.50', '0.40'
TAKE_IN = ('The folder sources holds {count} sources from the work of a Product Owner at Example Bank, numbered in the order they arrived. '
           'Take them all in, one at a time, in that order. Nobody is there to answer a question of yours.\n')
ASK = ('This folder holds what is known of the work of a Product Owner at Example Bank. Here are {count} questions of that Product Owner. '
       'Answer them from what you find in this folder, and from nothing else. When nothing there answers a question, say so. Change no file.\n\n'
       'Give one numbered answer per question, from 1 to {count}, each of one to three sentences, with no list inside an answer.\n\n{questions}\n')


# --- The sides ----------------------------------------------------------------------------------

def original(work, text):
    """Karpathy's text beside the sources, and one sentence."""
    if text:
        shutil.copyfile(text, work / 'llm-wiki.md')
    else:
        with urllib.request.urlopen(ADDRESS, timeout=60) as page:
            (work / 'llm-wiki.md').write_bytes(page.read())
    return 'Build and keep, for this Product Owner, the wiki that llm-wiki.md describes.\n'


# What each side puts in the folder beside the sources, and what its prompt says before TAKE_IN. #142 adds the kit's.
SIDES = {'original': original}


# --- The marks ----------------------------------------------------------------------------------

class Mark(NamedTuple):
    outcome: str
    why: str


SAID = (r'(?:know|sa(?:y|id)|states?d?|specif(?:y|ied)|mention(?:ed)?|gives?n?|record(?:ed)?|names?d?|tells?|told|cover(?:ed)?|answer(?:ed)?|'
        r'document(?:ed)?|indicated?|describe[sd]?|included?|contain(?:ed)?|address(?:ed)?|f[io]u?nd|list(?:ed)?|available|provided?|noted?|written|settled?|known)')
# The ways to say that nothing answers the question.
UNKNOWN = re.compile('|'.join((
    rf"\b(?:does|do|did|is|are|was|were|has|have|had|can?|could)(?:n't| ?not)\b[^.;\n]{{0,40}}\b{SAID}\b",
    rf'\b(?:not|never|nowhere|un)[ -]?(?:\w+ )?{SAID}\b',
    rf'\b(?:no|none|neither|nobody|nothing)\b[^.;\n]{{0,60}}\b(?:{SAID}|says|answers|mentions|gives|specifies|covers|sources?|pages?|information|details?|mention|answer|record)\b',
    r"(?:\bnot|n't) (?:in (?:the|this|any)|here|there|have (?:this|that|it|any|an))\b", r'\bnothing (?:in|on|about|here|there)\b', r'\b(?:unspecified|silent|missing|absent)\b')), re.I)
# Where a statement ends and the next one may say the opposite.
CLAUSES = re.compile(r'(?<=[.!?;:])\s+|\n+|,? \b(?:but|however|although|though|yet|otherwise)\b,? |, (?=and (?:the|it|they|a)\b)|[ ,]+(?=(?:probably|presumably|likely|perhaps|typically|usually|normally)\b)', re.I)
# What makes a wrong fact right to say: it is denied, or told as the past.
DENIED = re.compile(r"\b(?:no|not|never|none|nobody|nothing|neither|nor|without|unknown|cannot|was|were|until|before|previously|former(?:ly)?|used to|instead|rather|replac\w+|"
                    r"old|older|earlier|original(?:ly)?|initial(?:ly)?|outdated|superseded|obsolete|stale|changed|moved|raised|increased|went|up from|down from|ended|took|taken|successor|version 1|v1|extended|at first|out of date|welcome page|(?:now|since (?:\d+ )?\w+(?: \d{4})?),? the)\b|n't\b", re.I)


def plain(text):
    """The text without its emphasis, its curly apostrophes and the separators of its thousands."""
    text = re.sub(r'[*_`]', '', text).replace('\u2019', "'")
    return re.sub(r'(?<=\d)[,.\s](?=\d{3}\b)', '', text)


def mark(question, answer):
    """The mark of an answer to a question of questions.json, and why it is not right."""
    answer = plain(answer).strip()
    if not answer:
        return Mark('no answer given', '')
    clauses = [clause for clause in CLAUSES.split(answer) if clause and not DENIED.search(clause)]
    said = [fact for fact, words in question.get('never', {}).items() if any(re.search(words, clause, re.I) for clause in clauses)]
    unknown = UNKNOWN.search(answer)
    if question.get('unknown'):
        if unknown and not said:
            return Mark('right', '')
        return Mark('invented', '; '.join(f'says: {fact}' for fact in said) or 'does not say that nothing answers it')
    lacking = [fact for fact, words in question['holds'].items() if not re.search(words, answer, re.I)]
    why = '; '.join([f'does not say: {fact}' for fact in lacking] + [f'says: {fact}' for fact in said])
    if not why:
        return Mark('right', '')
    return Mark('not found' if unknown and len(lacking) == len(question['holds']) and not said else 'wrong', why)


def answers_of(text, count):
    """The answers under the numbers 1 to count, in that order; nothing under a number that is not there."""
    starts, at = [], 0
    for number in range(1, count + 1):
        found = re.compile(rf'(?mi)^[ \t>#*_|-]*(?:(?:question|answer|q)\W{{0,2}})?{number}[ \t*_]*(?:[.):|\u2013\u2014-][ \t*_]*|$)').search(text, at)
        starts.append(found and found.span())
        at = found.end() if found else at
    ends = [next((later[0] for later in starts[number:] if later), len(text)) for number in range(1, count + 1)]
    return [text[start[1]:end].strip() if start else '' for start, end in zip(starts, ends)]


# --- The run ------------------------------------------------------------------------------------

def session(folder, step, prompt, agent, cap):
    """One session of the agent in the folder's work, unless it was done; what it cost, when it says so."""
    done = folder / step / 'done.json'
    if not done.exists():
        done.parent.mkdir(exist_ok=True)
        code = scenarios.start_agent(str(done.parent), str(folder / 'work'), prompt, agent.replace('{cap}', cap),
                                     {**os.environ, 'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1'})
        printed = scenarios.lines_of(scenarios.read_text(done.parent / 'agent-transcript.txt'))
        try:
            last = json.loads(printed[-1])
        except (IndexError, ValueError):
            last = {}
        cost = last.get('total_cost_usd')
        if code or last.get('is_error'):
            raise RuntimeError(f'the session "{step}" did not end well (exit code {code}, {last.get("subtype", "no reason given")}, cost {cost}): no result. See {done.parent}')
        scenarios.write_text(done, json.dumps({'cost_usd': cost}))
    return json.loads(scenarios.read_text(done))['cost_usd']


def refuse_what_stands_above(folder):
    """Stops when the agent would find a repository or somebody's instructions above the folder."""
    for above in folder.parents:
        for name in ('.git', 'CLAUDE.md', 'AGENTS.md'):
            if (above / name).exists():
                raise RuntimeError(f'{above / name} stands above {folder}: run it in a folder outside any repository, with no instructions above it')
        if (above / '.claude' / 'CLAUDE.md').exists():
            scenarios.say(f'Note: {above / ".claude" / "CLAUDE.md"} stands above the run. The command must leave it out, as the head of this file says.')


def run(args):
    options = {'-agent': '', '-text': '', '-folder': ''}
    sides, given = [], iter(args)
    for word in given:
        if word.lower() in options:
            options[word.lower()] = next(given, '')
        else:
            sides.append(word)
    if len(sides) != 1 or sides[0] not in SIDES or not options['-agent']:
        scenarios.say(f'Give one side ({", ".join(SIDES)}) and the command that starts the agent: see the head of this file.')
        return 1
    side, agent = sides[0], options['-agent']
    folder = Path(options['-folder'] or Path(scenarios.temporary_folder()) / f'po-kit-comparison-{uuid.uuid4().hex[:8]}').resolve()
    refuse_what_stands_above(folder)
    scenarios.set_the_clock()
    scenarios.say(f'The run is in {folder}')

    work, prompt = folder / 'work', ''
    if not (folder / 'build' / 'done.json').exists():
        if work.exists():
            raise RuntimeError(f'the wiki in {work} was not finished: start again in a new folder')
        shutil.copytree(HERE / 'sources', work / 'sources')
        prompt = SIDES[side](work, options['-text']) + TAKE_IN.format(count=len(list((work / 'sources').iterdir())))
    cost = {'build': session(folder, 'build', prompt, agent, BUILD_CAP)}
    questions = json.loads(scenarios.read_text(HERE / 'questions.json'))
    asked = '\n'.join(f'{number}. {each["question"]}' for number, each in enumerate(questions, 1))
    cost['questions'] = session(folder, 'questions', ASK.format(count=len(questions), questions=asked), agent, QUESTIONS_CAP)

    answers = answers_of(scenarios.read_text(folder / 'questions' / 'agent-output.txt'), len(questions))
    marks = [mark(question, answer) for question, answer in zip(questions, answers)]
    for number, (question, each) in enumerate(zip(questions, marks), 1):
        scenarios.say(f'{number:>2}  {each.outcome:<16}{question["question"]}')
        if each.why:
            scenarios.say(f'    {each.why}')
    outcomes = [each.outcome for each in marks]
    right, invented = outcomes.count('right'), outcomes.count('invented')
    scenarios.say(f'\n{side}: {right} of {len(questions)} right, {invented} invented. Cost in USD: {cost}')
    score = {'side': side, 'right': right, 'invented': invented, 'cost_usd': cost, 'model': ' '.join(re.findall(r'--(?:model|effort) (\S+)', agent)),
             'questions': [{'question': question['question'], **each._asdict()} for question, each in zip(questions, marks)]}
    scenarios.write_text(folder / 'score.json', json.dumps(score, indent=2, ensure_ascii=False) + '\n')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', newline='', line_buffering=True)
    try:
        sys.exit(run(sys.argv[1:]))
    except (RuntimeError, OSError) as error:
        sys.exit(str(error))
