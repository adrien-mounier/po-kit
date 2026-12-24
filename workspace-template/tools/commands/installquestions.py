"""installquestions: the questions of the installation the PO may skip, which are due now, and their answers.

    installquestions                       what the daily review asks the PO now, if anything
    installquestions answered <question>   the PO answered, at any moment: never asked again
    installquestions declined <question>   the PO wants none: never asked again
    installquestions skipped <question>    the PO left it: asked once more, at the first daily review
                                           after the tour, then never again
    installquestions listed <tool> ...     the PO was shown the whole list of the agent's tools, these among
                                           them: that is their offer, and none of them is offered again
    installquestions told backup           the PO was told, once, that backups hold the messages copied among the raw
                                           sources: backups hold them from the day after
    installquestions newtools <tool> ...   of these tools connected to the agent, by name, which ones to
                                           offer the PO: each is offered once

The questions are working_hours, backup and tools. state/install-questions.json, which only this command
writes, holds for each its state, answered, declined or skipped, the day it was recorded, "on", and for a
skip how many "times"; a skip with no day is a question not asked yet. A question it does not list is not
asked in this workspace. "tour" says whether the first daily review of the workspace is the PO's tour,
during which nothing is due; review.py prepare says so to the agent. A question the settings answer, by a backup place or by working hours other
than the template's, is not asked. A workspace made before the kit asked these questions has no such file: only
the backup is due there, once, from its first daily review after the update. None is due in a practice workspace.

"backup_told" is the day the PO was told what backups hold. An agent may record it, then save on before the PO reads its
message: backups hold the copied messages from the day after, which also leaves the PO time to choose another place.
The words are in the labels, under "backup". A PO who has a place hears them at the first daily review after the
update, and one who chooses a place when the answer is recorded.

"tools_known" lists the names listed and newtools were ever given: a tool in it, or in connections.json, is new no more.
A tool that appears after the PO answered or skipped the question on the tools is offered once; none is to a
PO who wants none. A workspace that never asked that question has its first look kept as known, not offered.

"older_notes_offered" is the day the offer to fill the wiki from the notes filed before it was given to the agent, which is
once, at a daily review: only a workspace that filed notes before the wiki, and has some left to take in, gets it.

"documents_offered" is the day the PO was offered to have the collect read the documents they had put among the tools read when they
ask: once, at a daily review, or by the list of their tools, which "listed" records.
"""
import json

from register import Stop, field, git, is_iso_date, is_practice, read_json, say, stop, text_lines, text_of, write_json
import views
from wiki_folders import lacking_and_taken

# What each question is about, the question as the agent asks it, and where its answer goes before it is recorded here.
QUESTIONS = {
    'working_hours': ('the working hours', 'What are your working hours, and when is your lunch break?',
                      'write them first as working_hours in settings.json, one period before the lunch break and one after it, '
                      'and widen day_display when it does not hold them'),
    'backup': ('the backup', 'Where should I keep a daily backup copy of your workspace, or do you want none? The copy is not encrypted: '
               'whoever can open that folder can read it. Your employer must accept it for your work, your colleagues\' messages included.',
               'write the full path of the folder first as backup_folder in settings.json, one that is already there and outside the workspace, '
               'then run backup'),
    'tools': ('the tools to connect', 'Which of the tools connected to me may I read? First read the reference '
              'po-kit-connected-tools.md, beside the routines, and ask with the list it has you make: your tools sorted into Recommended, Useful when you ask '
              'and Not recommended, none of them opened.', 'record each first as that reference says'),
}
# The working hours of the template, in every new workspace: nobody's answer.
TEMPLATE_HOURS = [{'from': '09:00', 'to': '18:00'}]
TOLD, OFFERED, DOCUMENTS = 'backup_told', 'older_notes_offered', 'documents_offered'
MADE_BEFORE = {'tour': False, 'questions': {'backup': {'state': 'skipped', 'times': 1}}}


def kept_state(workspace):
    path = workspace / 'state' / 'install-questions.json'
    return read_json(path) if path.exists() else MADE_BEFORE


def told_of_the_copies(workspace):
    """The day the PO was told that backups hold the messages copied among the raw sources, or None. A file that cannot
    be read says none: these messages are then left out, and all the rest has its backup."""
    try:
        told = field(kept_state(workspace), TOLD)
    except (OSError, ValueError):
        return None
    return told if isinstance(told, str) and is_iso_date(told) else None


