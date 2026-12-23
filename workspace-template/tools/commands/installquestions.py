"""installquestions: the questions of the installation the PO may skip, which are due now, and their answers.

    installquestions                       what the daily review asks the PO now, if anything
    installquestions answered <question>   the PO answered, at any moment: never asked again
    installquestions declined <question>   the PO wants none: never asked again
    installquestions skipped <question>    the PO left it: asked once more, at the first daily review
                                           after the tour, then never again

The questions are working_hours, backup and tools. state/install-questions.json, which only this command
writes, holds for each its state, answered, declined or skipped, the day it was recorded, "on", and for a
skip how many "times"; a skip with no day is a question not asked yet. A question it does not list is not
asked in this workspace. "tour" says whether the first daily review of the workspace is the PO's tour,
during which nothing is due. A question the settings answer, by a backup place or by working hours other
than the template's, is not asked. A workspace made before the kit asked these questions has no such file: only
the backup is due there, once, from its first daily review after the update. None is due in a practice workspace.
"""
import json

from register import field, is_practice, read_json, say, stop, text_lines, text_of, write_json

# What each question is about, the question as the agent asks it, and where its answer goes before it is recorded here.
QUESTIONS = {
    'working_hours': ('the working hours', 'What are your working hours, and when is your lunch break?',
                      'write them first as working_hours in settings.json, one period before the lunch break and one after it, '
                      'and widen day_display when it does not hold them'),
    'backup': ('the backup', 'Where should I keep a daily backup copy of your workspace, or do you want none? The copy is not encrypted: '
               'whoever can open that folder can read it. It holds no mail, chat message or ticket exported to the workspace.',
               'write the full path of the folder first as backup_folder in settings.json, one that is already there and outside the workspace, '
               'then run backup'),
    'tools': ('the tools to connect', 'Which of the tools connected to me may I read?', 'declare each one first in connections.json'),
}
# The working hours of the template, in every new workspace: nobody's answer.
TEMPLATE_HOURS = [{'from': '09:00', 'to': '18:00'}]
MADE_BEFORE = {'tour': False, 'questions': {'backup': {'state': 'skipped', 'times': 1}}}


def tour_held(r):
    """Whether a daily review came to its end before the one of now: a new preparation puts the previous
    one in the history, and one interrupted is still the tour."""
    history = r.workspace / 'state' / 'daily-review-history.jsonl'
    return history.exists() and any(json.loads(line).get('status') == 'complete'
                                    for line in text_lines(history.read_text(encoding='utf-8')) if line.strip())


def filled(settings):
    """The questions the settings already answer, whoever wrote them there."""
    hours = field(settings, 'working_hours')
    return {name for name, answer in (('working_hours', hours and hours != TEMPLATE_HOURS),
                                      ('backup', text_of(field(settings, 'backup_folder')).strip())) if answer}


def run(r):
    path = r.workspace / 'state' / 'install-questions.json'
    kept = read_json(path) if path.exists() else MADE_BEFORE
    questions = kept['questions']
    due = [name for name in QUESTIONS if not is_practice() and questions.get(name, {}).get('state') == 'skipped' and questions[name]['times'] < 2
           and name not in filled(r.settings) and (not kept['tour'] or tour_held(r))]
    if not r.arguments:
        for name in due:
            _, question, first = QUESTIONS[name]
            say(f'Ask the PO, {name}: {question}' + f' On an answer, {first}.')
        say('One at a time, each recorded at once: installquestions answered, declined or skipped, then its name.' if due
            else 'No question of the installation is due now.')
        if len(due) < len(QUESTIONS):
            say(f'Do not ask the PO about {", ".join(about for name, (about, *_) in QUESTIONS.items() if name not in due)}.')
        hours = field(r.settings, 'working_hours')
        if hours and questions.get('working_hours', {}).get('state', 'answered') != 'answered':
            assumed = ' and '.join(f"{period['from']} to {period['to']}" for period in hours)
            say(f'The PO has not given their working hours: when you propose the day, say that you assume the working hours {assumed}, '
                'so that they can correct it in a word.')
        return
    if len(r.arguments) != 2 or r.arguments[0] not in ('answered', 'declined', 'skipped') or r.arguments[1] not in QUESTIONS:
        stop(f'installquestions takes answered, declined or skipped, then one of {", ".join(QUESTIONS)}. Nothing was recorded.')
    state, name = r.arguments
    if state != 'skipped':
        questions[name] = {'state': state, 'on': r.today}
    elif questions.get(name, {}).get('state') == 'skipped':
        # Only a skip of a question that was due counts as the second: one said again before is the same.
        questions[name] = {'state': state, 'on': r.today, 'times': questions[name]['times'] + (name in due)}
    write_json(path, kept)
    again = questions.get(name, {}).get('state') == 'skipped' and questions[name]['times'] < 2 and name not in filled(r.settings)
    say(f'Recorded. {name} is ' + ('asked once more, at the first daily review after the tour.' if again
                                   else 'not asked again; the PO can answer it at any time.'))
