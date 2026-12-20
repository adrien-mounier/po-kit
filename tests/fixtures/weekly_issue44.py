"""Fictional, internally consistent issue-44 data. Never read the operational register."""
from copy import deepcopy
from datetime import date, timedelta

STAGES = ["Cadrage", "Conception", "Développement", "Tests", "Pilote", "Mise en service"]
IDS = ["a-onboarding-mobile", "b-credit-memo", "c-card-disputes", "d-branch-search", "e-adviser-assistant", "f-quality-dashboard"]
NAMES = ["Onboarding mobile", "Mémo de crédit", "Litiges carte", "Recherche d'agence", "Assistant conseiller", "Tableau de bord qualité"]
CHANGES = ["Le scan de pièce d'identité est livré en recette", "Périmètre du pilote arrêté : deux équipes crédit",
           "Demande reçue, fiche d'entrée rédigée", "Maquettes en cours de validation", "Revue sécurité reportée au 4 décembre", ""]
NEXT = ["Validation du parcours mobile", "Ouvrir le pilote aux deux équipes crédit", "Revue d'entrée", "Validation des maquettes", "Revue sécurité", ""]
MEMO_LINES = [CHANGES[1], "Deux équipes crédit retenues pour le pilote", "Jeu de test porté à trente mémos", "Taux de relecture mesuré sur le jeu d'essai",
              "Compte rendu de cadrage relu", "Dossier de préparation du pilote ouvert", "Note pour le comité de pilotage préparée"]


def record(record_type, identifier, title, **fields):
    values = {"id": identifier, "type": record_type, "title": title, "status": "active" if record_type == "subject" else "open",
              "date_recorded": "2026-11-01", "date_updated": "2026-11-13", "evidence_level": "fact",
              "source": {"where": "fictional weekly fixture", "read_on": "2026-11-23"}, "history": []}
    if record_type in {"commitment", "decision", "risk"}:
        values["date_of_fact"] = "2026-11-13"
    values.update(fields)
    for item in values.get("history", []):
        item.setdefault("source", {"where": "fictional weekly fixture"}).setdefault("read_on", item["date"])
    return values


