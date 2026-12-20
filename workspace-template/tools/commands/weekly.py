"""weekly prepare <since> | write | verify <date> [--historical] | invalidate [date]: the PO's weekly.

    weekly prepare 2026-03-03       freezes what the weekly is written from: the export of the period
                                    since that date, its stamp and portfolio view, the coverage of the
                                    sources, the milestones of today's calendar and the workload
    weekly write                    writes today's presentation and notes, once the synthesis
                                    views/weekly/<today>.md verifies against the register as it is
    weekly verify 2026-03-10        checks a bundle written; --historical against the register as it was
    weekly invalidate [2026-03-10]  takes a bundle out of use, kept only in the recovery archive

The export, the synthesis templates and verify keep their behaviour. The weekly's own tool,
tools/weekly/tool.py, does the work and says what it did; this command gives it the context only
the register tool computes, and refuses as the weekly always refused.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
from types import SimpleNamespace

from register import (TOOLS, WORKSPACE, as_written, assert_register_committed, each, field, git, matches, read_all_text, read_json,
                      read_timestamp, sort_object, Stop, stop, text_of, through_windows_powershell, truthy, write_text)
import meeting_context
import notes
import records
import views
import workload


class Refused(Exception):
    """A synthesis that cannot be written from: the bundle of the day goes to the archive."""


def tool(*args):
    """Runs the weekly's tool with the Python of this run, with its arguments as Windows PowerShell
    handed them over; what it prints reaches the PO as it is."""
    sys.stdout.flush()
    return subprocess.run([sys.executable, '-B', str(TOOLS / 'weekly' / 'tool.py'), '--workspace', str(WORKSPACE), *through_windows_powershell(args)],
                          env=dict(os.environ, PYTHONIOENCODING='utf-8')).returncode


def export_text(r, since):
    """What export prints for the period, its lines joined by line feeds. The register tool in
    PowerShell ran export inside the weekly's run: a refusal of export ended export alone, and the
    weekly went on without it, for the weekly's tool to refuse the same date."""
    spec = importlib.util.spec_from_file_location('commands.export', TOOLS / 'commands' / 'export.py')
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed):
            export.run(SimpleNamespace(**dict(vars(r), arguments=[since])))
    except Stop as stopped:
        sys.stdout.flush()
        sys.stdout.buffer.write(''.join(f'{line}\n' for line in stopped.lines).encode('utf-8'))
        sys.stdout.buffer.flush()
    return printed.getvalue().removesuffix('\n')


def weekly_workload(r, every, calendar):
    """The workload of the next ten working days as the morning page counts it, without keeping
    today's free time: what does not fit, and the open commitments of the PO the plan cannot place."""
    if not truthy(calendar) or not text_of(field(calendar, 'read_at')).startswith(r.today):
        return {'available': False}
    commitments = [c for c in every if matches(field(c, 'type'), 'commitment', True) and matches(field(c, 'status'), 'open', True)]
    days = workload.working_days_ahead(r)
    share = workload.usable_share(r)
    room = {day: workload.free_days(r, calendar, day) * share['share'] for day in days}
    plan = workload.plan(workload.tasks(r, commitments, days), days, room)
    mine = [c for c in commitments if records.is_po(field(c, 'owner'))]
    # ponytail: summed in the order of the days, where .NET summed in its hash order; the last digit
    # could differ on a sum that is not exact.
    excess = float(sum(plan['over'].values()))
    # The fields in the order Windows PowerShell wrote them: the preparation keeps them so.
    return {'missing_due': len([c for c in mine if field(c, 'estimated_effort') is not None and not truthy(field(c, 'due_date'))]),
            'learned': share['learned'], 'excess': excess, 'missing_estimate': len([c for c in mine if field(c, 'estimated_effort') is None]),
            'from': days[0], 'available': True, 'until': days[-1], 'usable_share': share['share']}


def as_kept(source):
    """A source's coverage, its fields in the order Windows PowerShell wrote them."""
    if source.get('scoped'):
        # A scope never read was written as an empty object.
        read = {name: source['read'][name] for name in ('cutoff', 'collected_at', 'cap_reached', 'items')} if source['read'] else {}
        return {'covered': source['covered'], 'read': read, 'source': source['source'], 'mode': source['mode'], 'scoped': True}
    return {'covered': source['covered'], 'read': source['read'], 'source': source['source'], 'mode': source['mode']}


