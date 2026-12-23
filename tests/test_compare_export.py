"""The comparison of the work machine's export with an install from the repository, on a tiny fake
export: each of its four statuses, a file the move to Python replaced, a file step 4 made neutral,
a file step 5 changed, and the failure code."""
import tempfile
import unittest
from pathlib import Path

from compare_export import compare, read_rows


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


class CompareExportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_each_file_of_the_export_is_same_differs_for_a_listed_reason_differs_for_none_or_missing(self):
        export, install = self.root / 'export' / 'installed', self.root / 'install'
        write(export / 'skills/po-kit-workspace-resolution.md', 'Find the workspace.\r\n')
        write(install / 'skills/po-kit-workspace-resolution.md', 'Find the workspace.\n')
        write(export / 'skills/example-bank-daily-review/SKILL.md', 'The daily of Example Bank.\nPrepare.\nAsk.\n')
        write(install / 'skills/daily/SKILL.md', 'The daily.\nPrepare.\nAsk one question.\n')
        write(export / 'workspace/tools/register.ps1', 'Write the register.\n')
        write(install / 'workspace/tools/register.ps1', 'Write the register again.\n')
        write(export / 'workspace/tools/gone.ps1', 'Gone.\n')
        # Written by the installer at every install, with the version: never compared.
        write(export / 'skills/daily/installed-by-po-kit.txt', 'PO Kit 989d222 installed this folder.\n')
        write(export / 'workspace/tools/kit-version.txt', '989d222\n')
        rows = self.root / 'rows.tsv'
        write(rows, '# A comment.\n\n'
                    'rename\tskills/example-bank-daily-review/\tskills/daily/\n'
                    'reason\tskills/example-bank-daily-review/SKILL.md\ta name made generic\tthe bank is fictional\n')

        lines, failed = compare(export, install, read_rows(rows))

        self.assertEqual([
            'differs, a name made generic (4 lines)\tskills/example-bank-daily-review/SKILL.md -> skills/daily/SKILL.md',
            'same\tskills/po-kit-workspace-resolution.md',
            'missing\tworkspace/tools/gone.ps1',
            'differs for no listed reason (2 lines)\tworkspace/tools/register.ps1',
        ], lines)
        self.assertTrue(failed)

        write(install / 'workspace/tools/gone.ps1', 'Gone.\n')
        write(install / 'workspace/tools/register.ps1', 'Write the register.\n')
        self.assertFalse(compare(export, install, read_rows(rows))[1])

    def test_a_json_file_is_compared_by_what_it_holds_whatever_its_layout(self):
        export, install = self.root / 'export' / 'installed', self.root / 'install'
        write(export / 'workspace/tools/definitions/subject.json',
              '{\n  "fields": {\n    "horizon": {\n      "allowed": [\n        "now",\n        "later"\n      ]\n    }\n  }\n}\n')
        write(install / 'workspace/tools/definitions/subject.json', '{\n  "fields": {\n    "horizon": { "allowed": ["now", "later"] }\n  }\n}\n')
        write(export / 'workspace/tools/labels/en.json', '{\n  "morning": {\n    "title": "Morning"\n  }\n}\n')
        write(install / 'workspace/tools/labels/en.json',
              '{\n  "morning": { "title": "Morning", "setup": "Source set-up: {0} question(s)." }\n}\n')
        rows = self.root / 'rows.tsv'
        write(rows, '')

        lines, failed = compare(export, install, read_rows(rows))

        self.assertEqual([
            'same\tworkspace/tools/definitions/subject.json',
            'differs for no listed reason (3 lines)\tworkspace/tools/labels/en.json',
        ], lines)
        self.assertTrue(failed)

    def test_a_reason_that_is_not_one_of_the_seven_is_refused(self):
        rows = self.root / 'rows.tsv'
        write(rows, 'reason\tskills/daily/SKILL.md\tit looked better\n')
        with self.assertRaisesRegex(ValueError, 'it looked better'):
            read_rows(rows)

    def test_a_file_of_the_export_the_move_to_python_replaced_is_compared_with_its_rewrite_for_the_fifth_reason(self):
        export, install = self.root / 'export' / 'installed', self.root / 'install'
        write(export / 'workspace/tools/commands/check.ps1', 'Check the register.\n')
        write(install / 'workspace/tools/commands/check.py', '"""Check the register."""\n')
        rows = self.root / 'rows.tsv'
        write(rows, 'rename\tworkspace/tools/commands/check.ps1\tworkspace/tools/commands/check.py\n'
                    'reason\tworkspace/tools/commands/check.ps1\trewritten in Python (step 3)\tthe command in Python\n')

        lines, failed = compare(export, install, read_rows(rows))

        self.assertEqual(['differs, rewritten in Python (step 3) (2 lines)\tworkspace/tools/commands/check.ps1 -> workspace/tools/commands/check.py'], lines)
        self.assertFalse(failed)

    def test_a_file_of_the_export_step_4_made_neutral_differs_for_the_sixth_reason(self):
        export, install = self.root / 'export' / 'installed', self.root / 'install'
        write(export / 'skills/subject/SKILL.md', 'Ask which client banks it concerns.\n')
        write(install / 'skills/subject/SKILL.md', 'Ask which clients it concerns.\n')
        rows = self.root / 'rows.tsv'
        write(rows, 'reason\tskills/subject/SKILL.md\tmade neutral (step 4)\tclients, not client banks\n')

        lines, failed = compare(export, install, read_rows(rows))

        self.assertEqual(['differs, made neutral (step 4) (2 lines)\tskills/subject/SKILL.md'], lines)
        self.assertFalse(failed)

    def test_a_file_of_the_export_step_5_changed_differs_for_the_seventh_reason(self):
        export, install = self.root / 'export' / 'installed', self.root / 'install'
        write(export / 'skills/context/SKILL.md', 'Find the workspace.\n')
        write(install / 'skills/context/SKILL.md', 'Find the workspace from any folder.\n')
        rows = self.root / 'rows.tsv'
        write(rows, 'reason\tskills/context/SKILL.md\tinstallation and care of the kit (step 5)\tthe installation record\n')

        lines, failed = compare(export, install, read_rows(rows))

        self.assertEqual(['differs, installation and care of the kit (step 5) (2 lines)\tskills/context/SKILL.md'], lines)
        self.assertFalse(failed)

    def test_two_rows_of_one_kind_for_the_same_path_are_refused_and_a_rename_beside_a_reason_is_not(self):
        rows = self.root / 'rows.tsv'
        write(rows, 'rename\tskills/example-bank-daily-review/\tskills/daily/\n'
                    'reason\tskills/example-bank-daily-review/SKILL.md\ta name made generic\tthe bank is fictional\n')
        self.assertEqual('a name made generic', read_rows(rows)['reason']['skills/example-bank-daily-review/SKILL.md'])
        write(rows, 'reason\tskills/daily/SKILL.md\ta name made generic\tthe bank is fictional\n'
                    'reason\tskills/daily/SKILL.md\tpublic work merged\tthe day plan\n')
        with self.assertRaisesRegex(ValueError, 'two reason rows for skills/daily/SKILL.md'):
            read_rows(rows)


if __name__ == '__main__':
    unittest.main()
