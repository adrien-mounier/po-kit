"""installquestions: the questions of the installation the PO may skip, which are due now, and their answers.

    installquestions                       what the daily review asks the PO now, if anything
    installquestions answered <question>   the PO answered, at any moment: never asked again
    installquestions answered working_hours 09:00-12:30 13:30-18:00 [margin 30]
                                           the hours the PO gave, written in the settings: see set_hours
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

The older documents of a project are offered by readiness older, near the end of a daily, one project a day and only on a day when this command
offered nothing else. "tools_offered" is the day a new tool was, and one found on a day of older documents waits for the next daily.

"documents_offered" is the day the PO was offered to have the collect read the documents they had put among the tools read when they
ask: once, at a daily review, or by the list of their tools, which "listed" records.
"""
import json
import re

import booked
from source_readiness import Readiness
from register import Stop, as_written, field, git, is_iso_date, is_practice, read_json, say, stop, text_lines, text_of, write_json, write_text
import views
from wiki_folders import lacking_and_taken

# What each question is about, the question as the agent asks it, and where its answer goes before it is recorded here.
QUESTIONS = {
    'working_hours': ('the working hours', 'What are your working hours, and when is your lunch break?',
                      'record them, one period before the lunch break and one after it, as installquestions answered working_hours '
                      '09:00-12:30 13:30-18:00, which writes them in the settings'),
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
TOLD, OFFERED, DOCUMENTS, TOOLS = 'backup_told', 'older_notes_offered', 'documents_offered', 'tools_offered'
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


def tour_under_way(workspace):
    """Whether the PO's tour has started and is not over."""
    path = workspace / 'state' / 'daily-review.json'
    return in_tour(workspace) and path.exists() and read_json(path).get('status') != 'complete'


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


def kept_free(settings):
    """The hours kept free of planned work, in words, or nothing when there are none."""
    return ' and '.join(f"{period['from']} to {period['to']}" for period in field(settings, 'protected_hours') or [])


def set_hours(r, said):
    """Writes the hours the PO gave in the three settings that hold them: working_hours, the margins kept free of planned
    work at both ends of the day, protected_hours, and day_display. The margins are taken from inside the hours and keep the
    length they have, or take the minutes given after "margin", 0 for none: a workspace with none gets none unasked, and
    margins that stand around the hours stay around them. With no hours given, those of the settings stand. Gives
    back what to tell the agent."""
    settings, given, margin = as_written(r.settings), list(said), None
    at = lambda time: int(time.split(':')[0]) * 60 + int(time.split(':')[1])
    period = lambda start, end, **more: {'from': f'{start // 60:02}:{start % 60:02}', 'to': f'{end // 60:02}:{end % 60:02}', **more}
    if len(given) > 1 and given[-2] == 'margin' and re.fullmatch('[0-9]{1,3}', given[-1]):
        margin, given = int(given[-1]), given[:-2]
    old = [(at(p['from']), at(p['to'])) for p in settings.get('working_hours') or TEMPLATE_HOURS]
    clock = '([01]?[0-9]|2[0-3]):[0-5][0-9]'
    readable = all(re.fullmatch(f'{clock}-{clock}', one) for one in given)
    hours = [tuple(map(at, one.split('-'))) for one in given if readable] or old
    times = [time for one in hours for time in one]
    if not readable or any(a >= b for a, b in zip(times, times[1:])):
        stop('The working hours are given in order, with a break between two periods, as installquestions answered working_hours 09:00-12:30 13:30-18:00, '
             'and margin with a number of minutes after them, or alone, as margin 30. Nothing was recorded.')

    first, last = times[0], times[-1]
    kept = [(at(p['from']), at(p['to']), p['purpose']) for p in settings.get('protected_hours') or []]
    around = margin is None and all(end <= old[0][0] or start >= old[-1][1] for start, end, _ in kept)
    length = {purpose: end - start for start, end, purpose in kept} if margin is None else {'arrival': margin, 'overflow': margin}
    before, after = length.get('arrival', 0), length.get('overflow', 0)
    if around:
        ends = (max(first - before, 0), first), (last, min(last + after, 24 * 60 - 1))
    else:
        ends = (first, min(first + before, hours[0][1])), (max(last - after, hours[-1][0]), last)
    # Half of the day at least stays for work: a shorter one keeps no margin.
    too_short = not around and 2 * sum(b - a for a, b in ends) > sum(b - a for a, b in hours)
    margins = [] if too_short else [period(a, b, purpose=purpose) for (a, b), purpose in zip(ends, ('arrival', 'overflow')) if a < b]

    # A day page that showed these hours and no more follows them; one the PO set wider is only widened.
    shown = settings.get('day_display') or {'from': '09:00', 'to': '17:00'}
    edges = lambda spans: (min(a for a, *_ in spans), max(b for _, b, *_ in spans))
    a, b = edges([*hours, *ends])
    if (at(shown['from']), at(shown['to'])) != edges([*old, *kept]):
        a, b = min(a, at(shown['from'])), max(b, at(shown['to']))
    new = {'working_hours': [period(*one) for one in hours], 'day_display': period(a, b), 'protected_hours': margins}
    was = {'working_hours': [period(*one) for one in old], 'day_display': shown, 'protected_hours': settings.get('protected_hours') or []}
    if new != was:
        write_text(r.workspace / 'settings.json', json.dumps({**settings, **new}, ensure_ascii=False, indent=2) + '\n')
    if too_short:
        return ('This day is too short to keep its first and last hours free: work may be planned in all of it. Tell the PO so in one line. '
                f'Give margin {max(before, after)} after longer hours to keep them again.')
    return margins and (f'{kept_free(new)} are kept free of planned work: tell the PO so in one line, and that they may have less, or none. On their word: '
                        'installquestions answered working_hours margin 30, or margin 0.')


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
                     'after any of these: shall I start? Ask it among your questions of this review. On a yes, once the review is closed, follow the routine po-kit-add-to-wiki, '
                     '"take in my older notes". A no is final, and they can say these words any day. When the review ends before you asked, keep it in your open '
                     'questions: this command does not give it again.')


