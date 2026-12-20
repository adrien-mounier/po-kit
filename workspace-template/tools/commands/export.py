"""export: prints the digest of the register that the weekly synthesis is written from. It writes
nothing.

    export 2026-03-03    the register as it is, and what changed since that date, included

The same register state, the same date and the same moment given as -Now print the same export.

What it prints, in this order:
  # Export of the register since <date>
  ## Stamp                  the stamp of the view to write from this export, ready to copy
  ## Active subjects        with horizon, clearance and client banks ("all" when it names none),
                            then the scores and the AI Act mark it holds, each with its reason
  ## Changes since <date>   each record recorded since, each field corrected since
  ## Open commitments       with owner and due date; one the PO owns also with its effort,
                            adjusted as records.format_effort says, and its start with the sign seen
  ## Pending decisions      under one "### Awaited from: <person>" per person awaited
  ## Open risks             with severity, the urgent ones first
  ## Benefits               every open or achieved one, those measured since the date first:
                            metric, baseline, target, latest value with its date, who measures
                            it, and each value recorded since the date with the date it was
                            measured and its source
  ## Coverage per source    one line per source of connections.json, with the cap when the last
                            collect that read the source stopped there
  ## Records per objective  one line per objective of settings.json
  ## Portfolio view         the portfolio view as view writes it under its stamp, ready to copy:
                            from its first horizon to the last line of the export
A section that holds nothing says "None."

A record is one line: its title, its identifier in brackets as a view cites it, its type, its
evidence level, then what it says. A value the synthesis must state and the record does not give
is written "missing". Only the stamp and the portfolio view are in the language of the sponsor,
languages.sponsor of settings.json: the rest is read by the agent, as the preview is.
"""
from register import (assert_register_committed, compare, differs, display_timestamp, field, group_object, holds, is_iso_date, matches,
                      piped, sort_object, stop, text_of, trim, truthy, upper_ordinal)
import records
from records import format_measure, format_value
import views


def or_missing(value):
    """A value on one line, or the word that says the record does not give it."""
    return trim(format_value(value)) or 'missing'


def at_least(value, since):
    """value -ge since, for a date of the register against the start of the period."""
    return compare(value, since) >= 0


def format_record(r, record, closed, culture, effort_words, more=()):
    """One record as a line of the export, followed by anything more to say of it."""
    get = lambda name: field(record, name)
    # A field is compared as the register tool in PowerShell compared it (-ceq), for the same lines
    # on a record edited by hand.
    kind = lambda name: matches(get('type'), name, True)
    says = []
    if kind('subject'):
        says.append(f"horizon: {text_of(get('horizon'))}")
        says.append(f"clearance: {views.format_clearance(record, get('clearance'), 'by {0}', 'on {0}')}")
        # A subject that names no client bank concerns them all.
        says.append(f"banks: {format_value(get('banks')) if truthy(get('banks')) else 'all'}")
        # The scores and the AI Act mark it holds, each with its reason.
        for score in ('value', 'feasibility', 'risk'):
            if get(f'{score}_score') is not None:
                says.append(f"{score}: {text_of(get(f'{score}_score'))}, {format_value(get(f'{score}_reason'))}")
        if get('ai_act_high_risk') is not None:
            says.append(f"AI Act high-risk: {views.format_ai_act_mark(record, 'yes', 'no', '')}, {format_value(get('ai_act_reason'))}")
    else:
        says.append(f"subject: {text_of(get('subject'))}" + (' (closed)' if holds(closed, get('subject'), True) else ''))
        if differs(get('type'), 'benefit', True):
            says.append(f"date of fact: {text_of(get('date_of_fact'))}")
        says.append(f"status: {text_of(get('status'))}")
    if kind('benefit'):
        says.append(f"metric: {format_value(get('metric'))}")
        says.append(f"baseline: {or_missing(format_measure(record, get('baseline'), culture))}")
        says.append(f"target: {or_missing(format_measure(record, get('target'), culture))}")
        says.append('latest value: ' + (f"{text_of(format_measure(record, get('current_value'), culture))}, measured {text_of(get('measured_on'))}"
                                        if get('current_value') is not None else 'none measured yet'))
        says.append(f"measured by: {or_missing(get('owner'))}")
    if kind('commitment'):
        says.append(f"owner: {or_missing(get('owner'))}")
        says.append(f"due date: {or_missing(get('due_date'))}")
        # Only an open commitment has an estimate to adjust.
        if matches(get('status'), 'open', True):
            effort = records.format_effort(r, record, effort_words)
            if effort:
                says.append(f'effort: {effort}')
        elif get('estimated_effort') is not None:
            says.append(f"estimated effort: {records.format_number(get('estimated_effort'), 2)} d")
        if truthy(get('started_on')):
            sign = get('started_sign')
            says.append(f"started: {text_of(get('started_on'))}" + (f', {format_value(sign)}' if trim(text_of(sign)) else ''))
        if get('real_effort') is not None:
            says.append(f"real effort: {records.format_number(get('real_effort'), 2)} d")
    if kind('decision'):
        if matches(get('status'), 'pending', True):
            says += [f"needed from: {or_missing(get('needed_from'))}", f"needed by: {or_missing(get('needed_by'))}"]
        else:
            says.append(f"decided by: {or_missing(get('decided_by'))}")
    if kind('risk'):
        says.append(f"severity: {text_of(get('severity'))}")
        if truthy(get('owner')):
            says.append(f"owner: {format_value(get('owner'))}")
    # The type and the evidence level are joined as they are: a list among them reads System.Object[].
    joined = lambda value: 'System.Object[]' if isinstance(value, list) else text_of(value)
    return '- ' + ' | '.join([f"{format_value(get('title'))} [{text_of(get('id'))}]", joined(get('type')), joined(get('evidence_level'))] + says + list(more))


