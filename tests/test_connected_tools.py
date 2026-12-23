"""The on-request tools of the connections: recorded apart from the sources, shown as a source nowhere,
read by no program, and the source of a fact learned from one."""
import re
import unittest

from helpers import (assert_refused, edit_json, exported, git, read_check_report, read_json, read_page, record, record_operation,
                     section, set_proposal, start, succeeded, temporary_folder, workspace_with_subject, workspace_with_week, write_json)

LIBRARY = 'document-library'
NOW = '2026-03-10T09:15:00+01:00'
SOURCES = ['notes', 'mail', 'tracker', 'chat', 'calendar']


def add_tool(workspace, tools=({'tool': LIBRARY, 'what': "the organisation's documents"},)):
    edit_json(workspace / 'connections.json', lambda connections: connections.update(on_request_tools=list(tools) if isinstance(tools, tuple) else tools))
    git(workspace, 'commit', '-q', '--allow-empty', '-am', 'An on-request tool')


class OnRequestToolTests(unittest.TestCase):
    def test_an_on_request_tool_is_a_source_nowhere_the_day_page_the_stamps_the_check_the_coverage_the_source_set_up_and_the_weekly_are_as_without_it(self):
        workspace = workspace_with_week(self)

        def shown():
            """Everything that names the sources, as the kit shows it at one moment."""
            plan = succeeded(self, workspace, 'readiness', 'refresh', '-Now', NOW).stdout
            succeeded(self, workspace, 'morning', '-Now', NOW)
            succeeded(self, workspace, 'check', '-Now', NOW)
            succeeded(self, workspace, 'view', '-Now', NOW)
            prepared = succeeded(self, workspace, 'weekly', 'prepare', '2026-03-03', '-Now', NOW).stdout
            weekly = read_json(workspace / 'state' / 'weekly-preparations' / f"{first_run(prepared)}.json")
            return {'source set-up': plan, 'day page': read_page(workspace), 'check': read_check_report(workspace),
                    'stamp': (workspace / 'views' / 'portfolio.md').read_text(encoding='utf-8'),
                    'export': exported(self, workspace, '2026-03-03'), 'weekly': weekly['coverage']}

        without = shown()
        self.assertEqual(SOURCES[:4], re.findall(r'(?m)^- (\w+)', section(without['export'], 'Coverage per source')))
        add_tool(workspace)
        with_it = shown()
        for name, said in without.items():
            self.assertEqual(said, with_it[name], name)
            self.assertNotIn(LIBRARY, str(with_it[name]), name)

    def test_a_daily_review_neither_hears_of_an_on_request_tool_as_a_connection_nor_has_to_say_whether_it_was_read(self):
        workspace = workspace_with_subject(self)
        add_tool(workspace)
        review = lambda *args: start(workspace / 'tools' / 'review.py', *args)

        context = review('context')
        self.assertEqual(0, context.returncode, context.stdout)
        self.assertNotIn(LIBRARY, context.stdout)
        prepared = review('prepare', '--at', '2026-03-03T08:00:00+01:00')
        self.assertEqual(0, prepared.returncode, prepared.stdout)
        coverage = temporary_folder(self) / 'coverage.json'
        write_json(coverage, [{'source': source, 'status': 'off', 'detail': 'Off in this test.'} for source in SOURCES])
        for step in (['prepared', coverage], ['finish', 'complete', '--at', '2026-03-03T09:00:00+01:00']):
            run = review(*step)
            self.assertEqual(0, run.returncode, run.stdout)

    def test_a_collect_cannot_say_it_read_an_on_request_tool_nor_that_it_left_it_out(self):
        workspace = workspace_with_subject(self)
        add_tool(workspace)
        for name in ('on_request_tools', LIBRARY):
            set_proposal(workspace, {'collected_at': NOW, 'sources_read': [{'source': name, 'cutoff': NOW, 'items': 1}],
                                     'sources_not_covered': [], 'operations': []})
            assert_refused(self, workspace, f"source '{name}' is not declared in connections.json, which declares: notes, mail, tracker, chat, calendar[.]")

    def test_the_check_warns_in_plain_words_when_the_on_request_tools_are_not_written_as_a_list_of_tools_and_says_nothing_when_they_are(self):
        workspace = workspace_with_subject(self)
        heading = '### Tools read only on request, badly written in the connections'
        good = ({'tool': LIBRARY, 'what': "the organisation's documents"},)
        for tools in (good, (), {'tool': LIBRARY, 'what': 'documents'}, LIBRARY, (LIBRARY,), ({'tool': LIBRARY},),
                      ({'tool': ' ', 'what': 'documents'},), ({'tool': LIBRARY, 'what': 3},)):
            with self.subTest(tools=tools):
                add_tool(workspace, tools)
                succeeded(self, workspace, 'check', '-Today', '2026-03-03')
                report = read_check_report(workspace).replace('\r\n', '\n')
                if tools in (good, ()):
                    self.assertNotIn(heading, report)
                else:
                    self.assertIn(f'{heading}\n\n- connections.json (on_request_tools is a list; each tool in it gives its name, "tool", and '
                                  'what it holds, "what")', report)

    def test_a_fact_learned_from_an_on_request_tool_is_recorded_with_the_tool_and_the_item_as_its_source(self):
        workspace = workspace_with_subject(self)
        add_tool(workspace)
        where = f'{LIBRARY}: Onboarding pilot charter, version 3'
        set_proposal(workspace, {'operations': [record_operation('decision', title='Open the pilot in June', subject='mobile-onboarding', status='taken',
                                                                 decided_by='the sponsor', source={'where': where, 'read_on': '2026-03-03'})]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-03')
        self.assertEqual({'where': where, 'read_on': '2026-03-03'}, record(workspace, 'decisions/2026/D-2026-001.json')['source'])


def first_run(prepared):
    return re.search(r'"run": "([^"]+)"', prepared)[1]


if __name__ == '__main__':
    unittest.main()
