"""view: generates the portfolio view, views\\portfolio.md, from the register.

    view                     with the labels of the default language of settings.json
    view fr                  with the labels of another language; what the records say is never translated
    view client Acme Retail  the subjects of one client of settings.json and those that name no
                             client; its stamp says so. It names no other client, nor does another
                             view of one client. view fr client Acme Retail does both.
    view intake <subject>    the intake card of a subject, views\\intake\\<subject>.md; view intake
                             <subject> fr in another language
    view ranking             the ranked portfolio, views\\ranking.md; it takes a language and a client
                             as the portfolio view does: view ranking fr client Acme Retail
    view governance          the governance checklist, views\\governance.md; it takes a language and a
                             client as the ranked portfolio does
    view objectives          the objectives evidence, views\\objectives.md; view objectives fr in another
                             language

apply regenerates the portfolio view after every write, in the default language, with every
subject. The ranked portfolio, the governance checklist and the objectives evidence are written on
request only.

The ranked portfolio orders the active subjects by value times feasibility, highest first, ties by
value, then title; those without both scores follow, under "not scored", by title. Risk, the mark
when settings.json names one, under that name, and whether the work changes have their own columns:
they never weigh on the rank, and a subject marked yes is shown so, in a word and an icon, wherever
it stands.

The intake card is written from a template: templates\\intake-<language>.md in the workspace when the
organisation has its own, otherwise the kit's, tools\\templates\\intake-<language>.md. Each {name} of
the template is replaced by its value: {title}, {id}, {stamp}, the parts (records.INTAKE_PARTS),
{clients}, {work_changes} and {clearance}. A part the subject does not give is shown as not given,
and clients it names none of as all of them. A template that leaves out one of them is refused, so
that a card always holds them all. When settings.json lists no client, {clients} is not asked for:
each line of the template that holds it is left out, with the blank line after it, so that the card
never names clients. The mark, {mark_name} its name and {mark} its answer with its reason, is never
asked for; when settings.json names no mark, each line that holds either is left out the same way.
"""
import os
import re

from register import (NEWLINE, WORKSPACE, assert_register_committed, field, hashtable_key, holds, matches, piped, ps_format, read_all_text, sort_object, stop,
                      text_of, trim, truthy, write_text)
import records
from records import format_value
import views


def write_view(name, lines):
    write_text(WORKSPACE / 'views' / name, NEWLINE.join(lines) + NEWLINE)


def write_intake_card(r, subject, language):
    language = text_of(language)
    labels = views.get_labels(language)
    words = field(labels, 'intake')
    portfolio = field(labels, 'portfolio')
    # The path as printed, and the file it names.
    name = f'templates\\intake-{language}.md'
    template = WORKSPACE / 'templates' / f'intake-{language}.md'
    if not os.path.exists(template):
        name, template = 'tools\\' + name, WORKSPACE / 'tools' / 'templates' / f'intake-{language}.md'
    text = read_all_text(template)
    values = {'title': format_value(field(subject, 'title')), 'id': field(subject, 'id'), 'stamp': NEWLINE.join(views.stamp(r, labels))}
    for part in records.INTAKE_PARTS:
        said = trim(format_value(field(subject, part)))
        values[part] = said if said else field(words, 'not_given')
    # ponytail: a line that holds {clients}, {mark_name} or {mark} is left out whole, anything else on it
    # with it, another placeholder too. Cut by table cell or section if a template mixes them.
    if truthy(views.listed_clients(r)):
        values['clients'] = trim(format_value(field(subject, 'clients'))) or field(words, 'all_clients')
    else:
        text = re.sub(r'(?m)^.*\{clients\}.*(?:\r?\n(?:[ \t]*\r?\n)?|$)', '', text)
    answers = field(words, 'work_changes')
    work_changes, reason = field(subject, 'work_changes'), field(subject, 'work_changes_reason')
    values['work_changes'] = (text_of(field(answers, text_of(work_changes))) + (f': {format_value(reason)}' if trim(text_of(reason)) else '')
                              if truthy(work_changes) else field(words, 'not_given'))
    values['clearance'] = views.format_clearance(subject, field(field(portfolio, 'clearances'), text_of(field(subject, 'clearance'))),
                                                 text_of(field(portfolio, 'cleared_by')), text_of(field(portfolio, 'cleared_on')))
    lacking = [f'{{{key}}}' for key in values if f'{{{key}}}' not in text]
    if lacking:
        stop(f"The template {name} lacks {', '.join(lacking)}. Nothing was written. An intake card always holds every part: put each one in the template.")
    # The mark, never required of a template: an organisation's card made before the mark has none.
    mark = views.mark_name(r)
    if mark:
        said, reason = views.format_mark(subject, field(answers, 'yes'), field(answers, 'no'), ''), field(subject, 'mark_reason')
        values['mark_name'] = mark
        values['mark'] = text_of(said) + (f': {format_value(reason)}' if trim(text_of(reason)) else '') if said else field(words, 'not_given')
    else:
        text = re.sub(r'(?m)^.*\{mark(?:_name)?\}.*(?:\r?\n(?:[ \t]*\r?\n)?|$)', '', text)
    # In one pass, so that a value holding braces is left as it is.
    card = re.sub(r'\{([a-z_]+)\}', lambda found: text_of(values[found[1]]) if found[1] in values else found[0], text)
    os.makedirs(WORKSPACE / 'views' / 'intake', exist_ok=True)
    write_text(WORKSPACE / 'views' / 'intake' / f"{text_of(field(subject, 'id'))}.md", card)
    print(f"Intake card written in '{language}': views\\intake\\{text_of(field(subject, 'id'))}.md")


