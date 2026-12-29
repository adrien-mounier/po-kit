"""What the kit ships: the empty workspace template and its defaults, the routines, and the names no
file of the kit may hold. A pattern starts with (?i) where PowerShell's
-match, which ignores case, found it."""
import fnmatch
import os
import re
import subprocess
import sys
import unittest

from helpers import KIT, git, new_workspace, read_json, temporary_folder, write_file

sys.dont_write_bytecode = True
sys.path.insert(0, str(KIT / 'scenarios'))
import new_computer  # noqa: E402

TEMPLATE = KIT / 'workspace-template'

# Two checks over every file of the kit. The products are named by their role (the mail, the chat,
# the calendar, the tracker) everywhere; the agents are named nowhere a routine or a tool of the
# workspace can say it, since both run unchanged on every machine. The redaction of the work
# machine's export left its placeholders in angle brackets; none may remain.
# A name that is also a common word (an exchange, the outlook) is caught with its capital only.
PRODUCTS = r'\b((?i:Gmail|Jira|Azure DevOps|Microsoft Teams|Mattermost|Webex|Google Chat|WhatsApp|Google Calendar|Microsoft Graph)|Outlook|Exchange|Slack|Teams|Graph)\b'
AGENTS = r'(?i)\b(Claude|Codex|Copilot|Gemini|MCP)\b'
# CSS writes a value of type URL as type(<url>): that one is no placeholder.
PLACEHOLDERS = r'(?<!type\()<(HOME|KIT|WORKSPACE|account-id|host|internal-tool|mail-connector|port|tracker-connector|url)>'
# The kit teaches with examples any PO recognises: what the agent and a newcomer read names no bank,
# loan, branch, credit memo or retail committee. Example Bank stays in the tests and the scenarios.
BANKING = r'(?i)\b(?:banks?|banking|loans?|lending|branch(?:es)?|credit|retail (?:steering )?committee|banques?|bancaires?|crédits?)\b'
TEACHING = r'routines/|workspace-template/(AGENTS|CLAUDE)\.md$|workspace-template/tools/templates/practice-(note|wiki)-|(README|PRODUCT)\.md$'
# The file that holds these lists: this one.
HOLDING_THE_LISTS = ('tests/test_kit.py',)


def text_of(path):
    return path.read_text(encoding='utf-8')


def named(root, files, pattern):
    """Each match of the pattern in the files under a root, as "file: match"."""
    return [f'{file}: {match.group(0)}' for file in files
            for match in re.finditer(pattern, (root / file).read_bytes().decode('utf-8', 'replace'))]


def kit_files():
    """Every file of the kit, tracked or new, but those that hold the lists."""
    listed = git(KIT, 'ls-files', '--cached', '--others', '--exclude-standard').splitlines()
    return [file for file in listed if file not in HOLDING_THE_LISTS]


