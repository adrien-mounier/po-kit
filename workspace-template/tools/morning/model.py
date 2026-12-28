"""An agreed PO day plan and evidence-backed activity progress, separate from the register.

Record fulfilment is always read from committed register records. Activity outcomes
never close those records. All writes use the PO operation lock supplied by the launcher.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from meetings import find_occurrence

# tools/booked.py and tools/time_zone.py are one folder up.
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parents[1]))
import booked
from time_zone import po_time

VERSION = 1
KINDS = {"task", "meeting", "break", "buffer"}
LONG_DAY = 6 * 60  # In minutes: a working day longer than this holds a break.
STATUSES = {"open", "in_progress", "blocked", "done"}
PLAN = "state/day-plan.json"
PROGRESS = "state/day-progress.json"
RECEIPT = "state/morning-update.json"
VIEW = "state/morning-view.json"
BACKUP = "state/backup-status.json"


def read(path: Path, default=None):
    if not path.exists():
        return deepcopy(default)
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_bytes(path: Path, data: bytes):
    """A reader sees the old complete file or the new complete file, never half a page."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def write(path: Path, value):
    atomic_bytes(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def file_digest(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "absent"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def timestamp(value):
    try:
        result = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("Use a dated timestamp with its UTC offset.") from None
    if result.tzinfo is None:
        raise ValueError("A timestamp needs its UTC offset.")
    return result


def git(workspace: Path, *args):
    result = subprocess.run(["git", "-C", str(workspace), *args], capture_output=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"git {args[0]} failed; preserve the last commit and inspect the operation.")
    return result.stdout.strip()


def calendar_snapshot(workspace: Path):
    """The calendar snapshot as the day page reads it: without what the agent booked, and a time the calendar gives in
    another time zone is the PO's own."""
    calendar = read(workspace / "state/calendar.json") or {}
    calendar["meetings"] = booked.others(calendar.get("meetings") or [], booked.kept(workspace).get("bookings"), calendar.get("read_at"))
    zone = read(workspace / "settings.json", {}).get("timezone") or ""
    for meeting in calendar["meetings"]:
        for part in ("start", "end"):
            try:
                given = timestamp(meeting.get(part))
            except ValueError:
                continue  # morning and brief say so.
            at = po_time(zone, given)
            if at.utcoffset() != given.utcoffset():
                meeting[part] = at.isoformat()
    return calendar


def records(workspace: Path):
    result = {}
    for path in (workspace / "register").rglob("*.json"):
        value = read(path)
        if isinstance(value, dict) and value.get("id"):
            result[value["id"]] = value
    return result


def saved_state(workspace: Path):
    revision = git(workspace, "rev-parse", "HEAD:register")
    parts = {"record_revision": revision, "plan": file_digest(workspace / PLAN),
             "progress": file_digest(workspace / PROGRESS)}
    return {**parts, "saved_revision": digest(parts),
            "dirty": bool(git(workspace, "status", "--porcelain", "--untracked-files=all",
                              "--", "register", PLAN, PROGRESS))}


def begin_update(workspace: Path, operation: str, at=None):
    before = saved_state(workspace)
    receipt = {"version": VERSION, "id": os.urandom(16).hex(), "phase": "saving",
               "operation": operation, "started_at": at or now(), "before": before}
    write(workspace / RECEIPT, receipt)
    return {"id": receipt["id"]}


def finish_update(workspace: Path, receipt_id: str, code: int, at=None, defer_render=False):
    receipt = read(workspace / RECEIPT)
    if not receipt or receipt["id"] != receipt_id or receipt["phase"] != "saving":
        raise ValueError("The save receipt changed. Verify the saved state before retrying.")
    after = saved_state(workspace)
    changed = after["saved_revision"] != receipt["before"]["saved_revision"]
    if after["dirty"]:
        phase = "verify"
    elif code == 0:
        phase = "saved" if changed else "unchanged"
    elif changed:
        # A commit can succeed before a later preview/backup/report step fails.
        phase = "saved"
    else:
        phase = "failed"
    deferred = bool(defer_render and phase in {"saved", "unchanged"})
    receipt.update(phase=phase, finished_at=at or now(), exit_code=code, render_deferred=deferred,
                   after=after, followup_failed=(code != 0 and phase == "saved"))
    write(workspace / RECEIPT, receipt)
    return {"phase": phase, "should_render": phase in {"saved", "unchanged"} and not deferred,
            "render_deferred": deferred,
            "record_revision": after["record_revision"]}


def render_failed(workspace: Path):
    receipt = read(workspace / RECEIPT, {})
    if not receipt:
        receipt = {"version": VERSION, "phase": "view_failed"}
    receipt.update(render_failed=True, render_failed_at=now())
    write(workspace / RECEIPT, receipt)


def backup_ended(workspace: Path):
    """The receipt says how the backup that follows the save ended; the save itself stands as it is."""
    receipt = read(workspace / RECEIPT)
    if receipt:
        write(workspace / RECEIPT, {**receipt, "backup": read(workspace / BACKUP, {})})


def text(value, name, max_length=4000):
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ValueError(f"{name} must be non-empty text (at most {max_length} characters).")
    return value.strip()


def minutes(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise ValueError("A block time must use HH:MM.")
    hour, minute = map(int, value.split(":"))
    return hour * 60 + minute


def scope_hash(block):
    """Moving an unchanged activity preserves its outcome; changing its scope does not."""
    return digest({key: block.get(key) for key in
                   ("id", "kind", "title", "record_ids", "completion", "success")})


def protected_hours(settings):
    """Explicit margins are displayable time, excluded from routine scheduling."""
    periods = settings.get("protected_hours", [])
    previous = 0
    for period in periods:
        a, b = minutes(period["from"]), minutes(period["to"])
        if a < previous or a >= b or period.get("purpose") not in {"arrival", "overflow"}:
            raise ValueError("Protected hours must be ordered arrival/overflow intervals without overlap.")
        previous = b
    return periods


def protected_overlap(block, periods):
    return any(minutes(block["start"]) < minutes(p["to"]) and
               minutes(p["from"]) < minutes(block["end"]) for p in periods)


def validate_plan(candidate, known, date, calendar=None, settings=None):
    if not isinstance(candidate, dict) or set(candidate) - {"date", "start", "end", "blocks"}:
        raise ValueError("A plan holds date, start, end and blocks; no register fields or statuses.")
    if candidate.get("date") != date:
        raise ValueError("The plan must name the date being reviewed. A previous day's plan is not today's plan.")
    start, end = minutes(candidate.get("start", "09:00")), minutes(candidate.get("end", "17:00"))
    if start >= end:
        raise ValueError("The day must end after it starts.")
    blocks = candidate.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("An agreed plan needs its explicit blocks.")
    if len(blocks) > 64:
        raise ValueError("A day plan cannot have more than 64 blocks.")
    seen, previous, checked = set(), start, []
    periods = protected_hours(settings or {})
    fields = {"id", "kind", "start", "end", "title", "record_ids", "completion",
              "success", "why", "detail", "calendar_key", "calendar_id", "protected_time_exception", "skipped"}
    for block in blocks:
        if not isinstance(block, dict) or set(block) - fields:
            raise ValueError("A block contains only plan fields; completion evidence is captured separately.")
        value = deepcopy(block)
        identifier = text(value.get("id"), "Block ID", 80)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", identifier) or identifier in seen:
            raise ValueError("Use unique, stable block IDs made of letters, digits, dashes and underscores.")
        seen.add(identifier)
        if value.get("kind") not in KINDS:
            raise ValueError("A block is a task, meeting, break or buffer.")
        # A meeting the PO does not attend stays in the plan, skipped, under the blocks that take its time (#58).
        skipped = "skipped" in value
        if skipped and (value["skipped"] is not True or value["kind"] != "meeting"):
            raise ValueError(f'{identifier}: only a meeting the PO does not attend is marked "skipped": true.')
        a, b = minutes(value.get("start")), minutes(value.get("end"))
        if not start <= a < b <= end or (a < previous and not skipped):
            raise ValueError("Blocks must be ordered, inside the day and must not overlap; only a skipped meeting may overlap.")
        if not skipped:
            previous = b
        if "protected_time_exception" in value:
            value["protected_time_exception"] = text(value["protected_time_exception"], "Explicit PO time exception")
        # A meeting of the calendar is a fact, which the plan keeps wherever it falls (#162).
        if value["kind"] == "task" and protected_overlap(value, periods) and not value.get("protected_time_exception"):
            raise ValueError(f"{identifier}: protected arrival/overflow time needs an explicit PO exception; plan routine work within working hours.")
        value["title"] = text(value.get("title"), "Block title", 240)
        for key in ("why", "detail"):
            if key in value:
                value[key] = text(value[key], key)
        refs = value.get("record_ids", [])
        if not isinstance(refs, list) or any(not isinstance(r, str) or r not in known for r in refs) or len(set(refs)) != len(refs):
            raise ValueError(f"{identifier}: every record reference must exist and occur once.")
        value["record_ids"] = refs
        completion = value.get("completion", "activity" if value["kind"] == "task" else "none")
        if completion not in {"activity", "records", "none"}:
            raise ValueError("Completion is activity, records or none.")
        if value["kind"] != "task" and completion != "none":
            raise ValueError("Meetings, breaks and buffers do not acquire task completion controls.")
        if value["kind"] == "task" and completion == "none":
            raise ValueError("A task needs an explicit activity or full-record completion scope.")
        value["completion"] = completion
        if value["kind"] == "task":
            value["success"] = text(value.get("success"), "The block's completion condition")
        if completion == "records":
            if not refs or any(known[r].get("type") != "commitment" or
                               str(known[r].get("owner", "")).strip().lower() != "the po" for r in refs):
                raise ValueError("Full-record completion is only for complete commitments owned by the PO. A chase is an activity.")
        if value["kind"] in {"break", "buffer"} and refs:
            raise ValueError("Protected time does not fulfil a register commitment.")
        if value["kind"] == "meeting":
            key = value.get("calendar_key")
            eligible = calendar and str(calendar.get("read_at", "")).startswith(date)
            meetings = calendar.get("meetings", []) if eligible else []
            if not isinstance(key, str) or "|" not in key:
                keys = "; ".join(f'{m["start"]}|{m["title"]}' for m in meetings) or "none, no calendar was read for this day"
                raise ValueError(f"A planned meeting needs its calendar_key, one of those of the calendar snapshot: {keys}.")
            moment, _, title = key.partition("|")
            matching = find_occurrence(meetings, moment, title, value.get("calendar_id"))
            # A skipped meeting gone from the calendar was declined by the PO (#58).
            declined = skipped and matching is None
            if not declined and (not matching or matching["start"][11:16] != value["start"] or matching["end"][11:16] != value["end"]):
                raise ValueError("A planned meeting must match a calendar meeting read for this day; refresh or resolve it before agreeing the plan. It is not one when you booked it: a session you booked is a task block.")
        checked.append(value)
    try:
        hours = [minutes(p[side]) for p in (settings or {}).get("working_hours") or [] for side in ("from", "to")]
    except (KeyError, TypeError, ValueError):  # Written by hand in another way: the day of the plan serves.
        hours = []
    hours = hours or [start, end]
    if max(hours) - min(hours) > LONG_DAY and not any(b["kind"] == "break" for b in checked):
        raise ValueError("A working day of more than six hours holds a break: add a block of kind break, as the lunch.")
    if not any(b["kind"] == "buffer" for b in checked):
        raise ValueError("Every plan holds a buffer: add a block of kind buffer, for what overruns.")
    return {"date": date, "start": candidate.get("start", "09:00"),
            "end": candidate.get("end", "17:00"), "blocks": checked}


def preview(workspace: Path, candidate, at):
    held, today = booked.kept(workspace), timestamp(at).date().isoformat()
    checked = validate_plan(candidate, records(workspace), today, calendar_snapshot(workspace), read(workspace / "settings.json", {}))
    # A session agreed on an earlier day for this one: the plan is asked to hold it, under its name.
    ahead = [each for each in held.get("ahead", []) if each["start"].startswith(checked["date"]) and
             not any(b["id"] == each["block"] or b["title"] == each["title"] for b in checked["blocks"])]
    existing = read(workspace / PLAN)
    # A session the PO moved in the calendar since the plan was agreed (bookings.py), which this plan holds at other times.
    moved, stands = [], timestamp(existing["agreed_at"]) if existing and existing.get("date") == today else None
    for booking in held.get("bookings", []):
        put = booking.get("moved")
        if not put or booking.get("closed") or put["end"][:10] < today or stands and timestamp(put["at"]) < stands:
            continue
        there = [put["start"][:16], put["end"][:16]]
        tasks = [b for b in checked["blocks"] if b["kind"] == "task"]
        # By its title first: the plan of another day may give its ID to another activity.
        block = next((b for b in tasks if booked.alike(b["title"], booking["title"])), None) or next((b for b in tasks if b["id"] == booking["block"]), None)
        if block and there != [f'{today}T{block["start"]}', f'{today}T{block["end"]}']:
            moved.append({"block": block["id"], "title": block["title"], "start": there[0], "end": there[1]})
    progress = read(workspace / PROGRESS, {"events": []})
    reset = [b["id"] for b in checked["blocks"] if any(
        e["day"] == checked["date"] and e["block_id"] == b["id"] and e["scope_hash"] != scope_hash(b)
        for e in progress["events"])]
    return {"candidate": checked, "candidate_hash": digest(checked),
            "expected_plan": file_digest(workspace / PLAN), "replan": bool(existing and existing.get("date") == checked["date"]),
            "changed_scope_ids": reset, "applied": False,
            **({"agreed_ahead": ahead, "say": "The PO agreed these sessions for today on an earlier day: put each in the plan, with its name as the block ID, or ask the PO."} if ahead else {}),
            **({"moved_in_the_calendar": moved, "say_moved": "The PO moved these sessions in their calendar. Give each its times there in the plan, or tell the PO "
                "that a yes to this plan moves them back."} if moved else {})}


def commit_files(workspace, values, message):
    """A scoped commit preserves unrelated pending proposals, staged work and source cursors."""
    paths = list(values)
    if git(workspace, "status", "--porcelain", "--untracked-files=all", "--", "register", *paths):
        raise ValueError("The register or day-plan files have unsaved changes. Preserve them and reconcile before saving.")
    before = {name: (workspace / name).read_bytes() if (workspace / name).exists() else None for name in paths}
    committed = False
    try:
        for name, value in values.items():
            write(workspace / name, value)
        git(workspace, "add", "--", *paths)
        git(workspace, "commit", "--only", "-q", "-m", message, "--", *paths)
        committed = True
    finally:
        if not committed:
            for name, contents in before.items():
                path = workspace / name
                if contents is None:
                    path.unlink(missing_ok=True)
                else:
                    atomic_bytes(path, contents)
            # These paths were verified clean before the transaction. Do not reset other paths.
            subprocess.run(["git", "-C", str(workspace), "reset", "-q", "HEAD", "--", *paths],
                           capture_output=True)


def agree(workspace, candidate, expected_candidate, expected_plan, source, at):
    given = preview(workspace, candidate, at)
    if given["candidate_hash"] != expected_candidate or given["expected_plan"] != expected_plan:
        raise ValueError("The proposed or existing plan changed. Preview it again before agreeing the exact plan.")
    source = text(source, "The PO's dated agreement source")
    current = read(workspace / PLAN)
    # The same plan is agreed anew when the PO had moved one of its sessions in the calendar.
    if current and current.get("revision") == expected_candidate and not given.get("moved_in_the_calendar"):
        return {"saved": True, "unchanged": True, "revision": current["revision"]}
    # The meetings the calendar held for the day when the plan was agreed (#58): one the plan leaves
    # out was the PO's choice, and the day page draws only a later one as new.
    calendar = calendar_snapshot(workspace)
    today = calendar.get("meetings", []) if str(calendar.get("read_at", "")).startswith(given["candidate"]["date"]) else []
    value = {"version": VERSION, **given["candidate"], "status": "agreed", "revision": expected_candidate,
             "agreed_at": at, "source": source,
             "calendar_known": [f'{m["start"]}|{m["title"]}' for m in today if str(m.get("start", "")).startswith(given["candidate"]["date"])]}
    path = f"state/day-plan-history/{value['date']}/{expected_candidate}.json"
    if (workspace / path).exists():
        archived = read(workspace / path)
        if {k: archived.get(k) for k in given["candidate"]} != given["candidate"]:
            raise ValueError("An archived plan does not match its revision. Preserve it and inspect the history.")
        values = {PLAN: value}
    else:
        values = {PLAN: value, path: value}
    commit_files(workspace, values, f"Agree day plan: {value['date']}")
    return {"saved": True, "unchanged": False, "revision": value["revision"]}


def follow(workspace, identifier, times):
    """Puts a block of today's agreed plan at the times the PO gave its event in the calendar, or takes it out of the plan when
    times is None, the event being on another day. It is the PO's own change: the agreement on the rest of the plan stands."""
    plan = read(workspace / PLAN)
    margins = protected_hours(read(workspace / "settings.json", {}))
    blocks = []
    for block in plan["blocks"]:
        if block["id"] == identifier:
            if times is None:
                continue
            block = {**block, "start": times[0], "end": times[1]}
            if protected_overlap(block, margins):
                block.setdefault("protected_time_exception", "The PO moved this session there in their calendar.")
        blocks.append(block)
    blocks.sort(key=lambda b: (b["start"], b["end"]))
    held = {"date": plan["date"], "start": min([plan["start"], *(b["start"] for b in blocks)]),
            "end": max([plan["end"], *(b["end"] for b in blocks)]), "blocks": blocks}
    value = {**plan, **held, "revision": digest(held)}
    path = f"state/day-plan-history/{value['date']}/{value['revision']}.json"
    commit_files(workspace, {PLAN: value} if (workspace / path).exists() else {PLAN: value, path: value},
                 f"The day plan follows the calendar: {value['date']}")


def capture_progress(workspace, updates, expected_plan, expected_progress, at):
    plan = read(workspace / PLAN)
    if not plan or plan.get("status") != "agreed" or file_digest(workspace / PLAN) != expected_plan:
        raise ValueError("The agreed plan changed or is absent. Retrieve it before capturing activity progress.")
    if file_digest(workspace / PROGRESS) != expected_progress:
        raise ValueError("Activity progress changed. Retrieve it again before merging this evidence.")
    if plan["date"] != timestamp(at).date().isoformat():
        raise ValueError("This activity update names another day's plan. Retrieve that day's evidence explicitly.")
    if not isinstance(updates, dict) or set(updates) != {"events"} or not isinstance(updates["events"], list) or not updates["events"]:
        raise ValueError("Supply an events-only activity capture.")
    progress = read(workspace / PROGRESS, {"version": VERSION, "events": []})
    known = {e["event_id"]: e for e in progress["events"]}
    blocks = {b["id"]: b for b in plan["blocks"]}
    added = []
    for event in updates["events"]:
        if not isinstance(event, dict) or set(event) != {"event_id", "block_id", "status", "note", "source", "at"}:
            raise ValueError("Each activity event needs event_id, block_id, status, note, source and at.")
        identifier = text(event["event_id"], "Evidence event ID", 160)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", identifier):
            raise ValueError("Use a stable event ID without spaces or paths.")
        block = blocks.get(event["block_id"])
        if not block or block["completion"] != "activity":
            raise ValueError("Capture activity progress only for an activity block. Full-record status comes from the register.")
        if event["status"] not in STATUSES:
            raise ValueError("Activity status must be open, in_progress, blocked or done.")
        moment = timestamp(event["at"])
        if moment.date().isoformat() != plan["date"] or moment > timestamp(at):
            raise ValueError("The event must be dated for this plan and cannot be after the capture time.")
        value = {**event, "event_id": identifier, "note": text(event["note"], "Outcome"),
                 "source": text(event["source"], "Outcome evidence"), "day": plan["date"],
                 "scope_hash": scope_hash(block), "plan_revision": plan["revision"]}
        if identifier in known:
            if known[identifier] != value:
                raise ValueError("This event ID already names different evidence. Use a correction with a new event ID.")
            continue
        known[identifier] = value
        added.append(value)
    if added:
        progress["events"].extend(added)
        commit_files(workspace, {PROGRESS: progress}, f"Capture day activities: {plan['date']}")
    return {"saved": True, "added_events": [e["event_id"] for e in added],
            "unchanged": not added, "register_changed": False}


def block_state(block, known, progress, date):
    scope = block["completion"]
    refs = [known.get(r, {"id": r, "status": "missing", "title": r}) for r in block.get("record_ids", [])]
    result = {"status": "open" if scope != "none" else "reserved", "records": refs,
              "remaining": [r["id"] for r in refs if r.get("status") != "done"], "evidence": None}
    if scope == "records":
        done = [r for r in refs if r.get("status") == "done"]
        retired = any(r.get("status") in {"missing", "dropped", "superseded"} for r in refs)
        result["status"] = "needs_review" if retired else "done" if len(done) == len(refs) else "partial" if done else "in_progress" if any(r.get("started_on") for r in refs) else "open"
    elif scope == "activity":
        events = [e for e in progress.get("events", []) if e["day"] == date and
                  e["block_id"] == block["id"] and e["scope_hash"] == scope_hash(block)]
        if events:
            # Captured order is authoritative: a later correction may describe an earlier event.
            result.update(status=events[-1]["status"], evidence=events[-1])
    return result


def described(block, state, known):
    """One session of the plan, as the agent needs it: when, what, on which records and subjects, what it must produce."""
    status = {"open": "", "in_progress": ": started", "partial": ": partly done", "needs_review": ": a record it rests on was dropped, replaced or is missing"}
    lines = [f'{block["start"]}-{block["end"]}, "{block["title"]}" (block {block["id"]}){status.get(state["status"], ": " + state["status"])}']
    named = {r["id"]: r for r in state["records"]}
    named.update({r["subject"]: known[r["subject"]] for r in state["records"] if r.get("subject") in known})
    if named:
        lines.append("On: " + "; ".join(f'{r["title"]} [{identifier}]' for identifier, r in named.items()))
    lines.append(f'Must produce: {block["success"]}')
    if state["evidence"]:
        lines.append(f'Noted so far: {state["evidence"]["note"]}')
    return "\n    ".join(lines)


def meeting_at(workspace, plan, clock):
    """The meeting that stands at an hour: by the calendar when it was read this day, or else by the plan."""
    calendar = calendar_snapshot(workspace)
    if str(calendar.get("read_at")).startswith(plan["date"]):
        meetings = [{"title": m["title"], "start": m["start"][11:16], "end": m["end"][11:16]} for m in calendar["meetings"] if m["start"][:10] == plan["date"]]
    else:
        meetings = [b for b in plan["blocks"] if b["kind"] == "meeting"]
    return next((m for m in meetings if minutes(m["start"]) <= clock < minutes(m["end"])), None)


def session(workspace, at, hour=None):
    """The session planned for this hour, or for the one the PO named, or else the nearest one not done, then the others of the day."""
    moment = timestamp(at)
    date, time = moment.date().isoformat(), moment.hour * 60 + moment.minute
    named = (hour if ":" in hour else f"{hour}:00").zfill(5) if hour else ""
    clock = minutes(named) if named else time
    plan = read(workspace / PLAN) or {}
    starts = min((minutes(p["from"]) for p in read(workspace / "settings.json", {}).get("working_hours", [])), default=0)
    if named and ":" not in hour and clock < min(starts, 12 * 60):
        # "At 3", said of an afternoon.
        later = f"{int(hour) + 12}:00"
        if not any(b["kind"] == "task" and minutes(b["start"]) < minutes(later) + 60 and minutes(b["end"]) > minutes(later) for b in plan.get("blocks", [])):
            raise ValueError(f"{named} or {later}? Give the hour the PO means, with its minutes.")
        named, clock = later, minutes(later)
    if plan.get("date") != date:
        return (f"No day plan was agreed for today, {date}.\n"
                "Tell the PO so and ask what they want to work on. Begin once they answered.")
    known, progress = records(workspace), read(workspace / PROGRESS, {"events": []})
    states = {b["id"]: block_state(b, known, progress, date) for b in plan["blocks"]}
    sessions = [b for b in plan["blocks"] if b["kind"] == "task"]
    left = [b for b in sessions if states[b["id"]]["status"] != "done"]

    def away(block):
        """Minutes to its start or since its end, 0 while it runs; of two as near, the one ahead."""
        start, end = minutes(block["start"]), minutes(block["end"])
        return (max(start - clock, clock - end, 0), end <= clock)

    lines = [f'It is {moment:%H:%M} on {date}.']
    nearest = min(left, key=away, default=None)
    if nearest:
        text_of_it = described(nearest, states[nearest["id"]], known)
        if away(nearest) == (0, False):
            lines.append(f"Planned for {named or 'this hour'}: {text_of_it}")
        else:
            if meeting := meeting_at(workspace, plan, clock):
                lines.append(f'At {named or f"{moment:%H:%M}"} there is a meeting, "{meeting["title"]}", {meeting["start"]}-{meeting["end"]}, and no session with you: say so to the PO.')
            when = (f'It ended at {nearest["end"]}' if minutes(nearest["end"]) <= time else
                    f'It {"starts" if minutes(nearest["start"]) > time else "started"} at {nearest["start"]}')
            lines.append(f"No session is planned for {named or 'this hour'}. The nearest one. {when}: {text_of_it}")
    else:
        lines.append("Every session of today's plan is done." if sessions else "Today's plan holds no session.")
    others = [b for b in sessions if b is not nearest]
    if others:
        lines += ["The other sessions of today:", *(f"  {described(b, states[b['id']], known)}" for b in others)]
    lines.append("Ask the PO which one to start, naming the first one above with its time, and end your turn there: nothing begins before their yes."
                 if nearest else "Tell the PO so and ask what they want to work on. Begin once they answered.")
    return "\n".join(lines)


def current_status(workspace):
    receipt = read(workspace / RECEIPT, {})
    view = read(workspace / VIEW, {})
    phase = receipt.get("phase", "ready")
    if phase == "saving" and (datetime.now(timezone.utc) - timestamp(receipt["started_at"])).total_seconds() > 300:
        phase = "verify"
    return {"version": VERSION, "phase": phase, "operation": receipt.get("operation"),
            "saved_at": receipt.get("finished_at") if receipt.get("phase") == "saved" else None,
            "operation_at": receipt.get("finished_at") or receipt.get("started_at"),
            "view_at": view.get("generated_at"),
            "view_id": view.get("view_id"), "record_revision": view.get("record_revision"),
            "render_failed": receipt.get("render_failed", False),
            "render_deferred": receipt.get("render_deferred", False),
            "followup_failed": receipt.get("followup_failed", False),
            "saved_view_behind": bool(receipt.get("after") and
                                      receipt["after"]["saved_revision"] != view.get("saved_revision"))}


def require_launcher(workspace):
    token = os.environ.get("PO_KIT_LOCK_TOKEN")
    held = read(workspace / "state/operation.lock", {})
    if not token or held.get("token") != token:
        raise ValueError("Save through the workspace's launcher, tools/po.py, which owns the operation lock.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--at", default=now())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show")
    s = sub.add_parser("session")
    s.add_argument("hour", nargs="?")
    p = sub.add_parser("preview")
    p.add_argument("file", type=Path)
    a = sub.add_parser("agree")
    a.add_argument("file", type=Path)
    a.add_argument("--candidate", required=True)
    a.add_argument("--expected-plan", required=True)
    a.add_argument("--source", required=True)
    u = sub.add_parser("progress")
    u.add_argument("file", type=Path)
    u.add_argument("--expected-plan", required=True)
    u.add_argument("--expected-progress", required=True)
    b = sub.add_parser("begin-update")
    b.add_argument("--operation", required=True)
    f = sub.add_parser("finish-update")
    f.add_argument("--id", required=True)
    f.add_argument("--code", type=int, required=True)
    f.add_argument("--defer-render", action="store_true")
    sub.add_parser("render-failed")
    sub.add_parser("backup-ended")
    args = parser.parse_args()
    ws = args.workspace.resolve()
    if not (ws / "settings.json").is_file() or not (ws / "register").is_dir():
        raise ValueError("Use the resolved PO workspace.")
    if args.command not in {"show", "session", "preview"}:
        require_launcher(ws)
    if args.command == "show":
        result = {"plan": read(ws / PLAN), "progress": read(ws / PROGRESS, {"version": VERSION, "events": []}),
                  "plan_hash": file_digest(ws / PLAN), "progress_hash": file_digest(ws / PROGRESS)}
    elif args.command == "session":
        result = session(ws, args.at, args.hour)
    elif args.command == "preview":
        result = preview(ws, read(args.file), args.at)
    elif args.command == "agree":
        result = agree(ws, read(args.file), args.candidate, args.expected_plan, args.source, args.at)
    elif args.command == "progress":
        result = capture_progress(ws, read(args.file), args.expected_plan, args.expected_progress, args.at)
    elif args.command == "begin-update":
        result = begin_update(ws, args.operation)
    elif args.command == "finish-update":
        result = finish_update(ws, args.id, args.code, defer_render=args.defer_render)
    elif args.command == "backup-ended":
        backup_ended(ws)
        result = {}
    else:
        render_failed(ws)
        result = {"view_refreshed": False}
    # The register reads what is printed as UTF-8 whatever the console: a plan holds the calendar's titles.
    sys.stdout.reconfigure(encoding="utf-8")
    print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as error:
        sys.exit(str(error))