def fixture():
    settings = {"validation_mode": "interpreted", "languages": {"default": "fr", "sponsor": "fr"},
                "timezone": "SE Asia Standard Time", "banks": ["Harbour Bank", "North Bank"],
                "stages": [{"name": name} for name in STAGES], "gates": [], "objectives": [],
                "working_hours": [{"from": "09:00", "to": "18:00"}], "sponsor": {"name": "Sponsor", "email": ""}}
    subjects = []
    for i, identifier in enumerate(IDS):
        count = [3, 4, 0, 1, 2, 5][i]
        values = dict(kind="product", horizon="now" if i < 2 else "next", clearance="none",
                      banks=settings["banks"] if i in {0, 3} else ["Harbour Bank" if i in {1, 4} else "North Bank"],
                      passed_stages=STAGES[:count], current_stage=STAGES[count], next_step=NEXT[i],
                      notes="\n".join(MEMO_LINES) if i == 1 else CHANGES[i],
                      next_date=["2026-11-27", "2026-12-01", "2026-11-26", "2026-12-02", "2026-12-04", None][i],
                      next_date_confirmed=True)
        if i == 2:
            values.update(date_recorded="2026-11-18", date_updated="2026-11-18")
        elif i != 5:
            values["date_updated"] = "2026-11-20"
        if i in {0, 1}:
            values["history"] = [{"date": "2026-11-20", "field": "passed_stages", "previous": STAGES[:count - 1], "new": STAGES[:count], "source": {"where": "fictional weekly fixture"}}]
        elif i == 4:
            values["history"] = [{"date": "2026-11-21", "field": "next_date", "previous": "2026-11-27", "new": "2026-12-04", "source": {"where": "fictional weekly fixture"}}]
        if i == 3:
            values.update(evidence_level="reported", source={"where": "le tech lead", "read_on": "2026-11-20"})
        if i == 1:
            values["expected_gain"] = "Un mémo rédigé en une heure, contre trois aujourd'hui."
        elif i == 3:
            values["expected_gain"] = "Un parcours de recherche prêt pour la revue avec les agences."
        subjects.append(record("subject", identifier, NAMES[i], **values))
    subjects += [record("subject", "later-" + str(i), title, kind="product", horizon="later", clearance="none", banks=[])
                 for i, title in enumerate(["Assistant RH", "Recherche documentaire", "Synthèse des courriers"], 1)]
    subjects += [record("subject", "closed-subject", "Sujet clos", kind="product", horizon="now", status="closed", banks=[])]
    work = [
        record("commitment", "C-2026-001", CHANGES[0], subject=IDS[0], status="done", owner="Le tech lead", due_date="2026-11-20", date_of_fact="2026-11-20", date_updated="2026-11-20",
               history=[{"date": "2026-11-20", "field": "status", "previous": "open", "new": "done", "source": {"where": "fictional weekly fixture"}}]),
        record("commitment", "C-2026-002", CHANGES[1], subject=IDS[1], status="done", owner="Le responsable crédit", due_date="2026-11-20", date_of_fact="2026-11-20", date_updated="2026-11-20",
               history=[{"date": "2026-11-20", "field": "status", "previous": "open", "new": "done", "source": {"where": "fictional weekly fixture"}}]),
        record("commitment", "C-2026-006", "Revue sécurité", subject=IDS[1], owner="L'architecte", due_date="2026-11-20"),
        record("commitment", "C-2026-007", "Jeu d'essai incomplet", subject=IDS[1], owner="Le tech lead", due_date="2026-12-05", notes="Le jeu d'essai ne couvre pas encore les cas rejetés", date_updated="2026-11-21"),
        record("commitment", "C-2026-008", "Estimation du coût d'hébergement", subject=IDS[1], owner="L'architecte", due_date="2026-11-27"),
        record("commitment", "C-2026-009", "Formation des deux équipes crédit", subject=IDS[1], owner="Le responsable crédit", due_date="2026-12-02"),
        record("commitment", "C-2026-010", "Note de cadrage pour le comité de pilotage", subject=IDS[1], owner="the PO", due_date="2026-11-30", estimated_effort=15),
        record("commitment", "C-2026-011", "Validation du parcours mobile", subject=IDS[0], owner="Le responsable mobile", due_date="2026-11-27"),
        record("commitment", "C-2026-012", "Revue d'entrée", subject=IDS[2], owner="the PO", due_date="2026-11-26", estimated_effort=0.5, date_recorded="2026-11-18", date_updated="2026-11-18"),
        record("commitment", "C-2026-013", "Revue sécurité", subject=IDS[4], owner="L'architecte", due_date="2026-12-04", date_updated="2026-11-21",
               history=[{"date": "2026-11-21", "field": "due_date", "previous": "2026-11-27", "new": "2026-12-04", "source": {"where": "fictional weekly fixture"}}]),
    ]
    results = {"C-2026-008": "Coût mensuel du pilote estimé.",
               "C-2026-010": "Une note de cadrage relue pour le comité de pilotage.",
               "C-2026-011": "Un parcours mobile validé pour le test en agence.",
               "C-2026-012": "Périmètre de la demande clarifié pour le cadrage."}
    for r in work:
        if r["id"] in results:
            r["notes"] = results[r["id"]]
    decisions = [
        record("decision", "D-2026-007", "Valider le classement AI Act du mémo de crédit", subject=IDS[1], status="pending", needed_by="2026-11-28", needed_from="Le sponsor", notes="Le pilote n'ouvre pas aux équipes sans décision"),
        record("decision", "D-2026-005", "Retenir l'hébergement : sur site ou cloud du groupe", subject=IDS[1], status="pending", needed_from="L'architecte", notes="Le coût du pilote reste inconnu sans décision"),
        record("decision", "D-2026-008", "Arbitrer la priorité entre Litiges carte et Assistant conseiller", subject=IDS[2], status="pending", needed_from="Le sponsor", notes="Les deux sujets se partagent la même équipe en décembre"),
    ]
    benefits = [
        record("benefit", "B-2026-002", "Parcours menés à terme", subject=IDS[0], metric="Parcours menés à terme", unit="%", baseline=65, target=90, current_value=72, measured_on="2026-11-20", date_updated="2026-11-20"),
        record("benefit", "B-2026-004", "Mémos relus sans correction", subject=IDS[1], metric="Mémos relus sans correction", unit="%", baseline=40, target=80, current_value=55, measured_on="2026-11-20", date_updated="2026-11-20"),
        record("benefit", "B-2026-003", "Temps de rédaction d'un mémo", subject=IDS[1], metric="Temps de rédaction d'un mémo", unit="heures", baseline=3, target=1),
        record("benefit", "B-2026-006", "Rapports produits à temps", subject=IDS[5], metric="Rapports produits à temps", unit="%", baseline=70, target=95, current_value=88, measured_on="2026-11-13"),
    ]
    payload = {"run": "demo", "subjects": {}, "proposed": [{"record": IDS[1], "field": "next_step"}, {"record": IDS[3], "field": "next_step"}],
               "capacity": {"text": "Un développeur absent jeudi et vendredi ; pas de nouvelle livraison engagée cette semaine."}, "other_points": [],
               "decisions": {r["id"]: {"consequence": {"record": r["id"], "field": "notes"}} for r in decisions},
               "plan_results": {**{key: {"record": key, "field": "notes"} for key in results},
                                **{key: {"record": key, "field": "expected_gain"} for key in (IDS[1], IDS[3])}}}
    for i, identifier in enumerate(IDS):
        payload["subjects"][identifier] = {"this_week": [], "next": [], "blocking": []}
        if i != 5:
            payload["subjects"][identifier]["changed"] = {"record": identifier, "field": "notes", "quote": CHANGES[i]}
            payload["subjects"][identifier]["this_week"] = [{"record": identifier, "field": "notes", "quote": text} for text in (MEMO_LINES if i == 1 else [CHANGES[i]])]
            payload["subjects"][identifier]["next"] = [{"record": identifier, "field": "next_step"}]
    payload["subjects"][IDS[1]]["blocking"] = [{"record": "C-2026-007", "field": "notes"}]
    return settings, subjects + work + decisions + benefits, payload


