"""Compose the accepted morning layout around the existing verified PO Kit blocks."""
from __future__ import annotations

import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

import model
from meetings import MeetingContexts, occurrence_key, planned_occurrence

HERE = Path(__file__).resolve().parent
# The kit's table of zones lies one folder up, in tools/time_zone.py.
if str(HERE.parent) not in sys.path:
    sys.path.append(str(HERE.parent))
from time_zone import USUAL_NAME


def h(value):
    return html.escape(str(value or ""), quote=True)


def plain(value):
    return html.unescape(re.sub(r"<[^>]*>", " ", value)).strip()


def script_json(value):
    # Record text may contain </script>, U+2028 or markup. Never let it become HTML.
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


class Sections(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.sections, self.captures = {}, []

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        for _, chunks in self.captures:
            chunks.append(raw)
        if tag == "section":
            self.captures.append((dict(attrs).get("id"), [raw]))

    def handle_endtag(self, tag):
        for _, chunks in self.captures:
            chunks.append(f"</{tag}>")
        if tag == "section" and self.captures:
            key, chunks = self.captures.pop()
            if key:
                self.sections[key] = "".join(chunks)

    def handle_startendtag(self, tag, attrs):
        self.handle_data(self.get_starttag_text())

    def handle_data(self, data):
        for _, chunks in self.captures:
            chunks.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")


def icon(kind):
    paths = {
        "task": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V2h6v2M9 10h6M9 14h6"/>',
        "meeting": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4M17 3v4M3 11h18"/>',
        "break": '<path d="M5 8h12v7a5 5 0 0 1-10 0V8M17 9h1a3 3 0 0 1 0 6h-1M5 21h14M8 3v2M12 2v3"/>',
        "buffer": '<circle cx="12" cy="12" r="9"/><path d="M9 8v8M15 8v8"/>',
        "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
        "close": '<path d="m6 6 12 12M18 6 6 18"/>',
        "check": '<path d="m5 12 4 4L19 6"/>',
        "warn": '<path d="M12 3 2 21h20L12 3ZM12 9v5M12 17h.01"/>',
        "refresh": '<path d="M20 7v5h-5M4 17v-5h5M5 8a8 8 0 0 1 13-3l2 2M19 16a8 8 0 0 1-13 3l-2-2"/>',
        "gap": '<circle cx="12" cy="12" r="9"/><path d="M12 7v10M7 12h10"/>'
    }
    return f'<svg class="i" aria-hidden="true" viewBox="0 0 24 24">{paths[kind]}</svg>'


def button(label, ask, primary=False, describedby=None):
    description = f' aria-describedby="{h(describedby)}"' if describedby else ''
    return f'<button class="btn{" primary" if primary else ""}" type="button" data-ask="{h(ask)}"{description}>{icon("copy")}<span class="lbl">{h(label)}</span></button>'


def meeting_brief_html(brief, words, labels, date):
    """Render only the facts returned by the validated occurrence seam."""
    meeting = brief.meeting
    lines = [f'<ul class="meeting-brief" data-meeting-start="{h(meeting["start"])}" '
             f'data-meeting-title="{h(meeting["title"])}" data-meeting-id="{h(meeting.get("id"))}">'
             f'<li class="mtg"><details open><summary>{h(meeting["title"])}</summary>']
    if brief.note.get("key"):
        lines.append(f'<p class="d-key">{h(brief.note["key"]).replace(chr(10), "<br>")}</p>')
    lines.append('<dl class="brief">')
    if meeting.get("attendees"):
        lines.append(f'<dt>{h(words["with"])}</dt><dd>{h(", ".join(meeting["attendees"]))}</dd>')
    subjects = ', '.join(f'{h(r["title"])} <span class="id">{h(r["id"])}</span>' for r in brief.subjects)
    if not subjects:
        subjects = h(labels["meeting_unconfirmed"] if brief.scope_basis == "unconfirmed" else words["no_subject"])
    lines.append(f'<dt>{h(words["subjects"])}</dt><dd>{subjects}</dd>')
    if brief.commitments:
        lines.append(f'<dt>{h(words["commitments"])}</dt><dd><ul>')
        for record in brief.commitments:
            who = words["owes"].format(record.get("owner", ""), record["owed_to"]) if record.get("owed_to") else record.get("owner", "")
            due = ''
            if record.get("due_date"):
                text = h(words["due"].format(record["due_date"]))
                due = f', <span class="late">{text}</span>' if record["due_date"] < date else f', {text}'
            lines.append(f'<li>{h(record["title"])} <span class="who">{h(who)}{due}</span> '
                         f'<span class="id">{h(record["id"])}</span></li>')
        lines.append('</ul></dd>')
    if brief.decisions:
        lines.append(f'<dt>{h(words["decisions"])}</dt><dd><ul>')
        lacks = brief.note.get("lacks") or {}
        for record in brief.decisions:
            who = ', '.join(text for text in (
                words["from"].format(record["needed_from"]) if record.get("needed_from") else '',
                words["by"].format(record["needed_by"]) if record.get("needed_by") else '') if text)
            missing = f' <span class="missing">{h(words["lacks"].format(lacks[record["id"]]))}</span>' if isinstance(lacks, dict) and lacks.get(record["id"]) else ''
            lines.append(f'<li>{h(record["title"])} <span class="who">{h(who)}</span> '
                         f'<span class="id">{h(record["id"])}</span>{missing}</li>')
        lines.append('</ul></dd>')
    lines.append('</dl></details>')
    if brief.weekly_links:
        lines.append(brief.weekly_links)
    identity = {"start": meeting["start"], "title": meeting["title"]}
    if meeting.get("id"):
        identity["meeting_id"] = meeting["id"]
    request = words["ask"].format(meeting["start"][11:16], meeting["title"]) + "\n" + labels["meeting_identity_ask"].format(
        identity=json.dumps(identity, ensure_ascii=False))
    lines.append(button(words["button"], request))
    lines.append('</li></ul>')
    return ''.join(lines)


def date_title(date, language):
    at = datetime.fromisoformat(date)
    if language == "fr":
        weekdays = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
        months = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    else:
        weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    return f"{weekdays[at.weekday()]} {at.day} {months[at.month - 1]}"


def disclose_limits(section, key, labels):
    """Keep the queue's coverage visible, with its exact source detail one click away."""
    from html import unescape
    warnings = []
    warning_pattern = r'<span class="warn">(?:(?!<span\b).)*?</span>'

    def heading(match):
        body = match[2]
        found = re.findall(warning_pattern, body, re.S)
        if not found:
            return match[0]
        name = unescape(re.sub(r'<[^>]+>', '', body.split('<span', 1)[0])).strip()
        warnings.append(f'<section class="queue-limits" id="source-limits-{key}"><h3>{h(name)}</h3>' +
                        ''.join(f'<p>{warning}</p>' for warning in found) + '</section>')
        link = f'<a class="coverage-link" href="#source-limits-{key}">{icon("warn")}{h(labels["source_limits"])}</a>'
        body = re.sub(warning_pattern, lambda _: link, body, flags=re.S)
        body = re.sub(r',\s*(?=<a class="coverage-link")', ' · ', body)
        return match[1] + body + match[3]

    result = re.sub(r'(<h2\b[^>]*>)(.*?)(</h2>)', heading, section, count=1, flags=re.S)
    return result, warnings


def timezone_name(zone):
    """The usual name of the PO's zone, for the page's clock: a Windows name by the kit's table, a
    usual name as it is; None for no zone, and the page keeps the offset of the moment."""
    return USUAL_NAME.get(str(zone or "").casefold())


def linked_work(state, labels, heading):
    content = [f'<h3 class="linked-heading">{h(heading)}</h3><ul class="items">']
    for record in state["records"]:
        rstatus = record.get("status", "missing")
        rlabel = labels["done"] if rstatus == "done" else labels["remaining"] if rstatus in {"open", "pending"} else labels["needs_review"]
        content.append(f'<li><span><span class="t">{h(record["title"])}</span><span class="who">{h(record["id"])} · {h(record.get("owner"))}</span></span><strong class="state-{h(rstatus)}">{h(rlabel)}</strong></li>')
    content.append('</ul>')
    return "".join(content)


def compose(workspace: Path, context):
    language = context["language"]
    labels = model.read(HERE / "labels.json")[language]
    current = model.saved_state(workspace)
    if current["dirty"]:
        raise ValueError("The register or day plan has unsaved changes; the old morning view is preserved.")
    sections = Sections()
    sections.feed(context["blocks_html"])
    expected = {"first", "meetings", "start", "owe", "owed", "decisions", "messages", "backlog", "sort"}
    if set(sections.sections) != expected:
        raise ValueError("The upstream morning sections changed; preserve the old view and inspect the adapter.")
    known = model.records(workspace)
    progress = model.read(workspace / model.PROGRESS, {"version": model.VERSION, "events": []})
    plan = model.read(workspace / model.PLAN)
    date = context["date"]
    active = bool(plan and plan.get("status") == "agreed" and plan.get("date") == date)
    if active and model.digest({k: plan[k] for k in ("date", "start", "end", "blocks")}) != plan.get("revision"):
        raise ValueError("The agreed plan does not match its saved revision. Verify it before refreshing.")
    settings = model.read(workspace / "settings.json", {})
    periods = model.protected_hours(settings)
    display = settings.get("day_display", {})
    start, end = display.get("from", "09:00"), display.get("to", "17:00")
    meetings = context.get("meetings", []) or []
    if active:
        # Extend the visible day without moving or clipping an agreed block.
        start, end = min(start, plan["start"]), max(end, plan["end"])
    else:
        # A meeting outside the displayed hours stretches the day (#43): the early stand-up is on it.
        same_day = [m for m in meetings if m["start"][11:16] < m["end"][11:16]]
        start = min([start] + [m["start"][11:16] for m in same_day])
        end = max([end] + [m["end"][11:16] for m in same_day])
    if model.minutes(start) >= model.minutes(end):
        raise ValueError("The displayed day must end after it starts.")
    inputs = MeetingContexts(context, known, settings)
    meeting_words = model.read(workspace / f'tools/labels/{language}.json', {}).get("morning", {}).get("meetings", {})
    agreed = plan["agreed_at"][11:16] if active else ""
    arrived = []

    def meeting_block(identifier, m, **more):
        return {"id": identifier, "kind": "meeting", "title": m["title"], "start": m["start"][11:16], "end": m["end"][11:16],
                "calendar_key": f"{m['start']}|{m['title']}", "calendar_id": m.get("id"), "record_ids": [], "completion": "none", **more}
    if active:
        blocks = json.loads(json.dumps(plan["blocks"]))
        if context.get("calendar_read"):
            # What the calendar changed since the plan was agreed (#58): shown, never saved in the plan.
            planned = [b for b in blocks if b["kind"] == "meeting"]
            held = [planned_occurrence(meetings, b) for b in planned]
            for block, source in zip(planned, held):
                if source is None and not block.get("skipped"):
                    block["change"] = "cancelled"
            foreseen = {occurrence_key(*key.split("|", 1)) for key in plan.get("calendar_known", [])}
            booked = {(b["title"], b["start"], b["end"]) for b in blocks if b["kind"] == "task"}
            for index, m in enumerate(meetings):
                # The plan's own meeting, or an event of the PO's own that already holds a task block. What the
                # agent booked is not among the meetings (booked.py).
                if any(m is source for source in held) or not m["start"][11:16] < m["end"][11:16] or \
                        (m["title"], m["start"][11:16], m["end"][11:16]) in booked:
                    continue
                # The dot is refused by the plan's identifier rule, so that no plan block has this identifier.
                identifier = f"calendar.{index}"
                if occurrence_key(m["start"], m["title"]) in foreseen:
                    # In the calendar when the plan was agreed, and left out of it by the PO.
                    arrived.append(meeting_block(identifier, m, skipped=True))
                    continue
                new = meeting_block(identifier, m, change="new", over=[])
                for block in blocks:
                    if not (block.get("change") or block.get("skipped")) and block["start"] < new["end"] and new["start"] < block["end"]:
                        block.setdefault("overlapped_by", []).append(new)
                        new["over"].append(block["title"])
                arrived.append(new)
            blocks += arrived
            start = min([start] + [b["start"] for b in arrived])
            end = max([end] + [b["end"] for b in arrived])
    else:
        blocks = [meeting_block(f"calendar-{index}", m) for index, m in enumerate(meetings)
                  if start <= m["start"][11:16] < m["end"][11:16] <= end]
    # Keep every invitation and its own brief when blocks overlap.
    # A chronological list preserves the actual times without inventing agreement.
    blocks.sort(key=lambda b: (b["start"], b["end"]))
    stacked = any(a["end"] > b["start"] for a, b in zip(blocks, blocks[1:]))
    overlapping = stacked and not active
    # The standing break is independent of daily agreement. Derive it from
    # the configured work windows, without carrying yesterday's plan forward.
    windows = sorted(settings.get("working_hours", []), key=lambda p: p["from"])
    breaks = [{"from": a["to"], "to": b["from"]}
              for a, b in zip(windows, windows[1:]) if a["to"] < b["from"]] if not active else []
    def gap_blocks(a, b):
        boundaries = sorted({a, b} | {t for p in periods + breaks for t in (p["from"], p["to"]) if a < t < b})
        result = []
        for left, right in zip(boundaries, boundaries[1:]):
            period = next((p for p in periods if p["from"] <= left < right <= p["to"]), None)
            pause = next((p for p in breaks if p["from"] <= left < right <= p["to"]), None)
            block = {"id": f"gap-{left.replace(':', '')}", "kind": "buffer" if period else "break" if pause else "gap",
                     "title": labels[period["purpose"]] if period else labels["lunch"] if pause else labels["unplanned"],
                     "start": left, "end": right, "completion": "none", "record_ids": []}
            if period:
                block["reserved_margin"] = True
            result.append(block)
        return result

    # A meeting of the agreed plan is settled: only one the plan does not hold is still to look at.
    conflicts = [b for b in blocks if (b["kind"] == "task" or b["kind"] == "meeting" and (not active or b.get("change") == "new")) and not b.get("skipped") and
                 model.protected_overlap(b, periods) and not b.get("protected_time_exception")]
    lunch_conflicts = [p for p in breaks if any(model.protected_overlap(b, [p]) for b in blocks)]
    all_blocks, cursor = [], start
    for block in blocks:
        if cursor < block["start"]:
            all_blocks.extend(gap_blocks(cursor, block["start"]))
        all_blocks.append(block)
        cursor = max(cursor, block["end"])
    if cursor < end:
        all_blocks.extend(gap_blocks(cursor, end))
    # A day off, with no plan agreed for it: one sentence takes the place of the thread (#43).
    day_off = bool(context.get("day_off")) and not active
    if day_off:
        all_blocks = []
    # The sentence the PO pastes to re-plan, and the lines morning prints for the agent.
    changes = [b for b in blocks if b.get("change")]
    phrases = [labels["change_cancelled"].format(title=b["title"], start=b["start"]) if b["change"] == "cancelled" else
               labels["change_new"].format(title=b["title"], start=b["start"]) +
               (labels["change_over"].format(blocks=", ".join(b["over"])) if b["over"] else "") for b in changes]
    replan = button(labels["replan_with_agent"], labels["replan_changes_ask"].format(time=agreed, changes="; ".join(phrases)), True)
    told = [f'Cancelled since the plan of {agreed}: {b["title"]}, {b["start"]} to {b["end"]}; its time is freed.'
            if b["change"] == "cancelled" else f'New since the plan of {agreed}: {b["title"]}, {b["start"]} to {b["end"]}' +
            (f', over {", ".join(b["over"])}.' if b["over"] else '.') for b in changes]
    if told:
        told.append("Offer the PO a re-plan in one sentence; the plan stays as it is until the PO agrees a new one.")
    thread, details = [], []
    base = model.minutes(start)
    for index, block in enumerate(all_blocks):
        state = model.block_state(block, known, progress, date)
        kind, identifier = block["kind"], block["id"]
        duration = model.minutes(block["end"]) - model.minutes(block["start"])
        status = state["status"]
        occurrence = None
        meeting_brief = None
        if kind == "meeting":
            meeting_brief = inputs.for_block(block)
            occurrence = meeting_brief.occurrence if meeting_brief else None
            state['records'] = meeting_brief.agreed_preparation(state['records']) if meeting_brief else []
            status = {"held": "done", "cancelled": "cancelled", "not_attended": "not_attended"}.get(
                (occurrence or {}).get("status"), "scheduled")
            if block.get("change") == "cancelled":
                status = "cancelled"
            elif block.get("skipped"):
                status = "skipped"
        status_text = labels[status] if kind != "gap" else labels["gap"]
        flag = '' if kind == "gap" else f'<span class="flag {"done" if status == "done" else ""}">{h(status_text)}</span>'
        # One short line for what changed since the plan was agreed (#58).
        notes = {"new": [labels["new_since"].format(time=agreed)], "cancelled": [labels["time_freed"]]}.get(block.get("change"), [])
        notes += [labels["overlaps"].format(title=b["title"], start=b["start"]) for b in block.get("overlapped_by", [])]
        marks = f' is-{block["change"]}' if block.get("change") else ''
        marks += ' is-overlapped' if block.get("overlapped_by") else ''
        marks += ' is-skipped' if block.get("skipped") else ''
        thread.append(f'<li class="stop k-{h(kind)} {"is-done" if status == "done" else ""}{marks}" '
                      f'data-block="{h(identifier)}" data-start="{h(block["start"])}" data-end="{h(block["end"])}" '
                      f'style="grid-row:{model.minutes(block["start"]) - base + 1}/span {duration}">'
                      f'<time class="s-time">{h(block["start"])}</time><span class="s-dot" aria-hidden="true"></span>'
                      f'<button type="button" class="blk" data-select="{h(identifier)}" aria-controls="detail-{h(identifier)}" '
                      f'aria-pressed="false" aria-label="{h(" · ".join([block["start"] + "–" + block["end"], block["title"], status_text] + notes))}">'
                      f'<span class="b-line"><span class="b-title">{icon(kind)}{h(block["title"])}</span>'
                      f'<span class="b-meta"><span class="nowpill" data-current-cue hidden>{h(labels["now"])}</span>{flag}<span class="b-dur">{duration} {h(labels["minutes"])}</span></span></span>' +
                      ''.join(f'<span class="b-key">{h(note)}</span>' for note in notes) + '</button></li>')
        content = [f'<article class="detail" id="detail-{h(identifier)}" data-detail="{h(identifier)}" aria-labelledby="title-{h(identifier)}">',
                   f'<h2 class="d-title" id="title-{h(identifier)}">{h(block["title"])}</h2>',
                   f'<p class="d-meta"><span class="when">{h(block["start"])}–{h(block["end"])}</span>'
                   f'<span>{duration} {h(labels["minutes"])}</span><span>{h(labels[kind])}</span>' +
                   ('' if kind == "gap" else f'<strong class="state-{h(status)}">{h(status_text)}</strong>') + '</p>']
        content += [f'<p class="d-key">{h(note)}</p>' for note in notes]
        if block.get("change"):
            content.append(f'<div class="d-actions">{replan}</div>')
        if kind in {"buffer", "break"} and not block.get("reserved_margin"):
            reason = f'<p>{h(block["why"])}</p>' if block.get("why") else ''
            content.append(f'<div class="buffer-note">{icon(kind)}<div>{reason}<p>{h(block.get("detail", labels["protected_detail"]))}</p></div></div>')
        elif kind == "gap":
            content.append(f'<p class="d-key">{h(labels["unplanned_detail"])}</p><div class="d-actions">{button(labels["review"], labels["review_ask"], True)}</div>')
        elif not block.get("reserved_margin"):
            if block["completion"] != "none":
                content.append(f'<dl class="facts"><dt>{h(labels["condition"])}</dt><dd>{h(block["success"])}</dd>'
                               f'<dt>{h(labels["scope"])}</dt><dd>{h(labels["activity_scope"] if block["completion"] == "activity" else labels["records_scope"])}</dd></dl>')
            if block.get("detail") or block.get("why"):
                content.append(f'<p class="d-key">{h(block.get("detail") or block["why"])}</p>')
            if block.get("protected_time_exception"):
                content.append(f'<p class="d-key">{h(block["protected_time_exception"])}</p>')
            if kind == "meeting" and block.get("change") != "cancelled":
                content.append(meeting_brief_html(meeting_brief, meeting_words, labels, date) if meeting_brief else
                               f'<p class="d-key warn">{h(labels["meeting_unavailable"])}</p>')
                if occurrence:
                    content.append(f'<p class="evidence">{h(occurrence["confirmed_at"])} · {h(occurrence["source"])}</p>')
                if state["records"]:
                    content.append(linked_work(state, labels, labels["meeting_inputs"]))
            if block["completion"] != "none":
                if state["evidence"]:
                    event = state["evidence"]
                    content.append(f'<p class="scope-result"><strong>{h(labels["evidence"])}</strong>: {h(event["note"])}</p>'
                                   f'<p class="evidence">{h(event["at"])} · {h(event["source"])}</p>')
                elif block["completion"] == "activity":
                    content.append(f'<p class="evidence">{h(labels["no_outcome"])}</p>')
                if state["records"]:
                    content.append(linked_work(state, labels, labels["linked"]))
                ask = labels["update_ask"].format(**block)
                identity = f'update-context-{identifier}'
                content.append(f'<p class="update-context" id="{h(identity)}">{h(block["start"])}–{h(block["end"])} · <strong>{h(block["title"])}</strong></p>'
                               f'<div class="d-actions">{button(labels["update"], ask, True, identity)}</div><p class="action-hint">{h(labels["update_hint"])}</p>')
        if index + 1 < len(all_blocks):
            nxt = all_blocks[index + 1]
            content.append(f'<p class="next-block">{h(labels["next"])}: <button class="btn plain" type="button" data-select="{h(nxt["id"])}">{h(nxt["start"])} · {h(nxt["title"])}</button></p>')
        content.append('</article>')
        details.append("".join(content))
    thread.append(f'<li class="nottoday"><h2>{h(labels["day_off"])}</h2><p>{h(labels["day_off_detail"])}</p></li>' if day_off else
                  f'<li class="stop end-stop" style="grid-row:{model.minutes(end) - base + 1}"><time class="s-time">{h(end)}</time><span class="s-dot" aria-hidden="true"></span><span class="gap">{h(labels["day_end"])}</span></li>')
    pending_ids = ["owe", "owed", "decisions", "messages", "backlog", "start", "sort"]
    pending_count = sum(len(re.findall(r'<li\b[^>]*class="row(?:\s|\")', sections.sections[key]))
                        for key in pending_ids if key != "start")
    queue_limits = []
    for key in sections.sections:
        section = sections.sections[key]
        section = re.sub(r'class="block(?=[\s"])', 'class="block pg', section)
        section = re.sub(r'class="row(?=[\s"])', 'class="row prow', section)
        section = re.sub(r'class="ask(?=[\s"])', 'class="ask btn', section)
        section, warnings = disclose_limits(section, key, labels)
        queue_limits.extend(warnings)
        sections.sections[key] = section
    pending_html = (f'<nav class="queue-nav" aria-label="{h(labels["queue_groups"])}"><a href="#owe">{h(labels["queue_own"])}</a><a href="#owed">{h(labels["queue_incoming"])}</a></nav>' +
                    '<div class="cols2">' + sections.sections['owe'] + sections.sections['owed'] + '</div>' +
                    sections.sections['decisions'] + '<div class="cols2">' + sections.sections['messages'] +
                    sections.sections['backlog'] + '</div>' + sections.sections['start'] + sections.sections['sort'])
    first = sections.sections["first"]
    header = re.search(r'<header class="bar">.*?</header>', context["legacy_page"], re.S)
    if not header:
        raise ValueError("The upstream verification header is missing.")
    coverage = re.sub(r'<h1>.*?</h1>', "", header[0], count=1, flags=re.S)
    limits = bool(queue_limits or re.search(r'class="[^"]*(?:warn|fail)[^"]*"', coverage))
    coverage += ''.join(queue_limits)
    symbols = re.search(r'<svg width="0".*?</svg>', context["legacy_page"], re.S)
    renderer_revision = model.digest({name: model.file_digest(HERE / name) for name in
                                     ('brief.html', 'brief.css', 'brief.js', 'labels.json', 'render.py', 'model.py', 'meetings.py')})
    view_id = model.digest({"saved_revision": current["saved_revision"], "context": context, "settings": settings,
                            "renderer_revision": renderer_revision})
    data = {"version": model.VERSION, "date": date, "start": start, "end": end, "now": context["now"],
            "language": language, "timezone": timezone_name(context.get("timezone", "UTC")),
            "offset_minutes": int(model.timestamp(context["now"]).utcoffset().total_seconds() / 60),
            "view_id": view_id, "labels": labels, "blocks": [{"id": b["id"], "start": b["start"], "end": b["end"]} for b in all_blocks],
            "feedback": model.current_status(workspace)}
    data["feedback"].update(view_id=view_id, view_at=context["now"], saved_view_behind=False, render_failed=False)
    if data["feedback"].get("phase") == "view_failed":
        data["feedback"]["phase"] = "ready"
    doc = (HERE / "brief.html").read_text(encoding="utf-8")
    replacements = {
        "language": h(language), "title": h(labels["title"]), "date": h(date_title(date, language)),
        "css": (HERE / "brief.css").read_text(encoding="utf-8"),
        "script": (HERE / "brief.js").read_text(encoding="utf-8"), "data": script_json(data),
        "symbols": symbols[0] if symbols else "", "today": h(labels["today"]), "pending": h(labels["pending"]), "now": h(labels["now"]),
        "pending_count": str(pending_count), "details": h(labels["details"]), "close": h(labels["close"]),
        "plan_heading": h(labels["agreed"] if active else labels["no_plan"]),
        "plan_source": h(f"{plan['agreed_at']} · {plan['source']}") if active else h(labels["previous"] if plan else labels["plan_rule"]),
        "plan_rule": h(labels["plan_rule"]) + (f' <span class="warn">{h(labels["calendar_overlap"])}</span>' if overlapping else '') + (f' <span class="warn">{h(labels["protected_conflict"])}</span>' if conflicts else '') + ''.join(
            f' <span class="warn">{h(labels["lunch_conflict"].format(start=p["from"], end=p["to"]))}</span>' for p in lunch_conflicts),
        "plan_action": replan if changes else button(labels["replan"] if active else labels["review"], labels["replan_ask"] if active else labels["review_ask"]),
        "start": h(start), "end": h(end), "rows": str(model.minutes(end) - base),
        "row_unit": ".075rem" if active else ".01rem", "suggestions": h(labels["suggestions"]),
        "suggestions_open": "" if active else "open",
        "thread_class": " has-overlaps" if stacked else "", "thread": "".join(thread), "task_details": "".join(details), "pending_html": pending_html,
        "first": first, "coverage": coverage, "sources": h(labels["sources"]),
        "source_class": "has-limits" if limits else "", "source_summary": h(labels["limited_checks"] if limits else labels["sources"]),
        "source_limit": h(labels["limits"] if limits else labels["register"] + " · " + current["record_revision"][:12]),
        "footer": h(labels["footer"]), "copy_icon": icon("copy"), "close_icon": icon("close"),
        "request": h(labels["request"]), "select_copy": h(labels["select_copy"]), "dismiss": h(labels["dismiss"]),
        "generated": h(labels["generated"]), "generated_at": h(context["now"]), "generated_time": h(context["now"][11:16])
    }
    backup = context.get("backup")
    replacements["backup"] = f'<br><span class="backup{" has-limits" if backup["failing"] else ""}">{h(backup["text"])}</span>' if backup else ""
    # One substitution pass: literal {{...}} in a record never becomes a template directive.
    result = re.sub(r"\{\{([a-z_]+)\}\}", lambda m: replacements[m[1]], doc)
    return result, {"version": model.VERSION, "view_id": view_id, "generated_at": context["now"],
                    "saved_revision": current["saved_revision"], "record_revision": current["record_revision"],
                    "plan_revision": plan.get("revision") if active else None, "date": date, "changes": told}


def publish(workspace, context):
    page, view = compose(workspace, context)
    model.atomic_bytes(workspace / "views/morning.html", page.encode("utf-8"))
    # Publish the view receipt after the complete HTML exists.
    model.write(workspace / model.VIEW, view)
    receipt = model.read(workspace / model.RECEIPT, {})
    if receipt.get("render_deferred"):
        receipt["render_deferred"] = False
        model.write(workspace / model.RECEIPT, receipt)
    if receipt.get("render_failed"):
        receipt.pop("render_failed", None)
        receipt.pop("render_failed_at", None)
        if receipt.get("phase") == "view_failed":
            receipt["phase"] = "ready"
        model.write(workspace / model.RECEIPT, receipt)
    return view


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--context", type=Path, required=True)
    args = parser.parse_args()
    # The bridge reads what is printed as UTF-8 whatever the console, as review.py does.
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(publish(args.workspace.resolve(), model.read(args.context)), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        sys.exit(str(error))
