"""select: chooses a bounded batch from matched metadata before opening message bodies. It writes
nothing.

    select mail state/mail-matches.json             a source without scoped watches
    select mail state/mail-matches.json <scope-id>  one scope of readiness refresh, from its own cutoff

Each candidate has id (native ID, or stable versioned export path), when (timestamp), and optionally
where (the exact path or native reference). It prints the batch to open and the receipt to put in
the proposal, as JSON.
"""
import os

from register import given_path, ps_json, read_json, stop, text_of
import collect
import views


def run(r):
    source, given, scope = (text_of(r.arguments[at]) if at < len(r.arguments) else '' for at in range(3))
    if not given:
        stop('select takes a source and a JSON file of matched metadata.')
    path = given_path(r.workspace, given)
    if not os.path.isfile(path):
        stop(f"The matched metadata file '{given}' is not available.")
    if scope:
        batch = collect.select_scope_batch(r, source, scope, read_json(path))
    else:
        if collect.active_scopes(views.source_readiness(), source):
            stop('This source has scoped watches; use select <source> <matches.json> <scope-id> from readiness refresh.')
        batch = collect.select_collection_batch(r, source, read_json(path))
    print(ps_json(batch, depth=10))
