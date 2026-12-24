"""Persistent source readiness. Only the register tool applies approved watch lists.

This program manages adapter proofs, review questions and selector plans, never
source reads or register records. A health check is not a search capability proof.
"""
import argparse
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import sys
import uuid


# The sources a collect reads by the watch lists. A workspace whose connections do not name the documents has them off, and is told nothing of it.
COLLECTED = ("mail", "tracker", "chat", "documents")
# The fields of a watch list, each with the sources it is searched in. A person searches no document: it would open all of their work.
FIELDS = {
    "people": (("mail", "mail_person"), ("chat", "chat_person")),
    "keywords": (("mail", "mail_keyword"), ("chat", "chat_keyword"), ("documents", "document_keyword")),
    "tracker_projects": (("tracker", "tracker_project"),),
    "tracker_tickets": (("tracker", "tracker_ticket"),),
    "tracker_queues": (("tracker", "tracker_queue"),),
    "chat_channels": (("chat", "chat_channel"),),
}


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def moment(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("A timestamp with UTC offset is required.")
    return parsed


# The on-request tools lie in the connections apart from the sources, as [{"tool": ..., "what": ...}] under this
# name: read only when the PO asks, so no program takes them for a source.
ON_REQUEST = "on_request_tools"


def sources_of(connections):
    """The connections without the on-request tools: every program that goes through the sources takes them here."""
    return {name: c for name, c in connections.items() if name.casefold() != ON_REQUEST} if isinstance(connections, dict) else connections


def key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]


def connection_id(connection):
    # Verification is evidence, not configuration. Explicit connection_revision
    # lets an adapter invalidate proofs after a tool/API change on the same URL.
    return key({k: v for k, v in connection.items() if k != "verified"})