def offer_of_documents(r, kept):
    """The offer to have the documents read as the mail is, or None: only the agent can tell which tool holds them."""
    tools = [tool for tool in (r.on_request_tools if isinstance(r.on_request_tools, list) else ()) if field(tool, 'tool')]
    if not tools or DOCUMENTS in kept or field(r.connections, 'documents') or kept['questions'].get('tools', {}).get('state') == 'declined':
        return None
    listed = '; '.join(f"{text_of(field(tool, 'tool'))} ({text_of(field(tool, 'what'))})" for tool in tools)
    return (f'The PO has these tools read when they ask: {listed}. When one holds their documents, offer once, among your questions of this review: shall I also read, '
            'at each daily, the documents that changed and that hold a keyword of your projects? On a yes, do as "Connect what the PO picks" of po-kit-connected-tools.md '
            'says. Without one, it stays as it is. This command does not give this offer again.')


def questions_due(r, kept, tour):
    questions = kept['questions']
    return [name for name in QUESTIONS if not is_practice() and questions.get(name, {}).get('state') == 'skipped' and questions[name]['times'] < 2
            and name not in filled(r.settings) and not tour]


def may_offer_older_documents(r):
    """Whether the daily may offer the older documents of a subject: one is left, and the PO was asked or offered nothing else today."""
    kept, tour = kept_state(r.workspace), in_tour(r.workspace)
    offered = [*(kept.get(name) for name in (OFFERED, DOCUMENTS, TOOLS)), *(question.get('on') for question in kept['questions'].values())]
    readiness = Readiness(r.workspace, r.now)
    return not (tour or is_practice() or questions_due(r, kept, tour) or r.today in offered or readiness.older_shown_today()) and bool(readiness.older_left())


def run(r):
    path = r.workspace / 'state' / 'install-questions.json'
    kept, tour = kept_state(r.workspace), in_tour(r.workspace)
    questions, due = kept['questions'], questions_due(r, kept, tour)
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
            free = kept_free(r.settings)
            say(f'The PO has not given their working hours: when you propose the day, say that you assume the working hours {assumed}, '
                + (f'with {free} kept free of planned work, ' if free else '') +
                'so that they can correct it in a word.')
        if not is_practice() and not tools_still_asked(questions) and questions.get('tools', {}).get('state') != 'declined':
            say('A tool connected to you since is another matter: look at the names of your tools as the reference po-kit-connected-tools.md, beside the '
                'routines, says, then run installquestions newtools with the name of each useful one: it says which to offer the PO.')
        if Readiness(r.workspace, r.now).older_unread():
            say('The PO picked older documents that are not read yet: run readiness older, which names them, and tell the PO in one line.')
        elif may_offer_older_documents(r):
            say('Near the end of the review, after that look for a new tool, run readiness older: it gives the one offer left for today, the older documents of a '
                'project by their names, or says that there is none. It is a step of this review, even when the PO puts off the other questions of the set-up.')
        return
    names = [name.strip() for name in r.arguments[1:] if name.strip()]
    if r.arguments[0] in ('listed', 'newtools') and names:
        found = new_tools(r, kept, names)
        if r.arguments[0] == 'listed':
            kept.setdefault(DOCUMENTS, r.today)
        elif found and Readiness(r.workspace, r.now).older_shown_today():
            say('Say nothing of new tools to the PO today: they were offered older documents. This command gives them at the next daily.')
            return
        elif found:
            kept[TOOLS] = r.today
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
    hours_given = r.arguments[:2] == ['answered', 'working_hours']
    if (len(r.arguments) != 2 and not hours_given) or r.arguments[0] not in ('answered', 'declined', 'skipped') or r.arguments[1] not in QUESTIONS:
        stop(f'installquestions takes answered, declined or skipped, then one of {", ".join(QUESTIONS)}; '
             'or listed or newtools, then the name of each tool. Nothing was recorded.')
    told = set_hours(r, r.arguments[2:]) if hours_given else None
    state, name = r.arguments[:2]
    if state != 'skipped':
        questions[name] = {'state': state, 'on': r.today}
    elif questions.get(name, {}).get('state') == 'skipped':
        # Only a skip of a question that was due counts as the second: one said again before is the same.
        questions[name] = {'state': state, 'on': r.today, 'times': questions[name]['times'] + (name in due)}
    write_json(path, kept)
    again = questions.get(name, {}).get('state') == 'skipped' and questions[name]['times'] < 2 and name not in filled(r.settings)
    say(f'Recorded. {name} is ' + ('asked once more, at the first daily review after the tour.' if again
                                   else 'not asked again; the PO can answer it at any time.'))
    if told:
        say(told)
    if hours_given and 'agreed' in booked.kept(r.workspace).get('hours', {}):
        say('Events in the calendar block the start and the end of their day: run bookings, which says what to ask the PO about them.')
    if (state, name) == ('answered', 'backup') and has_place:
        tell_of_the_copies(r)
