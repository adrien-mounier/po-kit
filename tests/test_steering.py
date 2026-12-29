"""The steering pack: a deck of six slides that the register tool writes for a steering committee,
views/steering/<date>.html, from the register and the agent's commentary, and that the morning page
offers five working days ahead."""
from functools import cache, partial
import html
import re
import shutil
import unittest

from helpers import (KIT, block, edit_json, folder_of_the_run, git, made_workspace, new_workspace, po, read_json, read_page, record_operation,
                     set_proposal, snapshot, subject_operation, succeeded, temporary_folder, update_operation, write_file, write_json)
from test_benefits import benefit_operation, measure_operation

# Monday 2 March 2026; the retail steering committee meets on Monday 9 March, five working days on.
STEERING_NOW = '2026-03-02T07:12:00+01:00'
COMMITTEE = '2026-03-09'
DECK = f'views/steering/{COMMITTEE}.html'


def meeting(start, end, title):
    return {'start': start, 'end': end, 'title': title, 'attendees': ['the sponsor'], 'status': 'accepted'}


def committee_meeting(title='Retail steering committee', day=COMMITTEE):
    return meeting(f'{day}T10:00:00+01:00', f'{day}T12:00:00+01:00', title)


def set_steering_calendar(workspace, *meetings):
    """Declares the calendar as read from a folder, and leaves the snapshot the morning routine wrote
    from it today."""
    edit_json(workspace / 'connections.json', lambda connections: connections.update(calendar={'mode': 'folder', 'folder': 'exports/calendar'}))
    write_json(workspace / 'state' / 'calendar.json', {'read_at': '2026-03-02T07:05:00+01:00', 'from': '2026-02-27', 'to': '2026-03-16',
                                                       'meetings': list(meetings), 'absences': []})


def steering_workspace(test):
    """A workspace of Example Bank seen on Monday 2 March 2026; built once for all tests, then copied
    for each:
      mobile-onboarding          value 4, feasibility 4, risk 2, work changes: yes
      credit-memo-drafting       Harbour Bank; value 5, feasibility 3; marked yes for the mark the settings
                                 name, "AI Act high-risk"
      complaint-triage-assistant not scored
      B-2026-001  onboarding time: baseline 40, target 20 minutes, 31 measured on 27 February
      D-2026-001  taken on 20 February by the sponsor
      D-2026-002  pending, awaited from the retail steering committee by 9 March
      D-2026-003  pending, awaited from the architect
      D-2026-004  taken, then superseded by D-2026-005
      R-2026-001  urgent; R-2026-002 watch
      C-2026-001  the tech lead owes the test accounts, due 25 February: late
      C-2026-002  the PO owes the pilot report, due 20 March
    The calendar snapshot, read today, holds the committee and a meeting of today."""
    workspace = temporary_folder(test) / 'workspace'
    shutil.copytree(built_steering(), workspace)
    return workspace


def scored(title, value, feasibility, **more):
    return subject_operation(title=title, value_score=value, value_reason='It saves hours.', feasibility_score=feasibility,
                             feasibility_reason='The data is at hand.', **more)


@cache
def built_steering():
    built = made_workspace(folder_of_the_run('po-kit-tests-steering-') / 'workspace')
    edit_json(built / 'settings.json', lambda settings: settings.update(clients=['Harbour Bank', 'North Bank'], mark='AI Act high-risk'))
    decision, risk, commitment = (partial(record_operation, kind) for kind in ('decision', 'risk', 'commitment'))
    set_proposal(built, {'operations': [
        scored('Mobile onboarding', 4, 4, risk_score=2, risk_reason='A person checks each file.', work_changes='yes', work_changes_reason='Branch staff stop keying forms.'),
        scored('Credit memo drafting', 5, 3, clients=['Harbour Bank'], mark=True, mark_reason='It feeds a credit decision.'),
        subject_operation(title='Complaint triage assistant', horizon='later'),
        benefit_operation(subject='line 1', current_value=31, measured_on='2026-02-27', source={'where': 'inbox/pilot review.md', 'read_on': '2026-03-02'}),
        decision(title='Open the pilot to two branches', subject='line 1', status='taken', decided_by='the sponsor', date_of_fact='2026-02-20'),
        decision(title='Fund the second wave', subject='line 1', needed_from='the retail steering committee', needed_by='2026-03-09'),
        decision(title='Choose the hosting', subject='line 2', needed_from='the architect'),
        decision(title='Keep the paper option', subject='line 1', status='taken', decided_by='the sponsor', date_of_fact='2026-02-24'),
        risk(title='The pilot branches are not staffed', subject='line 1', severity='urgent'),
        risk(title='The scanner supplier may withdraw', subject='line 1'),
        commitment(title='Deliver the test accounts', subject='line 1', owner='the tech lead', owed_to='the PO', due_date='2026-02-25'),
        commitment(title='Write the pilot report', subject='line 1', owner='the PO', due_date='2026-03-20')]})
    run = po(built, 'apply', '-Today', '2026-02-27')
    if run.returncode:
        raise AssertionError(f'exit code when recording the portfolio, with output: {run.stdout}')
    set_proposal(built, {'operations': [record_operation('decision', title='Drop the paper option', status='taken', decided_by='the sponsor',
                                                         date_of_fact='2026-02-27', supersedes='D-2026-004')]})
    run = po(built, 'apply', '-Today', '2026-03-02')
    if run.returncode:
        raise AssertionError(f'exit code when superseding the decision, with output: {run.stdout}')
    set_steering_calendar(built, committee_meeting(),
                          {**meeting('2026-03-02T14:00:00+01:00', '2026-03-02T15:00:00+01:00', 'Onboarding design session'), 'attendees': ['the tech lead']})
    return built


def steer(workspace, *args):
    return po(workspace, 'steering', *args, '-Now', STEERING_NOW)


def steered(test, workspace):
    """Writes the deck of the committee, and fails the test unless it is written; gives the deck."""
    succeeded(test, workspace, 'steering', COMMITTEE, '-Now', STEERING_NOW)
    return read_deck(workspace)


def read_deck(workspace, day=COMMITTEE):
    return (workspace / 'views' / 'steering' / f'{day}.html').read_bytes().decode('utf-8')