def write_ranking_view(r, labels, client):
    words = field(labels, 'ranking')
    word = lambda name: text_of(field(words, name))
    portfolio = lambda name: text_of(field(field(labels, 'portfolio'), name))

    # The mark has its column, under the name the settings give it, only when they name one.
    mark = views.mark_name(r)

    # The cells of a subject after its rank and its score: itself, its scores, its mark and whether
    # the work changes.
    def cells(subject):
        work_changes = field(subject, 'work_changes')
        return ([views.subject_title(subject, client)] + [text_of(field(subject, score)) if field(subject, score) is not None else '-' for score in ('value_score', 'feasibility_score', 'risk_score')]
                + ([views.format_mark(subject, word('mark_yes'), word('mark_no'), '-')] if mark else [])
                + [field(field(field(labels, 'intake'), 'work_changes'), text_of(work_changes)) if truthy(work_changes) else '-'])
    ranked = views.ranked_subjects(client)
    rows = []
    for rank, subject in enumerate(ranked['scored'], 1):
        given = cells(subject)
        rows.append(views.table_row([str(rank), given[0], text_of(views.score(subject))] + given[1:]))
    others = [views.table_row(cells(subject)) for subject in ranked['others']]
    columns = [word('value'), word('feasibility'), word('risk')] + ([mark] if mark else []) + [word('work_changes')]
    lines = ['', ps_format(word('note'), f', {mark}' if mark else ''), '', f"## {word('ranked')}", '']
    lines += views.write_table([word('rank'), portfolio('subject'), word('score')] + columns, rows) if rows else [portfolio('no_subject')]
    lines += ['', f"## {word('not_scored')}", '']
    lines += views.write_table([portfolio('subject')] + columns, others) if others else [portfolio('no_subject')]
    write_view('ranking.md', [f"# {word('title')}", ''] + views.stamp(r, labels, client) + views.naming_no_other(r, labels, client, lines))


