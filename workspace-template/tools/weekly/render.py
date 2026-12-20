"""Render the selected prototype's structure with escaped, verified register data."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import base64
import hashlib
import html
import json
from pathlib import Path
import re

from .model import WORDS, WeeklyError, iso, is_po

HERE = Path(__file__).resolve().parent


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


class Renderer:
    def __init__(self, model, palette=None):
        self.m = model
        self.prep = model["preparation"]
        language = model["settings"].get("languages", {}).get("sponsor", "en")
        if language not in {"en", "fr"}:
            raise WeeklyError(f"No weekly labels for sponsor language {language!r}.")
        self.l = json.loads((HERE / "labels" / f"{language}.json").read_text(encoding="utf-8"))
        self.palette = palette

    def text(self, key, **values):
        return self.l[key].format(**values)

    def count(self, key, number, **values):
        return self.text(key + ("_one" if number == 1 else "_many"), n=number, **values)

    def day(self, value, short=False, year=False, weekday=False, month=True):
        d = iso(value)
        parts = []
        if weekday:
            parts.append(self.l["weekdays_short" if short else "weekdays"][d.weekday()])
        parts.append(str(d.day))
        if month:
            parts.append(self.l["months_short" if short else "months"][d.month - 1])
        if year:
            parts.append(str(d.year))
        return " ".join(parts)

    def range_parts(self, start, end, short=False, year=True):
        a, b = iso(start), iso(end)
        same = (a.year, a.month) == (b.year, b.month)
        return (self.day(start, short=short, year=year and a.year != b.year, weekday=True, month=not same),
                self.day(end, short=short, year=year, weekday=True))

    def owner(self, value):
        return self.text("the_po") if is_po(value, self.m["settings"]) else value or self.text("owner_unknown")

    def banks(self, subject):
        given = subject.get("banks") or []
        configured = self.m["settings"].get("banks") or []
        if given and configured and set(given) == set(configured):
            return self.text("all_banks")
        return ", ".join(given) if given else self.text("bank_unknown")

    def identifier(self, value):
        return f'<span class="id">{esc(value)}</span>'

    def statement_text(self, statement):
        text = statement["text"]
        if statement["level"] == "reported":
            text = self.text("reported", text=text.rstrip("."), source=statement.get("attribution") or self.text("recorded_source"))
        elif statement["level"] == "hypothesis":
            text = self.text("hypothesis", text=text)
        return text

    def statement(self, statement, citation=True):
        result = esc(self.statement_text(statement))
        return result + " " + self.identifier(statement["record"]) if citation else result

    def move(self, subject):
        return f'<span class="mv {WORDS[subject["word"]]}">{esc(self.text(subject["word"]))}</span>'

    def flag(self, subject):
        return f'<span class="flag sign alert">{esc(self.text("blocked"))}</span>' if subject["blocks"] else ""

    def percent(self, subject, bar=True):
        if subject["percent"] is None:
            return ""
        value = subject["percent"]
        if not bar:
            return f'<span class="p">{value} %</span>'
        return f'<span class="prog" aria-label="{esc(self.text("progress"))}: {value}%"><span class="bar" aria-hidden="true"><i style="width:{value}%"></i></span><span class="p">{value} %</span></span>'

    def folded(self, entries, limit=3, cls=""):
        if not entries:
            return ""
        first = "".join(entries[:limit])
        more = ""
        if len(entries) > limit:
            more = f'<details class="more"><summary>{esc(self.text("more", n=len(entries)-limit))}</summary><ul class="{esc(cls)}">{"".join(entries[limit:])}</ul></details>'
        return f'<ul class="{esc(cls)}">{first}</ul>{more}'

    def section(self, key, items, css="", limit=3, cls=""):
        if not items:
            return ""
        return f'<section class="d-sec {css}"><p class="label">{esc(self.text(key))}</p>{self.folded(items, limit, cls)}</section>'

    def due(self, date, key="due"):
        return self.text(key, date=self.day(date, short=True)) if date else self.text("no_date")

    def block_title(self, block, with_delay=True):
        title = self.statement_text(block["statement"]) if block.get("statement") else self.statement_text({"text": block["title"], "level": block["level"], "attribution": block.get("attribution")})
        if with_delay and block.get("late_days"):
            title += ": " + self.count("late", block["late_days"])
        return title

    def block_meta(self, block):
        return self.owner(block.get("owner")) + " · " + self.due(block.get("due"))

    def block_item(self, block):
        return f'<li>{esc(self.block_title(block))} {self.identifier(block["record"])}<span class="sub">{esc(self.block_meta(block))}</span></li>'

    def decision_title(self, decision):
        return self.statement_text(decision["title_line"]) if decision.get("title_line") else decision["title"]

    def consequence(self, decision):
        return self.statement_text(decision["consequence_line"]) if decision.get("consequence_line") else self.text("no_consequence")

    def decision_item(self, decision):
        meta = self.due(decision.get("needed_by"), "needed_by") + " · " + self.text("consequence") + " : " + self.consequence(decision)
        return f'<li>{esc(self.decision_title(decision))} {self.identifier(decision["id"])}<span class="sub">{esc(meta)}</span></li>'

    def work_item(self, record):
        return f'<li>{esc(record["title"])} {self.identifier(record["id"])}<span class="sub">{esc(self.owner(record.get("owner")))} · {esc(self.due(record.get("due_date")))}</span></li>'

    def number(self, value):
        numeric = format(Decimal(str(value)), "f")
        if "." in numeric:
            numeric = numeric.rstrip("0").rstrip(".")
        return numeric.replace(".", ",") if self.l["language"] == "fr" else numeric

    def measure(self, benefit, value, missing):
        if value is None:
            return f'<span class="nothing">{esc(self.text(missing))}</span>'
        unit = benefit.get("unit") or self.text("unit_unknown")
        if Decimal(str(value)) == 1:
            unit = {"heures": "heure", "hours": "hour"}.get(unit, unit)
        return f'<b>{esc(self.number(value))} {esc(unit)}</b>'

    def value_date(self, benefit):
        return self.text("measured_on", date=self.day(benefit["value_date"], short=True)) if benefit["value_kind"] == "measured" else self.text("baseline") if benefit["value_kind"] == "baseline" else self.text("unmeasured")

    def value_item(self, benefit):
        return (f'<li class="val"><span class="v-name">{esc(benefit["metric"])} {self.identifier(benefit["id"])}</span>'
                f'<span class="v-now"><span class="k">{esc(self.text("today"))}</span>{self.measure(benefit, benefit["today_value"], "unmeasured")}</span>'
                f'<span class="v-goal"><span class="k">{esc(self.text("goal"))}</span>{self.measure(benefit, benefit.get("target"), "no_target")}</span></li>')

    def advance(self, subject):
        if not self.m["stages"]:
            return ""
        labels = []
        for stage in self.m["stages"]:
            name = stage["name"]
            cls = "done" if name in (subject.get("passed_stages") or []) else "cur" if name == subject.get("current_stage") else ""
            current = ' aria-current="step"' if cls == "cur" else ""
            labels.append(f'<li class="{cls}"{current}>{esc(name)}</li>')
        return f'<div class="advance"><p class="label">{esc(self.text("progress"))} <b>{subject["percent"]} %</b></p><ol class="stages">{"".join(labels)}</ol></div>'

    def detail(self, subject, index, total):
        identifier = "sujet-" + subject["id"]
        week = [f'<li>{self.statement(s)}</li>' for s in subject["this_week"]]
        for outcome in subject["outcomes"]:
            key = "outcome_done" if outcome["done"] else "outcome_dropped" if outcome["status"] == "dropped" else "outcome_open" if outcome["known"] else "outcome_unknown"
            week.append(f'<li>{esc(self.text(key, title=outcome["title"]))} {self.identifier(outcome["record"])}</li>')
        left = self.section("this_week", week, "s-week", 4) + self.section("next", [f'<li>{self.statement(s)}</li>' for s in subject["next"]], "s-next")
        right = (self.section("blocks", [self.block_item(b) for b in subject["blocks"]], "s-blocks")
                 + self.section("pending", [self.decision_item(d) for d in subject["decisions"]], "s-decisions")
                 + self.section("open_work", [self.work_item(r) for r in subject["open_work"]], "s-progress")
                 + self.section("measured_value", [self.value_item(b) for b in subject["benefits"]], cls="vals"))
        content = f'<div class="detail"><div class="d-col">{left}</div><div class="d-col">{right}</div></div>' if left or right else f'<p class="none">{esc(self.text("no_detail"))}</p>'
        controls = (f'<div class="walk"><button type="button" data-step="-1"{" disabled" if index == 0 else ""}>{esc(self.text("previous"))}</button>'
                    f'<span>{index+1} / {total}</span><button type="button" data-step="1"{" disabled" if index+1 == total else ""}>{esc(self.text("following"))}</button></div>'
                    f'<span class="walk"><kbd>↑</kbd><kbd>↓</kbd> {esc(self.text("walk_hint"))} · <kbd>{esc(self.text("escape"))}</kbd> {esc(self.text("back_hint"))}</span>')
        return (f'<article class="pane" id="{esc(identifier)}" aria-labelledby="t-{esc(subject["id"])}">'
                f'<header><div class="d-head"><h2 class="d-title" id="t-{esc(subject["id"])}">{esc(subject["title"])}</h2>{self.move(subject)} {self.flag(subject)}<span class="bank">{esc(self.banks(subject))}</span></div>'
                f'<a class="back" href="#s1">{esc(self.text("all_subjects"))}</a></header>'
                f'<div class="scroll">{self.advance(subject)}{content}</div><footer>{controls}</footer></article>')

    def period_text(self, short=False):
        end = (iso(self.m["period"]["until"]) - timedelta(days=1)).isoformat()
        start, end = self.range_parts(self.m["period"]["from"], end, short=short)
        return self.text("week" if short else "period", start=start, end=end)

    def as_of(self):
        moment = datetime.fromisoformat(self.prep["now"])
        return self.text("register_as_of", date=self.day(moment.date().isoformat(), short=True, year=True), time=moment.strftime("%H:%M"))

    def source_footer(self):
        coverage = self.prep.get("coverage") or []
        missing = [c["source"] for c in coverage if not c.get("covered")]
        if missing:
            source = self.text("sources_missing", sources=", ".join(missing))
        elif not self.prep.get("last_collect"):
            source = self.text("sources_none")
        else:
            source = ""
        return " · ".join(s for s in (self.period_text(True), self.as_of(), source) if s)

    def footer(self, number):
        name = self.m["settings"].get("organisation", {}).get("name")
        deck = self.text("deck") + (" · " + name if name else "")
        return f'<footer class="foot"><span>{esc(self.source_footer())}</span><span class="deck">{esc(deck)}</span><span class="pg">{number} / 4</span></footer>'

    def overview(self):
        headers = ["subject"] + (["progress"] if self.m["stages"] else []) + ["this_week", "changed", None, "next_milestone", None]
        columns = "".join(f'<span{" class=" + chr(34) + "r" + chr(34) if key == "next_milestone" else ""}>{esc(self.text(key)) if key else ""}</span>' for key in headers)
        rows = []
        for subject in self.m["subjects"]:
            milestone = subject["milestone"]
            next_date = self.day(milestone["date"], short=True) if milestone else ""
            if milestone and not milestone["confirmed"]:
                next_date += f'<small class="unconfirmed">{esc(self.text("unconfirmed"))}</small>'
            else:
                next_date = esc(next_date)
            changed = self.statement(subject["changed"], citation=False) if subject["changed"] else esc(self.text("no_change"))
            cls = "subject row" + (" is-quiet" if subject["word"] == "quiet" else "")
            rows.append(f'<li><a class="{cls}" href="#sujet-{esc(subject["id"])}"><span class="who"><span class="nm">{esc(subject["title"])}</span><span class="bank">{esc(self.banks(subject))}</span></span>'
                        f'{self.percent(subject)}{self.move(subject)}<span class="chg">{changed}</span><span>{self.flag(subject)}</span><span class="nextd">{next_date}</span><span class="chev" aria-hidden="true"></span></a></li>')
        if not rows:
            rows = [f'<li class="empty"><p class="t">{esc(self.text("no_subject"))}</p></li>']
        later = ""
        if self.m["later"]:
            names = ", ".join(s["title"] for s in self.m["later"])
            later = f'<p class="later">{esc(self.count("later", len(self.m["later"]), names=names))}</p>'
        return f'<div class="overview"><ol class="dash"><li class="cols dcols" aria-hidden="true">{columns}</li>{"".join(rows)}</ol>{later}</div>'

    def dashboard(self):
        rail = []
        for subject in self.m["subjects"]:
            quiet = ' class="is-quiet"' if subject["word"] == "quiet" else ""
            rail.append(f'<li><a{quiet} href="#sujet-{esc(subject["id"])}"><span class="nm">{esc(subject["title"])}</span><span class="r-meta">{self.percent(subject, False)}{self.move(subject)} {self.flag(subject)}</span></a></li>')
        details = "".join(self.detail(s, i, len(rail)) for i, s in enumerate(self.m["subjects"]))
        lede = self.period_text() + " · " + self.count("subject", len(rail))
        if self.m["blocks"]:
            lede = esc(lede) + f' · <span class="n-block sign alert">{esc(self.count("block", len(self.m["blocks"])))}</span>'
        else:
            lede = esc(lede)
        compact = " print-compact" if len(rail) > 7 else ""
        return (f'<section class="slide dash-slide{compact}" id="s1"><header class="head"><h1>{esc(self.text("dashboard"))}</h1><p class="lede">{lede}</p></header>'
                f'<div class="body dashbody">{self.overview()}<div class="split"><ol class="rail">{"".join(rail)}</ol><div class="panes">{details}</div></div></div>{self.footer(1)}</section>')

    def empty(self, title, body, cls=""):
        return f'<div class="empty {cls}"><p class="t">{esc(self.text(title))}</p><p class="d">{esc(self.text(body))}</p></div>'

    def decisions(self):
        cards = []
        for d in self.m["decisions"]:
            subject = self.m["active"][d["subject"]]
            cards.append(f'<li><p class="when{" nodate" if not d.get("needed_by") else ""}">{esc(self.due(d.get("needed_by"), "needed_by"))}</p><h3>{esc(self.decision_title(d))}</h3>'
                         f'<p class="cons"><span class="k">{esc(self.text("consequence"))}</span> {esc(self.consequence(d))}</p><p class="meta">{esc(subject["title"])} {self.identifier(d["id"])}</p></li>')
        decision_part = f'<ol class="decisions">{"".join(cards)}</ol>' if cards else self.empty("no_decisions", "no_decision_body", "dec")
        blocks = "".join(f'<li><b>{esc(self.block_title(b, False))}</b><span class="by">{esc(self.block_meta(b))} {self.identifier(b["record"])}</span>'
                         f'<span class="due{" late" if b.get("late_days") else ""}">{esc(self.count("late", b["late_days"])) if b.get("late_days") else esc(self.day(b["due"], short=True) if b.get("due") else self.text("no_date"))}</span></li>' for b in self.m["blocks"])
        block_part = f'<div class="deps"><p class="label">{esc(self.text("blocks"))}</p>' + (f'<ul>{blocks}</ul>' if blocks else f'<p class="nothing">{esc(self.text("no_blocks"))}</p>') + '</div>'
        lede = self.count("decision", len(cards)) + " · " + self.count("block", len(self.m["blocks"]))
        compact = " print-compact" if len(cards) > 3 or len(self.m["blocks"]) > 4 else ""
        return f'<section class="slide{compact}" id="s2"><header class="head"><h2>{esc(self.text("decisions_title"))}</h2><p class="lede">{esc(lede)}</p></header><div class="body decide neutral">{decision_part}{block_part}</div>{self.footer(2)}</section>'

    def plan_title(self):
        weekday = self.l["weekdays"][iso(self.m["next_weekly"]).weekday()]
        return self.text("plan_title", weekday=weekday)

    def plan_result(self, identifier):
        result = self.m["plan_results"].get(identifier)
        return f'<p class="res">{esc(self.text("expected_result"))} {self.statement(result) if result else esc(self.text("result_unknown"))}</p>'

    def proposed_meta(self, statement):
        source = self.m["plan_sources"][statement["record"]]
        # A subject's next date is evidenced; a decision's awaited actor is not an assignee.
        value = source.get("next_date") if source["type"] == "subject" else None
        when = self.day(value, short=True, weekday=True) if value else self.text("date_to_agree")
        if value and not source.get("next_date_confirmed"):
            when += " · " + self.text("unconfirmed")
        return self.text("owner_to_agree") + " · " + when

    def plan(self):
        steps = []
        for r in self.m["agreed"]:
            steps.append(f'<li><div class="s-main"><h3>{esc(r["title"])}</h3>{self.plan_result(r["id"])}<p class="meta">{esc(self.owner(r.get("owner")))} · {esc(self.day(r["due_date"], short=True, weekday=True))} {self.identifier(r["id"])}</p></div><span class="st agreed">{esc(self.text("agreed"))}</span></li>')
        for p in self.m["proposed"]:
            steps.append(f'<li><div class="s-main"><h3>{esc(self.statement_text(p))}</h3>{self.plan_result(p["record"])}<p class="meta">{esc(self.proposed_meta(p))} {self.identifier(p["record"])}</p></div><span class="st proposed">{esc(self.text("proposed"))}</span></li>')
        step_part = f'<ol class="steps">{"".join(steps)}</ol>' if steps else self.empty("no_plan", "no_plan_body")
        miles = "".join(f'<li><b>{esc(self.day(m["date"], short=True))}</b><span>{esc(m["title"])}{" " + self.identifier(m["record"]) if m.get("record") else ""}'
                        f'{" " + esc(self.text("unconfirmed")) if not m.get("confirmed", True) else ""}</span></li>' for m in self.m["milestones"])
        side = f'<div class="side"><div class="miles"><p class="label">{esc(self.text("milestones"))}</p>' + (f'<ul>{miles}</ul>' if miles else f'<p class="nothing">{esc(self.text("no_milestones"))}</p>') + '</div>'
        capacity = self.m["capacity"].get("text", self.text("no_capacity"))
        side += f'<div><p class="label">{esc(self.text("capacity"))}</p><p class="q">{esc(capacity)}</p><cite>{esc(self.text("according_po"))}</cite></div>'
        if self.m["other_points"]:
            side += f'<div><p class="label">{esc(self.text("other_points"))}</p>' + "".join(f'<p class="q">{esc(p)}</p>' for p in self.m["other_points"]) + f'<cite>{esc(self.text("according_po"))}</cite></div>'
        side += '</div>'
        start, end = self.range_parts(self.m["date"], self.m["plan_until"], year=False)
        lede = self.text("plan_lede", start=start, end=end)
        compact = " print-compact" if len(steps) > 5 or len(self.m["milestones"]) > 6 else ""
        return f'<section class="slide{compact}" id="s3"><header class="head"><h2>{esc(self.plan_title())}</h2><p class="lede">{esc(lede)}</p></header><div class="body nextweek">{step_part}{side}</div>{self.footer(3)}</section>'

    def values(self):
        rows = []
        for b in self.m["benefits"]:
            s = self.m["active"][b["subject"]]
            rows.append(f'<li class="value"><div class="who"><h3>{esc(s["title"])}</h3><span class="bank">{esc(self.banks(s))}</span></div>'
                        f'<p class="metric">{esc(b["metric"])} {self.identifier(b["id"])}<span class="sub">{esc(self.value_date(b))}</span></p>'
                        f'<p class="v-now">{self.measure(b, b["today_value"], "unmeasured")}</p><p class="v-goal">{self.measure(b, b.get("target"), "no_target")}</p></li>')
        header = "".join(f'<span>{esc(self.text(k))}</span>' for k in ("subject", "metric", "today", "goal"))
        body = f'<ol class="values"><li class="cols vcols" aria-hidden="true">{header}</li>{"".join(rows)}</ol>' if rows else self.empty("no_values", "no_values_body")
        return f'<section class="slide" id="s4"><header class="head"><h2>{esc(self.text("value_title"))}</h2><p class="lede">{esc(self.text("annex_lede", n=len(rows)))}</p></header><div class="body">{body}</div>{self.footer(4)}</section>'

    def meta(self):
        return "\n".join(f'<meta name="po-{key}" content="{esc(value)}">' for key, value in {
            "run": self.prep["run"], "date": self.m["date"], "period-from": self.m["period"]["from"],
            "period-until": self.m["period"]["until"], "register": self.prep["register_revision"],
            "stamp": self.prep["stamp"], "source-as-of": self.prep["now"]}.items())

    def css(self, name):
        css = (HERE / name).read_text(encoding="utf-8")
        if self.palette:
            css = replace_palette(css, self.palette, shared=name == "notes.css")
        return css

    def public(self):
        script = (HERE / "navigation.js").read_text(encoding="utf-8").strip()
        script_hash = base64.b64encode(hashlib.sha256(("\n" + script + "\n").encode("utf-8")).digest()).decode("ascii")
        csp = f"default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'"
        dots = "".join(f'<a href="#s{n}" title="{esc(title)}" aria-label="{esc(title)}"></a>' for n, title in enumerate(
            (self.text("dashboard"), self.text("decisions_title"), self.plan_title(), self.text("value_title")), 1))
        cls = '' if self.m["stages"] else ' class="no-progress"'
        return (f'<!doctype html>\n<html lang="{self.l["language"]}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">\n<title>{esc(self.text("deck"))} · {esc(self.m["date"])}</title>\n{self.meta()}\n'
                f'<!-- Tool-generated from a frozen register export; correct records and regenerate. -->\n<style>\n{self.css("presentation.css")}\n</style>\n</head>\n<body{cls}>\n'
                f'<nav class="dots" aria-label="{esc(self.text("screens"))}">{dots}</nav>\n<main>\n{self.dashboard()}\n{self.decisions()}\n{self.plan()}\n{self.values()}\n</main>\n'
                f'<script>\n{script}\n</script>\n</body>\n</html>\n')

    def note_item(self, label, title, detail="", cls="", identifier=None):
        citation = " " + self.identifier(identifier) if identifier else ""
        return f'<li><span class="k {cls}">{esc(label)}</span><span><span class="t">{esc(title)}</span><span class="d">{esc(detail)}{citation}</span></span></li>'

    def note_section(self, identifier, before, title, items, empty):
        content = '<ul>' + "".join(items) + '</ul>' if items else f'<p class="d">{esc(self.text(empty))}</p>'
        return f'<section aria-labelledby="{identifier}"><h2 id="{identifier}"><b>{esc(self.text(before))}</b> {esc(self.text(title))}</h2>{content}</section>'

    def notes(self):
        previous = []
        for o in self.m["outcomes"]:
            key = "complete" if o["done"] else "incomplete" if o["known"] else "not_confirmed"
            previous.append(self.note_item(self.text(key), o["title"], self.text("outcome_done" if o["done"] else "outcome_dropped" if o["status"] == "dropped" else "outcome_open" if o["known"] else "outcome_unknown", title=o["title"]), "yes" if o["done"] else "no", o["record"]))
        priorities = []
        ordered = sorted(self.m["subjects"], key=lambda s: (0 if s["blocks"] else 1 if s["decisions"] else 2 if s["word"] == "new" else 3))
        for s in ordered:
            if s["blocks"] or s["decisions"] or s["word"] == "new":
                key = "blocked" if s["blocks"] else "decision" if s["decisions"] else "new"
                detail = " · ".join([self.count("block", len(s["blocks"]))] if s["blocks"] else [])
                if s["decisions"]:
                    detail += (" · " if detail else "") + self.count("decision", len(s["decisions"]))
                priorities.append(self.note_item(self.text(key), s["title"], detail))
        asks = []
        sponsor = self.m["settings"].get("sponsor", {}).get("name", "")
        for d in self.m["decisions"]:
            actor = d.get("needed_from") or self.text("actor_unknown")
            key = "to_me" if is_po(actor, self.m["settings"]) else "to_sponsor" if actor.casefold() in {sponsor.casefold(), "the sponsor", "le sponsor"} else "ask"
            detail = actor + " · " + self.due(d.get("needed_by"), "needed_by") + " · " + self.consequence(d)
            asks.append(self.note_item(self.text(key), self.decision_title(d), detail, "ask", d["id"]))
        for block in self.m["blocks"]:
            asks.append(self.note_item(self.text("support"), self.block_title(block), self.block_meta(block) + " · " + self.text("support_hint"), "ask", block["record"]))
        proposals = [self.note_item(self.text("proposed"), self.statement_text(p), self.proposed_meta(p), identifier=p["record"]) for p in self.m["proposed"]]
        private = []
        load = self.m.get("workload")
        if load and load.get("available") and load.get("excess", 0) > 0:
            private.append(self.note_item(self.text("my_load"), self.text("load_over", days=self.number(round(load["excess"], 2))),
                                          self.text("load_limit", missing=load.get("missing_estimate", 0) + load.get("missing_due", 0))))
        private.append(self.note_item(self.text("after"), self.text("after_title"), self.text("after_body")))
        left = self.note_section("n-last", "before", "previous_agreed", previous, "no_previous") + self.note_section("n-1", "screen_one", "open_first", priorities, "no_priority")
        right = (self.note_section("n-2", "screen_two", "ask", asks, "no_ask") + self.note_section("n-3", "screen_three", "validate", proposals, "no_proposed")
                 + self.note_section("n-me", "private_only", "outside_presentation", private, "no_proposed"))
        # At least 10 pt on paper; additional content never shrinks the print below that floor.
        print_size = 13.34
        csp = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'"
        return (f'<!doctype html>\n<html lang="{self.l["language"]}" style="--notes-print-size:{print_size:.2f}px">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">\n<title>{esc(self.text("private"))} · {esc(self.m["date"])}</title>\n{self.meta()}\n<style>\n{self.css("notes.css")}\n</style>\n</head>\n<body>\n'
                f'<div class="page"><header><h1>{esc(self.text("notes_title"))}</h1><p class="private">{esc(self.text("private"))}</p>'
                f'<p class="when">{esc(self.day(self.m["date"], weekday=True, year=True))} · {esc(self.period_text(True))} · {esc(self.as_of())}</p></header>'
                f'<div class="cols"><div>{left}</div><div>{right}</div></div><footer>{esc(self.text("notes_footer"))}</footer></div>\n</body>\n</html>\n')


def replace_palette(css, palette, shared=False):
    """Organisation-owned override: exactly one declaration block, with no loads or selectors."""
    clean = re.sub(r"/\*.*?\*/", "", palette, flags=re.S).strip()
    if not re.fullmatch(r":root\s*\{[^{}<>]*\}", clean) or re.search(r"@|url\s*\(|expression\s*\(|\\", clean, re.I):
        raise WeeklyError("The weekly palette must be a single :root block without URLs or other selectors.")
    declarations = re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;{}]+);", clean, re.I)
    inner = clean[clean.index("{") + 1:clean.rindex("}")]
    residue = re.sub(r"--[a-z0-9-]+\s*:\s*[^;{}]+;", "", inner, flags=re.I).strip()
    if residue or not declarations or len({k for k, _ in declarations}) != len(declarations):
        raise WeeklyError("The weekly palette needs distinct, complete custom-property declarations.")
    original = re.search(r":root\s*\{[^{}]*\}", css)
    if not original:
        raise WeeklyError("The selected template has lost its palette block.")
    allowed = set(re.findall(r"(--[a-z0-9-]+)\s*:", original.group()))
    if shared:
        public = re.search(r":root\s*\{[^{}]*\}", (HERE / "presentation.css").read_text(encoding="utf-8"))
        approved = set(re.findall(r"(--[a-z0-9-]+)\s*:", public.group()))
    else:
        approved = allowed
    if set(k for k, _ in declarations) - approved:
        raise WeeklyError("The weekly palette names a property outside the selected template.")
    replacement = original.group()
    for name, value in declarations:
        replacement = re.sub(re.escape(name) + r"\s*:\s*[^;{}]+;", lambda _: name + ": " + value + ";", replacement)
    return css[:original.start()] + replacement + css[original.end():]
