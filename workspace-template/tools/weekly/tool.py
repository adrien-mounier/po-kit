"""Local weekly command. Freeze inputs, verify, render and retain agreed work; never send."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from weekly.model import WeeklyError, build, iso, stages
from weekly.render import Renderer


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise WeeklyError(f"Duplicate JSON key: {key}.")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(WeeklyError(f"Invalid JSON number: {value}.")))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".weekly-", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class PageAudit(HTMLParser):
    """Check the self-contained document contract, including the exact generator metadata."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.links, self.scripts, self.styles = {}, [], [], []
        self.capture = None

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        if tag == "meta" and attrs.get("name", "").startswith("po-"):
            key = attrs["name"][3:]
            if key in self.meta:
                raise WeeklyError(f"Duplicate page metadata: {key}.")
            self.meta[key] = attrs.get("content", "")
        for attribute in ("href", "src", "action"):
            if attribute in attrs:
                target = attrs[attribute]
                if not (target.startswith("#") or target.startswith("data:")):
                    raise WeeklyError(f"External/local file load or link in a weekly page: {target!r}.")
                self.links.append(target)
        if any(k.lower().startswith("on") for k in attrs):
            raise WeeklyError("An inline event handler was injected into a weekly page.")
        if tag in {"script", "style"}:
            self.capture = tag
            (self.scripts if tag == "script" else self.styles).append("")

    def handle_data(self, data):
        if self.capture:
            values = self.scripts if self.capture == "script" else self.styles
            values[-1] += data

    def handle_endtag(self, tag):
        if tag == self.capture:
            self.capture = None


def audit_page(data, preparation, private=False):
    if data.startswith(b"\xef\xbb\xbf"):
        raise WeeklyError("The weekly page has a UTF-8 byte order mark.")
    text = data.decode("utf-8", errors="strict")
    audit = PageAudit()
    audit.feed(text)
    expected = {"run": preparation["run"], "date": preparation["date"], "period-from": preparation["period"]["from"],
                "period-until": preparation["period"]["until"], "register": preparation["register_revision"],
                "stamp": preparation["stamp"], "source-as-of": preparation["now"]}
    if audit.meta != expected:
        raise WeeklyError("The page no longer carries the exact preparation stamp and period.")
    if any(re.search(r"@import|url\s*\(\s*(?!['\"]?data:)", css, re.I) for css in audit.styles):
        raise WeeklyError("The weekly styles load an external resource.")
    expected_script = "\n" + (Path(__file__).parent / "navigation.js").read_text(encoding="utf-8").strip() + "\n"
    approved_hash = preparation.get("navigation_hash", digest(expected_script.encode("utf-8")))
    if (private and audit.scripts) or (not private and (len(audit.scripts) != 1 or digest(audit.scripts[0].encode("utf-8")) != approved_hash)):
        raise WeeklyError("The page contains a script other than the reviewed navigation.")
    if not private and re.search(r"notes\.html|weekly\.json|weekly-preparations", " ".join(audit.links), re.I):
        raise WeeklyError("The public presentation links to private working material.")
    return audit


