"""The day page knows every zone the kit knows (#59): it shows the hours in the PO's time zone, named
as Windows names it or by its usual name, through the table of tools/time_zone.py. Until the code
review of phase 1 the page knew five Windows names, and drew any other zone at a fixed offset, wrong
across a change of summer time."""
import json
import re
import subprocess
import sys
import unittest

from helpers import new_kit_only, new_workspace

sys.dont_write_bytecode = True
NOW = '2026-03-02T08:30:00+01:00'


@new_kit_only('the time zone table: the day page knows every zone the kit knows')
class DayPageZoneTests(unittest.TestCase):
    def page_zone(self, zone):
        """The zone the day page shows its hours in, once morning wrote it with that setting."""
        workspace = new_workspace(self)
        settings = json.loads((workspace / 'settings.json').read_text(encoding='utf-8'))
        settings['timezone'] = zone
        (workspace / 'settings.json').write_text(json.dumps(settings, indent=2) + '\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(workspace), 'commit', '-qam', 'Time zone'], check=True)

        done = subprocess.run([sys.executable, '-B', str(workspace / 'tools' / 'register.py'), 'morning', '-Now', NOW], capture_output=True)

        self.assertEqual(0, done.returncode, done.stdout.decode('utf-8', 'replace') + done.stderr.decode('utf-8', 'replace'))
        page = (workspace / 'views' / 'morning.html').read_text(encoding='utf-8')
        data = re.search(r'<script type="application/json" id="morning-data">(.*?)</script>', page, re.S)[1]
        return json.loads(data)['timezone']

    def test_a_windows_name_the_page_did_not_know_is_shown_by_its_usual_name(self):
        self.assertEqual('Asia/Calcutta', self.page_zone('India Standard Time'))

    def test_a_usual_name_is_shown_as_it_is(self):
        self.assertEqual('Europe/Paris', self.page_zone('Europe/Paris'))

    def test_a_windows_name_the_page_knew_is_shown_as_before(self):
        self.assertEqual('Asia/Bangkok', self.page_zone('SE Asia Standard Time'))

    def test_no_zone_leaves_the_page_on_the_offset_of_the_moment(self):
        self.assertIsNone(self.page_zone(''))


if __name__ == '__main__':
    unittest.main()