def write_governance_view(r, labels, client):
    # The governance checklist, views/governance.md: every active subject by title, its clearance
    # and the state of each gate settings.json lists, one column each, "-" for a gate it does not
    # state; then each subject missing a gate or whose clearance is missing gate, with the gates it lacks.
    words = field(labels, 'governance')
    word = lambda name: text_of(field(words, name))
    portfolio = field(labels, 'portfolio')
    clearance = lambda subject: views.format_clearance(subject, field(field(portfolio, 'clearances'), text_of(field(subject, 'clearance'))),
                                                       text_of(field(portfolio, 'cleared_by')), text_of(field(portfolio, 'cleared_on')))
    gates = [gate for gate in piped(field(r.settings, 'gates')) if truthy(gate)]
    subjects = sort_object(views.active_subjects(client), lambda subject: text_of(field(subject, 'title')))
    # The gates of a subject stated under a name, the case counting.
    stated = lambda subject, gate: [given for given in piped(field(subject, 'gates')) if matches(field(given, 'name'), gate, True)]
    state = lambda subject, gate: field((stated(subject, gate) or [None])[0], 'state')
    rows = []
    for subject in subjects:
        cells = [views.subject_title(subject, client), clearance(subject)]
        for gate in gates:
            cells.append(field(field(words, 'states'), text_of(state(subject, gate))) if truthy(state(subject, gate)) else '-')
        rows.append(views.table_row(cells))

    # A subject listed under "Needs attention", on one line, with what it lacks.
    def entry(subject, after, why):
        return f"- {format_value(field(subject, 'title'))} [{text_of(field(subject, 'id'))}]{after}: {'; '.join(w for w in why if w)}"
    # Missing: a gate stated missing, or the clearance missing gate, whatever the horizon.
    missing_tier = []
    for subject in subjects:
        missing = [name for given in piped(field(subject, 'gates')) if matches(field(given, 'state'), 'missing', True)
                   for name in (field(given, 'name') if isinstance(field(given, 'name'), list) else [field(given, 'name')])]
        missing_gate = matches(field(subject, 'clearance'), 'missing gate', True)
        if missing_gate or truthy(missing):
            missing_tier.append(entry(subject, '', [word('missing_gate') if missing_gate else None,
                                                    ps_format(word('missing'), ', '.join(text_of(name) for name in missing)) if truthy(missing) else None]))
    # To confirm: under Now or Next only, a pending clearance, or a gate of the settings stated
    # unknown or not stated. Under Later, pending is where every new request starts, and is no gap.
    confirm_tier = []
    for subject in (s for s in subjects if holds(['now', 'next'], field(s, 'horizon'), True)):
        unknown = [gate for gate in gates if matches(state(subject, gate), 'unknown', True)]
        unstated = [gate for gate in gates if not truthy(stated(subject, gate))]
        pending = matches(field(subject, 'clearance'), 'pending', True)
        if pending or truthy(unknown) or truthy(unstated):
            horizon = text_of(field(field(portfolio, 'horizons'), text_of(field(subject, 'horizon'))))
            confirm_tier.append(entry(subject, f' ({horizon})', [word('pending') if pending else None,
                                                                ps_format(word('unknown'), ', '.join(map(text_of, unknown))) if truthy(unknown) else None,
                                                                ps_format(word('not_stated'), ', '.join(map(text_of, unstated))) if truthy(unstated) else None]))
    lines = ['', word('note'), '', f"## {word('gates')}", '']
    if not truthy(gates):
        lines += [word('no_gate'), '']
    header = views.table_row([field(portfolio, 'subject'), field(portfolio, 'clearance')] + gates)
    lines += views.write_table(header, rows) if rows else [text_of(field(portfolio, 'no_subject'))]
    lines += ['', f"## {word('attention')}", '']
    if missing_tier or confirm_tier:
        lines += [f"### {word('missing_tier')}", '']
        lines += missing_tier or [word('none')]
        lines += ['', f"### {word('confirm_tier')}", '']
        lines += confirm_tier or [word('none')]
    else:
        lines.append(word('nothing'))
    write_view('governance.md', [f"# {word('title')}", ''] + views.stamp(r, labels, client) + views.naming_no_other(r, labels, client, lines))


