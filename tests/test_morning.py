"""The morning page: views/morning.html, written by the register tool from the register. The day page
of #43 holds the blocks of the morning in its pending view, in the look of docs/design/morning-handoff;
the stamp of the page is under its sources. Ported from morning.tests.ps1.

The readers of the page below serve the other tests of the day page too: items, alerts, start and
meetings. A pattern starts with (?i) where PowerShell's -match ignored case; [regex]::Matches minded it."""
import html
import re
import subprocess
import unittest

from helpers import (applied, new_workspace, po, read_json, record_operation, set_collect_proposal, set_proposal,
                     subject_operation, workspace_with_subject, write_file, write_json)

# Monday 2 March 2026: its week runs to Sunday 8 March.
EARLY = '2026-03-02T07:12:00+01:00'


# --- Reading the page -------------------------------------------------------------------------

def read_page(workspace):
    return (workspace / 'views' / 'morning.html').read_text(encoding='utf-8')


def first_match(pattern, text):
    """What a pattern matches first in a text, or '' as PowerShell's $Matches left nothing."""
    found = re.search(pattern, text)
    return found[0] if found else ''


def block(page, name):
    """The HTML of one block of the page, found by its identifier; '' when it is absent."""
    return first_match(f'(?is)<section class="block pg" id="{name}".*?</section>', page)


def block_order(page):
    return ' '.join(re.findall('<section class="block pg" id="([a-z]+)"', page))


def count(html_block):
    """The counts that open a block, as text. The link to the source limits of the block is not a count."""
    found = re.search('(?is)<span class="count">(.*?)</span></h2>', html_block)
    if found:
        counts = re.sub('(?i)(?: \u00B7 |, )?<a class="coverage-link".*?</a>', '', found[1])
        return html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', '', counts)).strip())
    return None


def text(html_text):
    """Some HTML as a reader sees it: its tags as spaces, its spaces as one."""
    return html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', html_text)).strip())


def ids(html_text):
    """The identifiers of the records the lines of some HTML name, in order."""
    return ' '.join(re.findall('<span class="ref"><span class="subj">[^<]*</span> &middot; <span class="ref-id">([^<]+)</span>', html_text))


def row(html_text, record):
    """The HTML of the line that names a record."""
    return first_match(f'(?is)<li class="row[^"]*">(?:(?!</li>).)*&middot; <span class="ref-id">{record}</span>.*?</li>', html_text)


def button(html_text):
    """The label and the request of the first button of some HTML."""
    found = re.search('(?i)<button class="ask[^"]*" type="button" data-ask="([^"]*)"><svg class="i" aria-hidden="true"><use href="#i-copy"/></svg>'
                      '<span class="lbl">([^<]*)</span></button>', html_text)
    return html.unescape(f'{found[2]} | {found[1]}') if found else None


# --- The workspace of the day -----------------------------------------------------------------

