---
name: po-kit-rank-projects
description: Rank the PO's projects by value, ease and risk - propose the scores that lack, each with its reason, for the PO to accept, then give the ranked list. Use when the PO says "rank my projects", asks which project to do first or for the ranked portfolio, or wants one scored, or in French "classe mes projets".
---

Before this routine, read [workspace resolution](../po-kit-workspace-resolution.md), resolve the declared PO workspace and read its local context. All paths below are relative to that workspace.

# Rank the projects

1. **The scores.** For each active project that lacks some, or the one the PO names, propose them as "Scores" and "The mark" in step 2 of [the record of a project](../po-kit-project-record.md) say, then follow its steps 3 and 4. They are recorded only on the PO's yes. When every project has its scores, go on.
2. **The list.** Run the register tool's `view ranking` (`view ranking client <client>` for one client). It writes `views/ranking.md`.
3. **Your answer**: the projects in that order, one line each with their value, ease and risk, why the first comes first, those not scored, and where the list is. The PO decides: you change no horizon from it.

Done when the PO has the list, and knows which scores still wait for them.