def write_objectives_view(r, labels):
    # The objectives evidence, views/objectives.md: for each objective of settings.json, the records
    # that show it. A record counts for an objective when it names it, or when its subject names
    # it. Only what is in play counts: active subjects, taken decisions, achieved and open benefits,
    # done and open commitments, open risks. No person is named.
    words = field(labels, 'objectives')
    word = lambda name: text_of(field(words, name))
    # Numbers are written as the language writes them: its labels name its culture.
    culture = text_of(field(field(labels, 'morning'), 'culture'))
    every = records.read_records()
    # The subjects by identifier, as a hashtable of the register tool in PowerShell held them.
    subjects = {}
    for record in every:
        if matches(field(record, 'type'), 'subject'):
            # ponytail: the register tool in PowerShell stopped here on a subject without identifier,
            # as it indexed the subjects by it; kept until a ticket of its own fixes it.
            if field(record, 'id') is None:
                raise RuntimeError('Index operation failed; the array index evaluated to null.')
            subjects[hashtable_key(field(record, 'id'))] = record

    def benefit_line(benefit):
        measure = lambda value: records.format_measure(benefit, value, culture)
        value = (ps_format(word('measured'), measure(field(benefit, 'current_value')), field(benefit, 'measured_on'))
                 if field(benefit, 'current_value') is not None else word('not_measured'))
        # A baseline or a target the benefit does not give is left out.
        ends = [ps_format(word(end), measure(field(benefit, end))) for end in ('baseline', 'target') if field(benefit, end) is not None]
        return value + (f" ({', '.join(ends)})" if ends else '')
    # Each part of an objective: its heading, the records it holds and what follows each title.
    due = lambda record: f", {ps_format(word('due'), field(record, 'due_date'))}" if truthy(field(record, 'due_date')) else ''
    parts = [('subjects', 'subject', 'active', lambda record: ''),
             ('decisions', 'decision', 'taken', lambda record: f", {text_of(field(record, 'date_of_fact'))}" if truthy(field(record, 'date_of_fact')) else ''),
             ('benefits_achieved', 'benefit', 'achieved', lambda record: f': {benefit_line(record)}'),
             ('benefits_open', 'benefit', 'open', lambda record: f': {benefit_line(record)}'),
             ('commitments_done', 'commitment', 'done', lambda record: ''),
             ('commitments_open', 'commitment', 'open', due),
             ('risks', 'risk', 'open', lambda record: '')]

    def serves(record, number):
        if holds(field(record, 'objectives'), number):
            return True
        subject = field(record, 'subject')
        if not truthy(subject):
            return False
        if isinstance(subject, list):
            return holds(records.member([subjects.get(hashtable_key(s)) for s in subject], 'objectives'), number)
        return holds(field(subjects.get(hashtable_key(subject)), 'objectives'), number)
    lines = [f"# {word('title')}", ''] + views.stamp(r, labels) + ['', word('note')]
    objectives = [objective for objective in piped(field(r.settings, 'objectives')) if truthy(objective)]
    if not truthy(objectives):
        lines += ['', word('no_objective')]
    for objective in objectives:
        number = field(objective, 'number')
        lines += ['', f"## {text_of(number)}. {format_value(field(objective, 'title'))}"]
        shown = False
        for name, type_name, status, after in parts:
            found = [record for record in every if matches(field(record, 'type'), type_name) and matches(field(record, 'status'), status, True)
                     and serves(record, number)]
            if not found:
                continue
            shown = True
            lines += ['', f'### {word(name)}', '']
            lines += [f"- {format_value(field(record, 'title'))} [{text_of(field(record, 'id'))}]{after(record)}" for record in found]
        if not shown:
            lines += ['', word('no_evidence')]
    write_view('objectives.md', lines)


def run(r):
    # The stamp of the view names a committed register.
    assert_register_committed()
    words = list(r.arguments)
    if words and words[0] == 'intake':
        found = records.find_record(text_of(words[1])) if len(words) > 1 else None
        if not found or found['type'].casefold() != 'subject':
            stop('view intake takes the identifier of a subject of the register' + (f", and '{words[1]}' is none" if len(words) > 1 else '')
                 + '. Nothing was written: view intake <subject>')
        write_intake_card(r, found['record'], words[2] if len(words) > 2 else field(field(r.settings, 'languages'), 'default'))
        return
    kind = words[0] if words and words[0] in ('ranking', 'governance', 'objectives') else None
    if kind:
        words = words[1:]
    client = None
    if 'client' in words:
        at = words.index('client')
        client = trim(' '.join(words[at + 1:]))
        words = words[:at]
    language = text_of(' '.join(words) if truthy(words) else field(field(r.settings, 'languages'), 'default'))
    labels = views.get_labels(language)
    if client is not None:
        listed = views.listed_clients(r)
        if not holds(listed, client, True):
            stop(f"The client '{client}' is not listed. Nothing was written. settings.json lists these clients under 'clients': "
                 f"{', '.join(text_of(c) for c in listed) if truthy(listed) else 'none'}. A client the PO names that is not listed, the PO adds there first.")
    if kind == 'objectives':
        if client is not None:
            stop('view objectives takes a language, not a client. Nothing was written: view objectives [language]')
        write_objectives_view(r, labels)
        print(f"Objectives evidence written in '{language}': views\\objectives.md")
        return
    for_client = f' for the client {client}' if client else ''
    if kind == 'ranking':
        write_ranking_view(r, labels, client)
        print(f"Ranked portfolio written in '{language}'{for_client}: views\\ranking.md")
        return
    if kind == 'governance':
        write_governance_view(r, labels, client)
        print(f"Governance checklist written in '{language}'{for_client}: views\\governance.md")
        return
    views.write_portfolio_view(r, labels, client)
    print(f"Portfolio view written in '{language}'{for_client}: views\\portfolio.md")
