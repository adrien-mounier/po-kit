"""The context of a meeting of the calendar snapshot: which one occurrence of the calendar it is, which
note of the agent's goes with it, the subjects the PO confirmed it concerns, and its brief, as brief
prints it. Occurrence evidence and subject scope are independent of invitation response and
fulfilment.

meetings is always every meeting of the calendar snapshot the command read, its times in the PO's
time zone (notes.calendar_snapshot), and notes the agent's notes on meetings that notes.morning_notes
accepted. A command imports it after register: import meeting_context. Standard library only.
"""
import re
import subprocess
import sys

from register import (TOOLS, WORKSPACE, differs, field, holds, matches, piped, ps_equal, read_json, read_timestamp, sort_object, text_of,
                      trim, truthy, unique)
from notes import same_moment
from records import member
from views import web_encode


def moment(value):
    return read_timestamp(text_of(value))


def before(a, b):
    return (a.at, a.ticks) < (b.at, b.ticks)


def is_occurrence(meeting, meetings):
    """Whether a meeting is one exact occurrence of the calendar: a valid start, an end after it and a
    title, and no other meeting of the same start and of its identifier, or of its title when the
    calendar gives it no identifier."""
    start, end = moment(field(meeting, 'start')), moment(field(meeting, 'end'))
    if start is None or end is None or not before(start, end) or not trim(text_of(field(meeting, 'title'))):
        return False
    native = isinstance(field(meeting, 'id'), str) and trim(field(meeting, 'id')) != ''
    by = 'id' if native else 'title'
    same = [m for m in piped(meetings) if same_moment(moment(field(m, 'start')), start) and matches(field(m, by), field(meeting, by), True)]
    if len(same) != 1 or differs(field(same[0], 'title'), field(meeting, 'title'), True) or not same_moment(moment(field(same[0], 'end')), end):
        return False
    identifier = field(same[0], 'id')
    return not trim(text_of(identifier)) or len([m for m in piped(meetings) if matches(field(m, 'id'), identifier, True)
                                                  and same_moment(moment(field(m, 'start')), start)]) == 1


def note_matches(meeting, note, meetings):
    """Whether a note goes with a meeting: the same start and title, and the same calendar identifier
    when the note gives one. A note without one goes with a meeting only when no other meeting has
    that start and title."""
    start = moment(field(meeting, 'start'))
    if not is_occurrence(meeting, meetings) or not same_moment(moment(field(note, 'start')), start) or differs(field(note, 'title'), field(meeting, 'title'), True):
        return False
    same = [m for m in piped(meetings) if same_moment(moment(field(m, 'start')), start) and matches(field(m, 'title'), field(meeting, 'title'), True)]
    if isinstance(note, dict) and 'meeting_id' in note:
        identifier = field(note, 'meeting_id')
        return (isinstance(identifier, str) and trim(identifier) != '' and ps_equal(identifier, field(meeting, 'id'), True)
                and len([m for m in same if matches(field(m, 'id'), identifier, True)]) == 1)
    return len(same) == 1


def meeting_note(meeting, notes, meetings):
    """The agent's note on a meeting, or None unless exactly one goes with it."""
    matching = [note for note in piped(notes) if note_matches(meeting, note, meetings)]
    return matching[0] if len(matching) == 1 else None


def is_weekly(r, meeting, meetings):
    """Whether a meeting is the PO's portfolio weekly, not every team's recurring meeting: "kind":
    "weekly" in the snapshot, or its calendar identifier in weekly_meeting_ids of settings.json.
    Its title is never enough."""
    if not is_occurrence(meeting, meetings):
        return False
    identifier = field(meeting, 'id')
    return matches(field(meeting, 'kind'), 'weekly', True) or (
        isinstance(identifier, str) and trim(identifier) != '' and holds(field(r.settings, 'weekly_meeting_ids'), identifier, True))


def holds_word(text, part):
    """Whether a text holds a part as whole words, whatever the case of the letters: the keyword AI is
    not in "Daily"."""
    part = trim(text_of(part))
    return part != '' and re.search(f'(?<![^\\W_]){re.escape(part)}(?![^\\W_])', text_of(text), re.IGNORECASE) is not None