class Weekly:
    def __init__(self, workspace):
        self.root = Path(workspace).resolve()
        if not (self.root / "register").is_dir() or not (self.root / ".git").exists():
            raise WeeklyError("Weekly must run in the configured, versioned PO workspace.")

    def local(self, relative):
        target = (self.root / relative).resolve()
        if target == self.root or not target.is_relative_to(self.root):
            raise WeeklyError("Weekly path leaves the configured workspace.")
        return target

    def git(self, *arguments):
        result = subprocess.run(["git", "-C", str(self.root), *arguments], capture_output=True, encoding="utf-8", errors="strict")
        if result.returncode:
            raise WeeklyError("Cannot read the committed register: " + result.stderr.strip())
        return result.stdout.strip()

    def revision(self):
        if self.git("status", "--porcelain", "--", "register"):
            raise WeeklyError("Commit the register before preparing or writing a weekly.")
        return self.git("rev-parse", "HEAD:register")

    def files(self):
        paths = list(self.local("register").rglob("*.json"))
        paths += [self.local(p) for p in ("settings.json", "connections.json", "state/calendar.json", "state/last-collect.json", "state/free-time.json", "templates/weekly-palette.css")]
        paths += [p for p in Path(__file__).parent.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
        return sorted(paths, key=str)

    def fingerprint(self):
        return digest(json_bytes({str(p.relative_to(self.root)) if p.is_relative_to(self.root) else "generator/" + str(p.relative_to(Path(__file__).parent)):
                                  digest(p.read_bytes()) if p.exists() else None for p in self.files()}))

    def live_context(self):
        return {"register": self.revision(), "settings": digest(self.local("settings.json").read_bytes())}

    def preparation(self, run):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-f0-9]{16}", run or ""):
            raise WeeklyError("A run identifier from weekly prepare is required.")
        prep = read_json(self.local(f"state/weekly-preparations/{run}.json"))
        if prep.get("run") != run:
            raise WeeklyError("Preparation identity has changed.")
        self.verify_preparation(prep)
        return prep

    def verify_preparation(self, prep):
        stable = {k: v for k, v in prep.items() if k not in {"run", "preparation_hash"}}
        calculated = digest(json_bytes(stable))
        if prep.get("preparation_hash") != calculated or prep.get("run") != prep["date"] + "-" + calculated[:16]:
            raise WeeklyError("The preparation was changed; prepare a new run instead of editing it.")

    def previous(self, today):
        folder = self.local("state/weekly-history")
        candidates = sorted(p for p in folder.glob("????-??-??.json") if p.stem < today) if folder.exists() else []
        if not candidates:
            return None
        previous = read_json(candidates[-1])
        # A complete bundle is the durable receipt; an interrupted history write cannot count.
        folders = [self.local(f"views/weekly/{previous['date']}")]
        archives = self.local("state/weekly-archives")
        if archives.exists():
            folders += sorted(archives.glob(previous['date'] + "-*"), reverse=True)
        for folder in folders:
            if not (folder / "manifest.json").exists():
                continue
            manifest = read_json(folder / "manifest.json")
            if not manifest.get("complete") or manifest.get("history_hash") != digest(json_bytes(previous)):
                continue
            if manifest.get("run") != previous.get("run") or manifest.get("date") != previous.get("date"):
                continue
            prep = self.preparation(manifest["run"])
            for filename, private in (("presentation.html", False), ("notes.html", True)):
                data = (folder / filename).read_bytes()
                if manifest["files"].get(filename) != digest(data):
                    raise WeeklyError("The earlier completed weekly's archived page changed.")
                audit_page(data, prep, private=private)
            # Outcomes come from the tool-owned agreed-plan receipt, not old synthesis prose.
            return previous
        raise WeeklyError("Previous weekly history has no matching complete bundle; restore its receipt.")

    def prepare(self, context, since):
        today = context["date"]
        if iso(since) >= iso(today):
            raise WeeklyError("The weekly period starts before today.")
        settings = read_json(self.local("settings.json"))
        stages(settings)
        revision = self.revision()
        if context["register_revision"] != revision[:12]:
            raise WeeklyError("The context and the committed export name different register trees.")
        moment = datetime.fromisoformat(context["now"])
        if moment.date().isoformat() != today or moment.tzinfo is None:
            raise WeeklyError("The preparation needs the workspace-local current timestamp, with its offset.")
        records = [read_json(p) for p in sorted(self.local("register").rglob("*.json"))]
        if len({r["id"] for r in records}) != len(records):
            raise WeeklyError("Register identifiers are not unique.")
        export = context["export"].replace("\r\n", "\n").rstrip() + "\n"
        stamp = context["stamp"].replace("\r\n", "\n").rstrip()
        portfolio = context["portfolio"].replace("\r\n", "\n").rstrip()
        if stamp not in export or portfolio not in export:
            raise WeeklyError("The stamp or portfolio differs from the original export.")
        prep = {"version": 1, "date": today, "now": context["now"], "period": {"from": since, "until": today},
                "register_revision": revision[:12], "live_context": self.live_context(), "fingerprint": self.fingerprint(),
                "settings": settings, "records": records, "portfolio_order": context["portfolio_order"],
                "export": export, "stamp": stamp, "portfolio": portfolio, "coverage": context.get("coverage", []),
                "last_collect": context.get("last_collect"), "calendar_milestones": context.get("calendar_milestones", []),
                "workload": context.get("workload"), "previous": self.previous(today),
                "navigation_hash": digest(("\n" + (Path(__file__).parent / "navigation.js").read_text(encoding="utf-8").strip() + "\n").encode("utf-8"))}
        calculated = digest(json_bytes(prep))
        prep.update(run=today + "-" + calculated[:16], preparation_hash=calculated)
        atomic(self.local(f"state/weekly-preparations/{prep['run']}.json"), json_bytes(prep))
        atomic(self.local(f"state/weekly-preparations/{prep['run']}.md"), export.encode("utf-8"))
        return {"run": prep["run"], "date": today, "period": prep["period"], "preparation": f"state/weekly-preparations/{prep['run']}.json",
                "export": f"state/weekly-preparations/{prep['run']}.md", "input": "state/weekly.json"}

    def invalidate(self, date, reason):
        iso(date)
        current = self.local(f"views/weekly/{date}")
        if current.exists():
            if not current.is_dir():
                raise WeeklyError("The current weekly path is not a tool-owned directory.")
            # Preserve every byte, including an incomplete or externally edited bundle, for recovery.
            archive = self.local("state/weekly-archives")
            archive.mkdir(parents=True, exist_ok=True)
            target = archive / (date + "-" + datetime.now().strftime("%Y%m%dT%H%M%S%f"))
            shutil.move(str(current), str(target))
        atomic(self.local(f"state/weekly-failures/{date}.json"), json_bytes({"date": date, "reason": str(reason), "current": False}))

    def synthesis(self, prep):
        path = self.local(f"views/weekly/{prep['date']}.md")
        text = path.read_text(encoding="utf-8", errors="strict").replace("\r\n", "\n")
        if text.startswith("\ufeff"):
            raise WeeklyError("The synthesis has a UTF-8 byte order mark.")
        if prep["stamp"] not in text or prep["portfolio"] not in text:
            raise WeeklyError("Copy the original export stamp and portfolio unchanged into the synthesis.")
        headings = read_json(Path(__file__).parent / "synthesis-headings.json")[prep["settings"]["languages"]["sponsor"]]
        if re.findall(r"^# (.+)$", text, re.M) != headings:
            raise WeeklyError("Keep the original seven synthesis headings in their original order.")
        return path, text

    def write(self, payload, date):
        try:
            prep = self.preparation(payload.get("run"))
            if prep["date"] != date:
                raise WeeklyError("Weekly input is for another date.")
            if prep["fingerprint"] != self.fingerprint() or prep["live_context"] != self.live_context():
                raise WeeklyError("Register, settings or source snapshots changed after export; prepare again.")
            path, synthesis = self.synthesis(prep)
            model = build(prep, payload)
            capacity = model["capacity"]
            if "text" in capacity:
                if capacity["text"] not in synthesis:
                    raise WeeklyError("The synthesis and presentation need the same exact PO capacity sentence.")
            else:
                empty = "Le PO n'a rien indiqué sur la capacité de l'équipe." if prep["settings"]["languages"]["sponsor"] == "fr" else "The PO provided no statement on team capacity."
                if empty not in synthesis:
                    raise WeeklyError("Keep the original synthesis's no-capacity statement when the PO gave none.")
            # Cited outcomes still resolve in the frozen register, including a normal replacement.
            if any(not outcome["known"] for outcome in model["outcomes"]):
                raise WeeklyError("An earlier agreed commitment is missing or has no current replacement.")
            palette = self.local("templates/weekly-palette.css")
            renderer = Renderer(model, palette.read_text(encoding="utf-8-sig") if palette.exists() else None)
            public = renderer.public().encode("utf-8")
            private = renderer.notes().encode("utf-8")
            audit_page(public, prep)
            audit_page(private, prep, private=True)
            history = {"version": 1, "date": date, "run": prep["run"], "agreed": [
                {"record": r["id"], "subject": r["subject"], "title": r["title"], "due": r["due_date"]} for r in model["agreed"]]}
            manifest = {"version": 1, "complete": True, "date": date, "run": prep["run"], "period": prep["period"],
                        "register_revision": prep["register_revision"], "live_context": prep["live_context"],
                        "preparation_hash": prep["preparation_hash"], "source_as_of": prep["now"],
                        "files": {"presentation.html": digest(public), "notes.html": digest(private), "../" + date + ".md": digest(path.read_bytes())},
                        "history_hash": digest(json_bytes(history))}
            folder = self.local(f"views/weekly/{date}")
            # Quarantine a previous same-day bundle before writing. Manifest is the last commit marker.
            if folder.exists():
                self.invalidate(date, "Same-day regeneration; replaced only after verification.")
            atomic(folder / "presentation.html", public)
            atomic(folder / "notes.html", private)
            atomic(self.local(f"state/weekly-history/{date}.json"), json_bytes(history))
            atomic(folder / "manifest.json", json_bytes(manifest))
            failure = self.local(f"state/weekly-failures/{date}.json")
            if failure.exists():
                failure.unlink()
            return {"verified": True, "date": date, "run": prep["run"], "presentation": f"views/weekly/{date}/presentation.html",
                    "notes": f"views/weekly/{date}/notes.html", "synthesis": f"views/weekly/{date}.md"}
        except Exception as error:
            self.invalidate(date, str(error))
            raise

    def verify(self, date, current=True):
        iso(date)
        folder = self.local(f"views/weekly/{date}")
        manifest = read_json(folder / "manifest.json")
        prep = self.preparation(manifest["run"])
        if not manifest.get("complete") or manifest["date"] != date or prep["date"] != date:
            raise WeeklyError("This weekly has no complete receipt for the requested date.")
        if manifest["preparation_hash"] != prep["preparation_hash"] or manifest["period"] != prep["period"]:
            raise WeeklyError("The weekly receipt no longer matches its preparation.")
        if current and manifest["live_context"] != self.live_context():
            raise WeeklyError("This weekly uses an earlier register/settings state. Regenerate it before the meeting.")
        expected_paths = {"presentation.html", "notes.html", "../" + date + ".md"}
        if set(manifest["files"]) != expected_paths:
            raise WeeklyError("The weekly receipt does not list the three required artifacts.")
        for name, expected in manifest["files"].items():
            artifact = (folder / name).resolve()
            if not artifact.is_relative_to(self.local("views/weekly")) or digest(artifact.read_bytes()) != expected:
                raise WeeklyError(f"The weekly artifact was changed or is missing: {name}.")
        audit_page((folder / "presentation.html").read_bytes(), prep)
        audit_page((folder / "notes.html").read_bytes(), prep, private=True)
        history = read_json(self.local(f"state/weekly-history/{date}.json"))
        if manifest["history_hash"] != digest(json_bytes(history)):
            raise WeeklyError("The persisted agreed-plan history has changed.")
        return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--context", required=True, type=Path)
    prepare.add_argument("--since", required=True)
    write = commands.add_parser("write")
    write.add_argument("--date", required=True)
    write.add_argument("--input", type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("date")
    verify.add_argument("--historical", action="store_true")
    invalidate = commands.add_parser("invalidate")
    invalidate.add_argument("date")
    invalidate.add_argument("reason")
    args = parser.parse_args()
    kit = Weekly(args.workspace)
    try:
        if args.action == "prepare":
            result = kit.prepare(read_json(args.context), args.since)
        elif args.action == "write":
            try:
                payload = read_json(args.input or kit.local("state/weekly.json"))
            except Exception as error:
                kit.invalidate(args.date, str(error))
                raise
            result = kit.write(payload, args.date)
        elif args.action == "verify":
            result = kit.verify(args.date, current=not args.historical)
            result = {"verified": True, "date": result["date"], "run": result["run"], "historical": args.historical}
        else:
            kit.invalidate(args.date, args.reason)
            result = {"date": args.date, "current": False}
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (WeeklyError, ValueError, KeyError, TypeError, OSError) as error:
        print("Weekly not verified: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