def measured_values(benefit):
    """Every value of a benefit, in the order recorded: the value, the date it was measured, its
    source and the day it was recorded. The value the benefit was recorded with comes first; then
    each update that changed the value or its date, whose history entries share their day and
    their source."""
    history = [entry for entry in piped(field(benefit, 'history')) if truthy(entry) and holds(['current_value', 'measured_on'], field(entry, 'field'), True)]

    def before(name, current):
        entry = next((entry for entry in history if matches(field(entry, 'field'), name, True)), None)
        return field(entry, 'previous') if truthy(entry) else current
    value = before('current_value', field(benefit, 'current_value'))
    on = before('measured_on', field(benefit, 'measured_on'))
    values = []
    if value is not None:
        values.append({'value': value, 'on': on, 'source': field(benefit, 'source'), 'recorded': field(benefit, 'date_recorded')})
    for _, update in group_object(history, lambda entry: f"{text_of(field(entry, 'date'))} {text_of(field(field(entry, 'source'), 'where'))}"):
        for entry in update:
            if matches(field(entry, 'field'), 'current_value', True):
                value = field(entry, 'new')
            else:
                on = field(entry, 'new')
        values.append({'value': value, 'on': on, 'source': field(update[0], 'source'), 'recorded': field(update[0], 'date')})
    return values


def section(heading, lines):
    for said in ['', f'## {heading}', ''] + (lines if truthy(lines) else ['None.']):
        print(said)


