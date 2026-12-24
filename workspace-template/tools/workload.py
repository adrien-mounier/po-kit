"""The workload of the PO's next ten working days, as the morning page shows it and the weekly
counts it: the free time of each day for work, the share of it really usable for tasks, and the plan
that sets the PO's open commitments against it.

The free time of a day is the PO's working hours, working_hours of settings.json, less the hours
kept free of planned work inside them, protected_hours, its accepted meetings and half its tentative
ones, and none on a day of absence. It is counted in days of the whole working hours: with an hour
kept at each end of 09:00 to 18:00, an empty day gives 7/9 of a day. The usable share starts
at 70%; it is learned from the real efforts of the PO's done tasks and the free time kept of each
morning, in state/free-time.json, once they span ten working days. Day after day, the usable free
time goes to the tasks begun, the earliest due first; what a task still needs after its last day
does not fit, on that day.

A command imports it after register: import workload. Standard library only.
"""
import math

from register import WORKSPACE, compare, differs, each, field, matches, piped, read_json, read_timestamp, sort_object, text_of, trim, truthy
import notes
import records


def to_double(value):
    """A value as [double] casts it."""
    if value is None:
        return 0.0
    return float(trim(value)) if isinstance(value, str) else float(value)


def round_double(value, places=0):
    """[Math]::Round of a double, half away from zero, as .NET Framework computes it: in doubles."""
    if not math.isfinite(value):
        return value
    power = 10.0 ** places
    scaled = value * power
    whole = math.trunc(scaled)
    fraction = scaled - whole
    if abs(fraction) >= 0.5:
        whole += math.copysign(1, fraction)
    return whole / power


def minutes(timestamp):
    """The time of day of a timestamp, in minutes, in the offset it carries."""
    at = read_timestamp(text_of(timestamp)).at
    return at.hour * 60 + at.minute


def periods(r, name):
    """The periods of a setting, working_hours or protected_hours, each as its start and end in minutes."""
    return [{'start': int(start[0:2]) * 60 + int(start[3:5]), 'end': int(end[0:2]) * 60 + int(end[3:5])}
            for start, end in ((field(period, 'from'), field(period, 'to')) for period in each(field(r.settings, name)))]


def working_hours(r):
    # ponytail: settings written before the working hours have none, and read as the template's.
    return periods(r, 'working_hours') if truthy(field(r.settings, 'working_hours')) else [{'start': 540, 'end': 1080}]


def free_time(r, meetings):
    """The stretches of the PO's working hours that neither a meeting nor an hour kept free of planned
    work takes, each as its start and end in minutes. A tentative meeting takes its time as an accepted one does."""
    busy = sort_object([{'start': minutes(field(m, 'start')), 'end': minutes(field(m, 'end'))} for m in meetings]
                       + (periods(r, 'protected_hours') if truthy(field(r.settings, 'protected_hours')) else []), lambda m: m['start'])
    stretches = []
    for period in working_hours(r):
        at, until = period['start'], period['end']
        for meeting in busy:
            if meeting['start'] > at and at < until:
                stretches.append({'start': at, 'end': min(meeting['start'], until)})
            at = max(at, meeting['end'])
        if at < until:
            stretches.append({'start': at, 'end': until})
    return stretches


def is_absent(calendar, day):
    """Whether the calendar marks a day as the PO's absence."""
    return any(matches(field(absence, 'date'), day) for absence in piped(field(calendar, 'absences')))


def free_days(r, calendar, day):
    """The free time of a day for work, in days of the PO's working hours: the working hours less the
    hours kept free of planned work, its accepted meetings and half its tentative ones, and none on a day of absence."""
    if is_absent(calendar, day):
        return 0.0
    meetings = notes.day_meetings(calendar, day)
    total = lambda stretches: float(sum(s['end'] - s['start'] for s in stretches))
    every = total(free_time(r, meetings))
    accepted = total(free_time(r, [m for m in meetings if differs(field(m, 'status'), 'tentative', True)]))
    hours = total([period for period in working_hours(r) if period['start'] < period['end']])
    # Working hours that hold no time give NaN, as .NET divides: the morning then keeps it in
    # state/free-time.json and stops at the workload view, an old fault kept until a ticket of its own.
    return (every + accepted) / 2 / hours if hours else math.nan