def in_tour(workspace):
    """Whether the daily review of now is the PO's tour: none came to its end before it. A new preparation
    puts the previous one in the history, and one interrupted is still the tour."""
    history = workspace / 'state' / 'daily-review-history.jsonl'
    return kept_state(workspace)['tour'] and not (history.exists() and any(json.loads(line).get('status') == 'complete'
                                                  for line in text_lines(history.read_text(encoding='utf-8')) if line.strip()))


def keep_to_the_example(workspace, saving=False):
    """Stops where the PO's own work would enter a practice workspace, which serves for its tour alone: a daily
    once that tour came to its end, and a save before it too."""
    if not is_practice(workspace):
        return
    path = workspace / 'state' / 'daily-review.json'
    last = read_json(path) if path.exists() else {}
    if not in_tour(workspace) or last.get('status') == 'complete':
        stop('The tour of this practice workspace is over: no daily is held and nothing is recorded in it any more. '
             'What the PO works on goes in their own workspace.')
    if saving and not last:
        stop('This is the example, a practice workspace. Its tour has not started, and nothing is recorded in it before. '
             'What the PO works on goes in their own workspace.')


def filled(settings):
    """The questions the settings already answer, whoever wrote them there."""
    hours = field(settings, 'working_hours')
    return {name for name, answer in (('working_hours', hours and hours != TEMPLATE_HOURS),
                                      ('backup', text_of(field(settings, 'backup_folder')).strip())) if answer}


def tools_still_asked(questions):
    """Whether the question on the tools has still to be asked: until then its own list tells the PO of them."""
    tools = questions.get('tools', {})
    return tools.get('state') == 'skipped' and tools['times'] < 2


def new_tools(r, kept, names):
    """The tools of these names to offer the PO, in the order given; all of them are known from now on."""
    known = kept.get('tools_known', [])
    connected = [field(connection, 'connector') for connection in (r.connections.values() if isinstance(r.connections, dict) else ())]
    connected += [field(tool, 'tool') for tool in (r.on_request_tools if isinstance(r.on_request_tools, list) else ())]
    seen = {text_of(name).strip().casefold() for name in (*known, *connected)}
    found = []
    for name in names:
        if name.casefold() not in seen:
            seen.add(name.casefold())
            found.append(name)
    first_look = 'tools_known' not in kept and 'tools' not in kept['questions']
    kept['tools_known'] = [*known, *found]
    return [] if first_look or kept['questions'].get('tools', {}).get('state') == 'declined' else found


def words_on_the_copies(r):
    return text_of(field(field(views.get_labels(field(field(r.settings, 'languages'), 'default')), 'backup'), 'holds_copies'))


def tell_of_the_copies(r):
    say('Tell the PO what a backup holds, once, word for word, in the message that ends this turn, before any question you ask in it:', f'  {words_on_the_copies(r)}',
        'Record it: installquestions told backup. When they want another place, write it as backup_folder in settings.json.')


def offer_of_older_notes(r):
    """The offer to fill the wiki from the notes filed before it, or None: the kit filed none in a workspace made since."""
    if not (r.workspace / 'inbox' / 'done').is_dir() or lacking_and_taken(r.workspace)[0]:
        return None
    from older import BATCH, left_of, older_notes
    try:
        left = len(left_of(older_notes(r)[0], r.today)[1])
    except Stop:
        return None  # What it needs is told by wiki older, when the PO asks.
    return left and (f'Offer the PO, once: {left} note{"s" * (left > 1)} from before the wiki can fill it, the most recent first, {BATCH} at a time, and they may stop '
                     'after any of these: shall I start? Ask it among your questions of this review. On a yes, once the review is closed, follow the routine wiki, '
                     '"take in my older notes". A no is final, and they can say these words any day. When the review ends before you asked, keep it in your open '
                     'questions: this command does not give it again.')


