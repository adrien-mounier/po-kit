"""Backlog health: the alerts the agent keeps in state/backlog-alerts.json on the tickets of the watched
projects (a ticket open for work a decision dropped, two tickets for the same need, a ticket not ready
for a refinement session near, a stale ticket), checked by the register tool and counted on the
morning page. Ported from alerts.tests.ps1."""
import html
import re
import unittest

from helpers import KIT, applied, new_workspace, po, read_json, record_operation, set_proposal, snapshot, subject_operation, write_json
from test_morning import block, count, read_page

# Monday 2 March 2026; the onboarding refinement meets on Wednesday 4 March.
NOW = '2026-03-02T07:12:00+01:00'
REFINEMENT = {'start': '2026-03-04T10:00:00+01:00', 'end': '2026-03-04T11:00:00+01:00', 'title': 'Onboarding refinement', 'attendees': [], 'status': 'accepted'}


def alerts_workspace(test):
    """A workspace of Example Bank seen on Monday 2 March 2026, its tracker read from a folder:
      D-2026-001  taken: the paper form is dropped
      D-2026-002  taken, then superseded by D-2026-003
    The calendar snapshot, read today, holds the onboarding refinement of Wednesday 4."""
    workspace = new_workspace(test)
    connections = read_json(workspace / 'connections.json')
    connections['tracker'] = {'mode': 'folder', 'folder': 'exports/tracker'}
    connections['calendar'] = {'mode': 'folder', 'folder': 'exports\\calendar'}
    write_json(workspace / 'connections.json', connections)
    d = lambda **fields: record_operation('decision', **{'subject': 'line 1', 'status': 'taken', 'decided_by': 'the sponsor', **fields})
    set_proposal(workspace, {'operations': [
        subject_operation(watch_list={'people': ['the tech lead'], 'tracker_projects': ['ONB']}),
        d(title='Drop the paper form'),
        d(title='Keep the branch finder out of the pilot')]})
    applied(test, workspace, '-Today', '2026-03-01')
    set_proposal(workspace, {'operations': [record_operation('decision', title='Put the branch finder in the pilot', status='taken',
                                                             decided_by='the sponsor', supersedes='D-2026-002')]})
    applied(test, workspace, '-Today', '2026-03-02')
    set_calendar(workspace, dict(REFINEMENT, attendees=['the tech lead']))
    return workspace


def set_calendar(workspace, *meetings):
    write_json(workspace / 'state' / 'calendar.json', {'read_at': '2026-03-02T07:05:00+01:00', 'from': '2026-02-27', 'to': '2026-03-16',
                                                       'meetings': list(meetings), 'absences': []})


def meeting(day, title):
    return dict(REFINEMENT, start=f'2026-03-{day}T10:00:00+01:00', end=f'2026-03-{day}T11:00:00+01:00', title=title)


def alerts(**parts):
    """Valid alerts, one of each kind; a part given replaces a kind."""
    return {
        'contradictions': [{'ticket': 'ONB-150', 'title': 'Build the paper form fallback', 'decision': 'D-2026-001', 'why': 'the paper form is dropped'}],
        'duplicates': [{'ticket': 'ONB-163', 'title': 'Find the nearest branch', 'same_as': 'ONB-151', 'why': 'both let the customer find the branch nearest to them'}],
        'not_ready': [{'ticket': 'ONB-151', 'title': 'Branch finder', 'missing': ['acceptance criteria', 'estimate']},
                      {'ticket': 'ONB-152', 'title': 'Selfie check', 'missing': ['dependency'], 'waits_for': 'ONB-140'}],
        'stale': [{'ticket': 'ONB-120', 'title': 'Language switch', 'updated': '2025-12-15'}],
        **parts}


def set_alerts(workspace, value):
    write_json(workspace / 'state' / 'backlog-alerts.json', value)


def alerts_block(workspace):
    return block(read_page(workspace), 'backlog')


def rows(html_block):
    """Each line of the block as a reader sees it."""
    return [html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', line)).strip()) for line in re.findall('(?s)<li class="row[^"]*">.*?</li>', html_block)]