def weekly_context(r, since):
    """What only the register tool computes for the weekly's preparation."""
    labels = views.get_labels(field(field(r.settings, 'languages'), 'sponsor'))
    every = [item for read in records.read_records() for item in each(read)]
    export = export_text(r, since)
    calendar = notes.calendar_snapshot(r)
    if truthy(calendar) and not text_of(field(calendar, 'read_at')).startswith(r.today):
        calendar = None
    meetings = field(calendar, 'meetings')
    # A meeting of a subject of the register, or a steering committee, apart from the PO's weekly.
    milestones = []
    for meeting in each(meetings):
        if read_timestamp(text_of(field(meeting, 'start'))) is None or meeting_context.is_weekly(r, meeting, meetings):
            continue
        if not truthy(meeting_context.meeting_brief(r, meeting, every, [], meetings)['subjects']) and not notes.is_steering_title(r, text_of(field(meeting, 'title'))):
            continue
        milestones.append({'date': text_of(field(meeting, 'start'))[:10], 'title': field(meeting, 'title'), 'record': None, 'calendar': True, 'subject': None})
    active = [s for s in every if matches(field(s, 'type'), 'subject', True) and matches(field(s, 'status'), 'active', True)]
    collect = WORKSPACE / 'state' / 'last-collect.json'
    return {
        'date': r.today, 'now': r.now, 'export': export, 'stamp': '\n'.join(views.stamp(r, labels)),
        'register_revision': ' '.join(git('write-tree', '--prefix=register/'))[:12],
        'portfolio': '\n'.join(views.portfolio_horizons(labels)),
        'portfolio_order': [field(s, 'id') for horizon in ('now', 'next', 'later')
                            for s in sort_object([s for s in active if matches(field(s, 'horizon'), horizon, True)], lambda s: field(s, 'id'))],
        'coverage': [as_kept(source) for source in views.coverage(r)],
        # No collect yet was written as an empty object.
        'last_collect': field(read_json(collect), 'collected_at') if collect.exists() else {},
        'calendar_milestones': milestones, 'workload': weekly_workload(r, every, calendar),
    }


def run(r):
    action = text_of(r.arguments[0]) if r.arguments else ''
    second = text_of(r.arguments[1]) if len(r.arguments) > 1 else ''
    if action == 'prepare':
        assert_register_committed()
        if not second:
            stop('weekly prepare takes the start date supplied by the previous weekly or the PO.')
        path = WORKSPACE / 'state' / 'weekly-context.json'
        write_text(path, json.dumps(as_written(weekly_context(r, second)), ensure_ascii=True))
        try:
            failed = tool('prepare', '--context', str(path), '--since', second)
        finally:
            path.unlink(missing_ok=True)
        if failed:
            stop('Weekly preparation failed. Correct the reported input and prepare again.')
    elif action == 'write':
        # On any refusal, remove a bundle labelled current; retain it only in the recovery archive.
        path = WORKSPACE / 'views' / 'weekly' / f'{r.today}.md'
        try:
            assert_register_committed()
            if not path.exists():
                raise Refused('Write and verify the original synthesis first.')
            problems = views.test_view(read_all_text(path), require_current=True)
            if problems:
                raise Refused(' '.join(problems))
        except Refused as refused:
            tool('invalidate', r.today, 'Original synthesis or current register verification failed.')
            stop(f'Weekly not verified: {refused}')
        if tool('write', '--date', r.today):
            stop('Weekly write refused. Fix the register or input, prepare again, and regenerate both pages.')
    elif action == 'verify':
        if not second:
            stop('weekly verify takes the date of a generated bundle.')
        if tool('verify', second, *(['--historical'] if '--historical' in r.arguments else [])):
            stop('Weekly bundle not verified.')
    elif action == 'invalidate':
        if tool('invalidate', second or r.today, 'Weekly verification failed; recover only from the archive.'):
            stop('Weekly invalidation failed.')
    else:
        stop('weekly prepare <since> | weekly write | weekly verify <date> [--historical] | weekly invalidate [date]')
