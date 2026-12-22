"""Moves each subject's data needed, which the intake no longer asks, to a line of its notes; leaves the line of the data needed out of the organisation's intake card templates; drops an open question on the data needed.
The history keeps what it says.
"""
import json
import re

LINE = 'Data needed, before the update: '
# The line that holds the placeholder, with a heading just above it and the blank line after each.
# ponytail: the line is the unit: anything else on it goes with it, another placeholder too, and a
# heading just above is taken for the placeholder's own. Cut by table cell or section if a template
# mixes them.
TEMPLATE_LINE = re.compile(r'(?m)^(?:#.*\r?\n(?:[ \t]*\r?\n)?)?.*\{data_needed\}.*(?:\r?\n(?:[ \t]*\r?\n)?|$)')
# ponytail: an open question records the subject it is about, never the field it asks, so one is taken
# to be on the data needed when its question or its recommended answer names them, in English or
# French. One worded otherwise stays, for the PO to dismiss; one that names them for another reason,
# as whether the data can be had, is dropped too. A field on each question naming what it asks would
# end the guess.
ON_DATA_NEEDED = re.compile(r'(?i)data[ _]needed|données nécessaires')
QUESTIONS = 'state/questions.json'


def move(w):
    said = []
    moved = []
    for record in w.subjects:
        if 'data_needed' not in record:
            continue
        answer = record.pop('data_needed')
        if isinstance(answer, str) and answer.strip():
            notes = record.get('notes')
            record['notes'] = (notes.rstrip() + '\n' if isinstance(notes, str) and notes.strip() else '') + LINE + answer.strip()
            moved.append(record)
    if moved:
        one = len(moved) == 1
        said.append(f"The data needed of {len(moved)} subject{'' if one else 's'} {'is' if one else 'are'} now a line of {'its' if one else 'their'} notes: "
                    + ', '.join(f"{record.get('title')} [{record.get('id')}]" for record in moved) + '.')
    for path in sorted((w.folder / 'templates').glob('intake-*.md')):
        name = f'templates/{path.name}'
        text = w.read(name)
        if '{data_needed}' in text:
            w.write(name, TEMPLATE_LINE.sub('', text))
            said.append(f'{name}: its line of the data needed is left out.')
    try:
        questions = json.loads(w.read(QUESTIONS) or 'null')
        listed = questions['questions']
        dropped = [question for question in listed if ON_DATA_NEEDED.search(f"{question.get('question')} {question.get('recommended')}")]
    except (ValueError, TypeError, KeyError, AttributeError):
        # A list the morning page cannot read either: it is left as it is.
        return said
    if dropped:
        questions['questions'] = [question for question in listed if question not in dropped]
        w.write(QUESTIONS, json.dumps(questions, ensure_ascii=False, indent=2) + '\n')
        one = len(dropped) == 1
        said.append(f"{len(dropped)} open question{'' if one else 's'} on the data needed {'is' if one else 'are'} dropped: "
                    + '; '.join(f"{question.get('question')}" + (f" [{question['about']}]" if question.get('about') else '') for question in dropped))
    return said
