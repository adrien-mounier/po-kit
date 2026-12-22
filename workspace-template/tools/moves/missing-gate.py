"""Moves the clearance out of frame, an employer's phrase, to missing gate; the history keeps what it says."""


def move(w):
    moved = [record for record in w.records.values() if record.get('clearance') == 'out of frame']
    for record in moved:
        record['clearance'] = 'missing gate'
    if not moved:
        return []
    many = len(moved) > 1
    return [f"{len(moved)} subject{'s' if many else ''} out of frame {'are' if many else 'is'} now missing gate: "
            + ', '.join(f"{record['title']} [{record['id']}]" for record in moved)]