def usable_share(r):
    """The share of free time really usable for tasks: 70% to start with, then learned once the PO's
    own done tasks span ten working days of free time kept in state/free-time.json: the real effort
    they took over the free time of the working days they spanned, from their start to the day they
    were done. A task that spans a day whose free time was not kept is left out."""
    path = WORKSPACE / 'state' / 'free-time.json'
    kept = {}
    if path.exists():
        found = read_json(path)
        for day, days in (found.items() if isinstance(found, dict) else ()):
            kept[day.casefold()] = to_double(days)
    spanned, real = {}, 0.0
    # A record file that holds a list gives each of its items, as the register tool in PowerShell read it.
    done_tasks = [c for read in records.read_records_of('commitment') for c in each(read)
                  if matches(field(c, 'status'), 'done', True) and records.is_po(field(c, 'owner')) and truthy(field(c, 'started_on'))
                  and compare(field(c, 'real_effort'), 0) > 0]
    for commitment in done_tasks:
        done = [field(h, 'date') for h in piped(field(commitment, 'history'))
                if matches(field(h, 'field'), 'status') and matches(field(h, 'new'), 'done', True)]
        done = done[-1] if done else None
        if not truthy(done):
            continue
        # The working days from its start to the day it was done, both included.
        before = records.add_working_days(text_of(field(commitment, 'started_on')), -1)
        span, n = [], 1
        while compare(records.add_working_days(before, n), done) <= 0:
            span.append(records.add_working_days(before, n))
            n += 1
        if any(day.casefold() not in kept for day in span):
            continue
        real += to_double(field(commitment, 'real_effort'))
        for day in span:
            spanned[day.casefold()] = True
    # ponytail: summed in the order the days were met, where .NET summed in its hash order; the last
    # digit of the share could differ on a sum that is not exact.
    free = float(sum(kept[day] for day in spanned))
    if len(spanned) < 10 or free <= 0:
        return {'share': 0.7, 'learned': False}
    return {'share': min(1.0, max(0.1, round_double(real / free, 2))), 'learned': True}


def working_days_ahead(r):
    """The ten working days from today, or from the next one on a weekend."""
    before = records.add_working_days(r.today, -1)
    return [records.add_working_days(before, n) for n in range(1, 11)]


def latest(*days):
    return sort_object(list(days), lambda day: day)[-1]


def tasks(r, commitments, days):
    """The PO's open commitments as the plan sees them: every one with an estimate and a due date,
    begun on the first day when it is started or its latest start has come, on its latest start
    otherwise, and due on the working day before its due date."""
    found = []
    for commitment in commitments:
        if not records.is_po(field(commitment, 'owner')):
            continue
        start = records.latest_start(r, commitment)
        if not start:
            continue
        due = field(commitment, 'due_date')
        found.append({'id': field(commitment, 'id'), 'due': due, 'effort': records.adjusted_effort(r, commitment)['adjusted'], 'record': commitment,
                      'start': days[0] if trim(text_of(field(commitment, 'started_on'))) or compare(start, days[0]) < 0 else start,
                      'last': latest(days[0], records.add_working_days(text_of(due), -1))})
    return found


def key(task):
    return text_of(task['id']).casefold()


def plan(tasks, days, room):
    """The work planned on each day and the work that does not fit, in days, and which task does
    not fit on which day (late)."""
    planned = {'work': {}, 'over': {}, 'late': []}
    left = {key(task): to_double(task['effort']) for task in tasks}
    for day in days:
        free = room[day]
        planned['work'][day] = 0.0
        planned['over'][day] = 0.0
        begun = sort_object([t for t in tasks if compare(t['start'], day) <= 0 and left[key(t)] > 0], lambda t: t['due'], lambda t: t['id'])
        for task in begun:
            done = min(free, left[key(task)])
            free -= done
            left[key(task)] -= done
            planned['work'][day] += done
        for task in [t for t in tasks if matches(t['last'], day) and left[key(t)] > 1e-9]:
            planned['over'][day] += left[key(task)]
            planned['late'].append({'id': task['id'], 'day': day})
            left[key(task)] = 0
    return planned
