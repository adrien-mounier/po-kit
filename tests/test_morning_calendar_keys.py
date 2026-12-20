"""Meeting notes survive the snapshot's harmless timestamp precision change."""
import unittest

import morning_fixture  # noqa: F401  puts the day page's tools on the path
from meetings import occurrence_key, find_occurrence


class CalendarKeys(unittest.TestCase):
    def test_snapshot_zero_fraction_matches_saved_plan(self):
        meeting = {'start': '2026-11-27T15:00:00+07:00', 'title': 'AI Usages Review'}
        found = find_occurrence([meeting], '2026-11-27T15:00:00.0000000+07:00', 'AI Usages Review')
        self.assertIs(meeting, found)

    def test_nonzero_fraction_retains_exact_instant(self):
        self.assertEqual(occurrence_key('2026-11-27T15:00:00.1234000+07:00', 'Review'),
                         occurrence_key('2026-11-27T15:00:00.1234+07:00', 'Review'))
        self.assertNotEqual(occurrence_key('2026-11-27T15:00:00.1234001+07:00', 'Review'),
                            occurrence_key('2026-11-27T15:00:00.1234000+07:00', 'Review'))

    def test_different_meetings_do_not_merge(self):
        key = occurrence_key('2026-11-27T15:00:00+07:00', 'Review')
        self.assertNotEqual(key, occurrence_key('2026-11-27T15:01:00+07:00', 'Review'))
        self.assertNotEqual(key, occurrence_key('2026-11-27T15:00:00+07:00', 'Other review'))


if __name__ == '__main__':
    unittest.main()
