"""Four old behaviours of the register tool in PowerShell that the Python one keeps, on every system,
until their tickets correct them (#59, user story 35): a line named in hexadecimal, a proposal written
as a JSON list, a value nested past the depth ConvertTo-Json wrote, and a connection written as a
text, which PowerShell gave a length."""
import json
import subprocess
import sys
import unittest

from helpers import new_workspace

sys.dont_write_bytecode = True
NOW = '2026-03-02T09:15:00+01:00'


def subject(title):
    return {'op': 'create', 'type': 'subject', 'interpreted': False,
            'fields': {'title': title, 'kind': 'product', 'horizon': 'now', 'clearance': 'pending', 'evidence_level': 'reported',
                       'source': {'where': 'the PO, in conversation', 'read_on': '2026-03-02'}}}


def nested(levels):
    value = {'leaf': 1}
    for level in range(levels):
        value = {f'level{level}': value, 'list': [1, {'x': 1}, [2], None, 's']}
    return value


class KeptDepartureTests(unittest.TestCase):
    def setUp(self):
        self.ws = new_workspace(self)

    def write(self, name, value):
        path = self.ws / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding='utf-8')

    def commit(self):
        subprocess.run(['git', '-C', str(self.ws), 'add', '-A', '--', '.', ':(exclude)state'], check=True)
        subprocess.run(['git', '-C', str(self.ws), 'commit', '-qm', 'Fixture'], check=True)

    def register(self, *args):
        done = subprocess.run([sys.executable, '-B', str(self.ws / 'tools' / 'register.py'), *args, '-Now', NOW], capture_output=True)
        return done.returncode, done.stdout.decode('utf-8').replace('\r\n', '\n')

    def test_a_line_named_in_hexadecimal_is_a_line_of_the_proposal(self):
        self.write('state/proposal.json', {'operations': [subject('Mobile onboarding'), subject('Branch finder')]})

        code, said = self.register('apply', '0x2')

        self.assertEqual((0, 'Dropped: line 1, 2. Nothing was recorded, and no proposal is pending.\n'), (code, said))

    def test_a_proposal_written_as_a_list_gives_the_operations_of_each_item(self):
        self.write('state/proposal.json', [{'operations': [subject('Mobile onboarding')]}, {'operations': [subject('Branch finder')]}, 'a note'])

        code, said = self.register('preview')

        self.assertEqual(0, code, said)
        self.assertIn('Pending proposal: 2 operation(s).', said)

    def test_a_value_nested_past_ten_levels_is_printed_as_text_by_select(self):
        self.write('connections.json', {'notes': {'mode': 'folder'}, 'mail': {'mode': 'off'}, 'tracker': {'mode': 'folder', 'folder': 'exports/tracker'},
                                        'chat': {'mode': 'off'}, 'calendar': {'mode': 'off'}})
        self.commit()
        self.write('state/matches.json', [{'id': 'ONB-142', 'when': '2026-03-01T10:00:00+01:00', 'nest': nested(12)}])

        code, said = self.register('select', 'tracker', 'state/matches.json')

        self.assertEqual(0, code, said)
        self.assertIn('"level4":  "@{level3=; list=System.Object[]}"', said)
        self.assertIn('"list":  "1  System.Object[]  s"', said)

    def test_a_connection_written_as_a_text_has_a_length_and_its_scope_is_refused_as_changed(self):
        self.write('connections.json', {'notes': {'mode': 'folder'}, 'mail': 'exports/mail', 'tracker': {'mode': 'off'}, 'chat': {'mode': 'off'},
                                        'calendar': {'mode': 'off'}})
        self.commit()
        self.write('state/source-readiness.json', {
            'connections': {'mail': {'identity': 'i', 'configuration': {}, 'capabilities': {}}},
            'scopes': {'s1': {'source': 'mail', 'active': True, 'identity': 'i', 'capability': [], 'from': '2026-02-23T09:15:00+01:00'}}})
        self.write('state/matches.json', [{'id': 'm-1', 'when': '2026-03-01T10:00:00+01:00', 'scope': 's1'}])

        code, said = self.register('select', 'mail', 'state/matches.json', 's1')

        self.assertEqual((1, 'Connection configuration changed; run readiness refresh and retest the required searches.\n'), (code, said))


if __name__ == '__main__':
    unittest.main()
