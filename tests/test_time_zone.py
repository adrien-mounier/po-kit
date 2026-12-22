"""The time zone module, tools/time_zone.py: a moment in the PO's time zone, named as Windows names
it, by its usual name or by another of its names, on Windows and on a Mac, with nothing downloaded."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import importlib.util
import os
import subprocess
import sys
import unittest
from unittest import mock

from helpers import KIT_ROOT, temporary_folder

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('time_zone', KIT_ROOT / 'workspace-template/tools/time_zone.py')
time_zone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(time_zone)


def at(text):
    return datetime.fromisoformat(text)


# The reference: .NET's own clock of the Windows time zones, through Windows PowerShell 5.1, which the
# kit's clock answered with before the kit moved to Python. A moment in a zone, to the fraction of a
# second, with its offset. Written at run time: no file of the kit is in PowerShell.
CLOCK = '''param([string]$Zone, [string]$At)
$ErrorActionPreference = 'Stop'
$local = [TimeZoneInfo]::ConvertTime([DateTimeOffset]::Parse($At), [TimeZoneInfo]::FindSystemTimeZoneById($Zone))
$local.ToString('yyyy-MM-ddTHH:mm:ss.FFFFFFFzzz', [Globalization.CultureInfo]::InvariantCulture)
'''


class FixedMoments(unittest.TestCase):
    def assertTime(self, zone, moment, expected):
        # The same instant is not enough: the wall clock and the offset are what the PO sees.
        self.assertEqual(time_zone.po_time(zone, at(moment)).isoformat(), expected)

    def test_a_zone_without_summer_time(self):
        self.assertTime('SE Asia Standard Time', '2026-07-01T02:30:00+00:00', '2026-07-01T09:30:00+07:00')

    def test_either_side_of_both_summer_time_changes_by_either_name(self):
        # In 2026 the clocks of Paris go forward at 01:00 UTC on 29 March, and back on 25 October.
        for zone in ('Romance Standard Time', 'Europe/Paris'):
            with self.subTest(zone=zone):
                self.assertTime(zone, '2026-03-29T00:59:00+00:00', '2026-03-29T01:59:00+01:00')
                self.assertTime(zone, '2026-03-29T01:00:00+00:00', '2026-03-29T03:00:00+02:00')
                self.assertTime(zone, '2026-10-25T00:59:00+00:00', '2026-10-25T02:59:00+02:00')
                self.assertTime(zone, '2026-10-25T01:00:00+00:00', '2026-10-25T02:00:00+01:00')

    def test_a_half_hour_offset(self):
        self.assertTime('India Standard Time', '2026-03-02T08:00:00+01:00', '2026-03-02T12:30:00+05:30')

    def test_the_current_spelling_of_a_renamed_zone_as_a_mac_shows_it(self):
        for zone, expected in (('Asia/Kolkata', '2026-07-01T17:30:00+05:30'),
                               ('Asia/Kathmandu', '2026-07-01T17:45:00+05:45'),
                               ('Asia/Yangon', '2026-07-01T18:30:00+06:30'),
                               ('Asia/Ho_Chi_Minh', '2026-07-01T19:00:00+07:00'),
                               ('Europe/Kyiv', '2026-07-01T15:00:00+03:00'),
                               ('America/Nuuk', '2026-07-01T11:00:00-01:00')):
            with self.subTest(zone=zone):
                self.assertTime(zone, '2026-07-01T12:00:00+00:00', expected)

    def test_a_zone_the_mapping_links_to_no_windows_zone_stays_unknown(self):
        with self.assertRaises(ValueError) as stopped:
            time_zone.po_time('Antarctica/Troll', at('2026-07-01T12:00:00+00:00'))
        self.assertEqual(str(stopped.exception),
                         "Unknown workspace timezone 'Antarctica/Troll'. Name it in settings.json by its usual name, as Europe/Paris, or by its Windows name, as Romance Standard Time.")

    def test_a_windows_name_in_any_case_as_windows_reads_it(self):
        self.assertTime('romance standard time', '2026-07-01T12:00:00+00:00', '2026-07-01T14:00:00+02:00')

    def test_the_moment_keeps_its_fraction_of_a_second(self):
        self.assertTime('Romance Standard Time', '2026-01-15T12:00:00.123456+00:00',
                        '2026-01-15T13:00:00.123456+01:00')

    def test_an_unknown_name_stops_with_the_register_tools_sentence(self):
        for zone in ('Mars Standard Time', 'Europe/Atlantis', ' Romance Standard Time'):
            with self.subTest(zone=zone), self.assertRaises(ValueError) as stopped:
                time_zone.po_time(zone, at('2026-03-02T08:00:00+01:00'))
            self.assertEqual(str(stopped.exception),
                             f"Unknown workspace timezone '{zone}'. Name it in settings.json by its usual name, as Europe/Paris, or by its Windows name, as Romance Standard Time.")

    def test_an_empty_setting_keeps_the_offset_of_the_moment(self):
        for zone in ('', '   '):
            with self.subTest(zone=zone):
                self.assertTime(zone, '2026-03-02T08:30:00.500000+03:00', '2026-03-02T08:30:00.500000+03:00')


class Now(unittest.TestCase):
    def test_an_empty_setting_keeps_the_machines_clock(self):
        before = datetime.now().astimezone()
        now = time_zone.po_time('')
        self.assertEqual(now.utcoffset(), before.utcoffset())
        self.assertLess(abs((now - before).total_seconds()), 5)

    def test_now_in_the_zone(self):
        before = datetime.now().astimezone()
        now = time_zone.po_time('SE Asia Standard Time')
        self.assertEqual(now.utcoffset().total_seconds(), 7 * 3600)
        self.assertLess(abs((now - before).total_seconds()), 5)


class TheMachinesZone(unittest.TestCase):
    def test_it_is_named_as_both_systems_know_it_and_gives_the_hours_of_the_machines_clock_in_winter_and_in_summer(self):
        zone = time_zone.machine_zone()
        self.assertIn(zone, [name for windows, usual in time_zone.TABLE.items() for name in (usual, *time_zone.ALIASES[windows].split())])
        for month in (1, 7):
            here = datetime(2026, month, 15, 12).astimezone()
            self.assertEqual(here.isoformat(), time_zone.po_time(zone, here).isoformat())

    def test_a_zone_the_kit_does_not_know_on_both_systems_is_not_told(self):
        with mock.patch.object(time_zone, 'USUAL_NAME', {}):
            self.assertEqual('', time_zone.machine_zone())

    @unittest.skipIf(sys.platform == 'win32', 'a Mac keeps its zone as a link')
    def test_a_mac_names_its_zone_by_the_link_it_keeps(self):
        for link, zone in (('/var/db/timezone/zoneinfo/Europe/Madrid', 'Europe/Madrid'), ('/var/db/timezone/zoneinfo/Antarctica/Troll', ''), (OSError, '')):
            with self.subTest(link=link), mock.patch('os.readlink', **{'side_effect' if link is OSError else 'return_value': link}):
                self.assertEqual(zone, time_zone.machine_zone())


@unittest.skipUnless(sys.platform == 'win32', ".NET's clock of the Windows time zones runs on Windows only")
class AgreesWithTheCurrentClock(unittest.TestCase):
    # Mid-January and mid-July, each hemisphere's two seasons; just after Europe's clocks went
    # forward; just after those of the US Pacific coast went back.
    MOMENTS = ('2026-01-15T12:00:00+00:00', '2026-03-29T01:30:00+00:00',
               '2026-07-15T12:00:00+00:00', '2026-11-01T09:30:00+00:00')

    def test_every_zone_of_the_machine_by_each_of_its_names(self):
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Time Zones') as key:
            zones = [winreg.EnumKey(key, index) for index in range(winreg.QueryInfoKey(key)[0])]
        clock = temporary_folder(self) / 'clock.ps1'
        clock.write_text(CLOCK, encoding='ascii')

        def current(case):
            zone, moment = case
            return subprocess.run(['powershell.exe', '-NoProfile', '-File', str(clock), '-Zone', zone, '-At', moment],
                                  capture_output=True, text=True, check=True).stdout.strip()

        cases = [(zone, moment) for zone in zones for moment in self.MOMENTS]
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            told = list(pool.map(current, cases))
        for (zone, moment), expected in zip(cases, told):
            for name in filter(None, (zone, time_zone.TABLE.get(zone), *time_zone.ALIASES.get(zone, '').split())):
                with self.subTest(zone=name, moment=moment):
                    self.assertEqual(time_zone.po_time(name, at(moment)).isoformat(), expected)


@unittest.skipIf(sys.platform == 'win32', 'on Windows, the agreement with the current clock covers the table')
class TheTableOnAMac(unittest.TestCase):
    def test_every_zone_of_the_table_is_in_the_macs_zone_data(self):
        for zone in (name for names in time_zone.TABLE.items() for name in names):
            with self.subTest(zone=zone):
                # A zone the Mac's data lacks raises.
                time_zone.po_time(zone, at('2026-07-15T12:00:00+00:00'))


if __name__ == '__main__':
    unittest.main()