def as_read(text):
    """Text of a page as a reader sees it: its tags as spaces, its spaces as one, no space before a
    stop, a comma, a semicolon or a colon, its characters decoded."""
    return html.unescape(re.sub(r' ([.,;:])', r'\1', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', text))).strip())


def slide(deck, name):
    """The text of a slide, as a reader sees it; the test fails when the deck has no such slide."""
    found = re.search(rf'(?s)<section class="slide[^"]*" id="slide-{name}".*?</section>', deck)
    if not found:
        raise AssertionError(f'the deck has no slide {name}')
    return as_read(found[0])


def deck_text(deck):
    """The text of the whole deck, as a reader sees it."""
    return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', re.sub(r'(?s)<head>.*?</head>', '', deck))).strip())


def slide_names(deck):
    return ' '.join(re.findall(r'<section class="slide[^"]*" id="slide-([a-z]+)', deck))


def slide_count(deck, name):
    """How many slides a list slide takes: the first, then each continued one."""
    return len(re.findall(rf'<section class="slide[^"]*" id="slide-{name}(?:-\d+)?"', deck))


def assert_deck_whole(test, workspace, deck):
    """Every slide numbered out of the slides built, the deck verified."""
    count = deck.count('<section class="slide')
    numbers = [f'{shown}/{of}' for shown, of in re.findall(r'<footer class="s-foot">.*?<span>(\d+) / (\d+)</span></footer>', deck)]
    test.assertEqual(' '.join(f'{number}/{count}' for number in range(1, count + 1)), ' '.join(numbers), 'the slide numbers')
    test.assertNotRegex(deck, r'(?i)And \d+ more', 'a list of the deck is cut short')
    test.assertEqual(0, po(workspace, 'verify', DECK).returncode, 'verify on the deck')


def french_labels():
    return read_json(KIT / 'workspace-template' / 'tools' / 'labels' / 'fr.json')


def first_block(test, workspace):
    """The Do first block of the morning page; the test fails when the page has none."""
    found = block(read_page(workspace), 'first')
    test.assertTrue(found, 'the Do first block of the morning page')
    return found


# What a deck template of the organisation may not hold: a script, an address outside the page, a
# file share, and any address that is not an embedded image or a place in the page.
REACHES_OUT = (
    '<script>alert(1)</script>', '<SCRIPT src="brand.js"></SCRIPT>', '<iframe src="brand.html"></iframe>', '<object data="brand.svg"></object>', '<embed src="brand.svg">',
    '<meta http-equiv="refresh" content="0; url=brand.html">', '<div onclick="go()">Harbour Group</div>', '<body onload = "go()">',
    '<style>@import "brand.css";</style>', '<style>@import url(https://fonts.example.com/brand.css);</style>',
    '<link rel="stylesheet" href="https://fonts.example.com/brand.css">', '<style>body { background: url(http://cdn.example.com/logo.png); }</style>',
    '<style>body { background: url( "//cdn.example.com/logo.png"); }</style>',
    '<img src="https://cdn.example.com/logo.png">', '<img src="//cdn.example.com/logo.png">', "<img src='//cdn.example.com/logo.png'>",
    '<img srcset="logo.png 1x, https://cdn.example.com/logo2.png 2x">', '<img srcset="logo.png 1x, //cdn.example.com/logo2.png 2x">',
    '<a href="http://intranet.example.com/">Harbour Group</a>',
    # An address hidden behind a character reference or a CSS escape, a file share, a script
    # address, and any address that is not an embedded image or a place in the page.
    '<img src="&#104;ttps://cdn.example.com/a.png">', '<img src="&#47;&#47;cdn.example.com/b.png">', '<img src="&colon;//cdn.example.com/b.png">',
    r'<style>body { background: url(\68ttps://cdn.example.com/c.png); }</style>', r'<style>body { background: image-set("\68ttps://cdn.example.com/h.png" 1x); }</style>',
    '<style>body { background: image-set("data:image/png;base64,iVBORw0KGgo=" 1x, "https://cdn.example.com/h2.png" 2x); }</style>',
    '<style>body { background: url(brand/logo.png); }</style>',
    '<style>@import url(data:text/css;base64,QGltcG9ydCB1cmwoaHR0cHM6Ly9jZG4uZXhhbXBsZS5jb20veC5jc3MpOw==);</style>',
    r'<img src="\\files.example.com\share\d.png">', r'<link rel="stylesheet" href="\\files.example.com\f.css">', r'<base href="\\files.example.com\"><link rel="icon" href="g.ico">',
    '<a href="javascript:alert(1)">Harbour Group</a>', '<img src="logo.png">', '<img srcset="data:image/png;base64,iVBORw0KGgo= 1x, //cdn.example.com/x.png 2x">',
    '<svg><use href="//cdn.example.com/e.svg#i"/></svg>', '<svg><image xlink:href="brand.svg"/></svg>', '<form action="//forms.example.com/"></form>',
    '<video poster="cover.png"></video>', '<table background="paper.png"></table>', '<a href="#x" ping="https://track.example.com/">Harbour Group</a>',
    '<link rel="preload" as="image" imagesrcset="//cdn.example.com/x.png 1x">',
    '<img alt=">" onerror="go()" src="data:image/png;base64,iVBORw0KGgo=">', '<img/onerror="go()" src="data:image/png;base64,iVBORw0KGgo=">',
    '<meta name=">" http-equiv="refresh" content="0; url=brand.html">',
    '<link rel="stylesheet" href="data:text/css;base64,Ym9keXtiYWNrZ3JvdW5kOnVybChodHRwczovL2Nkbi5leGFtcGxlLmNvbS94LnBuZyl9">',
    # image-set() takes an address from a variable or behind a comment: it is refused whole.
    '<style>body { --u: "https://cdn.example.com/v.png"; background-image: image-set(var(--u)); }</style>',
    '<style>body { background-image: -webkit-image-set(var(--u) 1x); }</style>',
    """<style>body { background-image: image-set(/*"data:image/x*/'https://cdn.example.com/k.png'); }</style><!-- " ) -->""",
    '<style>body { background: IMAGE-SET("data:image/png;base64,iVBORw0KGgo=" 1x); }</style>',
    # A frame runs an embedded image as a page; a link reads an embedded image as a style sheet.
    '</head><frameset rows="*"><frame src="data:image/svg+xml;base64,PHN2Zy8+"></frameset><head>', '<link rel="stylesheet" href="data:image/png;base64,Ym9keXt9">',
    '<LINK rel="icon" href="data:image/png;base64,iVBORw0KGgo=">', '<style>div { background-image: attr(data-u type(<url>)); }</style>')


class SteeringTests(unittest.TestCase):
    def test_steering_date_writes_the_deck_of_that_committee_six_slides_in_a_fixed_order_one_per_landscape_page_readable_with_no_script_and_no_network(self):
        workspace = steering_workspace(self)

        run = succeeded(self, workspace, 'steering', COMMITTEE, '-Now', STEERING_NOW)

        self.assertRegex(run.stdout, r'views\\steering\\2026-03-09\.html', 'where the deck is')
        deck = read_deck(workspace)
        self.assertEqual('title portfolio value decisions risks next', ' '.join(re.findall(r'<section class="slide[^"]*" id="slide-([a-z]+)"', deck)), 'the slides, in order')
        self.assertRegex(deck, r'@page\s*\{\s*size:\s*A4 landscape', 'a landscape page')
        self.assertRegex(deck, r'\.slide\s*\{[^}]*break-after:\s*page', 'one slide per page')
        self.assertRegex(deck, r'\.slide\s*\{[^}]*break-inside:\s*avoid', 'a slide never cut')
        self.assertNotRegex(deck, r'(?i)<script|<link|<img|https?:|@import|url\(', 'the deck needs a script or the network')
        self.assertRegex(slide(deck, 'title'), r'Retail steering committee .*Monday 9 March 2026', 'the title slide names the meeting of the calendar and its date')
        self.assertRegex(slide(deck, 'title'), r'Generated: 2026-03-02T07:12:00\+01:00\.', 'the title slide carries the stamp')
        self.assertRegex(slide(deck, 'next'), r'\b6 / 6\b', 'the slide number')

    def test_the_portfolio_slide_ranks_the_scored_subjects_by_value_times_feasibility_with_risk_the_mark_under_its_name_and_whether_the_work_changes_beside_the_score_then_names_those_not_scored(self):
        workspace = steering_workspace(self)

        text = slide(steered(self, workspace), 'portfolio')

        self.assertIn('Rank Project Value x feasibility Value Feasibility Risk AI Act high-risk Work changes 1 Mobile onboarding [mobile-onboarding] 16 4 4 2 - Yes '
                      '2 Credit memo drafting [credit-memo-drafting] Harbour Bank 15 5 3 - Yes -', text, 'the ranked rows')
        self.assertIn('Not scored yet: Complaint triage assistant [complaint-triage-assistant].', text, 'the projects not scored')
        self.assertIn('Risk, AI Act high-risk and whether the work changes stand beside the score, never in it.', text, 'the note')

    def test_with_no_mark_named_the_portfolio_slide_has_no_mark_column_and_its_note_names_none_in_french_too(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [update_operation('credit-memo-drafting', mark=None, mark_reason=None)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        edit_json(workspace / 'settings.json', lambda settings: settings.update(mark=''))

        text = slide(steered(self, workspace), 'portfolio')

        self.assertIn('Rank Project Value x feasibility Value Feasibility Risk Work changes 1 Mobile onboarding [mobile-onboarding] 16 4 4 2 Yes '
                      '2 Credit memo drafting [credit-memo-drafting] Harbour Bank 15 5 3 - -', text, 'the ranked rows, with no mark column')
        self.assertIn('Risk and whether the work changes stand beside the score, never in it.', text, 'the note')
        self.assertNotIn('mark', text.lower(), 'a mark on the slide, with none named')

        edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(sponsor='fr'))
        text = slide(steered(self, workspace), 'portfolio')
        self.assertIn('Rang Projet Valeur x faisabilité Valeur Faisabilité Risque Le travail change 1 ', text, 'the French header, with no mark column')
        self.assertIn('Le risque et le changement du travail sont à côté de la note, jamais dedans.', text, 'the French note')

    def check_portfolio_hides_no_subject(self, count):
        workspace = steering_workspace(self)
        more = [subject_operation(title=f'Use case {i} for the branch advisers of Example Bank', value_score=4, value_reason='It saves hours.',
                                  feasibility_score=2, feasibility_reason='The data is scattered.') for i in range(3, count)]
        more.append(subject_operation(title='Fraud alert explanation for branch advisers', value_score=1, value_reason='It helps a little.', feasibility_score=1,
                                      feasibility_reason='Nothing is ready.', mark=True, mark_reason='It feeds a fraud decision.'))
        set_proposal(workspace, {'operations': more})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        deck = steered(self, workspace)

        text = deck_text(deck)
        for title in [f'Use case {i} for the branch advisers of Example Bank' for i in range(3, count)] + ['Mobile onboarding', 'Credit memo drafting']:
            self.assertIn(title, text, f'the project {title}')
        self.assertRegex(text, rf'\b{count} Fraud alert explanation for branch advisers \[fraud-alert-explanation-for-branch-advisers\] 1 1 1 - Yes',
                         'the project marked yes ranked last, with its mark')
        first = re.search(r'<h2 id="h-portfolio">The portfolio, ranked \(1/(\d)\)</h2>', deck)
        self.assertIsNotNone(first, 'the first portfolio slide, marked as continued')
        slides = int(first[1])
        self.assertGreater(slides, 1, 'the first portfolio slide, marked as continued')
        self.assertIn(f'<h2 id="h-portfolio-{slides}">The portfolio, ranked ({slides}/{slides})</h2>', deck, 'the last portfolio slide')
        self.assertEqual(f"title {' '.join(['portfolio'] * slides)} value decisions risks next", slide_names(deck), 'the slides, in order')
        assert_deck_whole(self, workspace, deck)

    def test_the_portfolio_slide_hides_no_subject_with_9_scored_the_ranking_goes_on_over_slides_of_the_same_title_marked_as_continued_and_the_high_risk_one_ranked_last_is_there_with_its_mark(self):
        self.check_portfolio_hides_no_subject(9)

    def test_the_portfolio_slide_hides_no_subject_with_15_scored_the_ranking_goes_on_over_slides_of_the_same_title_marked_as_continued_and_the_high_risk_one_ranked_last_is_there_with_its_mark(self):
        self.check_portfolio_hides_no_subject(15)

    def test_every_list_slide_hides_nothing_benefits_decisions_risks_and_commitments_late_beyond_what_a_slide_holds_go_on_over_slides_of_the_same_title_marked_as_continued_in_french_too(self):
        workspace = steering_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(sponsor='fr'))
        source = {'where': 'inbox/pilot review.md', 'read_on': '2026-03-02'}
        operations = []
        for i in range(1, 13):
            operations += [
                benefit_operation(title=f'Gain {i} of the onboarding pilot', metric='Minutes per file', current_value=31, measured_on='2026-03-02', source=source),
                record_operation('decision', title=f'Taken decision {i} of the pilot', status='taken', decided_by='the sponsor', date_of_fact='2026-03-02'),
                record_operation('decision', title=f'Committee decision {i} of the pilot', needed_from='the retail steering committee', needed_by='2026-03-20'),
                record_operation('decision', title=f'Other decision {i} of the pilot', needed_from='the architect'),
                record_operation('risk', title=f'Risk {i} of the pilot'),
                record_operation('commitment', title=f'Late commitment {i} of the pilot', owner='the tech lead', due_date='2026-02-26')]
        set_proposal(workspace, {'operations': operations})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        deck = steered(self, workspace)

        text = deck_text(deck)
        for kind in ('Gain', 'Taken decision', 'Committee decision', 'Other decision', 'Risk', 'Late commitment'):
            for i in range(1, 13):
                self.assertRegex(text, rf'\b{kind} {i} of (?:the|the onboarding) pilot\b', f'{kind} {i}')
        french = french_labels()
        for name in ('value', 'decisions', 'risks'):
            heading = re.escape(french['steering'][f'{name}_heading'])
            self.assertRegex(html.unescape(deck), rf'<h2 id="h-{name}-2">{heading} \(2/\d\)</h2>', f'the {name} slide continued')
        assert_deck_whole(self, workspace, deck)

    def test_a_list_slide_holds_the_rows_their_estimated_height_allows_not_a_fixed_number_long_titles_carry_the_rows_of_each_list_slide_over_to_continued_slides_and_every_title_is_there(self):
        workspace = steering_workspace(self)
        long = ' for the branch advisers, the call centre and the private banking arm of Example Bank in every region'
        operations = []
        for i in range(1, 5):
            operations += [
                benefit_operation(title=f'Gain {i} of the pilot{long}{long}', metric='Minutes per file', current_value=31, measured_on='2026-03-02',
                                  source={'where': 'inbox/pilot review.md', 'read_on': '2026-03-02'}),
                record_operation('decision', title=f'Taken decision {i}{long}', status='taken', decided_by='the sponsor', date_of_fact='2026-03-02'),
                record_operation('risk', title=f'Risk {i}{long}{long}'),
                record_operation('commitment', title=f'Late commitment {i}{long}{long}', owner='the tech lead', due_date='2026-02-26')]
        for i in range(1, 4):
            operations += [
                subject_operation(title=f'Use case {i}{long}{long}', value_score=3, value_reason='It saves hours.', feasibility_score=3, feasibility_reason='The data is at hand.'),
                record_operation('decision', title=f'Committee decision {i}{long}', needed_from='the retail steering committee', needed_by='2026-03-20')]
        operations.append(record_operation('decision', title=f'Other decision 1{long}', needed_from='the architect'))
        set_proposal(workspace, {'operations': operations})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        deck = steered(self, workspace)

        # Five projects, five benefits, six decisions taken, four awaited from the committee and two
        # from others, six risks and five commitments late: what a slide of short titles holds. The
        # titles of a hundred characters fill two lines, those of two hundred four.
        for name in ('portfolio', 'value', 'decisions', 'risks'):
            self.assertGreater(slide_count(deck, name), 1, f'the {name} slide continued, with long titles')
        text = deck_text(deck)
        titles = [title for i in range(1, 5) for title in (f'Gain {i} of the pilot', f'Taken decision {i}', f'Risk {i}', f'Late commitment {i}')]
        titles += [title for i in range(1, 4) for title in (f'Use case {i}', f'Committee decision {i}')] + ['Other decision 1']
        for title in titles:
            self.assertIn(f'{title}{long}', text, f'the title {title}')
        assert_deck_whole(self, workspace, deck)

    def test_a_run_of_letters_longer_than_a_line_counts_as_the_lines_it_fills_once_wrapped_four_risks_each_holding_an_identifier_of_140_letters_go_on_to_a_continued_slide(self):
        workspace = steering_workspace(self)
        letters = ('EXAMPLEBANK' * 13)[:140]
        set_proposal(workspace, {'operations': [record_operation('risk', title=f'Risk {i} {letters}') for i in range(1, 5)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        deck = steered(self, workspace)

        self.assertGreater(slide_count(deck, 'risks'), 1, 'the risks slide continued')
        assert_deck_whole(self, workspace, deck)

    def test_the_commentary_of_a_slide_counts_in_what_it_holds_eight_risks_share_a_slide_with_a_sentence_of_commentary_and_go_on_to_a_continued_slide_under_a_commentary_of_four_lines(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [record_operation('risk', title=f'Risk {i} of the pilot') for i in range(1, 7)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        write_json(workspace / 'state' / 'steering.json', {'risks': 'The test accounts are late [C-2026-001].'})

        self.assertEqual(1, slide_count(steered(self, workspace), 'risks'), 'the risks slides, under one sentence')

        sentence = ' The branches of the pilot wait on them, and the committee should know that the second wave depends on the same accounts.'
        write_json(workspace / 'state' / 'steering.json', {'risks': f'The test accounts are late [C-2026-001].{sentence}{sentence}{sentence}'})
        deck = steered(self, workspace)

        self.assertEqual(2, slide_count(deck, 'risks'), 'the risks slides, under four lines')
        text = deck_text(deck)
        for i in range(1, 7):
            self.assertRegex(text, rf'\bRisk {i} of the pilot \[R-', f'risk {i}')
        assert_deck_whole(self, workspace, deck)

    def test_the_value_slide_sets_each_benefit_in_play_against_its_target_baseline_latest_value_with_the_day_it_was_measured_target_and_who_measures_it(self):
        workspace = steering_workspace(self)

        text = slide(steered(self, workspace), 'value')

        self.assertRegex(text, r'^Value delivered Benefit Baseline Latest value Target Measured by Halve the time to open an account \[B-2026-001\] Mobile onboarding . '
                               r'Time a customer takes to open an account 40 minutes 31 minutes measured 27 Feb 2026 20 minutes the head of retail operations',
                         'the benefit against its target')

    def test_the_decisions_slide_lists_those_taken_since_the_last_committee_and_those_awaited_from_the_committee_first_a_superseded_decision_is_never_shown(self):
        workspace = steering_workspace(self)

        text = slide(steered(self, workspace), 'decisions')

        self.assertIn('Taken since 9 Feb 2026 Open the pilot to two branches [D-2026-001] the sponsor, 20 Feb 2026 Drop the paper option [D-2026-005] the sponsor, '
                      '27 Feb 2026 Awaited from the committee Fund the second wave [D-2026-002] from the retail steering committee, by 9 Mar 2026 '
                      'Awaited from others Choose the hosting [D-2026-003] from the architect', text, 'the decisions')
        self.assertNotIn('D-2026-004', text, 'the superseded decision is shown')

        # With a deck of the last committee stored, the decisions are those taken since it met.
        shutil.copyfile(workspace / DECK, workspace / 'views' / 'steering' / '2026-02-23.html')
        text = slide(steered(self, workspace), 'decisions')

        self.assertIn('Taken since 23 Feb 2026 Drop the paper option [D-2026-005]', text, 'the decisions since the last deck')
        self.assertNotIn('D-2026-001', text, 'a decision taken before the last committee is shown')

    def test_a_decision_is_awaited_from_the_committee_when_who_it_is_needed_from_names_the_committee_or_a_steering_word_as_a_whole_word_whatever_the_case(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [record_operation('decision', title='Approve the pilot budget', needed_from='The Committee'),
                                                record_operation('decision', title='Name the data owner', needed_from='the subcommittee chair')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        text = slide(steered(self, workspace), 'decisions')

        self.assertIn('Awaited from the committee Fund the second wave [D-2026-002] from the retail steering committee, by 9 Mar 2026 Approve the pilot budget '
                      '[D-2026-006] from The Committee Awaited from others Choose the hosting [D-2026-003] from the architect Name the data owner [D-2026-007] '
                      'from the subcommittee chair', text, 'the decisions awaited')

    def test_the_risks_slide_lists_the_open_risks_the_urgent_first_and_the_commitments_late_in_red_with_how_late_they_are(self):
        workspace = steering_workspace(self)

        deck = steered(self, workspace)

        text = slide(deck, 'risks')
        self.assertIn('Open risks Urgent The pilot branches are not staffed [R-2026-001] Mobile onboarding Watch The scanner supplier may withdraw [R-2026-002] '
                      'Mobile onboarding Commitments late Deliver the test accounts [C-2026-001] the tech lead owes it, due 25 Feb 2026, 5 day(s) late', text,
                      'the risks and the commitment late')
        self.assertNotIn('C-2026-002', text, 'a commitment not late is shown')
        self.assertRegex(deck, r'<span class="late">[^<]*<svg[^>]*>.*?</svg> due 25 Feb 2026', 'the commitment late is in red')

    def test_verify_checks_a_deck_as_it_checks_the_weekly_synthesis_it_passes_on_the_deck_written_and_fails_once_a_record_it_cites_is_superseded_or_when_its_stamp_is_cut(self):
        workspace = steering_workspace(self)
        deck = steered(self, workspace)

        run = succeeded(self, workspace, 'verify', DECK)

        self.assertRegex(run.stdout, r'^Verified: views/steering/2026-03-09\.html carries its stamp, and the \d+ record\(s\)', 'output')

        write_file(workspace / DECK, re.sub(r'<p>Register state: [^<]*</p>', '', deck))
        run = po(workspace, 'verify', DECK)
        self.assertEqual(1, run.returncode, f'exit code with the stamp cut, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?m)^- The stamp is absent', 'the stamp cut')

        write_file(workspace / DECK, deck)
        set_proposal(workspace, {'operations': [record_operation('decision', title='Fund the second wave from the Q3 budget', status='taken', decided_by='the sponsor',
                                                                 date_of_fact='2026-03-03', supersedes='D-2026-002')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-03')
        run = po(workspace, 'verify', DECK)
        self.assertEqual(1, run.returncode, f'exit code once a record it cites is superseded, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?m)^- D-2026-002 is superseded by D-2026-006\.$', 'the record superseded')

    def test_the_agents_commentary_of_state_steering_json_goes_on_its_slides_citing_records_as_a_view_does_and_the_next_steps_on_the_last_slide_a_commentary_citing_a_superseded_record_is_refused_and_nothing_is_written(self):
        workspace = steering_workspace(self)
        write_json(workspace / 'state' / 'steering.json', {
            'headline': 'Onboarding is on track; the committee is asked to fund the second wave [D-2026-002].',
            'portfolio': 'Mobile onboarding leads the portfolio [mobile-onboarding].',
            'value': 'Onboarding time is down from 40 to 31 minutes [B-2026-001].',
            'decisions': 'One decision is asked of the committee today [D-2026-002].',
            'risks': 'The test accounts are late [C-2026-001].',
            'next_steps': ['The PO writes the pilot report by 20 March [C-2026-002].', 'The tech lead delivers the test accounts [C-2026-001].']})

        run = succeeded(self, workspace, 'steering', COMMITTEE, '-Now', STEERING_NOW)

        deck = read_deck(workspace)
        self.assertIn('Onboarding is on track; the committee is asked to fund the second wave [D-2026-002].', slide(deck, 'title'), 'the headline')
        self.assertRegex(slide(deck, 'portfolio'), r'^The portfolio, ranked Mobile onboarding leads the portfolio \[mobile-onboarding\]\. Rank', 'the sentence of the portfolio slide')
        self.assertIn('Onboarding time is down from 40 to 31 minutes [B-2026-001].', slide(deck, 'value'), 'the sentence of the value slide')
        self.assertIn('One decision is asked of the committee today [D-2026-002].', slide(deck, 'decisions'), 'the sentence of the decisions slide')
        self.assertIn('The test accounts are late [C-2026-001].', slide(deck, 'risks'), 'the sentence of the risks slide')
        self.assertRegex(slide(deck, 'next'), r'^Next steps 1 The PO writes the pilot report by 20 March \[C-2026-002\]\. 2 The tech lead delivers the test accounts \[C-2026-001\]\.',
                         'the next steps')
        self.assertEqual(0, po(workspace, 'verify', DECK).returncode, 'verify on the deck with its commentary')

        (workspace / DECK).unlink()
        write_json(workspace / 'state' / 'steering.json', {'headline': 'The paper option is kept [D-2026-004].', 'next_steps': ['Ask the architect [D-2026-099].']})
        before = snapshot(workspace)

        run = steer(workspace, COMMITTEE)

        self.assertEqual(1, run.returncode, f'exit code with a superseded record cited, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'Not verified: state\\steering\.json', 'output')
        self.assertRegex(run.stdout, r'(?m)^- D-2026-004 is superseded by D-2026-005\.$', 'the superseded record')
        self.assertRegex(run.stdout, r'(?m)^- D-2026-099 is not in the register\.$', 'the missing record')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_steering_writes_no_deck_that_verify_would_fail_as_one_whose_record_text_cites_a_superseded_record_and_says_why_the_morning_page_then_still_offers_the_pack(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [record_operation('risk', title='The branches may reopen the paper option [D-2026-004]', subject='mobile-onboarding')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        before = snapshot(workspace)

        run = steer(workspace, COMMITTEE)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'Not verified: views\\steering\\2026-03-09\.html', 'output')
        self.assertRegex(run.stdout, r'(?m)^- D-2026-004 is superseded by D-2026-005\.$', 'the superseded record')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')
        self.assertRegex(succeeded(self, workspace, 'morning', '-Now', STEERING_NOW).stdout, r'(?m)^Steering pack to offer: Retail steering committee on 2026-03-09\.$', 'the pack still offered')

    def test_the_deck_takes_the_sponsors_language_as_the_weekly_synthesis_does_its_labels_its_dates_and_its_stamp_and_verify_recognises_it(self):
        workspace = steering_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(sponsor='fr'))

        succeeded(self, workspace, 'steering', COMMITTEE, '-Now', STEERING_NOW)

        deck = read_deck(workspace)
        self.assertIn('<html lang="fr">', deck, 'the language of the deck')
        french = french_labels()
        self.assertIn(french['steering']['kicker'] + ' Retail steering committee lundi 9 mars 2026', slide(deck, 'title'), 'the title slide in French')
        self.assertIn(re.sub(r' ([.,;:])', r'\1', french['stamp']['generated'].replace('{0}', '2026-03-02T07:12:00+01:00')), slide(deck, 'title'), 'the stamp in French')
        self.assertTrue(slide(deck, 'value').startswith(french['steering']['value_heading']), 'a heading in French')
        self.assertEqual(0, po(workspace, 'verify', DECK).returncode, 'verify on the deck in French')

    def test_a_decimal_value_of_a_benefit_is_written_as_the_sponsors_language_writes_numbers(self):
        workspace = steering_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(sponsor='fr'))
        set_proposal(workspace, {'operations': [measure_operation(27.5, '2026-03-02', 'pilot figures.md')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        self.assertRegex(slide(steered(self, workspace), 'value'), r'\b27,5 minutes\b', 'the value in French')

    def test_a_deck_template_of_the_organisation_in_the_workspace_replaces_the_kits_for_that_workspace_one_that_leaves_out_a_place_to_fill_is_refused_and_writes_nothing(self):
        workspace = steering_workspace(self)
        kit_template = workspace / 'tools' / 'templates' / 'steering.html'
        kit_before = kit_template.read_bytes()
        write_file(workspace / 'templates' / 'steering.html',
                   '<!doctype html><html lang="{{language}}"><head><title>Harbour Group | {{title}}</title><style>.slide { break-after: page; }</style></head>'
                   '<body class="group-brand">\n{{slides}}\n<p class="conf one" data-note="on paper only">Printed // Harbour Group, confidential</p></body></html>')

        run = succeeded(self, workspace, 'steering', COMMITTEE, '-Now', STEERING_NOW)

        deck = read_deck(workspace)
        self.assertIn('<title>Harbour Group | Steering pack, Retail steering committee, Monday 9 March 2026</title>', deck, 'the title of the organisation')
        self.assertRegex(deck, r'<body class="group-brand">\s*<section class="slide cover" id="slide-title"', "the slides in the organisation's page")
        self.assertEqual(kit_before, kit_template.read_bytes(), "the kit's template")

        write_file(workspace / 'templates' / 'steering.html', '<html><body>{{slides}}</body></html>')
        before = snapshot(workspace)
        run = steer(workspace, COMMITTEE)
        self.assertEqual(1, run.returncode, f'exit code with a template that lacks places, with output: {run.stdout}')
        self.assertIn(r'templates\steering.html lacks {{language}}, {{title}}', run.stdout, 'the places it lacks')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_a_meeting_title_holding_a_place_to_fill_is_written_as_it_is_never_filled(self):
        workspace = steering_workspace(self)
        set_steering_calendar(workspace, committee_meeting('Retail steering committee {{slides}} {{language}}'))

        deck = steered(self, workspace)

        self.assertIn('<title>Steering pack, Retail steering committee {{slides}} {{language}}, Monday 9 March 2026</title>', deck, 'the title as the calendar gives it')
        self.assertEqual(6, deck.count('<section class="slide'), 'the slides, written once')

    def test_a_deck_template_of_the_organisation_that_could_run_a_script_or_call_the_network_is_refused_and_writes_nothing(self):
        """One case per template of the table, on one workspace that
        each leaves as it found it."""
        workspace = steering_workspace(self)
        (workspace / 'templates').mkdir()
        for added in REACHES_OUT:
            with self.subTest(template=added):
                before = snapshot(workspace)
                write_file(workspace / 'templates' / 'steering.html',
                           '<!doctype html><html lang="{{language}}"><head><title>{{title}}</title>' + added + '</head><body>{{slides}}</body></html>')

                run = steer(workspace, COMMITTEE)

                (workspace / 'templates' / 'steering.html').unlink()
                self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
                self.assertIn(r'The template templates\steering.html holds a script or calls the network. Nothing was written.', run.stdout, 'the reason')
                self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_a_deck_template_of_the_organisation_is_accepted_when_it_reaches_nothing_outside_the_page_the_kits_own_and_a_rebranded_copy_whose_logo_is_embedded_as_data(self):
        workspace = steering_workspace(self)
        kit = (workspace / 'tools' / 'templates' / 'steering.html').read_bytes().decode('utf-8')
        logo = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
        rebranded = (kit.replace('--brand: #0f5661;', '--brand: #aa0000;')
                     .replace('</style>', f'.deck {{ background-image: url("{logo}"); }} .mark-x {{ background: url({logo}); }}</style>')
                     .replace('<main class="deck">', f'<main class="deck" data-org="example-bank"><img class="logo" src="{logo}" alt="Example Bank &amp; partners"><a href="#slide-title">Top</a>'))
        for template in (kit, rebranded):
            write_file(workspace / 'templates' / 'steering.html', template)

            run = steer(workspace, COMMITTEE)

            (workspace / 'templates' / 'steering.html').unlink()
            self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn(f'<img class="logo" src="{logo}"', read_deck(workspace), 'the logo of the organisation')

    def test_steering_alone_names_the_committee_whose_pack_to_offer_and_the_day_its_decisions_are_taken_since_and_writes_nothing_a_date_that_is_not_one_is_refused(self):
        workspace = steering_workspace(self)
        before = snapshot(workspace)

        run = succeeded(self, workspace, 'steering', '-Now', STEERING_NOW)

        self.assertEqual('Steering committee to prepare: Retail steering committee on 2026-03-09, decisions taken since 2026-02-09. '
                         'Write its deck with: steering 2026-03-09\n', run.stdout, 'output')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

        run = steer(workspace, 'next monday')
        self.assertEqual(1, run.returncode, f'exit code with no date, with output: {run.stdout}')
        self.assertIn('steering takes the date of the committee', run.stdout, 'output')

    def test_the_morning_page_offers_the_steering_pack_in_do_first_with_a_button_that_asks_the_agent_to_draft_it_from_five_working_days_before_a_committee_of_the_calendar_until_its_deck_exists_morning_prints_it_to_offer(self):
        workspace = steering_workspace(self)

        said = succeeded(self, workspace, 'morning', '-Now', STEERING_NOW).stdout

        self.assertRegex(said, r'(?m)^Steering pack to offer: Retail steering committee on 2026-03-09\.$', 'what morning prints')
        self.assertRegex(first_block(self, workspace),
                         r'<div class="suggest">\s*<p><b>Steering pack:</b> Retail steering committee, Mon 9\. Its pack is not drafted yet\.</p>\s*<span class="btns">'
                         r'<button class="ask btn" type="button" data-ask="Draft the steering pack for Retail steering committee of 2026-03-09">(?:(?!</button>).)*'
                         r'<span class="lbl">Draft the pack</span></button></span>\s*</div>', 'the offer in Do first')

        # Six working days ahead, the committee is not offered yet.
        set_steering_calendar(workspace, committee_meeting(day='2026-03-10'))
        said = succeeded(self, workspace, 'morning', '-Now', STEERING_NOW).stdout
        self.assertNotIn('Steering pack to offer', said, 'a committee six working days ahead is offered')
        self.assertNotIn('Steering pack', first_block(self, workspace), 'a committee six working days ahead is on the page')

        # Once its deck exists, it is no longer offered.
        set_steering_calendar(workspace, committee_meeting())
        steered(self, workspace)
        self.assertNotIn('Steering pack to offer', succeeded(self, workspace, 'morning', '-Now', STEERING_NOW).stdout, 'a committee whose deck exists is offered')

    def test_the_words_that_show_a_steering_committee_in_a_meeting_title_are_a_setting_steering_words_steering_committee_by_default_whatever_the_case(self):
        self.assertEqual(['steering committee'], read_json(KIT / 'workspace-template' / 'settings.json')['steering_words'], 'the default words')

        workspace = steering_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(steering_words=['Portfolio Board']))
        set_steering_calendar(workspace, meeting('2026-03-04T10:00:00+01:00', '2026-03-04T12:00:00+01:00', 'Retail steering committee'),
                              meeting('2026-03-06T10:00:00+01:00', '2026-03-06T12:00:00+01:00', 'Q1 portfolio board'))

        said = succeeded(self, workspace, 'morning', '-Now', STEERING_NOW).stdout

        self.assertEqual('Steering pack to offer: Q1 portfolio board on 2026-03-06.',
                         ' | '.join(line for line in said.splitlines() if line.lower().startswith('steering pack to offer')), 'the committee offered')

    def test_the_kit_ships_the_steering_routine_and_the_deck_template_and_the_workspace_rules_say_where_a_deck_template_of_the_organisation_goes_and_how_the_commentary_is_written(self):
        rules = (KIT / 'workspace-template' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertRegex(rules, r'A template of the organisation goes in `templates/steering\.html` in this workspace', 'where the deck template of the organisation goes')
        self.assertIn('`steering_words`: as `["steering committee"]`', rules, 'the setting')
        self.assertIn('A decision the steering committee is to take is recorded with `needed_from` `the steering committee`', rules, 'how a decision of the committee is recorded')
        self.assertIn("`needed_from` who must make it (`the steering committee` when it is the committee's to take)",
                      (KIT / 'routines' / 'po-kit-collect.md').read_text(encoding='utf-8'), 'the collect records it so')
        self.assertIn('{ "headline": "...", "portfolio": "...", "value": "...", "decisions": "...", "risks": "...", "next_steps": [', rules, 'the commentary')
        routine = (KIT / 'routines' / 'po-kit-prepare-steering-committee' / 'SKILL.md').read_text(encoding='utf-8')
        self.assertIn('`verify views/steering/2026-03-09.html`', routine, 'the routine verifies the deck')
        self.assertIn('a deck that fails is never offered', routine, 'a deck that fails')
        self.assertNotRegex(routine, r'(?i)delete the deck', 'the routine has the agent delete a deck, a view only the register tool writes')
        self.assertIn('You send nothing', routine, 'the routine sends nothing')
        template = KIT / 'workspace-template' / 'tools' / 'templates' / 'steering.html'
        self.assertNotEqual(0xEF, template.read_bytes()[0], 'the deck template opens with a byte order mark')
        # A run of letters with no break, as an identifier or a long link, wraps inside its column
        # rather than widening it past the slide.
        page = template.read_text(encoding='utf-8')
        self.assertRegex(page, r'\.slide \{[^}]*overflow-wrap: anywhere', 'a long run of letters wraps')
        self.assertRegex(page, r'\.cols \{[^}]*grid-template-columns: minmax\(0, 1fr\) minmax\(0, 1fr\)', 'the columns keep their width')


class CoveredSubjectsTests(unittest.TestCase):
    """What a committee covers: one subject, several or all, kept for the next committee of the same title."""

    def workspace(self):
        """The workspace of Example Bank, where the credit memo drafting has a record of each kind, each with a word found nowhere else."""
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [
            benefit_operation(title='Gain zebra', metric='Minutes zebra', owner='the zebra lead', subject='credit-memo-drafting'),
            record_operation('decision', title='Taken zebra', subject='credit-memo-drafting', status='taken', decided_by='the zebra lead'),
            record_operation('decision', title='Awaited zebra', subject='credit-memo-drafting', needed_from='the steering committee'),
            record_operation('risk', title='Risk zebra', subject='credit-memo-drafting', severity='urgent', owner='the zebra lead'),
            record_operation('commitment', title='Late zebra', subject='credit-memo-drafting', owner='the zebra lead', due_date='2026-02-25'),
            record_operation('risk', title='The testers are lent to the crédit memo  drafting', subject='mobile-onboarding')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        return workspace

    def refused(self, workspace, *args):
        before = snapshot(workspace)
        run = steer(workspace, *args)
        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')
        return run.stdout

    def test_a_deck_on_one_subject_holds_no_text_of_another_on_any_slide_says_what_it_covers_and_names_to_the_agent_a_record_that_speaks_of_both(self):
        workspace = self.workspace()
        everything = steered(self, workspace)
        for word in ('zebra', 'redit memo', 'credit-memo-drafting', 'Harbour Bank', 'the architect', 'omplaint'):
            self.assertIn(word, everything, 'the deck on all subjects, where what is looked for below is there to find')

        said = succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', '-Now', STEERING_NOW).stdout

        deck = read_deck(workspace)
        self.assertNotRegex(html.unescape(deck), '(?i)zebra|cr[eé]dit.memo|harbour|architect|complaint|D-2026-003', 'a text of a subject left out')
        self.assertIn('Covers only: Mobile onboarding', slide(deck, 'title'), 'what the deck covers')
        for name, identifier in (('portfolio', 'mobile-onboarding'), ('value', 'B-2026-001'), ('decisions', 'D-2026-001'), ('decisions', 'D-2026-002'),
                                 ('risks', 'R-2026-001'), ('risks', 'C-2026-001')):
            self.assertIn(f'[{identifier}]', slide(deck, name), f'the {name} of the subject covered')
        self.assertRegex(said, r'Not in the deck, .*: The testers are lent to the crédit memo  drafting \[R-2026-004\]\. Tell the PO\.', 'the record that speaks of both')
        assert_deck_whole(self, workspace, deck)

    def test_a_record_that_names_no_subject_or_a_covered_one_and_another_is_left_out(self):
        workspace = self.workspace()
        for identifier, subject in (('R-2026-001', None), ('C-2026-001', ['mobile-onboarding', 'credit-memo-drafting'])):
            path = next((workspace / 'register').rglob(f'{identifier}.json'))
            edit_json(path, lambda record: record.update(subject=subject))
        git(workspace, 'commit', '-qam', 'Edited by hand')

        said = succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', '-Now', STEERING_NOW).stdout

        self.assertNotRegex(read_deck(workspace), 'R-2026-001|C-2026-001', 'a record that is not of the subject covered alone')
        self.assertIn('[R-2026-001]', said, 'the record without a subject, named to the agent')

    def test_a_deck_on_several_subjects_names_them_in_the_sponsors_language_and_one_on_every_active_subject_names_none(self):
        workspace = self.workspace()
        edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(sponsor='fr'))

        succeeded(self, workspace, 'steering', COMMITTEE, 'credit-memo-drafting,', 'MOBILE-onboarding', '-Now', STEERING_NOW)
        deck = read_deck(workspace)
        self.assertIn('Porte uniquement sur : Credit memo drafting, Mobile onboarding', html.unescape(deck), 'what the deck covers')
        self.assertIn('Risk zebra', deck, 'a record of the second subject')
        self.assertNotIn('omplaint', deck, 'the subject left out')
        assert_deck_whole(self, workspace, deck)

        succeeded(self, workspace, 'steering', COMMITTEE, 'credit-memo-drafting', 'mobile-onboarding', 'complaint-triage-assistant', '-Now', STEERING_NOW)
        self.assertNotIn('Porte uniquement', read_deck(workspace), 'a deck on every active subject')

    def test_a_list_of_subjects_too_long_for_the_title_slide_is_told_by_its_number(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(title=f'Use case {i} for the branch advisers of Example Bank') for i in range(1, 11)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        succeeded(self, workspace, 'steering', COMMITTEE, *[f'use-case-{i}-for-the-branch-advisers-of-example-bank' for i in range(1, 11)], '-Now', STEERING_NOW)

        self.assertIn('Covers only the 10 named in the portfolio', slide(read_deck(workspace), 'title'), 'what the deck covers')

    def test_a_commentary_that_cites_or_names_what_the_committee_does_not_cover_is_refused_and_nothing_is_written(self):
        workspace = self.workspace()
        for sentence, name in (('The hosting is still open [D-2026-003].', 'D-2026-003'), ('Next to come [credit-memo-drafting].', 'Credit memo drafting'),
                               ('CREDIT MEMO DRAFTING takes the testers.', 'Credit memo drafting'), ('The testers are lent [R-2026-004].', 'R-2026-004')):
            with self.subTest(sentence=sentence):
                write_json(workspace / 'state' / 'steering.json', {'headline': 'Onboarding is on track [mobile-onboarding].', 'next_steps': [sentence]})
                said = self.refused(workspace, COMMITTEE, 'mobile-onboarding')
                self.assertIn('Not verified: state\\steering.json', said, 'output')
                self.assertIn(f'- It speaks of {name}, which is not among what this committee covers.', said, 'what it speaks of')

        write_json(workspace / 'state' / 'steering.json', {'headline': 'Onboarding is on track [mobile-onboarding].', 'next_steps': ['The report is due [C-2026-002].']})
        succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', '-Now', STEERING_NOW)

    def test_a_covered_subject_whose_title_holds_that_of_one_left_out_is_no_mention_of_it(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(title='Onboarding')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        write_json(workspace / 'state' / 'steering.json', {'headline': 'Mobile onboarding is on track [mobile-onboarding].'})

        succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', '-Now', STEERING_NOW)

        write_json(workspace / 'state' / 'steering.json', {'headline': 'Mobile onboarding is on track [mobile-onboarding].'})
        self.assertIn('It speaks of Mobile onboarding,', self.refused(workspace, COMMITTEE, 'onboarding'), 'the longer title, left out')

    def test_the_deck_of_another_committee_does_not_shorten_the_period(self):
        workspace = steering_workspace(self)
        decks = workspace / 'views' / 'steering'
        decks.mkdir(parents=True, exist_ok=True)
        for day, title in (('2026-02-23', 'Risk steering committee'), ('2026-02-16', 'Retail  Steering committee')):
            (decks / f'{day}.html').write_text(f'<h1 id="h-title">{title}</h1>', encoding='utf-8')
        self.assertIn('decisions taken since 2026-02-16.', succeeded(self, workspace, 'steering', '-Now', STEERING_NOW).stdout, 'its own last deck')

    def test_an_unknown_or_closed_subject_is_refused_by_name_and_nothing_is_written(self):
        workspace = steering_workspace(self)
        set_proposal(workspace, {'operations': [update_operation('complaint-triage-assistant', status='closed')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        said = self.refused(workspace, COMMITTEE, 'mobile-onboarding', 'complaint-triage-assistant', 'branch-robots', 'D-2026-001')

        for line in ('complaint-triage-assistant is closed.', 'branch-robots is no project of the register.', 'D-2026-001 is no project of the register.'):
            self.assertIn(f'- {line}', said, 'the subject refused')

    def test_the_choice_is_kept_for_the_next_committee_of_the_same_title_alone_until_all_is_given(self):
        workspace = steering_workspace(self)
        set_steering_calendar(workspace, committee_meeting(), committee_meeting('Risk steering committee', '2026-03-10'), committee_meeting('RETAIL  steering committee', '2026-03-16'))
        succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', '-Now', STEERING_NOW)
        self.assertEqual({'committees': [{'title': 'Retail steering committee', 'subjects': ['mobile-onboarding']}]}, read_json(workspace / 'state' / 'committees.json'), 'the choice kept')

        self.assertIn('Kept for Retail steering committee: mobile-onboarding.', succeeded(self, workspace, 'steering', '-Now', STEERING_NOW).stdout, 'the choice proposed')
        succeeded(self, workspace, 'steering', '2026-03-16', '-Now', STEERING_NOW)
        self.assertIn('Covers only: Mobile onboarding', slide(read_deck(workspace, '2026-03-16'), 'title'), 'the next committee of that title')
        succeeded(self, workspace, 'steering', '2026-03-10', '-Now', STEERING_NOW)
        self.assertIn('credit-memo-drafting', read_deck(workspace, '2026-03-10'), 'a committee of another title covers all')

        succeeded(self, workspace, 'steering', '2026-03-16', 'all', '-Now', STEERING_NOW)
        self.assertIn('credit-memo-drafting', read_deck(workspace, '2026-03-16'), 'all subjects, once given')
        self.assertEqual({'committees': []}, read_json(workspace / 'state' / 'committees.json'), 'nothing kept for a committee on all')

    def test_a_kept_list_is_never_taken_for_all_when_its_subjects_are_closed_the_meeting_is_not_in_the_calendar_or_the_file_is_broken(self):
        workspace = steering_workspace(self)
        succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', 'complaint-triage-assistant', '-Now', STEERING_NOW)
        self.assertIn('Kept for Retail steering committee: mobile-onboarding, complaint-triage-assistant.', self.refused(workspace, '2026-03-12'), 'a day with no committee')

        set_proposal(workspace, {'operations': [update_operation('complaint-triage-assistant', status='closed')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        self.assertIn('Kept for Retail steering committee: mobile-onboarding. No longer active, so left out: complaint-triage-assistant.',
                      succeeded(self, workspace, 'steering', '-Now', STEERING_NOW).stdout, 'a subject closed since')
        self.assertIn('Covers only: Mobile onboarding', slide(steered(self, workspace), 'title'), 'the subjects still active')

        write_json(workspace / 'state' / 'committees.json', {'committees': [{'title': 'Retail steering committee', 'subjects': ['complaint-triage-assistant']}]})
        self.assertIn('No project kept for Retail steering committee is still active.', self.refused(workspace, COMMITTEE), 'every subject closed')
        write_file(workspace / 'state' / 'committees.json', '{ "committees": [ { "title": ')
        self.assertIn('state\\committees.json, the projects each committee covers, cannot be read.', self.refused(workspace, COMMITTEE), 'a file cut short')

    def test_a_forget_names_the_kept_list_that_holds_the_title_of_a_committee(self):
        workspace = steering_workspace(self)
        succeeded(self, workspace, 'steering', COMMITTEE, 'mobile-onboarding', '-Now', STEERING_NOW)
        write_json(workspace / 'state' / 'forget.json', {'words': ['Retail steering committee'], 'remove': []})

        said = succeeded(self, workspace, 'wiki', 'forget', '-Now', STEERING_NOW).stdout

        self.assertRegex(said, r"(?m)^To correct by hand after the PO's yes, and not before:\n- state/committees\.json$", 'the list, to correct by hand')


class SteeringFreshnessTests(unittest.TestCase):
    def test_a_changed_register_leaves_the_existing_committee_offer_settled_and_keeps_current_verification_strict(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), record_operation('commitment', subject='line 1', due_date='2026-03-20', owner='the PO')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-10')
        connections = read_json(workspace / 'connections.json')
        connections['calendar'] = {'mode': 'folder', 'folder': 'exports/calendar'}
        write_json(workspace / 'connections.json', connections)
        write_json(workspace / 'state' / 'calendar.json', {'read_at': '2026-03-10T08:00:00+01:00', 'from': '2026-03-09', 'to': '2026-03-24', 'absences': [],
                                                           'meetings': [{**committee_meeting(day='2026-03-16'), 'end': '2026-03-16T11:00:00+01:00', 'attendees': []}]})
        now = '2026-03-10T09:00:00+01:00'
        # Before its deck, the committee is offered: what the checks below find absent is there to find.
        self.assertRegex(succeeded(self, workspace, 'morning', '-Now', now).stdout, r'(?m)^Steering pack to offer: Retail steering committee on 2026-03-16\.$', 'the committee offered before its deck')

        succeeded(self, workspace, 'steering', '2026-03-16', '-Now', now)
        self.assertNotIn('Steering pack to offer', succeeded(self, workspace, 'morning', '-Now', now).stdout, 'fresh deck is not offered again')

        set_proposal(workspace, {'operations': [update_operation('C-2026-001', due_date='2026-04-10')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-10')
        self.assertNotIn('Steering pack to offer', succeeded(self, workspace, 'morning', '-Now', now).stdout, 'an existing committee deck is not offered again')
        current = po(workspace, 'verify', 'views/steering/2026-03-16.html')
        self.assertNotEqual(0, current.returncode, 'stale deck still fails current verification')


if __name__ == '__main__':
    unittest.main()