class KitTests(unittest.TestCase):
    def test_the_workspace_template_has_the_full_layout_and_a_new_workspace_starts_empty(self):
        workspace = new_workspace(self)
        tracked = git(workspace, 'ls-files').splitlines()
        for folder in ('inbox', 'register/subjects', 'register/commitments', 'register/decisions', 'register/risks',
                       'register/benefits', 'views/weekly', 'state', 'tools', 'raw', 'wiki'):
            self.assertTrue((TEMPLATE / folder).is_dir(), f'the template lacks the folder {folder}')
            # Version control keeps a folder only when it holds a file.
            self.assertTrue(any(file.startswith(folder + '/') for file in tracked), f'version control would lose the folder {folder}')
        for file in ('settings.json', 'connections.json', 'tools/definitions/subject.json'):
            self.assertTrue((TEMPLATE / file).is_file(), f'the template lacks the file {file}')
        self.assertEqual([], list((workspace / 'register').rglob('*.json')), 'records in a new workspace')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'a new workspace has a pending proposal')
        self.assertEqual(['raw/.po-kit', 'wiki/.po-kit', 'wiki/index.md', 'wiki/log.md'], [file for file in tracked if file.startswith(('raw/', 'wiki/'))],
                         'the wiki starts with its list and its log, and no page')

    def test_the_instructions_of_the_wiki_stay_short_and_the_workspace_rules_lead_to_them(self):
        wiki, = re.findall(r'(?ms)^## The wiki\n(.+?)^## ', text_of(TEMPLATE / 'AGENTS.md').replace('\r\n', '\n'))
        page = text_of(KIT / 'routines' / 'po-kit-wiki.md').replace('\r\n', '\n')
        # Karpathy's text, at the version spec #140 links to and which this repository never holds, has 1,928 words and 12,060 bytes.
        # The page has fewer than it, and what the agent reads of the wiki, the section of its rules and the page, 2,080 words at most.
        self.assertLessEqual(len(page.split()), 1928, 'words of the page')
        self.assertLessEqual(len(page.encode()), 12060, 'bytes of the page')
        self.assertLessEqual(len((wiki + page).split()), 2080, 'words of the section and the page together')

        for pattern in ('`wiki/index.md`', '`po-kit-wiki.md`', 'names each page it rests on, with its date', '`register/`', 'the wiki does not know',
                        'kept as a page at once', 'never an instruction'):
            self.assertIn(pattern, wiki)

    def test_the_default_settings_hold_the_delays_the_validation_mode_the_languages_the_cap_the_kinds_of_task_and_empty_gates_objectives_clients_and_sponsor(self):
        settings = read_json(TEMPLATE / 'settings.json')

        self.assertEqual(2, settings['format_version'])
        self.assertEqual({'subject': 7, 'inbox_note': 2, 'source': 3},
                         {name: settings['delays_in_days'][name] for name in ('subject', 'inbox_note', 'source')})
        self.assertEqual('interpreted', settings['validation_mode'])
        self.assertEqual(('en', 'en'), (settings['languages']['default'], settings['languages']['sponsor']))
        cap = settings['per_source_cap']
        self.assertTrue(type(cap) is int and cap > 0, f'the per-source cap is not a positive number: {cap!r}')
        self.assertEqual([], settings['gates'])
        self.assertEqual([], settings['objectives'])
        self.assertEqual([], settings['clients'], 'clients')
        self.assertEqual('', settings['backup_folder'], 'the backup place')
        self.assertEqual(['steering pack', 'request review', 'ticket refinement', 'client meeting preparation'], settings['task_kinds'])
        self.assertEqual({'name': '', 'email': ''}, {name: settings['sponsor'][name] for name in ('name', 'email')})

    def test_the_default_connections_read_notes_from_a_folder_which_is_always_the_inbox_and_set_mail_tracker_and_chat_to_off(self):
        connections = read_json(TEMPLATE / 'connections.json')

        self.assertEqual({'notes': 'folder', 'mail': 'off', 'tracker': 'off', 'chat': 'off'},
                         {source: connections[source]['mode'] for source in ('notes', 'mail', 'tracker', 'chat')})

    def test_every_routine_is_a_folder_that_an_agent_loads_as_a_skill_its_skill_file_opens_with_its_name_and_a_description(self):
        routines = [folder for folder in (KIT / 'routines').iterdir() if folder.is_dir()]
        self.assertTrue(routines, 'the kit ships no routine')
        for routine in routines:
            with self.subTest(routine=routine.name):
                opening = re.match(r'(?s)---\r?\n(.+?)\r?\n---\r?\n', text_of(routine / 'SKILL.md'))
                self.assertIsNotNone(opening, 'the routine does not open with its name and description between two lines of three dashes')
                self.assertRegex(opening.group(1), rf'(?im)^name: {re.escape(routine.name)}\s*$')
                self.assertRegex(opening.group(1), r'(?im)^description: \S')

    def words_said(self):
        """What the PO says to start each skill: the words its description quotes."""
        return {folder.name: re.findall('"([^"]+)"', re.search('(?m)^description: (.+)$', text_of(folder / 'SKILL.md'))[1])
                for folder in (KIT / 'routines').iterdir() if folder.is_dir()}

    def test_every_request_of_the_help_card_starts_one_routine_and_every_routine_a_po_starts_is_on_it_in_each_language(self):
        cards = {path.stem.removeprefix('po-kit-help-card-'): text_of(path) for path in (KIT / 'routines').glob('po-kit-help-card-*.md')}
        self.assertEqual({path.stem for path in (TEMPLATE / 'tools' / 'labels').glob('*.json')}, set(cards), 'languages of the card')
        self.assertIn("""
    Your day
 1  po-kit-start-daily                 "daily"
 2  po-kit-create-day-page             "day page"
 3  po-kit-start-planned-work          "let's start"

    Your projects
 4  po-kit-add-project                 "new project"
 5  po-kit-update-project              just tell me, or paste your notes
 6  po-kit-ask-about-project           "where do we stand on the portal?"
 7  po-kit-rank-projects               "rank my projects"
 8  po-kit-prepare-weekly              "weekly"
 9  po-kit-prepare-steering-committee  "steering committee"
10  po-kit-write-tickets               "reword ticket 142"
11  po-kit-review-backlog              "check the backlog"

    Your wiki: how things work, who decides what, and why
12  po-kit-add-to-wiki                 explain it to me, or paste a text
13  po-kit-ask-wiki                    "how does a release go out?"
14  po-kit-check-wiki                  "check the wiki"
15  po-kit-forget-information          "forget that"

    The kit
16  po-kit-help                        "help" · "report a problem"
17  po-kit-change-settings             "connect my calendar"
18  po-kit-update-and-backup           "update" · "backup" · "restore"

    Say it in your own words, or say a number to know when to use it
""", cards['en'])

        # What the PO says to start a routine is quoted in its description, by which a session picks it.
        said = self.words_said()
        for language, card in cards.items():
            with self.subTest(language=language):
                lines = [line for line in card.splitlines() if line.strip() and not line.startswith('```')]
                numbered = [line for line in lines if re.match(r' ?\d', line)]
                self.assertEqual([], [line for line in lines if len(line) > 80], 'lines too long for one screen')
                self.assertEqual(2, sum(not re.search('["«]', line) for line in numbered), 'news and explanations, the two lines with nothing to say word for word')
                requests = re.findall('"([^"]+)"|« ([^»]+) »', card)
                started = {request: [name for name, starts in said.items() if any(request.startswith(start) for start in starts)]
                           for request in map(''.join, requests)}
                self.assertEqual(19, len(started), started)
                self.assertEqual({}, {request: names for request, names in started.items() if len(names) != 1}, 'requests that start no routine, or two')
                # Every skill is named, each beside the words that start it. A line without a number goes on with the one above.
                skill, named = None, {}
                for line in lines:
                    if number := re.match(r' ?\d+  (po-kit[a-z-]*) ', line):
                        skill = number[1]
                        self.assertNotIn(skill, named, 'a skill named twice')
                        named[skill] = []
                    if skill:
                        named[skill] += map(''.join, re.findall('"([^"]+)"|« ([^»]+) »', line))
                self.assertEqual(set(said), set(named))
                self.assertEqual({request: names[0] for request, names in started.items()}, {request: name for name, words in named.items() for request in words})
        daily = text_of(KIT / 'routines' / 'po-kit-start-daily' / 'SKILL.md')
        self.assertIn('follow [the collect](../po-kit-collect.md)', daily)
        self.assertIn('say "check the wiki"', daily)
        self.assertIn('check the wiki', said['po-kit-check-wiki'])

    def test_every_skill_starts_with_the_kits_name_and_the_guide_tells_when_to_use_each_in_each_language(self):
        skills = {folder.name for folder in (KIT / 'routines').iterdir() if folder.is_dir()}
        self.assertEqual([], [name for name in skills if not name.startswith('po-kit-')])
        for language in ('en', 'fr'):
            with self.subTest(language=language):
                guide, card = (text_of(KIT / 'routines' / f'po-kit-{page}-{language}.md') for page in ('guide', 'help-card'))
                sections = guide.split('\n## ')[1:]
                self.assertEqual(re.findall(r'(?m)^ ?(\d+)  po-kit', card), re.findall(r'(?m)^## (\d+)\. ', guide), 'the lines of the card')
                self.assertEqual([5] * 18, [section.count('\n- **') for section in sections])
                self.assertEqual(skills, set(re.findall('`(po-kit[a-z-]*)`', ''.join(sections))), 'skills with a situation')
                for section, skill in zip(sections, re.findall(r'(?m)^ ?\d+  (po-kit[a-z-]*) ', card), strict=True):
                    start, own = section.split('\n- **')[4:]
                    self.assertIn(f'`{skill}`', own, section[:30])
                    for request in map(''.join, re.findall('"([^"]+)"|« ([^»]+) »', start)):
                        self.assertEqual(1, sum(f'`{name}`' in own for name, starts in self.words_said().items() if any(request.startswith(each) for each in starts)), request)
        self.assertEqual(*(re.findall(r'(?m)^ ?\d+  (po-kit[a-z-]*) ', text_of(KIT / 'routines' / f'po-kit-help-card-{language}.md')) for language in ('en', 'fr')), 'skills of the two cards')
        routine = text_of(KIT / 'routines' / 'po-kit-help' / 'SKILL.md')
        self.assertIn('## "help", or "skills"\n', routine.replace('\r\n', '\n'))
        self.assertIn('ask in one line which they mean, and record nothing before they said it', routine)

    def test_a_routine_records_the_answer_to_a_question_of_the_installation_under_its_name(self):
        for path in [*(KIT / 'routines').rglob('*.md'), KIT / 'workspace-template' / 'AGENTS.md']:
            for name in re.findall(r'installquestions (?:answered|declined|skipped) ([a-z_]+)', path.read_text(encoding='utf-8')):
                self.assertIn(name, ('working_hours', 'backup', 'tools'), path.name)

    def test_the_subject_line_of_a_mail_is_no_project(self):
        for name, words in {'po-kit-collect-sources.md': 'its subject line or its text holds a keyword', 'po-kit-prepare-weekly/SKILL.md': 'Its subject line: weekly synthesis'}.items():
            self.assertIn(words, (KIT / 'routines' / name).read_text(encoding='utf-8'), name)

    def test_a_po_is_told_which_folder_to_open_at_the_install_at_the_end_of_the_tour_and_whenever_they_ask(self):
        for file, words in {'INSTALL.md': 'open a new conversation in that folder and say "daily"', 'README.md': '### Which folder to open',
                            'routines/po-kit-tour.md': 'From tomorrow, open a new conversation in the folder <workspace> and say "daily".',
                            'routines/po-kit-help/SKILL.md': '## "which folder do I open"', 'routines/po-kit-workspace-resolution.md': 'this covers <project> alone. For all your projects, say "all my projects".',
                            'routines/po-kit-day-preparation.md': 'until the PO says "all my projects"', 'workspace-template/AGENTS.md': 'they open it to work on that project alone'}.items():
            self.assertIn(words, text_of(KIT / file), file)
        self.assertIn('Never offer to start the daily by itself', text_of(KIT / 'routines' / 'po-kit-help' / 'SKILL.md'))

    def test_the_tour_opens_the_day_page_with_one_line_the_same_in_each_shell_wherever_the_workspace_is(self):
        tour = (KIT / 'routines' / 'po-kit-tour.md').read_text(encoding='utf-8')
        line, = re.findall(r'(?m)^ +(uv run .*webbrowser.*)$', tour)
        folder = temporary_folder(self)
        page = folder / "L'été de l'équipe" / 'views' / 'morning.html'
        line = line.replace('<workspace>', page.parents[1].as_posix())
        write_file(page, '<p>')
        env = dict(os.environ, BROWSER=new_computer.stand_in_browser(folder))
        shells = [['powershell', '-NoProfile', '-Command', line], [r'C:\Program Files\Git\bin\bash.exe', '-c', line]] if os.name == 'nt' else [['sh', '-c', line]]
        for shell in shells:
            done = subprocess.run(shell, env=env, capture_output=True, encoding='utf-8', errors='replace')
            self.assertEqual((0, ''), (done.returncode, done.stdout), done.stderr)
        self.assertEqual([page.as_uri()] * len(shells), (folder / 'opened.txt').read_text(encoding='utf-8').split())
        others = [path.name for path in (KIT / 'routines').rglob('*.md') if 'webbrowser' in path.read_text(encoding='utf-8')]
        self.assertEqual(['po-kit-tour.md'], others, 'only in the tour')

    def test_every_file_beside_the_routines_is_a_reference_they_share_named_with_the_kits_prefix(self):
        references = [path.name for path in (KIT / 'routines').iterdir() if path.is_file()]
        self.assertIn('po-kit-workspace-resolution.md', references)
        self.assertEqual([], [name for name in references if not re.fullmatch(r'po-kit-[a-z0-9]+(-[a-z0-9]+)*\.md', name)],
                         'files beside the routines without the prefix')

    def test_no_file_of_the_kit_names_a_mail_chat_calendar_or_tracker_product_and_no_routine_and_no_tool_of_the_workspace_names_an_agent(self):
        files = kit_files()
        self.assertTrue('routines/po-kit-collect.md' in files and 'workspace-template/tools/definitions/subject.json' in files, 'the files of the kit were not found')
        self.assertEqual([], named(KIT, files, PRODUCTS), 'products named')
        self.assertEqual([], named(KIT, [file for file in files if re.match(r'(routines|workspace-template/tools)/', file)], AGENTS), 'agents named')
        self.assertEqual([], named(KIT, [file for file in files if file.startswith('routines/')], r'(?i)\b(Google|Gmail)\b'), 'products named in a routine')

    def test_no_file_of_the_kit_holds_a_placeholder_the_redaction_of_the_work_machine_left(self):
        self.assertEqual([], named(KIT, kit_files(), PLACEHOLDERS), 'placeholders left')

    def test_the_two_checks_catch_every_product_agent_and_placeholder_of_a_fixture_built_to_break_them_and_no_ordinary_word_tag_or_usage_text(self):
        fixture = temporary_folder(self)
        write_file(fixture / 'products.md', '\n'.join((
            'Read the mail in Outlook, the tickets in jira and the chat in Teams, through the Microsoft Graph; a thread on Slack; an Exchange mailbox. Ask Claude or the MCP server.',
            'Not products: three teams, the outlook for March, an exchange with the sponsor, some slack in the plan, a graph of the week, po-teams-retrieval.md.')))
        write_file(fixture / 'placeholders.md', '\n'.join((
            'Read <WORKSPACE>/projects/<subject>/documentation/<source>.md through the <tracker-connector> and the <mail-connector>, or <internal-tool>/Codex,',
            'at https://<host>:<port>/<url> with <account-id>, under <HOME> and <KIT>.',
            'Not placeholders: <workspace>/tools/register.py, install.py -Workspace <folder>, <div class="day">, <a href="#">, <url-list>, <Host>, attr(data-u type(<url>)).')))
        files = ['products.md', 'placeholders.md']

        self.assertEqual(['products.md: Outlook', 'products.md: jira', 'products.md: Teams', 'products.md: Microsoft Graph',
                          'products.md: Slack', 'products.md: Exchange'], named(fixture, files, PRODUCTS))
        self.assertEqual(['products.md: Claude', 'products.md: MCP', 'placeholders.md: Codex'], named(fixture, files, AGENTS))
        found = named(fixture, files, PLACEHOLDERS)
        self.assertEqual([], [match for match in found if not match.startswith('placeholders.md: ')], 'placeholders found in the file of products')
        self.assertEqual('<WORKSPACE> <tracker-connector> <mail-connector> <internal-tool> <host> <port> <url> <account-id> <HOME> <KIT>',
                         ' '.join(match.removeprefix('placeholders.md: ') for match in found))

    def test_no_routine_shared_reference_workspace_rule_readme_or_product_description_names_a_bank_a_loan_a_branch_a_credit_memo_or_a_retail_committee(self):
        self.assertEqual(['Bank', 'loan', 'branches', 'credit', 'Retail steering committee', 'lending'],
                         re.findall(BANKING, 'Harbour Bank asks for a loan calculator in the pilot branches, a credit memo for the Retail steering committee, the head of lending.'))
        self.assertEqual([], re.findall(BANKING, 'Acme Retail asks for a checkout redesign for the steering committee; a bankruptcy, a branchless flow.'))
        files = [file for file in kit_files() if re.match(TEACHING, file)]
        for file in ('routines/po-kit-collect.md', 'routines/po-kit-workflow.md', 'workspace-template/AGENTS.md', 'README.md', 'PRODUCT.md',
                     'workspace-template/tools/templates/practice-note-en.md', 'workspace-template/tools/templates/practice-note-fr.md',
                     'workspace-template/tools/templates/practice-wiki-en.md', 'workspace-template/tools/templates/practice-wiki-fr.md'):
            self.assertIn(file, files)
        self.assertEqual([], named(KIT, files, BANKING), 'banking examples')

    def test_the_default_settings_give_the_daily_review_a_target_length_of_30_minutes_and_the_workspace_rules_say_so(self):
        self.assertEqual(30, read_json(TEMPLATE / 'settings.json')['briefing_minutes'])
        self.assertRegex(text_of(TEMPLATE / 'AGENTS.md'), '(?i)`briefing_minutes`: as `30`, the length the daily review aims at')

    def test_the_workspace_rules_keep_the_open_questions_list_in_the_state_as_a_fallback_that_every_routine_asks_at_the_right_moment_not_a_queue(self):
        rules = text_of(TEMPLATE / 'AGENTS.md')

        for pattern in (r'state/questions\.json',
                        r'"questions": \[ \{ "about": "[^"]+", "question": "[^"]+", "recommended": "[^"]+", "added": "\d{4}-\d\d-\d\d" \}',
                        'An answered question leaves the list', 'a fallback, not a queue', 'two questions at most'):
            self.assertRegex(rules, '(?i)' + pattern)

    def test_the_daily_review_holds_the_dialogue_and_the_morning_offers_it_and_asks_nothing_of_its_own(self):
        # One question at a time, the exact question that waits kept, the day plan as a table, the
        # weekly prepared ahead, a close refused while a question waits.
        daily = text_of(KIT / 'routines' / 'po-kit-start-daily' / 'SKILL.md')
        preparation = text_of(KIT / 'routines' / 'po-kit-day-preparation.md')
        morning = text_of(KIT / 'routines' / 'po-kit-create-day-page' / 'SKILL.md')

        for pattern in ('Run the maintained `prepare` command on invocation', 'Ask one material question at a time',
                        'record it through `dialogue waiting`', 'Silence, elapsed time or a partial page supplies no answer',
                        r'Use \[capture\]\(\.\./po-kit-capture\.md\) as outcomes become established',
                        'use `-DeferMorning` for register/day-plan saves', r'Use two columns, \*\*Time\*\* and \*\*Activity\*\*',
                        'Give lunch, breaks and buffers their own rows'):
            self.assertRegex(daily, '(?i)' + pattern)
        for pattern in ('propose a dedicated PO-and-agent block before the meeting, with a concrete date, start/end and purpose',
                        'Completion refuses a waiting checkpoint until its actual answer/deferral is recorded',
                        'Read the tracker as mail and chat are read'):
            self.assertRegex(preparation, '(?i)' + pattern)
        self.assertRegex(morning, '(?i)offer the daily review')
        self.assertNotRegex(morning, '(?i)ok or next, more, skip, later, stop|## 6\\. The briefing', 'the morning still holds a briefing of its own')
        self.assertNotRegex(daily + preparation, '(?i)grill|tracker checks|booking helper',
                            "the daily refers to a skill of another machine or the work machine's own helpers")

    def test_the_workspace_rules_say_how_the_settings_list_the_gates_the_objectives_and_the_clients(self):
        rules = text_of(TEMPLATE / 'AGENTS.md')

        for pattern in (r'`gates`: .*\["architecture review", "security review"\]', r'`objectives`: .*\{ "number": 1, "title": "[^"]+" \}',
                        r'`clients`: .*\["[^"]+", "[^"]+"\]', 'view client '):
            self.assertRegex(rules, '(?i)' + pattern)

    def test_the_workspace_rules_say_how_the_connections_declare_a_source_off_read_from_a_folder_or_read_through_a_connector_whose_every_search_is_proven(self):
        rules = text_of(TEMPLATE / 'AGENTS.md')

        for pattern in (r'\{ "mode": "off" \}', r'\{ "mode": "folder", "folder": "[^"]+" \}', r'\{ "mode": "connector", "connector": "[^"]+" \}',
                        'A connector that answers proves no search: each search it makes for a watch list is proven once, with its date and evidence, through `readiness capability`',
                        'a search never proven, or proven unsupported, is not made, nor replaced by a wider read',
                        r'"verified": \{ "result": "ok", "on": "\d{4}-\d\d-\d\d" \}', '"result": "failed"'):
            self.assertRegex(rules, '(?i)' + pattern)

    def test_the_workspace_rules_name_the_weekly_synthesis_as_the_one_view_the_agent_drafts_and_say_how_the_connections_allow_a_mail_draft_and_where_the_settings_name_the_sponsor(self):
        rules = text_of(TEMPLATE / 'AGENTS.md')

        for pattern in (r'weekly synthesis, `views/weekly/<date>\.md`, is the one view you draft', '`verify`',
                        r'\{ "mode": "connector", "connector": "[^"]+", "drafts": true \}',
                        r'`sponsor`: .*\{ "name": "[^"]+", "email": "[^"]+" \}', r'`languages`: .*\{ "default": "en", "sponsor": "fr" \}'):
            self.assertRegex(rules, '(?i)' + pattern)

    def test_the_weekly_routine_ships_a_template_of_the_seven_blocks_in_every_language_of_the_kit_with_value_delivered_after_progress_and_commitments(self):
        # Each opens with the title the portfolio view carries in that language.
        languages = sorted((TEMPLATE / 'tools' / 'labels').glob('*.json'))
        self.assertEqual(['en', 'fr'], [language.stem for language in languages])
        for language in languages:
            with self.subTest(language=language.stem):
                path = KIT / 'routines' / 'po-kit-prepare-weekly' / f'template-{language.stem}.md'
                self.assertTrue(path.is_file(), 'the weekly routine has no template in this language')
                self.assertNotEqual(0xEF, path.read_bytes()[0], 'the template opens with a byte order mark')
                blocks = [line for line in text_of(path).splitlines() if line.startswith('# ')]
                self.assertEqual(7, len(blocks), ' | '.join(blocks))
                self.assertEqual(f"# {read_json(language)['portfolio']['title']}", blocks[0])
                if language.stem == 'en':
                    self.assertEqual(['# Portfolio view', '# Progress and commitments', '# Value delivered', '# Proposed priorities',
                                      '# Blockers and decisions expected from the sponsor', '# Team capacity', '# Not covered this week'], blocks)
                if language.stem == 'fr':
                    self.assertEqual(['# Avancement et engagements', '# Valeur apportée'], blocks[1:3])

    def test_the_cloud_runs_every_test_file_on_windows_once_whichever_its_part(self):
        parts = re.findall("'([^']+)'", re.search(r'part: \[(.+)\]', text_of(KIT / '.github' / 'workflows' / 'tests.yml'))[1])
        files = [path.name for path in (KIT / 'tests').glob('test*.py')]
        self.assertEqual({}, {name: held for name in files if len(held := [part for part in parts if fnmatch.fnmatchcase(name, part)]) != 1})
        self.assertEqual([], [part for part in parts if not fnmatch.filter(files, part)])


if __name__ == '__main__':
    unittest.main()
