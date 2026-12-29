"""selectbatch: selects every scope a daily review enumerated in one call, with one cap per source.
It writes no register, proposal, source cursor or message body.

    selectbatch <manifest> -Now <the review's preparation cutoff>

The manifest names the review's preparation and cutoff, and one batch per scope: its source, its
scope and generation, whether its enumeration is complete with the detail of its paging, and the
file of what its search matched (metadata). A scope reached once its source's cap is spent is
deferred, with no receipt.
"""
import os

from register import assign, differs, each, field, given_path, hashtable_key, holds, matches, piped, ps_json, read_json, stop, text_of, trim, truthy
from source_readiness import COLLECTED
import collect
import views


def next_step(r, cutoff, selected):
    """What the agent does with the selection, up to the record. Without it one opened the mail, spoke of its promise and recorded none (#170)."""
    pending = r.workspace / 'state' / 'proposal.json'
    try:
        waiting = len(each(field(read_json(pending), 'operations'))) if pending.exists() else 0
    except ValueError as error:
        stop(f'state/proposal.json cannot be read, and may hold lines that wait for the PO: correct it first. {error}')
    return ''.join((
        'Nothing is collected yet. Before you ask the PO anything: ',
        'open each selected item once; ' if selected else '',
        f'state/proposal.json holds {waiting} line(s) that wait for the PO: keep every one, in its order, as the first operations of the proposal '
        'you write, each as it is but with "interpreted": true, with the "messages" they rest on, or it is lost; ' if waiting else '',
        f'write state/proposal.json as step 5 of po-kit-collect.md shows, with "collected_at" "{cutoff}", each scope_read below unchanged in '
        '"scope_reads", but that of a scope whose items you could not open, none of these sources in "sources_read", ',
        f'one operation for each fact {"a selected item or " if selected else ""}a note of the inbox establishes',
        ' and no waiting line holds' if waiting else '', ' (a promise is a commitment, by whoever made it)',
        ', and each selected item that led to something, once, in "messages"; step 4 of po-kit-collect-sources.md gives the "where" of a selected item, the same in both' if selected else '',
        '; then leave its lines to the PO, or run apply at once when it holds none.' if matches(field(r.settings, 'validation_mode'), 'all', True)
        else '; then run apply plain.'))


def run(r):
    given = text_of(r.arguments[0]) if r.arguments else ''
    if not given:
        stop('selectbatch requires a preparation-bound metadata manifest.')
    path = given_path(r.workspace, given)
    manifest = read_json(path)
    review = read_json(r.workspace / 'state' / 'daily-review.json')
    if (not truthy(review) or differs(field(manifest, 'preparation_id'), field(review, 'id'), True)
            or views.ticks(field(manifest, 'cutoff')) != views.ticks(field(review, 'preparation_cutoff'))
            or views.ticks(r.now) != views.ticks(field(manifest, 'cutoff'))):
        stop('Use this review ID and its exact preparation cutoff with -Now.')
    seen = []
    inputs = []
    for batch in piped(field(manifest, 'batches')):
        scope = field(batch, 'scope')
        # A scope is told apart as a key of a hashtable.
        key = hashtable_key(scope)
        if not holds(list(COLLECTED), field(batch, 'source'), True) or not truthy(scope) or key in seen:
            stop('Provide each matched scope of a source of the collect exactly once.')
        seen.append(key)
        try:
            ready = collect.ready_scope(r, field(batch, 'source'), scope)
        except collect.Refused as refused:
            stop(str(refused))
        if (not [subject for subject in piped(field(ready, 'subjects')) if holds(field(review, 'scope'), subject, True)]
                or differs(field(batch, 'generation'), field(ready, 'generation'), True)):
            stop('This scope is outside the preparation or belongs to an obsolete generation.')
        complete = field(batch, 'complete')
        if not isinstance(complete, bool) or not complete or not trim(text_of(field(batch, 'detail'))):
            stop('Enumeration must be complete with factual paging/version limits; retain incomplete reads as partial coverage.')
        inputs.append((batch, read_json(given_path(os.path.dirname(path), text_of(field(batch, 'metadata'))))))

    cap = collect.per_source_cap(field(r.settings, 'per_source_cap'))
    totals = dict.fromkeys(COLLECTED, 0)
    results = []
    for batch, matched in inputs:
        source = text_of(field(batch, 'source'))
        remaining = cap - totals[source]
        if remaining <= 0:
            results.append({'scope': field(batch, 'scope'), 'status': 'deferred', 'detail': 'Per-source cap exhausted; no receipt or cursor advance.',
                            'source': field(batch, 'source'), 'metadata': field(batch, 'metadata')})
            continue
        # The cap of this scope is what its source has left.
        assign(r.settings, 'per_source_cap', remaining)
        selection = collect.select_scope_batch(r, source, text_of(field(batch, 'scope')), matched)
        # Those that wait count too: the receipts of a source hold no more than its cap.
        totals[source] += selection['scope_read']['items']
        results.append({**{name: selection[name] for name in ('selected', 'already_waiting') if name in selection}, 'scope': field(batch, 'scope'), 'source': field(batch, 'source'),
                        'scope_read': selection['scope_read'], 'detail': field(batch, 'detail'),
                        'status': 'partial' if selection['scope_read']['cap_reached'] else 'selected'})
    # First, as an agent reads the beginning of a long answer alone.
    print(ps_json({'next': next_step(r, text_of(field(manifest, 'cutoff')), any(result.get('selected') for result in results)),
                   'cutoff': field(manifest, 'cutoff'), 'totals': totals, 'batches': results, 'per_source_cap': cap,
                   'collection_settled': False, 'preparation_id': field(review, 'id')}))
