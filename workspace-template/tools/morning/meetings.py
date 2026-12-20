"""Bind one calendar occurrence to validated subject evidence and its own work.

No HTML, list position, title keyword or shared contact establishes a subject scope.
The PowerShell adapter and this module independently enforce that rule.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re


def _ticks(value):
    """Canonical instant retaining the calendar's 100 ns precision and timezone offset."""
    if not isinstance(value, str):
        raise ValueError("A meeting timestamp must be text with an explicit timezone.")
    match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,7}))?(Z|[+-]\d\d:\d\d)", value)
    if not match:
        raise ValueError("A meeting timestamp must have an explicit timezone and calendar precision.")
    at = datetime.fromisoformat(match[1] + match[3]).astimezone(timezone.utc)
    elapsed = at - datetime(1, 1, 1, tzinfo=timezone.utc)
    return (elapsed.days * 86400 + elapsed.seconds) * 10_000_000 + int((match[2] or "").ljust(7, "0"))


def occurrence_key(start, title):
    if not isinstance(title, str) or not title.strip():
        raise ValueError("A calendar occurrence needs its exact title.")
    return _ticks(start), title


def _native(value):
    native = value.get("id")
    if native is not None and not isinstance(native, str):
        raise ValueError("A calendar meeting identifier must be text.")
    return native if native and native.strip() else None


def find_occurrence(meetings, start, title, native_id=None):
    """Return one exact occurrence, or None when missing or ambiguous.

    Existing start/title plans remain valid when unique. Native IDs distinguish identical
    invitations, and the start prevents a recurring ID from carrying yesterday's evidence.
    """
    key = occurrence_key(start, title)
    if native_id is not None:
        if not isinstance(native_id, str) or not native_id.strip():
            return None
        matching = [m for m in meetings if _native(m) == native_id and _ticks(m["start"]) == key[0]]
        return matching[0] if len(matching) == 1 and matching[0]["title"] == title else None
    matching = [m for m in meetings if occurrence_key(m["start"], m["title"]) == key]
    if len(matching) != 1:
        return None
    found = matching[0]
    # Duplicate native identities remain ambiguous even when their displayed titles differ.
    if _native(found) and sum(_native(m) == _native(found) and _ticks(m["start"]) == key[0] for m in meetings) != 1:
        return None
    return found


def planned_occurrence(meetings, block):
    """The calendar meeting a planned meeting block stands for, at the block's own times; None when
    the calendar no longer has it so (cancelled, moved, or matched twice)."""
    start, separator, title = block.get("calendar_key", "").partition("|")
    if not separator:
        return None
    try:
        source = find_occurrence(meetings, start, title, block.get("calendar_id"))
    except ValueError:
        return None
    if source is None or source["start"][11:16] != block["start"] or source["end"][11:16] != block["end"]:
        return None
    return source


def _identity(meeting):
    return (_ticks(meeting["start"]), "id", _native(meeting)) if _native(meeting) else (
        _ticks(meeting["start"]), "title", meeting["title"])


def _ids(value):
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value) or len(set(value)) != len(value):
        raise ValueError("Meeting subject scope must be a list of distinct subject identifiers.")
    return value


@dataclass(frozen=True)
class MeetingContext:
    meeting: dict
    scope_basis: str
    subject_ids: list[str]
    subjects: list[dict]
    commitments: list[dict]
    decisions: list[dict]
    note: dict
    weekly_links: str

    @property
    def occurrence(self):
        return self.note.get("occurrence")

    def agreed_preparation(self, records):
        # These exact references come from the PO's accepted block, never from discovery.
        # A later explicit subject correction narrows them without changing the saved plan.
        if self.scope_basis == "unconfirmed":
            return records
        return [r for r in records if r.get("subject") in self.subject_ids]


