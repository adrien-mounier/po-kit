"""Texts sorted on a Mac come out in the order Windows gives them. The register tool sorts subjects by
title, the portfolio's titles and the steering pack as Windows PowerShell did, with the culture's
word sort that Windows keeps; off Windows it compares with a key of its own. On Windows, both must
order fictional titles of Example Bank the same way, pair by pair and once sorted."""
import ctypes
import functools
import importlib.util
import itertools
import sys
import unittest

from helpers import KIT_ROOT, new_kit_only

sys.dont_write_bytecode = True
TOOLS = KIT_ROOT / 'workspace-template' / 'tools'
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('register', TOOLS / 'register.py')
register = importlib.util.module_from_spec(spec)
spec.loader.exec_module(register)

TITLES = [
    "Écran d'accueil", 'Ecran d’accueil', 'écran', 'Ecran', 'ecran', 'Écrans', 'Zèbre', 'zebre', 'Zebre', 'Zoé',
    'Élève', 'eleve', 'Élysée', 'œuvre', 'Oeuvre', 'Œuvre commune', 'cœur', 'coeur', 'côte', 'coté', 'côté', 'cote',
    'garçon', 'Garcon', 'Straße', 'Strasse', 'strasse', 'Müller', 'Mueller', 'Muller', 'Äpfel', 'Apfel', 'Öl', 'Ölfeld',
    'Zürich', 'Ærø', 'Aero', 'Søren', 'Łódź', 'Lodz', 'Ðorđe', 'Þing',
    'co-op', 'coop', 'Co-op', 'mobile', 'mobile-app', 'mobileapp', 'mobile-onboarding', 'Mobile app',
    "can't", 'cant', 'can’t', 'can', 'canu', 'Rendez-vous', 'rendez vous', 'rendezvous', 'Pilot – phase 2', 'Pilot — phase 2',
    'Pilot - phase 2', 'Pilot phase 2', 'Release 10', 'Release 2', 'Release 1', 'release 01', 'Release2', 'R2-D2',
    'a b', 'a.b', 'a_b', 'ab', 'a-b', 'A1', 'a10', 'a2', 'a  b', 'a\u00a0b', 'a,b', 'a:b', 'a(b)', 'a/b', 'a&b', 'a@b',
    'Branch finder (pilot)', 'Branch finder: pilot', 'Branch finder, pilot', 'Branch finder!', 'Branch finder?',
    '"Quoted" title', '« Projet »', '“Smart” quotes', '€ budget', '£ budget', '$ budget', '#42 ticket', '100% digital',
    'Réunion\u202fpoint', 'Réunion point', 'Credit memo pilot', 'Credit-memo pilot', 'Crédit mémo', 'Harbour Bank',
    'North Bank', 'Alpine Bank', 'the PO', 'The sponsor', 'the tech lead', 'Kundenportal Überarbeitung', 'Überweisung',
    'Ubersicht', 'Fähigkeit', 'Fahrplan', 'Zahlung', 'Élan', 'élan', 'Ève', 'Eve', 'Ēve', 'Ève-Marie', 'Eve Marie',
    'naïve', 'naive', 'Noël', 'Noel', 'Señor', 'Senor', 'São Paulo', 'Sao Paulo', 'Ålesund', 'Alesund',
    '', ' ', 'Z', 'z', 'Ž', 'é', 'e', 'E', 'É', 'è', 'ê', 'ë',
]


def windows(a, b):
    return register.culture_compare(a, b)


def portable(a, b):
    a, b = register.word_sort_key(a), register.word_sort_key(b)
    return (a > b) - (a < b)


def sign(n):
    return (n > 0) - (n < 0)


def user_locale():
    name = ctypes.create_unicode_buffer(85)
    ctypes.WinDLL('kernel32').GetUserDefaultLocaleName(name, 85)
    return name.value


@new_kit_only('the Mac: the key the register tool in Python sorts with off Windows; the old tool, in PowerShell, '
              'ran on Windows only and had no key of its own')
@unittest.skipUnless(sys.platform == 'win32', 'The order to match is the one Windows gives.')
class SameOrderAsWindows(unittest.TestCase):
    def setUp(self):
        # Windows set to French orders accents from the end of a word; the key follows English (United
        # States), as the cloud's Windows does.
        if user_locale() != 'en-US':
            self.skipTest(f'The key follows Windows in en-US, and this machine is in {user_locale()}.')

    def test_every_pair_compares_the_same_way(self):
        different = [(a, b, windows(a, b), portable(a, b)) for a, b in itertools.permutations(TITLES, 2)
                     if sign(windows(a, b)) != sign(portable(a, b))]
        self.assertEqual(different, [])

    def test_titles_sorted_come_out_in_the_same_order(self):
        for start in range(0, len(TITLES), 7):
            titles = TITLES[start:] + TITLES[:start]
            self.assertEqual(register.dotnet_sort(titles, portable), register.dotnet_sort(titles, windows))

    def test_a_title_with_an_accent_sorts_beside_its_letter(self):
        self.assertEqual(sorted(['Zèbre', "Écran d'accueil", 'Ecran'], key=functools.cmp_to_key(portable)),
                         ['Ecran', "Écran d'accueil", 'Zèbre'])


if __name__ == '__main__':
    unittest.main()
