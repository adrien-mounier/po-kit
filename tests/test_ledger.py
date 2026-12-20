"""The test ledger, test-ledger.tsv: what became of each case of the PowerShell suite in the Python
tests. The suite's own output at 6cd5bf9, powershell-cases.txt, lists its 538 cases; it stayed when
the PowerShell tests left. The check fails while a case has no row, a row names a case the suite
never ran or a Python test that does not exist, or a case is pending once its file has left tests/."""
import ast
from functools import cache
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
# What a row says of its case, and whether it names a Python test (True) or gives a reason (False).
KINDS = {'replaced by': True, 'merged into': True, 'dropped': False, 'pending': None}


def read_cases(path):
    """The cases of the PowerShell suite, from its output: [(file, case)], in the order they ran. It
    prints the name of each file, then '  ok    <case>' for each case of it."""
    cases, file = [], None
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.endswith('.tests.ps1') and not line.startswith(' '):
            file = line
        elif line.startswith('  ok    '):
            cases.append((file, line[len('  ok    '):]))
    return cases


def read_ledger(path):
    """The rows of the ledger: {(file, case): (kind, test or reason)}."""
    rows = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        file, case, kind, value = (line.split('\t') + [''])[:4]
        if kind not in KINDS or (KINDS[kind] is not None) != bool(value):
            raise ValueError(f'{path.name}: not one of "replaced by <test>", "merged into <test>", "dropped <reason>", "pending": {line}')
        if (file, case) in rows:
            raise ValueError(f'{path.name}: two rows for {file}\t{case}: keep one')
        rows[file, case] = (kind, value)
    return rows


@cache
def tests_of(path):
    """The tests a Python test file defines, as Class.method, read without running the file."""
    if not path.is_file():
        return set()
    return {f'{node.name}.{method.name}' for node in ast.parse(path.read_text(encoding='utf-8')).body
            if isinstance(node, ast.ClassDef)
            for method in node.body if isinstance(method, ast.FunctionDef) and method.name.startswith('test')}


def problems(cases, rows, folder):
    """What keeps the ledger from accounting for every case, one line each; none when it does."""
    found = [f'no row:\t{file}\t{case}' for file, case in cases if (file, case) not in rows]
    ran = set(cases)
    for (file, case), (kind, value) in rows.items():
        module, _, test = value.partition('.')
        if (file, case) not in ran:
            found.append(f'no such case of the PowerShell suite:\t{file}\t{case}')
        elif KINDS[kind] and test not in tests_of(folder / f'{module}.py'):
            found.append(f'no such test:\t{value}\tfor {file}\t{case}')
        elif kind == 'pending' and not (folder / file).is_file():
            found.append(f'pending, and the file has left the tests:\t{file}\t{case}')
    return found


def write(path, text):
    path.write_bytes(text.encode('utf-8'))


class LedgerTests(unittest.TestCase):
    def test_the_check_fails_on_a_case_without_a_row_a_test_that_does_not_exist_and_a_case_left_pending_after_its_file(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-')
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        write(folder / 'powershell-cases.txt',
              '\nfirst.tests.ps1\n  ok    a case replaced\n  ok    a case merged\n  ok    a case dropped\n  ok    a case pending\n'
              '\ngone.tests.ps1\n  ok    a case pending after its file left\n  ok    a case without a row\n\n6 passed, 0 failed\n')
        write(folder / 'first.tests.ps1', "Test 'a case pending' { }\n")
        write(folder / 'test_first.py', 'import unittest\n\n\nclass FirstTests(unittest.TestCase):\n'
                                        '    def test_a_case(self):\n        pass\n\n    def helper(self):\n        pass\n')
        write(folder / 'ledger.tsv',
              '# A comment.\n\n'
              'first.tests.ps1\ta case replaced\treplaced by\ttest_first.FirstTests.test_a_case\n'
              'first.tests.ps1\ta case merged\tmerged into\ttest_first.FirstTests.test_gone\n'
              'first.tests.ps1\ta case dropped\tdropped\tit checks the PowerShell source itself\n'
              'first.tests.ps1\ta case pending\tpending\n'
              '\n'
              'gone.tests.ps1\ta case pending after its file left\tpending\n'
              'gone.tests.ps1\ta case the suite never ran\treplaced by\ttest_first.FirstTests.helper\n')

        found = problems(read_cases(folder / 'powershell-cases.txt'), read_ledger(folder / 'ledger.tsv'), folder)

        self.assertEqual([
            'no row:\tgone.tests.ps1\ta case without a row',
            'no such test:\ttest_first.FirstTests.test_gone\tfor first.tests.ps1\ta case merged',
            'pending, and the file has left the tests:\tgone.tests.ps1\ta case pending after its file left',
            'no such case of the PowerShell suite:\tgone.tests.ps1\ta case the suite never ran',
        ], found)

    def test_a_row_of_no_known_kind_or_twice_the_same_case_or_dropped_without_a_reason_is_refused(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-')
        self.addCleanup(temporary.cleanup)
        ledger = Path(temporary.name) / 'ledger.tsv'
        for rows, says in (('a.tests.ps1\ta case\tported to\ttest_a.ATests.test_a\n', 'not one of'),
                           ('a.tests.ps1\ta case\tpending\na.tests.ps1\ta case\tpending\n', 'two rows'),
                           ('a.tests.ps1\ta case\tdropped\n', 'not one of')):
            write(ledger, rows)
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, says):
                read_ledger(ledger)

    def test_every_case_of_the_powershell_suite_has_a_row_and_every_row_holds(self):
        cases = read_cases(TESTS / 'powershell-cases.txt')
        self.assertEqual(538, len(cases))
        self.assertEqual([], problems(cases, read_ledger(TESTS / 'test-ledger.tsv'), TESTS))


if __name__ == '__main__':
    unittest.main()
