"""The source of a line that waits follows its note when the note is filed. Ported from pending-provenance.tests.ps1."""
import unittest

from helpers import add_inbox_note, applied, new_workspace, read_json, record_operation, set_proposal, subject_operation


class PendingProvenanceTests(unittest.TestCase):
    def test_an_archived_note_remains_findable_for_a_plain_line_and_the_interpreted_line_still_awaiting_approval(self):
        """Ported from pending-provenance.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})
        applied(self, workspace, '-Today', '2026-03-10')
        add_inbox_note(workspace, 'shared.md', 'Two fictional commitments.')
        source = {'where': 'inbox/shared.md', 'read_on': '2026-03-10'}
        interpreted = record_operation('commitment', title='Interpretation to approve', source=source)
        interpreted['interpreted'] = True
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Plain task', source=source), interpreted],
                                 'collected_at': '2026-03-10T09:00:00+01:00', 'notes_processed': ['shared.md']})

        applied(self, workspace, 'plain', '-Today', '2026-03-10')

        waiting = read_json(workspace / 'state' / 'proposal.json')['operations'][0]['fields']['source']['where']
        self.assertEqual('inbox/done/2026-03/shared.md', waiting, 'source of the line that waits')
        self.assertTrue((workspace / waiting).exists(), 'the source of the line that waits is not there')

        applied(self, workspace, '-Today', '2026-03-10')

        approved = read_json(workspace / 'register' / 'commitments' / '2026' / 'C-2026-002.json')['source']['where']
        self.assertTrue((workspace / approved).exists(), f'the source of the record approved later is not there: {approved}')


if __name__ == '__main__':
    unittest.main()