def day_workspace(test):
    """A workspace of Example Bank seen on Monday 2 March 2026, whose week runs to Sunday 8 March:
      C-2026-001  the PO owes the sponsor, due Thu 26 Feb: late
      C-2026-002  the PO owes the tech lead, due today
      C-2026-003  the PO owes, due Thu 5 Mar: this week
      C-2026-004  the PO owes, due Fri 13 Mar: later
      C-2026-005  the tech lead owes the PO, due Fri 27 Feb: late
      C-2026-006  the architect owes the PO, due Wed 4 Mar: this week
      C-2026-007  the tech lead owes the architect: not the PO's
      C-2026-008  the PO owed it, done
      D-2026-001  pending, awaited from the PO by Wed 4 Mar
      D-2026-002  pending, awaited from the sponsor by Fri 27 Mar
      D-2026-003  taken"""
    workspace = new_workspace(test)
    c = lambda **fields: record_operation('commitment', subject='line 1', **fields)
    d = lambda **fields: record_operation('decision', subject='line 1', **fields)
    # The notes were read this morning, and the other sources are off.
    set_proposal(workspace, {
        'collected_at': '2026-03-02T06:50:00+01:00', 'sources_read': [{'source': 'notes', 'cutoff': '2026-03-02T06:50:00+01:00', 'items': 0}],
        'operations': [
            subject_operation(),
            c(title='Send the onboarding figures', owner='the PO', owed_to='the sponsor', due_date='2026-02-26'),
            c(title='Confirm the test scope', owner='the PO', owed_to='the tech lead', due_date='2026-03-02'),
            c(title='Review the target journey', owner='the PO', due_date='2026-03-05'),
            c(title='Draft the pilot timeline', owner='the PO', due_date='2026-03-13'),
            c(title='Deliver the test accounts', owner='the tech lead', owed_to='the PO', due_date='2026-02-27'),
            c(title='Send the hosting options', owner='the architect', owed_to='the PO', due_date='2026-03-04'),
            c(title='Share the sequence diagrams', owner='the tech lead', owed_to='the architect', due_date='2026-03-03'),
            c(title='Book the committee room', owner='the PO', due_date='2026-03-03', status='done'),
            d(title='Choose the pilot branches', needed_from='the PO', needed_by='2026-03-04'),
            d(title='Fund the second pilot', needed_from='the sponsor', needed_by='2026-03-27'),
            d(title='Keep the paper option', status='taken', decided_by='the sponsor')]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def mail_from_a_folder(workspace):
    connections = read_json(workspace / 'connections.json')
    connections['mail'] = {'mode': 'folder', 'folder': 'exports\\mail'}
    write_json(workspace / 'connections.json', connections)


def morning(test, workspace, *args, now=EARLY):
    """Runs morning through the launcher, and fails the test unless it writes the page."""
    run = po(workspace, 'morning', *args, '-Now', now)
    test.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
    return run


class MorningTests(unittest.TestCase):
    def test_morning_writes_views_morning_html_one_self_contained_file_utf8_without_a_byte_order_mark_its_blocks_in_order(self):
        """Ported from morning.tests.ps1."""
        workspace = workspace_with_subject(self)

        run = morning(self, workspace)

        self.assertRegex(run.stdout, r'(?i)views\\morning\.html', 'output')
        self.assertNotEqual(0xEF, (workspace / 'views' / 'morning.html').read_bytes()[0], 'the page opens with a byte order mark')
        page = read_page(workspace)
        self.assertRegex(page, '(?i)^<!doctype html>', 'first line of the page')
        self.assertRegex(page, '(?i)<meta charset="utf-8">', 'the page says its encoding')
        self.assertRegex(page, '(?i)<style>', 'inline styles')
        self.assertRegex(page, '(?i)<script>', 'inline script')
        # The page's script builds a URL of its own location: url( in a style sheet is what loads.
        self.assertNotRegex(page, r'(?i)(src|href)="(https?:)?//|<link|@import|(?-i:url)\(', 'the page loads something from elsewhere')
        self.assertEqual('first owe owed decisions messages backlog start sort', block_order(page),
                         'blocks of the page, in order: the suggestions of the day, then the pending view')

    def test_each_line_is_in_its_block_the_earliest_date_first(self):
        """Ported from morning.tests.ps1: what the PO owes, what is owed to the PO, the decisions
        awaited from the PO and from others."""
        workspace = day_workspace(self)

        morning(self, workspace)

        page = read_page(workspace)
        self.assertEqual('C-2026-001 C-2026-002 C-2026-003 C-2026-004', ids(block(page, 'owe')), 'lines of What you owe')
        self.assertEqual('C-2026-005 C-2026-006', ids(block(page, 'owed')), 'lines of What others owe you')
        decisions = block(page, 'decisions')
        self.assertRegex(decisions, '(?is)<h3 class="grp">Awaited from you</h3>\\s*<ul class="rows">(?:(?!<h3).)*D-2026-001</span>(?:(?!<h3).)*'
                                    '<h3 class="grp">You are waiting for</h3>(?:(?!<h3).)*D-2026-002</span>', 'decisions under their groups')
        self.assertNotRegex(decisions, '(?i)D-2026-003', 'a taken decision is listed')
        self.assertNotRegex(page, '(?i)C-2026-007|C-2026-008', 'a commitment that is not the PO, or is done, is listed')
        self.assertRegex(row(page, 'C-2026-001'), '(?i)Send the onboarding figures</span> <span class="who">to the sponsor</span>', 'who a line of What you owe is for')
        self.assertRegex(row(page, 'C-2026-005'), '(?i)<span class="who">from the tech lead</span>', 'who owes a line of What others owe you')
        self.assertRegex(row(page, 'D-2026-002'), '(?i)<span class="who">from the sponsor</span>', 'who a decision is awaited from')

    def test_each_block_opens_on_its_counts_and_the_command_prints_them_one_block_per_line(self):
        """Ported from morning.tests.ps1."""
        workspace = day_workspace(self)

        run = morning(self, workspace)

        page = read_page(workspace)
        self.assertEqual('1 late, 1 due today, 1 this week, 1 later', count(block(page, 'owe')), 'counts of What you owe')
        self.assertEqual('1 late, 1 this week', count(block(page, 'owed')), 'counts of What others owe you')
        self.assertEqual('1 awaited from you, 1 you are waiting for, 1 this week, 1 later', count(block(page, 'decisions')), 'counts of Decisions')
        self.assertRegex(run.stdout, '(?im)^What you owe 1 late, 1 due today, 1 this week, 1 later, Mail: off; Tracker: off; Chat: off$', 'counts printed for What you owe')
        self.assertRegex(run.stdout, '(?im)^Decisions 1 awaited from you, 1 you are waiting for, 1 this week, 1 later, Mail: off; Tracker: off; Chat: off$', 'counts printed for Decisions')

    def test_a_late_line_is_red_a_line_due_today_or_this_week_amber_a_later_line_neither(self):
        """Ported from morning.tests.ps1: a late line is red with a warning icon and how late it is, a
        line due today or this week amber with a clock icon and its word, a later line neither."""
        workspace = day_workspace(self)

        morning(self, workspace)

        page = read_page(workspace)
        self.assertRegex(row(page, 'C-2026-001'), '(?i)<li class="row prow is-late">\\s*<span class="when"><svg class="i" aria-hidden="true"><use href="#i-alert"/></svg>'
                                                  '<b>Thu 26</b> <span class="lag">4 days late</span>', 'the late line')
        self.assertRegex(row(page, 'C-2026-005'), '(?i)<span class="lag">3 days late</span>', 'how late the line owed is')
        self.assertRegex(row(page, 'C-2026-002'), '(?i)<li class="row prow is-soon">\\s*<span class="when"><svg class="i" aria-hidden="true"><use href="#i-clock"/></svg>'
                                                  '<b>Today</b>', 'the line due today')
        self.assertRegex(row(page, 'C-2026-003'), '(?i)<li class="row prow is-soon">\\s*<span class="when"><svg class="i" aria-hidden="true"><use href="#i-clock"/></svg>'
                                                  '<b>Thu 5</b> <span class="lag">this week</span>', 'the line due this week')
        self.assertRegex(row(page, 'C-2026-004'), '(?i)<li class="row prow">\\s*<span class="when"><b>Fri 13</b></span>', 'the later line')

    def test_each_line_carries_a_button_that_copies_a_request_for_the_agent(self):
        """Ported from morning.tests.ps1: a reminder for what is owed late, a nudge for what is owed
        within three working days."""
        workspace = day_workspace(self)

        morning(self, workspace)

        page = read_page(workspace)
        self.assertEqual('Prepare it | Help me prepare C-2026-001: Send the onboarding figures', button(row(page, 'C-2026-001')), 'button of a line the PO owes')
        self.assertEqual('Draft reminder | Draft the reminder for C-2026-005', button(row(page, 'C-2026-005')), 'button of a line owed late')
        self.assertEqual('Nudge | Draft a nudge for C-2026-006', button(row(page, 'C-2026-006')), 'button of a line owed within three working days')
        self.assertEqual('Prepare it | Help me prepare decision D-2026-001: Choose the pilot branches', button(row(page, 'D-2026-001')), 'button of a decision awaited from the PO')
        self.assertEqual("What's missing | Show what D-2026-002 is still waiting for", button(row(page, 'D-2026-002')), 'button of a later decision awaited from others')
        # A request the clipboard refuses shows in a field to copy by hand.
        self.assertRegex(page, '(?i)<textarea id="request-text" readonly', 'the field to copy by hand')

    def test_a_block_that_holds_nothing_its_sources_all_read_is_its_heading_and_none_on_one_line(self):
        """Ported from morning.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collect_proposal(workspace, '2026-03-02T06:50:00+01:00', ['notes'])
        applied(self, workspace, '-Today', '2026-03-02')

        morning(self, workspace)

        page = read_page(workspace)
        for name, heading in (('owe', 'What you owe'), ('owed', 'What others owe you'), ('decisions', 'Decisions'), ('sort', 'To sort')):
            self.assertRegex(block(page, name), f'(?i)^<section class="block pg" id="{name}" aria-labelledby="h-{name}">\\r?\\n<h2 id="h-{name}">{heading} '
                                                f'<span class="count">none[^\\n]*</span></h2>\\r?\\n</section>$', f'the empty block {name}')
            self.assertEqual('none', count(block(page, name)), f'the count of the empty block {name}')

    def test_when_the_last_collect_did_not_read_a_source_each_block_says_so_empty_or_not_and_so_does_the_bar(self):
        """Ported from morning.tests.ps1."""
        workspace = day_workspace(self)
        mail_from_a_folder(workspace)

        po(workspace, 'morning', '-Now', EARLY)

        page = read_page(workspace)
        # Each block keeps its counts and leads, one click away, to what its sources did not cover.
        self.assertEqual('1 late, 1 due today, 1 this week, 1 later', count(block(page, 'owe')), 'counts of What you owe')
        self.assertEqual('none', count(block(page, 'sort')), 'counts of To sort')
        self.assertRegex(block(page, 'sort'), '(?i)<a class="coverage-link" href="#source-limits-sort">', 'the link of To sort to its source limits')
        unread = 'Mail: not covered by last settled collection; current check unconfirmed'
        self.assertRegex(page, f'(?is)<section class="queue-limits" id="source-limits-sort">.*?<span class="warn"><svg class="i" aria-hidden="true">'
                               f'<use href="#i-warn"/></svg> {unread}', 'what To sort says as a warning, with an icon and words, not in red')
        self.assertNotRegex(page, '(?i)class="late"><svg[^>]*><use href="#i-alert"/></svg> Mail', 'a source not read said in red')
        self.assertRegex(page, f'(?i)<p class="sources">{unread}; Tracker: off; Chat: off</p>', 'what the sources of the page say')

    def test_the_bar_is_the_stamp_of_the_page(self):
        """Ported from morning.tests.ps1: the date, when it was written, the sources read and by which
        collect, those not read or off, and the register state."""
        workspace = day_workspace(self)
        mail_from_a_folder(workspace)

        po(workspace, 'morning', '-Now', EARLY)

        page = read_page(workspace)
        state = subprocess.run(['git', '-C', str(workspace), 'rev-parse', 'HEAD:register'], capture_output=True, text=True, check=True).stdout.strip()[:12]
        self.assertRegex(page, '(?i)<h1>Monday 2 March</h1>', 'the date')
        self.assertRegex(page, '(?i)Generated <time datetime="2026-03-02T07:12:00\\+01:00">07:12</time>', 'when the page was written')
        self.assertRegex(page, '(?i)<p class="sources"><span class="src">[^\\n]*Last settled collection: 2026-03-02T06:50:00\\+01:00; covered sources: Inbox notes\\.</span> '
                               f'<span class="src">Off: tracker, chat, calendar</span> <span class="src">Register state {state}</span></p>', 'the sources and the register state')
        self.assertRegex(page, '(?i)<p class="sources">Mail: not covered by last settled collection; current check unconfirmed; Tracker: off; Chat: off</p>', 'the source not read')
        self.assertRegex(page, '(?i)<title>Your day \u00B7 Monday 2 March</title>', 'the title of the page')

        fresh = workspace_with_subject(self)
        po(fresh, 'morning', '-Now', EARLY)
        self.assertRegex(read_page(fresh), '(?i)No collect has run yet: no source is read', 'the bar before any collect')

    def test_to_sort_is_one_count_line_that_opens_in_place(self):
        """Ported from morning.tests.ps1: the pending proposal, each unclassified item and each stale subject."""
        workspace = day_workspace(self)
        write_file(workspace / 'state' / 'unclassified.md', '- 2026-02-27 | mail from the tech lead | Who owns the queue screens?\n'
                                                            '- 2026-03-02 | inbox/corridor.md | The branch network asks for a demo.\n')
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Send the demo dates')]})

        # The subject was last updated on 2 March, and is stale more than seven days later.
        morning(self, workspace, now='2026-03-12T07:12:00+01:00')

        sort = block(read_page(workspace), 'sort')
        self.assertRegex(sort, '(?is)^<section class="block pg" id="sort"[^>]*>\\s*<details class="fold">\\s*<summary>\\s*<h2 id="h-sort">To sort <span class="count">',
                         'the count line opens in place')
        self.assertEqual('4: 1 proposal waiting for your yes, 2 unclassified, 1 stale subject(s)', count(sort), 'counts of To sort')
        self.assertRegex(sort, '(?i)<b>Proposal</b></span>\\s*<span class="what"><span class="t">1 line\\(s\\) waiting for your yes</span></span>', 'the pending proposal')
        self.assertRegex(sort, '(?i)<span class="t">Who owns the queue screens\\?</span> <span class="who">mail from the tech lead</span></span>\\s*'
                               '<span class="ref">collected Fri 27</span>', 'an unclassified item')
        self.assertRegex(sort, '(?i)<b>10 days</b></span>\\s*<span class="what"><span class="t">Mobile onboarding</span> <span class="who">stale subject: '
                               'no update since Mon 2</span></span>\\s*<span class="ref">mobile-onboarding</span>', 'the stale subject')
        self.assertRegex(sort, '(?i)data-ask="Show what is still open on mobile-onboarding"', 'the request for the stale subject')

    def test_the_lines_due_later_than_this_week_fold_beyond_a_short_list_while_late_today_and_this_week_lines_never_fold(self):
        """Ported from morning.tests.ps1."""
        workspace = new_workspace(self)
        later = [record_operation('commitment', title=f'Later task {n}', subject='line 1', owner='the PO', due_date=f'2026-03-1{n}') for n in range(1, 7)]
        late = [record_operation('commitment', title=f'Late task {n}', subject='line 1', owner='the PO', due_date=f'2026-02-1{n}') for n in range(1, 7)]
        set_proposal(workspace, {'operations': [subject_operation(), *later, *late]})
        applied(self, workspace, '-Today', '2026-03-02')

        po(workspace, 'morning', '-Now', EARLY)

        owe = block(read_page(workspace), 'owe')
        folds = re.search('(?is)^(.*)<details class="more">(.*)$', owe)
        self.assertTrue(folds, 'nothing folds')
        shown, folded = folds[1], folds[2]
        self.assertEqual('C-2026-007 C-2026-008 C-2026-009 C-2026-010 C-2026-011 C-2026-012', ids(shown), 'lines shown')
        self.assertRegex(folded, '(?i)<span class="closed-label">Show 6 more</span>', 'what the fold says')
        self.assertEqual('C-2026-001 C-2026-002 C-2026-003 C-2026-004 C-2026-005 C-2026-006', ids(folded), 'lines folded')

    def test_the_labels_are_in_the_default_language_of_the_settings_and_another_language_can_be_asked_for(self):
        """Ported from morning.tests.ps1: what the records say is not translated."""
        workspace = day_workspace(self)
        settings = read_json(workspace / 'settings.json')
        settings['languages']['default'] = 'fr'
        write_json(workspace / 'settings.json', settings)

        morning(self, workspace)

        page = read_page(workspace)
        self.assertRegex(page, '(?i)<html lang="fr">', 'language of the page')
        self.assertRegex(page, '(?i)<h1>Lundi 2 mars</h1>', 'the date')
        self.assertRegex(page, '(?i)<h2 id="h-owe">Ce que vous devez <span class="count"><span class="late">1 en retard</span>', 'heading of What you owe')
        self.assertRegex(row(page, 'C-2026-001'), '(?i)<b>jeu\\. 26</b> <span class="lag">4 jours de retard</span>', 'a late line')
        self.assertRegex(row(page, 'C-2026-001'), '(?i)Send the onboarding figures', 'the title of a record')

        po(workspace, 'morning', 'en', '-Now', EARLY)
        self.assertRegex(read_page(workspace), '(?i)<html lang="en">', 'language asked for')
        run = po(workspace, 'morning', 'xx', '-Now', EARLY)
        self.assertEqual(1, run.returncode, 'exit code in a language without labels')

    def test_what_a_record_says_is_shown_as_text_markup_or_a_place_of_the_page_in_a_title_stays_as_written(self):
        """Ported from morning.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), record_operation(
            'commitment', title='Check <b>bold</b> & {{blocks}} "quotes"', subject='line 1', owner='the PO')]})
        applied(self, workspace, '-Today', '2026-03-02')

        po(workspace, 'morning', '-Now', EARLY)

        line = row(read_page(workspace), 'C-2026-001')
        self.assertRegex(line, '(?i)<span class="t">Check &lt;b&gt;bold&lt;/b&gt; &amp; \\{\\{blocks\\}\\} &quot;quotes&quot;</span>', 'the title on the page')
        self.assertRegex(line, '(?i)data-ask="Help me prepare C-2026-001: Check &lt;b&gt;bold&lt;/b&gt; &amp; \\{\\{blocks\\}\\} &quot;quotes&quot;"', 'the title in the request')
        self.assertRegex(line, '(?i)<li class="row prow">\\s*<span class="when"></span>', 'a line without a date')

    def test_morning_replaces_the_page_at_each_run_and_apply_commits_it_with_the_rest_of_the_views(self):
        """Ported from morning.tests.ps1."""
        workspace = day_workspace(self)
        po(workspace, 'morning', '-Now', EARLY)
        po(workspace, 'morning', '-Now', '2026-03-03T07:12:00+01:00')
        self.assertRegex(read_page(workspace), '(?i)<h1>Tuesday 3 March</h1>', 'the page of the second run')

        set_collect_proposal(workspace, '2026-03-03T07:00:00+01:00', ['notes'])
        # The launcher writes the page again after a save, and leaves that page to the next commit:
        # -DeferMorning keeps the page apply committed, as the register tool run alone did.
        run = po(workspace, 'apply', '-Today', '2026-03-03', '-DeferMorning')

        self.assertEqual(0, run.returncode, f'exit code of apply, with output: {run.stdout}')
        git = lambda *args: subprocess.run(['git', '-C', str(workspace), *args], capture_output=True, text=True, check=True).stdout
        self.assertEqual('', git('status', '--porcelain', 'views').strip(), 'views left uncommitted')
        self.assertRegex(git('show', '--stat', '--format=', 'HEAD'), '(?i)views/morning\\.html', 'files of the commit')


if __name__ == '__main__':
    unittest.main()