def offer_of_documents(r, kept):
    """The offer to have the documents read as the mail is, or None: only the agent can tell which tool holds them."""
    tools = [tool for tool in (r.on_request_tools if isinstance(r.on_request_tools, list) else ()) if field(tool, 'tool')]
    if not tools or DOCUMENTS in kept or field(r.connections, 'documents') or kept['questions'].get('tools', {}).get('state') == 'declined':
        return None
    listed = '; '.join(f"{text_of(field(tool, 'tool'))} ({text_of(field(tool, 'what'))})" for tool in tools)
    return (f'The PO has these tools read when they ask: {listed}. When one holds their documents, offer once, among your questions of this review: shall I also read, '
            'at each daily, the documents that changed and that hold a keyword of your subjects? On a yes, do as "Connect what the PO picks" of po-kit-connected-tools.md '
            'says. Without one, it stays as it is. This command does not give this offer again.')


def run(r):
    path = r.workspace / 'state' / 'install-questions.json'
    kept, tour = kept_state(r.workspace), in_tour(r.workspace)
    questions = kept['questions']
    due = [name for name in QUESTIONS if not is_practice() and questions.get(name, {}).get('state') == 'skipped' and questions[name]['times'] < 2
           and name not in filled(r.settings) and not tour]
    # A remote of the workspace, which apply pushes to, is a backup too.
    has_place = 'backup' in filled(r.settings) or bool(git('remote'))
    if not r.arguments:
        if told_of_the_copies(r.workspace):
            say('Do not tell the PO again what a backup holds.')
        elif has_place and not tour and not is_practice():
            tell_of_the_copies(r)
        for name in due:
            _, question, first = QUESTIONS[name]
            say(f'Ask the PO, {name}: {question}' + f' On an answer, {first}.')
        say('One at a time, each recorded once the PO has replied: installquestions answered, declined or skipped, then its name. '
            'skipped is the PO\'s word, never yours: while they have not replied, record nothing and let the question wait.' if due
            else 'No question of the installation is due now.')
        if not tour and not is_practice() and (offer := offer_of_documents(r, kept)):
            kept = {**kept, DOCUMENTS: r.today}
            write_json(path, kept)
            say(offer)
        if OFFERED not in kept and not tour and not is_practice() and (offer := offer_of_older_notes(r)):
            write_json(path, {**kept, OFFERED: r.today})
            say(offer)
        elif kept.get(OFFERED, r.today) != r.today:
            say('Do not offer the PO to fill the wiki from their older notes, nor tell them that some are left: they were asked once, and say so when they want it.')
        if len(due) < len(QUESTIONS):
            say(f'Do not ask the PO about {", ".join(about for name, (about, *_) in QUESTIONS.items() if name not in due)}.')
        hours = field(r.settings, 'working_hours')
        if hours and questions.get('working_hours', {}).get('state', 'answered') != 'answered':
            assumed = ' and '.join(f"{period['from']} to {period['to']}" for period in hours)
            say(f'The PO has not given their working hours: when you propose the day, say that you assume the working hours {assumed}, '
                'so that they can correct it in a word.')
        if not is_practice() and not tools_still_asked(questions) and questions.get('tools', {}).get('state') != 'declined':
            say('A tool connected to you since is another matter: look at the names of your tools as the reference po-kit-connected-tools.md, beside the '
                'routines, says, then run installquestions newtools with the name of each useful one: it says which to offer the PO.')
        return
    names = [name.strip() for name in r.arguments[1:] if name.strip()]
    if r.arguments[0] in ('listed', 'newtools') and names:
        found = new_tools(r, kept, names)
        if r.arguments[0] == 'listed':
            kept.setdefault(DOCUMENTS, r.today)
        write_json(path, kept)
        say('Recorded: these tools are not offered again. Say nothing of it to the PO.' if r.arguments[0] == 'listed' else
            f'Offer the PO, once: {"; ".join(found)}.' if found else 'No new tool: say nothing of them to the PO.')
        return
    if r.arguments == ['told', 'backup']:
        if not has_place:
            stop('No backup place is set: the PO is told what a backup holds when they choose one. Nothing was recorded.')
        write_json(path, {**kept, TOLD: r.today})
        say('Recorded: backups hold the copied messages from tomorrow. The message that ends this turn tells the PO so:',
            f'  {words_on_the_copies(r)}')
        return
    if len(r.arguments) != 2 or r.arguments[0] not in ('answered', 'declined', 'skipped') or r.arguments[1] not in QUESTIONS:
        stop(f'installquestions takes answered, declined or skipped, then one of {", ".join(QUESTIONS)}; '
             'or listed or newtools, then the name of each tool. Nothing was recorded.')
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
    if (state, name) == ('answered', 'backup') and has_place:
        tell_of_the_copies(r)
