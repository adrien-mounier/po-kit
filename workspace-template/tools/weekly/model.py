"""Compute the weekly from a frozen register; validate every selected source sentence.

No model computes dates, movement words, stage percentages, values or agreement outcomes.
The agent selects source-bound sentences. A citation alone never proves arbitrary prose.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import math
import re
import unicodedata


class WeeklyError(ValueError):
    """An operator-readable refusal; no generated view may be offered after this error."""


WORDS = {"new": "new", "done": "done", "deferred": "def", "ongoing": "adv", "quiet": "none"}
TEXT_FIELDS = {"title", "notes", "next_step", "problem", "expected_gain", "started_sign"}


def iso(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise WeeklyError(f"Invalid ISO date: {value!r}") from exc
    if parsed.isoformat() != value:
        raise WeeklyError(f"Invalid ISO date: {value!r}")
    return parsed


def normal(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def in_period(value, period):
    return isinstance(value, str) and period["from"] <= value < period["until"]


def is_po(owner, settings):
    aliases = {"the po"}
    if settings.get("po", {}).get("name"):
        aliases.add(normal(settings["po"]["name"]).casefold())
    return normal(str(owner or "")).casefold() in aliases


def stages(settings):
    configured = settings.get("stages") if settings.get("stages") is not None else []
    if not isinstance(configured, list):
        raise WeeklyError("settings.json.stages must be an ordered list of names and optional weights.")
    result, names = [], set()
    for entry in configured:
        if not isinstance(entry, dict) or set(entry) - {"name", "weight"}:
            raise WeeklyError("Each stage has only a name and an optional positive weight.")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise WeeklyError("Stage names must be non-empty and unique.")
        weight = entry.get("weight", 1)
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0:
            raise WeeklyError(f"Stage {name!r} needs a finite positive weight.")
        result.append({"name": name, "weight": weight})
        names.add(name)
    return result


def progress(subject, configured):
    if not configured:
        return None
    names = [s["name"] for s in configured]
    passed = subject.get("passed_stages") or []
    current = subject.get("current_stage")
    if not isinstance(passed, list) or len(set(passed)) != len(passed) or any(p not in names for p in passed):
        raise WeeklyError(f"{subject['id']}: passed_stages must name distinct configured stages.")
    if current and (current not in names or current in passed):
        raise WeeklyError(f"{subject['id']}: current_stage must be configured and not already passed.")
    total = sum(Decimal(str(s["weight"])) for s in configured)
    done = sum(Decimal(str(s["weight"])) for s in configured if s["name"] in passed)
    return int((done / total * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def updated(record, period):
    return any(in_period(record.get(key), period) for key in ("date_recorded", "date_updated")) or any(
        in_period(h.get("date"), period) for h in record.get("history", [])
    )


def crossed(record, period):
    wanted = {"commitment": "done", "decision": "taken"}.get(record.get("type"))
    history = record.get("history", [])
    if wanted and any(h.get("field") == "status" and h.get("new") == wanted and in_period(h.get("date"), period) for h in history):
        return True
    if wanted and record.get("status") == wanted and not any(h.get("field") == "status" for h in history):
        return in_period(record.get("date_of_fact"), period)
    if record.get("type") == "subject":
        return any(
            h.get("field") == "passed_stages" and in_period(h.get("date"), period)
            and set(h.get("new") or []) - set(h.get("previous") or []) for h in history
        )
    return False


def postponed(record, period):
    return any(
        h.get("field") in {"due_date", "next_date", "needed_by"}
        and in_period(h.get("date"), period)
        and h.get("previous") and h.get("new")
        and str(h["new"]) > str(h["previous"]) for h in record.get("history", [])
    )


def word(subject, records, period):
    if in_period(subject.get("date_recorded"), period):
        return "new"
    related = [subject] + records
    if any(crossed(r, period) for r in related):
        return "done"
    if any(postponed(r, period) for r in related):
        return "deferred"
    if any(updated(r, period) for r in related):
        return "ongoing"
    return "quiet"


def sentences(value):
    """Only whole fields/lines/sentences: do not let an excerpt erase a negation."""
    choices = [normal(value)]
    for line in value.splitlines():
        choices.append(normal(line))
        choices.extend(normal(s) for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9])", line))
    return {c.rstrip(".") for c in choices if c}


def field_text(record, field, period, role):
    if field in TEXT_FIELDS:
        value = record.get(field)
    elif re.fullmatch(r"history\.\d+\.new", field or ""):
        index = int(field.split(".")[1])
        try:
            entry = record["history"][index]
        except (KeyError, IndexError) as exc:
            raise WeeklyError(f"{record['id']}: no source field {field}.") from exc
        if role in {"changed", "this_week"} and not in_period(entry.get("date"), period):
            raise WeeklyError(f"{record['id']}: {field} is outside the reporting period.")
        if entry.get("field") not in TEXT_FIELDS:
            raise WeeklyError(f"{record['id']}: select a textual source fact, not a computed value.")
        value = entry.get("new")
    else:
        raise WeeklyError(f"{record['id']}: source field {field!r} is not a statement field.")
    if not isinstance(value, str) or not value.strip():
        raise WeeklyError(f"{record['id']}: source field {field!r} is empty or not text.")
    return value


def line(binding, records, period, role, subject=None):
    if not isinstance(binding, dict) or set(binding) - {"record", "field", "quote", "attribution"}:
        raise WeeklyError(f"{role}: a line has record, field, optional whole-sentence quote and attribution.")
    identifier = binding.get("record")
    record = records.get(identifier)
    if not record:
        raise WeeklyError(f"{identifier}: record is missing, closed or superseded in this export.")
    parent = record["id"] if record["type"] == "subject" else record.get("subject")
    if subject and parent != subject:
        raise WeeklyError(f"{identifier}: the statement belongs to {parent}, not {subject}.")
    if role in {"changed", "this_week"} and not updated(record, period) and not crossed(record, period):
        raise WeeklyError(f"{identifier}: no change of this record is in the reporting period.")
    if role in {"next", "proposed"} and record.get("status") in {"done", "taken", "dropped"}:
        raise WeeklyError(f"{identifier}: completed work cannot be presented as an open next step.")
    value = field_text(record, binding.get("field"), period, role)
    quote = binding.get("quote", value)
    if not isinstance(quote, str) or normal(quote).rstrip(".") not in sentences(value):
        raise WeeklyError(f"{identifier}: the quote must reproduce a whole source field, line or sentence.")
    attribution = binding.get("attribution")
    if attribution is not None and (not isinstance(attribution, str) or normal(attribution) != normal(record.get("source", {}).get("where", ""))):
        raise WeeklyError(f"{identifier}: attribution must be the recorded source, unchanged.")
    return {"text": quote, "record": identifier, "field": binding["field"], "subject": parent,
            "level": record["evidence_level"], "attribution": attribution or record.get("source", {}).get("where")}


def measured(benefit, today):
    """Latest measurement by measurement date; later corrections of that date win."""
    history = [h for h in benefit.get("history", []) if h.get("field") in {"current_value", "measured_on"}]
    def initial(field):
        first = next((h for h in history if h["field"] == field), None)
        return first.get("previous") if first else benefit.get(field)
    value, on = initial("current_value"), initial("measured_on")
    values = [(on, value)] if value is not None and on else []
    groups = []
    for h in history:
        key = (h.get("date"), h.get("source", {}).get("where"))
        if not groups or groups[-1][0] != key:
            groups.append((key, []))
        groups[-1][1].append(h)
    for _, entries in groups:
        for h in entries:
            if h["field"] == "current_value":
                value = h.get("new")
            else:
                on = h.get("new")
        if value is not None and on:
            values.append((on, value))
    valid = [(d, v, n) for n, (d, v) in enumerate(values) if d <= today]
    if valid:
        on, value, _ = max(valid, key=lambda x: (x[0], x[2]))
        return {**benefit, "today_value": value, "value_kind": "measured", "value_date": on}
    baseline = benefit.get("baseline")
    return {**benefit, "today_value": baseline, "value_kind": "baseline" if baseline is not None else "missing", "value_date": None}


def automatic_block(record, today, settings):
    due, owner = None, None
    if record["type"] == "commitment" and record.get("status") == "open" and record.get("owner") and not is_po(record["owner"], settings):
        due, owner = record.get("due_date"), record["owner"]
    elif record["type"] == "decision" and record.get("status") == "pending":
        due, owner = record.get("needed_by"), record.get("needed_from")
    if due and due < today:
        return {"record": record["id"], "subject": record["subject"], "title": record["title"], "owner": owner,
                "due": due, "late_days": (iso(today) - iso(due)).days, "level": record["evidence_level"],
                "attribution": record.get("source", {}).get("where"), "manual": False}
    return None


def dated_records(records, today, horizon):
    found = []
    for record in records:
        if record["type"] == "subject":
            pairs = [("next_date", record.get("next_date"))]
        elif record["type"] == "commitment" and record.get("status") == "open":
            pairs = [("due_date", record.get("due_date"))]
        elif record["type"] == "decision" and record.get("status") == "pending":
            pairs = [("needed_by", record.get("needed_by"))]
        else:
            pairs = []
        for field, value in pairs:
            if value and today <= value < horizon:
                found.append({"date": value, "title": record.get("next_step") or record["title"] if field == "next_date" else record["title"],
                              "record": record["id"], "subject": record["id"] if record["type"] == "subject" else record["subject"],
                              "field": field, "confirmed": field != "next_date" or bool(record.get("next_date_confirmed"))})
    return sorted(found, key=lambda x: (x["date"], x["record"]))


def previous_outcomes(previous, all_records):
    result = []
    for agreed in (previous or {}).get("agreed", []):
        identifier, seen = agreed["record"], set()
        record = all_records.get(identifier)
        while record and record.get("status") == "superseded" and record.get("superseded_by") not in seen:
            seen.add(identifier)
            identifier = record.get("superseded_by")
            record = all_records.get(identifier)
        done = bool(record and record.get("status") == "done")
        result.append({**agreed, "record": identifier or agreed["record"], "done": done,
                       "known": bool(record and record.get("status") != "superseded"), "status": record.get("status") if record else None})
    return result


def build(preparation, payload):
    if not isinstance(payload, dict) or set(payload) - {"run", "subjects", "proposed", "capacity", "other_points", "decisions", "plan_results"}:
        raise WeeklyError("Weekly input has run, subjects, proposed, capacity, other_points and optional decisions and plan_results.")
    if payload.get("run") != preparation["run"]:
        raise WeeklyError("The input names another preparation. Prepare again and use its run identifier.")
    capacity = payload.get("capacity")
    if not isinstance(capacity, dict) or set(capacity) not in ({"text"}, {"none"}):
        raise WeeklyError("Capacity must contain the PO's exact text, or none: true.")
    if "text" in capacity and (not isinstance(capacity["text"], str) or not capacity["text"].strip()):
        raise WeeklyError("Capacity text is missing. Ask the PO, together with up to three other points.")
    if "none" in capacity and capacity["none"] is not True:
        raise WeeklyError("The PO's explicit word that there is no capacity point is required.")
    points = payload.get("other_points")
    if not isinstance(points, list) or len(points) > 3 or any(not isinstance(p, str) or not p.strip() for p in points):
        raise WeeklyError("other_points holds the PO's zero to three exact sentences; an empty list means none.")
    settings, period, today = preparation["settings"], preparation["period"], preparation["date"]
    configured = stages(settings)
    all_records = {r["id"]: r for r in preparation["records"]}
    active = {r["id"]: r for r in all_records.values() if r["type"] == "subject" and r.get("status") == "active"}
    eligible = {k: r for k, r in all_records.items() if r.get("status") not in {"superseded", "closed"}
                and (r["type"] == "subject" or r.get("subject") in active)}
    shown = {k for k, r in active.items() if r.get("horizon") in {"now", "next"}}
    selected = payload.get("subjects", {})
    if not isinstance(selected, dict) or set(selected) - set(active):
        raise WeeklyError("Subject notes must name only active subjects in this export.")
    # Explicit meeting selections extend visibility without changing register priorities.
    shown.update(selected)
    decisions_input = payload.get("decisions", {})
    pending = sorted((r for r in eligible.values() if r["type"] == "decision" and r.get("status") == "pending" and r["subject"] in shown),
                     key=lambda r: (r.get("needed_by") or "9999-12-31", r["id"]))
    if not isinstance(decisions_input, dict) or set(decisions_input) - {r["id"] for r in pending}:
        raise WeeklyError("Decision notes must name a pending decision of a shown subject.")
    for d in pending:
        notes = decisions_input.get(d["id"], {})
        if not isinstance(notes, dict) or set(notes) - {"title", "consequence"}:
            raise WeeklyError(f"{d['id']}: decision notes contain only a source-bound title and consequence.")
        for key in ("title", "consequence"):
            if key in notes:
                d = {**d, key + "_line": line(notes[key], eligible, period, "decision", d["subject"])}
        # An actor belongs in notes or a factual overdue block, never in the decision card.
        actor = normal(d.get("needed_from") or "")
        for public in (d.get("title_line", {}).get("text", d["title"]), d.get("consequence_line", {}).get("text", "")):
            if actor and actor.casefold() in normal(public).casefold():
                raise WeeklyError(f"{d['id']}: the public decision line names its actor; select a neutral source sentence.")
        pending[pending.index(next(x for x in pending if x["id"] == d["id"]))] = d
    horizon = (iso(today) + timedelta(days=28)).isoformat()
    dated = dated_records(list(eligible.values()), today, horizon)
    ahead = dated_records(list(eligible.values()), today, "9999-12-31")
    outcomes = previous_outcomes(preparation.get("previous"), all_records)
    subjects = []
    for identifier in preparation["portfolio_order"]:
        if identifier not in shown:
            continue
        subject = active[identifier]
        related = [r for r in eligible.values() if r.get("subject") == identifier]
        movement = word(subject, related, period)
        supplied = selected.get(identifier, {})
        if not isinstance(supplied, dict) or set(supplied) - {"changed", "this_week", "next", "blocking"}:
            raise WeeklyError(f"{identifier}: subject notes have changed, this_week, next and blocking only.")
        changed = line(supplied["changed"], eligible, period, "changed", identifier) if supplied.get("changed") else None
        if movement != "quiet" and changed is None:
            raise WeeklyError(f"{identifier}: select a source-bound line on what changed.")
        if movement == "quiet" and changed:
            raise WeeklyError(f"{identifier}: no change was recorded in this period.")
        lists = {}
        for role in ("this_week", "next", "blocking"):
            values = supplied.get(role, [])
            if not isinstance(values, list):
                raise WeeklyError(f"{identifier}: {role} is a list of source-bound lines.")
            lists[role] = [line(b, eligible, period, role, identifier) for b in values]
        blocks = {b["record"]: b for r in related if (b := automatic_block(r, today, settings))}
        for statement in lists["blocking"]:
            record = eligible[statement["record"]]
            if record.get("status") not in {"active", "open", "pending"}:
                raise WeeklyError(f"{record['id']}: closed/completed work is not a current blocking point.")
            if record["id"] not in blocks:
                blocks[record["id"]] = {"record": record["id"], "subject": identifier, "title": statement["text"],
                                         "owner": record.get("owner") or record.get("needed_from"), "due": record.get("due_date") or record.get("needed_by"),
                                         "late_days": None, "level": statement["level"], "manual": True, "statement": statement}
        milestones = [m for m in ahead if m["subject"] == identifier]
        subjects.append({**subject, "word": movement, "percent": progress(subject, configured), "changed": changed,
                         **lists, "blocks": list(blocks.values()), "decisions": [d for d in pending if d["subject"] == identifier],
                         "open_work": [r for r in related if r["type"] == "commitment" and r.get("status") == "open"],
                         "benefits": [measured(r, today) for r in related if r["type"] == "benefit" and r.get("status") in {"open", "achieved"}],
                         "outcomes": [o for o in outcomes if o["subject"] == identifier], "milestone": milestones[0] if milestones else None})
    subjects.sort(key=lambda s: s["word"] == "quiet")  # stable: retain the actual portfolio order
    plan_end = (iso(today) + timedelta(days=7)).isoformat()
    agreed = [r for r in eligible.values() if r["type"] == "commitment" and r.get("status") == "open"
              and r["subject"] in shown and r.get("due_date") and today <= r["due_date"] < plan_end]
    agreed.sort(key=lambda r: (r["due_date"], r["id"]))
    proposed_input = payload.get("proposed", [])
    if not isinstance(proposed_input, list):
        raise WeeklyError("proposed is a list of source-bound next-step suggestions.")
    proposed = [line(b, eligible, period, "proposed") for b in proposed_input]
    if any(p["subject"] not in shown for p in proposed):
        raise WeeklyError("A proposed step belongs to a subject outside the shown portfolio.")
    if any(eligible[p["record"]]["type"] == "commitment" for p in proposed):
        raise WeeklyError("A recorded commitment is already agreed; do not relabel it proposed.")
    plan_sources = {r["id"]: r for r in agreed}
    plan_sources.update({p["record"]: eligible[p["record"]] for p in proposed})
    results_input = payload.get("plan_results", {})
    if not isinstance(results_input, dict) or set(results_input) - set(plan_sources):
        raise WeeklyError("plan_results names only a current agreed or proposed step.")
    plan_results = {key: line(binding, eligible, period, "plan_result",
                             source["id"] if source["type"] == "subject" else source["subject"])
                    for key, binding in results_input.items() for source in [plan_sources[key]]}
    all_benefits = [measured(r, today) for r in eligible.values() if r["type"] == "benefit" and r.get("status") in {"open", "achieved"}]
    all_benefits.sort(key=lambda b: (b["subject"], b["id"]))
    calendar_milestones = [m for m in preparation.get("calendar_milestones", []) if today <= m["date"] < horizon]
    milestones = sorted(dated + calendar_milestones, key=lambda m: (m["date"], m.get("record", ""), m["title"]))
    # One dated fact, once: a matching calendar event and register milestone do not double it.
    unique = {(m["date"], normal(m["title"]).casefold()): m for m in milestones}
    return {"preparation": preparation, "settings": settings, "period": period, "date": today, "stages": configured,
            "subjects": subjects, "active": active, "later": [active[k] for k in preparation["portfolio_order"] if k in active and active[k]["horizon"] == "later" and k not in shown],
            "blocks": [b for s in subjects for b in s["blocks"]], "decisions": pending, "agreed": agreed, "proposed": proposed,
            "benefits": all_benefits, "milestones": list(unique.values()), "outcomes": outcomes, "capacity": capacity,
            "other_points": points, "plan_results": plan_results, "plan_sources": plan_sources,
            "plan_until": (iso(plan_end) - timedelta(days=1)).isoformat(), "next_weekly": plan_end,
            "workload": preparation.get("workload")}