def meeting_scope(r, meeting, records, notes, meetings):
    """The subjects a meeting concerns and on what basis: those its note names (explicit, [] for
    none), the subjects under Now and Next for the PO's weekly (weekly), or none (unconfirmed), with
    the active subjects whose watch list names one of its attendees or a keyword its title holds as
    discovery candidates only: they import no commitment or decision without a confirmed scope."""
    if not is_occurrence(meeting, meetings):
        return {'subjects': [], 'candidates': [], 'basis': 'unconfirmed', 'note': None}
    note = meeting_note(meeting, notes, meetings)
    active = [record for record in records if matches(field(record, 'type'), 'subject', True) and matches(field(record, 'status'), 'active', True)]
    if isinstance(note, dict) and 'subject_ids' in note:
        return {'subjects': [s for s in active if holds(field(note, 'subject_ids'), field(s, 'id'), True)], 'candidates': [], 'basis': 'explicit', 'note': note}
    if is_weekly(r, meeting, meetings):
        return {'subjects': [s for s in active if holds(['now', 'next'], field(s, 'horizon'), True)], 'candidates': [], 'basis': 'weekly', 'note': note}
    title, attendees = field(meeting, 'title'), piped(field(meeting, 'attendees'))
    candidates = [s for s in active
                  if any(holds_word(title, keyword) for keyword in piped(member(field(s, 'watch_list'), 'keywords')))
                  or any(holds_word(attendee, person) for person in piped(member(field(s, 'watch_list'), 'people')) for attendee in attendees)]
    return {'subjects': [], 'candidates': candidates, 'basis': 'unconfirmed', 'note': note}


def meeting_brief(r, meeting, records, notes, meetings):
    """The brief of a meeting, from the records of the register and the agent's notes:
    - subjects: those of its scope (meeting_scope). A meeting that names a client of the
      settings, in its title or an attendee, as whole words, keeps the subjects that name that client
      or none, as view client does, unless its note names them;
    - clients: the clients it names, or else those of its subjects;
    - commitments and decisions: the open commitments and the pending decisions of its subjects,
      the earliest due first, then by identifier; one with no date last;
    - note: the agent's note on it; scope_basis and candidate_subjects, as meeting_scope gives them."""
    title = field(meeting, 'title')
    attendees = [attendee for attendee in piped(field(meeting, 'attendees')) if truthy(attendee)]
    named = [client for client in piped(field(r.settings, 'clients')) if holds_word(title, client) or any(holds_word(attendee, client) for attendee in attendees)]
    scope = meeting_scope(r, meeting, records, notes, meetings)
    subjects = [s for s in scope['subjects'] if scope['basis'] == 'explicit' or not truthy(named) or not truthy(field(s, 'clients'))
                or any(holds(named, client, True) for client in piped(field(s, 'clients')))]
    ids = member(subjects, 'id')
    dated = lambda day: day if truthy(day) else '9999-99-99'
    awaited = lambda kind, status, by: sort_object(
        [record for record in records if matches(field(record, 'type'), kind, True) and matches(field(record, 'status'), status, True)
         and holds(ids, field(record, 'subject'), True)], lambda record: dated(field(record, by)), lambda record: field(record, 'id'))
    return {
        'subjects': subjects,
        'clients': named if truthy(named) else unique([client for client in member(subjects, 'clients') if truthy(client)]),
        'commitments': awaited('commitment', 'open', 'due_date'),
        'decisions': awaited('decision', 'pending', 'needed_by'),
        'note': scope['note'],
        'scope_basis': scope['basis'],
        'candidate_subjects': scope['candidates'],
    }


def weekly_meeting_links(r, meeting, meetings, language):
    """What the day page shows under the PO's weekly: the links to today's weekly presentation and
    notes once their preparation verifies, or else the request to prepare it. None for any other
    meeting. Whether it verifies is asked once per run."""
    if not is_weekly(r, meeting, meetings):
        return None
    said = read_json(TOOLS / 'weekly' / 'labels' / f'{language}.json')
    word = lambda name: web_encode(text_of(field(said, name)))
    if getattr(r, 'weekly_link_date', None) != r.today:
        r.weekly_link_date, r.weekly_links_valid = r.today, False
        if (WORKSPACE / 'views' / 'weekly' / r.today / 'manifest.json').exists():
            done = subprocess.run([sys.executable, '-B', str(TOOLS / 'weekly' / 'tool.py'), '--workspace', str(WORKSPACE), 'verify', r.today],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
            # The register tool in PowerShell stopped the whole morning at the first line the weekly's
            # verify wrote to its errors, so at every verify that fails: an old fault, kept until a
            # ticket of its own corrects it.
            if done.stderr:
                raise RuntimeError(done.stderr.splitlines()[0])
            r.weekly_links_valid = done.returncode == 0
    if r.weekly_links_valid:
        return (f'<p class="weekly-links"><a href="weekly/{r.today}/presentation.html" target="_blank" rel="noopener">{word("open_presentation")}</a> &middot; '
                f'<a href="weekly/{r.today}/notes.html" target="_blank" rel="noopener">{word("open_notes")}</a></p>')
    return f'<p class="weekly-links">{word("weekly_missing")} <button class="ask" type="button" data-ask="{word("weekly_request")}">{word("prepare_weekly")}</button></p>'