class MeetingContexts:
    """The renderer's single seam for occurrence identity, scope and preparation records."""

    def __init__(self, context, known, settings):
        if context.get("version") != 2:
            raise ValueError("The morning requires structured occurrence briefs; reinstall the matching adapter.")
        self.meetings = context.get("meetings", [])
        briefs = context.get("meeting_briefs", [])
        if not isinstance(self.meetings, list) or not isinstance(briefs, list):
            raise ValueError("The calendar and meeting briefs must be arrays.")
        for value in self.meetings:
            self._check_meeting(value)
        self._contexts = {}
        grouped = {}
        for brief in briefs:
            if not isinstance(brief, dict) or not isinstance(brief.get("meeting"), dict):
                raise ValueError("Each brief needs its calendar occurrence identity.")
            value = brief["meeting"]
            self._check_meeting(value, participants=False)
            source = find_occurrence(self.meetings, value["start"], value["title"], _native(value))
            if source is None or _native(value) != _native(source) or _ticks(value["end"]) != _ticks(source["end"]):
                continue
            grouped.setdefault(_identity(source), []).append((source, brief))
        for identity, rows in grouped.items():
            if len(rows) == 1:
                source, brief = rows[0]
                self._contexts[identity] = self._validate(source, brief, known, settings, context["now"])

    @staticmethod
    def _check_meeting(value, participants=True):
        if not isinstance(value, dict):
            raise ValueError("A meeting must contain calendar facts.")
        occurrence_key(value.get("start"), value.get("title"))
        if _ticks(value.get("end")) <= _ticks(value["start"]):
            raise ValueError("A meeting must end after it starts.")
        _native(value)
        if participants:
            attendees = value.get("attendees", [])
            if not isinstance(attendees, list) or any(not isinstance(a, str) for a in attendees):
                raise ValueError("Meeting participants must come from the calendar invitation.")

    def _validate(self, source, brief, known, settings, now):
        basis = brief.get("scope_basis")
        ids = _ids(brief.get("subject_ids"))
        if basis not in {"explicit", "weekly", "unconfirmed"}:
            raise ValueError("Meeting subject association has an unknown basis.")
        for identifier in ids:
            record = known.get(identifier, {})
            if record.get("type") != "subject" or record.get("status") != "active":
                raise ValueError("Meeting scope names a missing or inactive subject.")
        weekly_ids = settings.get("weekly_meeting_ids") or []
        if not isinstance(weekly_ids, list) or any(not isinstance(i, str) or not i.strip() for i in weekly_ids):
            raise ValueError("PO weekly identifiers must be an explicit calendar identifier list.")
        po_weekly = source.get("kind") == "weekly" or (
            _native(source) is not None and _native(source) in weekly_ids)
        note = brief.get("note") or {}
        if not isinstance(note, dict):
            raise ValueError("A meeting note must contain occurrence evidence.")
        if note:
            if occurrence_key(note.get("start"), note.get("title")) != occurrence_key(source["start"], source["title"]):
                raise ValueError("A meeting note belongs to another occurrence.")
            note_id = note.get("meeting_id")
            if "meeting_id" in note:
                if not isinstance(note_id, str) or not note_id.strip() or note_id != _native(source):
                    raise ValueError("A meeting note belongs to another calendar identifier.")
            elif find_occurrence(self.meetings, note["start"], note["title"]) is None:
                raise ValueError("A legacy meeting note is ambiguous.")
            if "occurrence" in note:
                evidence = note["occurrence"]
                if not isinstance(evidence, dict) or set(evidence) != {"status", "source", "confirmed_at"} or evidence["status"] not in {
                    "held", "cancelled", "not_attended", "scheduled", "unknown"} or not isinstance(evidence["source"], str) or not evidence["source"].strip():
                    raise ValueError("Meeting attendance needs explicit status, source and confirmation time.")
                at = _ticks(evidence["confirmed_at"])
                if at > _ticks(now) or (evidence["status"] in {"held", "not_attended"} and at < _ticks(source["start"])):
                    raise ValueError("Future meeting attendance is not established.")
        if basis == "explicit":
            scope = _ids(note.get("subject_ids"))
            if any(known.get(i, {}).get("type") != "subject" or known[i].get("status") == "superseded" for i in scope):
                raise ValueError("Explicit meeting evidence names an unusable subject.")
            expected = {i for i in scope if known[i].get("status") == "active"}
            if set(ids) != expected:
                raise ValueError("The brief differs from its explicit subject evidence.")
        elif basis == "weekly":
            if not po_weekly:
                raise ValueError("Portfolio aggregation requires an explicitly identified PO weekly.")
            if any(known[i].get("horizon") not in {"now", "next"} for i in ids) or "subject_ids" in note:
                raise ValueError("Weekly scope cannot override explicit meeting evidence.")
        elif ids or "subject_ids" in note:
            raise ValueError("An unconfirmed association cannot import subject work.")
        links = brief.get("weekly_links", "")
        if not isinstance(links, str) or (links and not po_weekly):
            raise ValueError("PO weekly actions need an explicitly identified PO weekly.")
        related = set(ids)
        commitments = sorted((r for r in known.values() if r.get("type") == "commitment" and r.get("status") == "open" and r.get("subject") in related),
                             key=lambda r: (r.get("due_date") or "9999-99-99", r["id"]))
        decisions = sorted((r for r in known.values() if r.get("type") == "decision" and r.get("status") == "pending" and r.get("subject") in related),
                           key=lambda r: (r.get("needed_by") or "9999-99-99", r["id"]))
        return MeetingContext(source, basis, ids, [known[i] for i in ids], commitments, decisions, note, links)

    def for_block(self, block):
        source = planned_occurrence(self.meetings, block)
        return self._contexts.get(_identity(source)) if source else None
