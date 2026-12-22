"""Moves each subject's AI Act mark and reason to its mark and reason; when any subject holds one, names the mark "AI Act high-risk" and adds the kit's former guidance on judging it to the end of the PO's context file.
The kit no longer carries that guidance: the PO's own context file keeps it, so the agent judges the mark as before.
"""
NAME = 'AI Act high-risk'
CONTEXT = 'workspace-context.md'
GUIDANCE = f"""## The mark: {NAME}

The kit's former guidance on the AI Act mark, added here when the kit became neutral. The mark is a mark to check, never legal advice. Answer yes when the subject would fall in an area that the EU AI Act lists as high-risk (its Annex III), such as assessing the creditworthiness or the credit score of natural persons, deciding their access to essential private services, or recruiting and managing workers; or when it would be the safety component of a product. Answer no when it plainly falls in none, as a tool that drafts a text a person reviews. Name the area in the mark's reason, and tell the PO that the mark is theirs and the organisation's compliance function's to confirm. When you cannot tell, leave the mark out and keep the question.
"""


def move(w):
    marked = 0
    for path, record in w.records.items():
        if not path.startswith('register/subjects/') or not isinstance(record, dict):
            continue
        for old, new in (('ai_act_high_risk', 'mark'), ('ai_act_reason', 'mark_reason')):
            if old in record:
                record[new] = record.pop(old)
        marked += record.get('mark') is not None
    if not marked:
        return []
    w.settings['mark'] = NAME
    said = w.read(CONTEXT)
    newline = '\r\n' if said and '\r\n' in said else '\n'
    w.write(CONTEXT, (said.rstrip('\r\n') + newline * 2 if said and said.strip() else '') + GUIDANCE.replace('\n', newline))
    subjects = f"{marked} subjects' AI Act marks are" if marked > 1 else "1 subject's AI Act mark is"
    return [f'{subjects} now the mark "{NAME}"; the kit\'s former guidance on judging it is at the end of {CONTEXT}.']