def run(r):
    # The stamp of the export names a committed register.
    assert_register_committed()
    since = text_of(r.arguments[0]) if r.arguments else ''
    if not is_iso_date(since):
        stop('export takes the date its period starts on, as an ISO date (yyyy-mm-dd)' + (f", not '{since}'" if since else '') + ': export 2026-03-03')
    labels = views.get_labels(field(field(r.settings, 'languages'), 'sponsor'))
    # An effort is stated in English, as the rest that the agent reads.
    effort_words = field(views.get_labels('en'), 'effort')
    # A value of a benefit is written as the sponsor's language writes numbers: the synthesis quotes
    # it as the export gives it.
    culture = text_of(field(field(labels, 'morning'), 'culture'))

    # Every record of the register, type after type, in the order of the identifiers.
    every = records.read_records()

    # What the export leaves out, so that an abandoned plan cannot resurface: a record that is
    # superseded or closed, and a record attached to a closed subject unless it is still open. An
    # open commitment, a pending decision or an open risk is listed whatever the state of its
    # subject, because someone still owes something, as the check keeps its warnings on it: its
    # line says that its subject is closed. The identifier of a record left out is cited nowhere:
    # no line says which record another supersedes.
    closed = [field(record, 'id') for record in every if matches(field(record, 'type'), 'subject', True) and matches(field(record, 'status'), 'closed', True)]
    kept = [record for record in every if not holds(['superseded', 'closed'], field(record, 'status'), True)
            and (not holds(closed, field(record, 'subject'), True) or holds(['open', 'pending'], field(record, 'status'), True))]
    line = lambda record, more=(): format_record(r, record, closed, culture, effort_words, more)
    # One status is compared with -ceq, several with -ccontains, as the register tool in PowerShell did.
    of = lambda type_name, *statuses: [record for record in kept if matches(field(record, 'type'), type_name, True) and (
        not statuses or (matches(field(record, 'status'), statuses[0], True) if len(statuses) == 1 else holds(list(statuses), field(record, 'status'), True)))]

    for said in [f'# Export of the register since {since}', '',
                 'Each record is one line: Title [identifier] | type | evidence level | what it says. The records that are superseded or closed are left out, '
                 'and so are those of a closed subject unless they are still open: an open commitment, a pending decision or an open risk of a closed subject '
                 'is listed, and its line says "(closed)" after its subject.']:
        print(said)
    section('Stamp', views.stamp(r, labels))
    section('Active subjects', [line(record) for record in of('subject')])

    changed = []
    for record in kept:
        changes = [f"recorded {text_of(field(record, 'date_recorded'))}"] if at_least(field(record, 'date_recorded'), since) else []
        for entry in piped(field(record, 'history')):
            if not at_least(field(entry, 'date'), since):
                continue
            # A next date that is not confirmed is not shown, as in the portfolio view: the
            # synthesis never promises it.
            if matches(field(entry, 'field'), 'next_date', True) and not truthy(field(record, 'next_date_confirmed')):
                continue
            # A change of subject is named without its values: the subject left may be closed
            # since, and the line already says the subject of the record.
            changes.append(f"changed {text_of(field(entry, 'date'))}: " + ('subject' if matches(field(entry, 'field'), 'subject', True) else records.format_change(entry)))
        if changes:
            changed.append(line(record, changes))
    section(f'Changes since {since}', changed)

    section('Open commitments', [line(record) for record in of('commitment', 'open')])

    # One group per person awaited, whatever the case of the name, in the order of the names.
    awaited = {}
    for decision in of('decision', 'pending'):
        name = or_missing(field(decision, 'needed_from'))
        awaited.setdefault(upper_ordinal(name), (name, []))[1].append(line(decision))
    section('Pending decisions', [said for _, (name, group) in sorted(awaited.items()) for said in [f'### Awaited from: {name}'] + group])

    risks = of('risk', 'open')
    # A severity that is a list is in neither group, as (-ceq 'urgent') -eq $urgent left it out.
    section('Open risks', [line(risk) for urgent in (True, False) for risk in risks
                           if not isinstance(field(risk, 'severity'), list) and matches(field(risk, 'severity'), 'urgent', True) == urgent])

    # Every benefit open or achieved: those measured since the date first, the latest measured
    # first, then the others in the order of their identifiers.
    benefits = sort_object(of('benefit', 'open', 'achieved'),
                           (lambda b: field(b, 'measured_on') if at_least(field(b, 'measured_on'), since) else '', True), lambda b: field(b, 'id'))
    said = []
    for benefit in benefits:
        values = [f"{text_of(format_measure(benefit, value['value'], culture))} measured {text_of(value['on'])} ({format_value(field(value['source'], 'where'))})"
                  for value in measured_values(benefit) if at_least(value['recorded'], since)]
        said.append(line(benefit, [f"values recorded since {since}: {'; '.join(values) if values else 'none'}"]))
    section('Benefits', said)

    # "covered" is whether the last collect read the source, as the stamp counts it.
    covered = []
    for source in views.coverage(r):
        read = source['read']
        read = (f"read up to {display_timestamp(r.settings, field(read, 'cutoff'))} by the collect of {display_timestamp(r.settings, field(read, 'collected_at'))}: "
                f"{text_of(field(read, 'items'))} item(s){views.format_cap_reached(read)}") if truthy(read) else 'never read'
        covered.append(f"- {source['source']} | mode: {text_of(source['mode'])} | covered: {'yes' if source['covered'] else 'no'} | {read}")
    section('Coverage per source', covered)

    objectives = []
    for objective in (o for o in piped(field(r.settings, 'objectives')) if truthy(o)):
        number = field(objective, 'number')
        count = sum(1 for record in kept if holds(field(record, 'objectives'), number))
        objectives.append(f"- Objective {text_of(number)}, {format_value(field(objective, 'title'))}: {count} record(s)")
    section('Records per objective', objectives)

    print()
    print('## Portfolio view')
    for said in views.portfolio_horizons(labels):
        print(said)