def preparation():
    settings, records, payload = fixture()
    previous = {"date": "2026-11-17", "agreed": [{"record": identifier, "subject": subject, "title": title, "due": "2026-11-20"}
        for identifier, subject, title in [("C-2026-001", IDS[0], CHANGES[0]), ("C-2026-002", IDS[1], CHANGES[1]), ("C-2026-006", IDS[1], "Revue sécurité")]]}
    prep = {"run": "demo", "date": "2026-11-24", "now": "2026-11-24T09:00:00+07:00", "period": {"from": "2026-11-17", "until": "2026-11-24"},
            "settings": settings, "records": records, "portfolio_order": [r["id"] for r in records if r["type"] == "subject" and r["status"] == "active"],
            "previous": previous, "register_revision": "0123456789ab", "stamp": "> Fixture stamp", "coverage": [], "last_collect": None,
            "calendar_milestones": [], "workload": {"available": True, "excess": 8.5, "missing_estimate": 0, "missing_due": 0}}
    return prep, payload


def case(name):
    prep, payload = preparation()
    if name in {"quiet", "empty"}:
        prep["previous"] = None
        for r in prep["records"]:
            r.update(date_recorded="2026-11-01", date_updated="2026-11-13", history=[])
            if r["type"] in {"commitment", "decision", "risk"}:
                r["date_of_fact"] = "2026-11-13"
            if r.get("due_date"):
                r["due_date"] = "2026-12-04"
        payload.update(subjects={}, proposed=[], decisions={}, plan_results={}, capacity={"none": True}, other_points=[])
        if name == "empty":
            for r in prep["records"]:
                if r["type"] == "subject":
                    r.pop("next_date", None)
                elif r["type"] == "benefit":
                    r["status"] = "dropped"
                elif r["type"] == "decision":
                    r.update(status="taken", decided_by="fixture PO")
                else:
                    r["status"] = "done"
    elif name in {"overflow", "heavy"}:
        for i in range(7, 13):
            identifier = f"g-volume-{i:02}"
            source = record("subject", identifier, f"Sujet de volume {i}", kind="product", horizon="next", clearance="none", banks=[], notes=f"Fiche {i} enregistrée", next_step="Clarifier le périmètre", passed_stages=[], current_stage=STAGES[0], date_recorded="2026-11-19", date_updated="2026-11-19")
            prep["records"].append(source)
            prep["portfolio_order"].append(identifier)
            payload["subjects"][identifier] = {"changed": {"record": identifier, "field": "notes"}, "this_week": [], "next": [], "blocking": []}
        if name == "heavy":
            lines = [f"Point de suivi détaillé {i} consigné dans le registre" for i in range(1, 26)]
            memo = next(r for r in prep["records"] if r["id"] == IDS[1])
            memo["notes"] += "\n" + "\n".join(lines)
            payload["subjects"][IDS[1]]["this_week"] += [{"record": IDS[1], "field": "notes", "quote": line} for line in lines]
    elif name == "gaps":
        prep["settings"].pop("stages")
        for r in prep["records"]:
            if r["type"] == "benefit":
                for field in ("baseline", "target", "current_value", "measured_on"):
                    r.pop(field, None)
        next(r for r in prep["records"] if r["id"] == IDS[0]).update(next_date="2026-11-25", next_date_confirmed=False)
    elif name == "english":
        prep["settings"]["languages"] = {"default": "en", "sponsor": "en"}
        prep["settings"]["stages"] = [{"name": name, "weight": 1} for name in ["Scoping", "Design", "Development", "Testing", "Pilot", "Live service"]]
        for r in prep["records"]:
            if r["type"] == "subject":
                count = len(r.get("passed_stages", []))
                r["passed_stages"] = [s["name"] for s in prep["settings"]["stages"][:count]]
                r["current_stage"] = prep["settings"]["stages"][count]["name"]
        payload["capacity"] = {"text": "One developer is away on Thursday and Friday; no new delivery committed this week."}
    else:
        raise ValueError(name)
    return prep, payload