class AlertsTests(unittest.TestCase):
    def test_backlog_alerts_checks_the_alerts_lists_them_and_names_the_refinement_session_near_whose_tickets_not_ready_to_list(self):
        """Ported from alerts.tests.ps1: backlog alerts checks the alerts of state/backlog-alerts.json."""
        workspace = alerts_workspace(self)
        set_alerts(workspace, alerts())
        before = snapshot(workspace)

        run = po(workspace, 'backlog', 'alerts', '-Now', NOW)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?im)^Backlog alerts: 1 contradiction\\(s\\), 1 duplicate\\(s\\), 2 not ready, 1 stale; valid\\.$', 'the counts')
        self.assertRegex(run.stdout, '(?im)^- ONB-150 is open for work D-2026-001 dropped: the paper form is dropped$', 'a contradiction')
        self.assertRegex(run.stdout, '(?im)^- ONB-163 describes the same need as ONB-151: both let the customer find the branch nearest to them$', 'a duplicate')
        self.assertRegex(run.stdout, '(?im)^- ONB-152 is not ready: waits for ONB-140$', 'a ticket not ready')
        self.assertRegex(run.stdout, '(?im)^- ONB-120 is stale: no update for 77 days$', 'a stale ticket')
        self.assertRegex(run.stdout, '(?im)^Refinement session to prepare: Onboarding refinement on 2026-03-04\\. List under not_ready the tickets not ready for it\\.$',
                         'the refinement session')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_backlog_alerts_refuses_the_file_whole_saying_why(self):
        """Ported from alerts.tests.ps1: a decision missing, superseded or no decision, a ticket updated
        within the delay of a stale ticket, a ticket its own duplicate, a dependency without the ticket
        it waits for, and any field that names who works on a ticket."""
        workspace = alerts_workspace(self)
        against = lambda decision: {'contradictions': [{'ticket': 'ONB-150', 'title': 'Paper form', 'decision': decision, 'why': 'dropped'}]}
        for parts, reason in (
                (against('D-2026-009'), 'D-2026-009 is not in the register\\.'),
                (against('D-2026-002'), 'D-2026-002 is superseded by D-2026-003\\.'),
                (against('mobile-onboarding'), 'ONB-150: mobile-onboarding is no decision\\.'),
                ({'stale': [{'ticket': 'ONB-120', 'title': 'Language switch', 'updated': '2026-01-05'}]},
                 'ONB-120: updated 56 day\\(s\\) ago, it is not stale: a ticket is stale after 60 days without an update\\.'),
                ({'duplicates': [{'ticket': 'ONB-151', 'title': 'Branch finder', 'same_as': 'ONB-151', 'why': 'same'}]}, 'ONB-151: a ticket is no duplicate of itself\\.'),
                ({'not_ready': [{'ticket': 'ONB-152', 'title': 'Selfie check', 'missing': ['dependency']}]},
                 'ONB-152: a dependency not cleared names the ticket it waits for in waits_for\\.'),
                ({'not_ready': [{'ticket': 'ONB-152', 'title': 'Selfie check', 'missing': ['owner']}]},
                 "Alerts: field 'not_ready\\.missing' is 'owner'; allowed: acceptance criteria, estimate, dependency\\."),
                ({'stale': [{'ticket': 'ONB-120', 'title': 'Language switch', 'updated': '2025-12-15', 'assignee': 'the tech lead'}]},
                 "Alerts: unknown field 'stale\\.assignee'\\.")):
            set_alerts(workspace, alerts(**parts))
            run = po(workspace, 'backlog', 'alerts', '-Now', NOW)
            self.assertEqual(1, run.returncode, f'exit code for {reason}, with output: {run.stdout}')
            self.assertRegex(run.stdout, '(?im)^Backlog alerts refused: state\\\\backlog-alerts\\.json is left off the morning page\\.$', f'the refusal for {reason}')
            self.assertRegex(run.stdout, f'(?im)^- {reason}$', 'the reason')

    def test_the_delay_of_a_stale_ticket_and_the_words_that_show_a_refinement_session_are_settings(self):
        """Ported from alerts.tests.ps1: the delay of a stale ticket is delays_in_days.ticket of the
        settings, 60 days in the template, and the words that show a refinement session in a meeting
        title are refinement_words, "refinement" and "backlog grooming" in the template, whatever the case."""
        template = read_json(KIT / 'workspace-template' / 'settings.json')
        self.assertEqual(60, template['delays_in_days']['ticket'], 'the default delay')
        self.assertEqual('refinement, backlog grooming', ', '.join(template['refinement_words']), 'the default words')

        workspace = alerts_workspace(self)
        settings = read_json(workspace / 'settings.json')
        settings['delays_in_days']['ticket'] = 30
        settings['refinement_words'] = ['Sprint Planning']
        write_json(workspace / 'settings.json', settings)
        set_alerts(workspace, alerts(stale=[{'ticket': 'ONB-120', 'title': 'Language switch', 'updated': '2026-01-05'}]))
        set_calendar(workspace, REFINEMENT, meeting('05', 'Onboarding sprint planning'), meeting('12', 'Payments sprint planning'))

        run = po(workspace, 'backlog', 'alerts', '-Now', NOW)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?im)^- ONB-120 is stale: no update for 56 days$', 'stale after the delay of the settings')
        self.assertRegex(run.stdout, '(?im)^Refinement session to prepare: Onboarding sprint planning on 2026-03-05\\.', "the session the settings' words show")
        self.assertNotRegex(run.stdout, '(?i)Onboarding refinement|Payments sprint planning',
                            f'a meeting the words do not show, or one beyond five working days, is named: {run.stdout}')

        (workspace / 'state' / 'backlog-alerts.json').unlink()
        set_calendar(workspace)
        run = po(workspace, 'backlog', 'alerts', '-Now', NOW)
        self.assertEqual(0, run.returncode, f'exit code without alerts, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?im)^No backlog alerts: state\\\\backlog-alerts\\.json does not exist\\.$', 'without the file')
        self.assertRegex(run.stdout, '(?im)^No refinement session within five working days', 'without a session near')

    def test_the_morning_page_counts_the_backlog_alerts(self):
        """Ported from alerts.tests.ps1: a red line per ticket open for work a decision dropped, then
        the duplicates, the tickets not ready for the refinement session near and the stale ones, folded."""
        workspace = alerts_workspace(self)
        set_alerts(workspace, alerts())

        run = po(workspace, 'morning', '-Now', NOW)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        backlog = alerts_block(workspace)
        self.assertEqual('1 contradict(s) a decision, 1 possible duplicate(s), 2 not ready for Onboarding refinement, Wed 4, 1 stale', count(backlog),
                         'counts of the backlog alerts')
        self.assertRegex(backlog, '(?i)<span class="count"><span class="late">1 contradict\\(s\\) a decision</span>', 'the contradiction counted in red')
        self.assertEqual('\n'.join([
            'ONB-150 Build the paper form fallback against D-2026-001: the paper form is dropped mobile-onboarding Show conflict',
            'ONB-163 Find the nearest branch same need as ONB-151: both let the customer find the branch nearest to them Compare',
            'ONB-151 Branch finder not ready: no acceptance criteria, no estimate What it needs',
            'ONB-152 Selfie check not ready: waits for ONB-140 What it needs',
            'ONB-120 Language switch stale: no update for 77 days Close or keep']), '\n'.join(rows(backlog)), 'the lines, in order')
        self.assertRegex(backlog, '(?is)</ul>\\s*<details class="more">.*ONB-163', 'the lines after the contradictions folded')
        self.assertRegex(backlog, '(?i)data-ask="Compare ONB-163 with ONB-151 and tell me which to keep"', 'the PO decides on a duplicate')
        self.assertRegex(run.stdout, '(?im)^Backlog alerts 1 contradict\\(s\\) a decision, 1 possible duplicate\\(s\\), 2 not ready for Onboarding refinement, '
                                     'Wed 4, 1 stale, Tracker: .*$', 'what morning prints')

        # With two refinement sessions near, the page names each.
        set_calendar(workspace, REFINEMENT, meeting('06', 'Payments refinement'))
        po(workspace, 'morning', '-Now', NOW)
        self.assertEqual('1 contradict(s) a decision, 1 possible duplicate(s), 2 not ready for Onboarding refinement, Wed 4; Payments refinement, Fri 6, 1 stale',
                         count(alerts_block(workspace)), 'counts with two sessions near')

        # With no refinement session near, the tickets not ready are left off.
        set_calendar(workspace)
        po(workspace, 'morning', '-Now', NOW)
        backlog = alerts_block(workspace)
        self.assertEqual('1 contradict(s) a decision, 1 possible duplicate(s), 1 stale', count(backlog), 'counts without a session near')
        self.assertNotRegex(backlog, '(?i)ONB-152', f'a ticket not ready is shown with no session near: {backlog}')

    def test_without_backlog_alerts_the_block_says_the_agent_wrote_none_and_alerts_refused_could_not_be_written(self):
        """Ported from alerts.tests.ps1: without backlog alerts the block says the agent wrote none;
        alerts refused leave the block saying they could not be written, and morning prints why."""
        workspace = alerts_workspace(self)

        po(workspace, 'morning', '-Now', NOW)

        self.assertEqual('the agent wrote nothing for it', count(alerts_block(workspace)), 'without the file')

        set_alerts(workspace, alerts(contradictions=[{'ticket': 'ONB-150', 'title': 'Paper form', 'decision': 'D-2026-002', 'why': 'dropped'}]))
        run = po(workspace, 'morning', '-Now', NOW)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        backlog = alerts_block(workspace)
        self.assertRegex(read_page(workspace), '(?is)id="source-limits-backlog">.*?<span class="warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> '
                                               'could not be written</span>', 'refused, in the source limits of the block')
        self.assertNotRegex(backlog, '(?i)ONB-1', f'a line of the refused file is shown: {backlog}')
        self.assertRegex(run.stdout, '(?im)^Not verified: state\\\\backlog-alerts\\.json\\..*\\n- D-2026-002 is superseded by D-2026-003\\.$', 'what morning prints')


if __name__ == '__main__':
    unittest.main()