class Readiness:
    def __init__(self, workspace, now):
        self.workspace = Path(workspace).resolve()
        self.now = now
        moment(now)
        self.path = self.workspace / "state/source-readiness.json"
        self.questions_path = self.workspace / "state/questions.json"
        self.state = read(self.path, {"format_version": 1, "connections": {}, "scopes": {}, "gaps": {}, "suggestions": {}})
        self.connections = sources_of(read(self.workspace / "connections.json", {}))
        self.subjects = {s["id"]: s for s in (read(p) for p in sorted((self.workspace / "register/subjects").glob("*.json")))
                         if s.get("status") == "active"}

    def save(self):
        write(self.path, self.state)

    def documentation(self):
        """Check declared working folders only; never scan document contents."""
        root = self.workspace
        projects = read(self.workspace / "settings.json", {}).get("project_folders") or []
        result = {}
        for subject, record in self.subjects.items():
            candidates = []
            unverified = []
            paths = []
            # A project folder the PO tied to the subject in the settings is trusted where it lies.
            for project in projects:
                if project.get("subject") == subject and project.get("folder"):
                    path = str((self.workspace / project["folder"] / "documentation").resolve())
                    if path not in paths:
                        paths.append(path)
            for link in record.get("links") or []:
                if not isinstance(link, str):
                    continue
                if "://" in link:
                    unverified.append(link)
                    continue
                path = self.workspace / link
                if not path.suffix:
                    candidates.append(path)
            for candidate in candidates:
                path = candidate.resolve()
                if path == root or not path.is_relative_to(root):
                    unverified.append(str(candidate))
                elif str(path) not in paths:
                    paths.append(str(path))
            ready = [path for path in paths if Path(path).is_dir()]
            status = "ready" if ready else "missing" if paths else "unverified" if unverified else "unmapped"
            result[subject] = {"status": status, "paths": paths, "unverified_links": unverified,
                               "detail": "Local folder existence only; document availability, versions and remote access remain separate checks."}
        return result

    def refresh(self):
        for source, connection in self.connections.items():
            identity = connection_id(connection)
            if self.state["connections"].get(source, {}).get("identity") != identity:
                self.state["connections"][source] = {"identity": identity, "configuration": {k: v for k, v in connection.items() if k != "verified"}, "capabilities": {}}
        desired = {}
        gaps = {}
        documentation = self.documentation()
        for subject, record in self.subjects.items():
            watch = record.get("watch_list") or {}
            for field, routes in FIELDS.items():
                for value in watch.get(field) or []:
                    for source, capability in routes:
                        if self.connections.get(source, {}).get("mode", "off") == "off":
                            continue
                        identity = self.state["connections"][source]["identity"]
                        sid = key([source, identity, field, value.strip().casefold()])
                        entry = desired.setdefault(sid, {"source": source, "identity": identity, "field": field,
                                                        "value": value, "capability": capability, "subjects": []})
                        if subject not in entry["subjects"]:
                            entry["subjects"].append(subject)
            if record.get("horizon") not in ("now", "next"):
                continue
            needed = []
            if not (watch.get("people") or watch.get("keywords")):
                needed.append(("scope", "Which people or keywords should be followed?",
                               "Propose the subject title as a keyword for confirmation; people remain unknown."))
            if self.connections.get("tracker", {}).get("mode", "off") != "off" and not any(watch.get(f) for f in ("tracker_projects", "tracker_tickets", "tracker_queues")):
                needed.append(("tracker", "Is a ticket, queue or tracker project known yet?",
                               "Leave the mapping unknown if no identifier is available; ask again in a week."))
            if documentation[subject]["status"] != "ready":
                needed.append(("documentation", "Where is the dedicated document workspace, and is it accessible?",
                               "Confirm an existing working folder or create one under the subject's unchanged identity; keep remote access unverified until checked."))
            for kind, question, recommended in needed:
                gid = key([subject, kind])
                old = self.state["gaps"].get(gid, {})
                gaps[gid] = old | {"about": subject, "question": f"{record['title']}: {question}",
                                  "recommended": recommended, "added": old.get("added", self.now[:10])}
        for sid, entry in desired.items():
            scope = self.state["scopes"].get(sid)
            # Re-addition also catches up: an earlier generation is not coverage
            # of the period while this entry was absent.
            if not scope or not scope.get("active"):
                scope = {"added_at": self.now, "generation": uuid.uuid4().hex,
                         "from": (moment(self.now) - timedelta(days=7)).isoformat(),
                         "cutoff": None, "cursor_ids": [], "complete": False, "items": 0}
            scope.update(entry, active=True)
            self.state["scopes"][sid] = scope
        for sid, scope in self.state["scopes"].items():
            if sid not in desired:
                scope["active"] = False
        self.state["gaps"] = gaps
        for suggestion in self.state["suggestions"].values():
            record = self.subjects.get(suggestion["about"], {})
            values = (record.get("watch_list") or {}).get(suggestion["field"]) or []
            if suggestion["value"].casefold() in [v.casefold() for v in values]:
                suggestion["status"] = "accepted"
        self.save()
        self.sync_questions()
        return self.plan()

    def sync_questions(self):
        questions = read(self.questions_path, {})
        retained = [q for q in questions.get("questions", []) if not str(q.get("readiness_id", "")).startswith("source:")]
        for gid, gap in self.state["gaps"].items():
            if gap.get("next_ask") and moment(gap["next_ask"]) > moment(self.now):
                continue
            retained.append({k: gap[k] for k in ("about", "question", "recommended", "added")} | {"readiness_id": "source:" + gid})
        for sid, suggestion in self.state["suggestions"].items():
            record = self.subjects.get(suggestion["about"], {})
            if suggestion["status"] != "proposed" or record.get("horizon") not in ("now", "next"):
                continue
            effect = " This permits reading this person's exchanged mail and full one-to-one chat conversation within the bounded collection interval." if suggestion["field"] == "people" else ""
            retained.append({"about": suggestion["about"], "question": f"Follow {suggestion['field']} entry '{suggestion['value']}', seen at {suggestion['source']['where']}?{effect}",
                             "recommended": "Confirm this exact watch-list addition, or reject it.", "added": suggestion["added"],
                             "readiness_id": "source:" + sid})
        questions["questions"] = retained
        if questions != read(self.questions_path, {}):
            write(self.questions_path, questions)

    def capability(self, proof):
        source, capability = proof["source"], proof["capability"]
        known = {c for routes in FIELDS.values() for s, c in routes if s == source}
        if source == "tracker":
            known.add("tracker_updates")
        connection = self.state["connections"].get(source, {})
        if capability not in known or proof.get("identity") != connection.get("identity"):
            raise ValueError("Unknown search or stale connection proof; use the current plan identity.")
        if proof.get("status") not in ("supported", "unsupported", "unavailable") or not proof.get("evidence"):
            raise ValueError("State the tested search result and actual evidence.")
        if moment(proof["tested_at"]) > moment(self.now):
            raise ValueError("Capability evidence is in the future.")
        if proof["status"] == "supported" and (proof.get("bounded") is not True or
                (capability in ("chat_keyword", "document_keyword") and proof.get("matched_only") is not True)):
            raise ValueError("A supported search must be bounded; a keyword search of the chat or of the documents must show what matches only (matched_only).")
        connection["capabilities"][capability] = proof
        self.save()
        return self.plan()

    def suggest(self, suggestions):
        incoming = {}
        for suggestion in suggestions:
            subject, field, value = suggestion["about"], suggestion["field"], suggestion["value"].strip()
            evidence = suggestion.get("source", {})
            if subject not in self.subjects or field not in FIELDS or not value or not evidence.get("where") or not evidence.get("read_on") or not suggestion.get("reason"):
                raise ValueError("Suggestions need an active subject, watch field, value, reason and permitted source provenance.")
            sid = key([subject, field, value.casefold()])
            if sid not in self.state["suggestions"]:
                incoming[sid] = suggestion | {"value": value, "added": self.now[:10], "status": "proposed"}
        self.state["suggestions"].update(incoming)
        self.save()
        return self.refresh()

    def defer(self, identifier):
        identifier = identifier.removeprefix("source:")
        if identifier not in self.state["gaps"]:
            raise ValueError("Defer a current source-gap question by its readiness_id.")
        self.state["gaps"][identifier]["next_ask"] = (moment(self.now) + timedelta(days=7)).isoformat()
        self.save()
        self.sync_questions()
        return self.plan()

    def reject(self, identifier):
        identifier = identifier.removeprefix("source:")
        if identifier not in self.state["suggestions"]:
            raise ValueError("Reject a current watch suggestion by its readiness_id.")
        self.state["suggestions"][identifier]["status"] = "rejected"
        self.save()
        self.sync_questions()
        return self.plan()

    def plan(self):
        scopes = []
        for sid, scope in self.state["scopes"].items():
            if not scope.get("active"):
                continue
            proofs = self.state["connections"][scope["source"]]["capabilities"]
            required = [scope["capability"]] + (["tracker_updates"] if scope["source"] == "tracker" else [])
            # A folder of exported files is searched by the kit itself, matched files only: nothing to prove.
            if self.connections.get(scope["source"], {}).get("mode") == "folder":
                required = []
            statuses = [proofs.get(c, {}).get("status", "untested") for c in required]
            scopes.append(scope | {"id": sid, "status": "ready" if all(s == "supported" for s in statuses) else "skipped",
                                   "required_probes": required, "probe_statuses": statuses,
                                   "query_from": scope.get("cutoff") or scope["from"], "query_through": self.now})
        probes = []
        for scope in scopes:
            for capability in scope["required_probes"]:
                proof = self.state["connections"][scope["source"]]["capabilities"].get(capability)
                retry = proof and proof.get("status") == "unavailable" and proof.get("tested_at", "")[:10] < self.now[:10]
                if not proof or retry:
                    item = {"source": scope["source"], "capability": capability, "identity": scope["identity"],
                            "scope": {"field": scope["field"], "value": scope["value"]}}
                    if not any(p["source"] == item["source"] and p["capability"] == capability for p in probes):
                        probes.append(item)
        return {"connections": self.state["connections"], "scopes": scopes, "probes_needed": probes,
                "questions": [q for q in read(self.questions_path, {}).get("questions", []) if q.get("readiness_id")],
                "suggestions": self.state["suggestions"], "documentation": self.documentation()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--now", required=True)
    parser.add_argument("command", choices=["refresh", "capability", "suggest", "defer", "reject"])
    parser.add_argument("value", nargs="?")
    args = parser.parse_args()
    service = Readiness(args.workspace, args.now)
    service.refresh()
    if args.command == "refresh":
        result = service.plan()
    elif args.command in ("capability", "suggest"):
        result = getattr(service, args.command)(read(Path(args.value)))
    else:
        result = getattr(service, args.command)(args.value)
    # The register tool reads what it prints as UTF-8, whatever the console's code page.
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(str(error))
