"""morning: writes the day page, views/morning.html, from the register: one self-contained HTML file
that the PO reads in a browser, replaced at each run.

    morning       with the labels of the default language of settings.json
    morning fr    with the labels of another language; what the records say is never translated

The page opens on the stamp of a view, in a bar: the date, when the page was written, the register
state, the sources the last collect read and those it did not, the calendar, what the last daily
review prepared and how far each source was read. Its blocks follow, in this order:
  first      Do first, in the white sheet of the day, left of the meetings: the three actions the
             agent recommends in state/morning.json, each with its line of why and its button, and
             first, in the page's words, a commitment of the PO to start today or late to start,
             not started, that the agent's actions leave out. Below them, on a line of its own, the
             steering pack of each committee near, as notes.steering_committees finds them.
  meetings   Today's meetings, in the white sheet of the day: a timeline of the meetings of the
             calendar snapshot, each with its duration, the agent's sentence on what matters and
             its brief opening in place, then the free time for work within the PO's working hours.
             A calendar off, or not read today, is a block that says it was not read.
  start      Start soon, after the white sheet: the commitments of the PO whose latest start falls
             within the lead, under named columns (one started is never late to start: only its due
             date past is in red), then the workload of the next ten working days in half-days, one
             sentence per week, a day that does not fit in red, how many commitments it leaves out
             for lack of an estimate or a due date, and one way out when a day does not fit. The
             calendar not read, the workload says so.
  owe        What you owe: the open commitments whose owner is the PO
  owed       What others owe you: the open commitments owed to the PO, with a reminder offered for
             one late and a nudge for one due within three working days with no sign of progress in
             state/morning.json
  decisions  Decisions: the pending decisions awaited from the PO, then those awaited from others
  messages   Messages awaiting your reply: those the agent found in mail and chat
  backlog    Backlog alerts, from the agent's state/backlog-alerts.json: the tickets open for work a
             decision dropped, in red, then the duplicates, those not ready for the refinement
             session near, while one is, and the stale ones, folded
  sort       To sort: the pending proposal, the unclassified items, the stale subjects and the
             agent's open questions of state/questions.json, each with its age in working days, as
             one count line that opens in place
The bar at the top also says "No backup" while the PO has neither chosen a place nor said they want
none, the date of the last good backup while the backup fails, the folder it waits to hear of from the PO, and
that it leaves out the copied messages while the PO was not told that backups hold them.
The agent's file is verified as verify checks a view: one that cites a record missing or superseded
is left off whole, and the blocks it feeds say they could not be written. An item has its button
once, in its highest block; a lower block shows its line with a pointer to it. Each block is one
method below that gives its HTML, and blocks() puts them in order: adding a block means adding its
method and its place in that list. The styles and the script of the blocks are in
tools/templates/morning.html; the day page around them, the agreed day plan or the calendar's
meetings, is drawn by tools/morning/render.py.

A record names the PO "the PO", as the routines write it. A line is late when its date is past,
then due today, this week (up to Sunday), later, or without a date, in that order. The late, today
and this-week lines are always shown; the others fill the list up to five lines, and the rest fold.
Each line carries a button that copies a request for the agent: the page changes nothing itself.
Each block opens on its counts; a block that holds nothing says "none". When the last collect did
not read a source that is not off, every block says so: what that source holds may be missing from
the register.

It prints where the page is, then the heading of each block with its counts, one per line, then
each session the agent booked that the PO moved in the calendar, which the day plan follows, then
what the calendar changed since the day plan was agreed, the way out of a day that does not fit,
each task to start today, each reminder and nudge to offer the PO, each steering pack to offer, and
each open question with its age, for the daily review.

The French words of the review header are written as the register tool in PowerShell wrote them.
"""
from datetime import timedelta
import math
import re
import sys
import traceback

from commands.installquestions import told_of_the_copies
from wiki_folders import files_of, is_copied_message
from register import (NEWLINE, SPACE, TOOLS, WORKSPACE, as_written, assert_register_committed, backup_status, backup_waits_for, compare, differs,
                      display_timestamp, each, field, git, holds, is_practice, load_command, matches, parse_day, piped, ps_format, ps_json, read_all_text, read_json,
                      read_timestamp, say, sort_object, stop, text_lines, text_of, trim, truthy, unique, workspace_moment, write_json)
import meeting_context
import notes
import records
from records import format_value
from source_readiness import COLLECTED
import views
from views import html_encode as html, web_encode
import workload

SHORT_LIST = 5
DATED_CLASS = {'late': ' is-late', 'today': ' is-soon', 'week': ' is-soon'}
LAYOUT_FAILED = ('The morning layout could not be generated. The previous complete page is preserved; correct the reported cause and '
                 'rerun morning.')


def icon(name, kind='i'):
    return f'<svg class="{kind}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def two_digits(number):
    """A whole number as .NET writes it with the format 00."""
    return ('-' if number < 0 else '') + f'{abs(number):02d}'


def format_minutes(minutes):
    return f'{two_digits(minutes // 60)}:{two_digits(minutes % 60)}'


class Morning:
    def __init__(self, r, language):
        self.r = r
        self.language = language
        self.labels = views.get_labels(language)
        self.words = field(self.labels, 'morning')
        self.culture = text_of(field(self.words, 'culture'))
        self.day = parse_day(r.today)
        self.sunday = (self.day + timedelta(days=(7 - (self.day.weekday() + 1) % 7) % 7)).isoformat()
        # Where an item has its full treatment, its sentence and its button: the identifier of its
        # record, then the anchor of its line, the heading of its block and, in Do first, its number.
        # A block lower down shows the item as a plain line with a pointer to it, and no second button.
        self.placed = {}
        # The header on review coverage and sources: what the last daily review prepared and how far
        # each source was read, said in the counts of each block too. With no source declared, one
        # source without a name, as the register tool in PowerShell read it.
        self.current_review = self.read_current_review()
        self.source_limits = [entry['source'] for entry in views.coverage(r)] or [None]
        # A record file that holds a list gives each of its items, as the register tool in PowerShell read it.
        kept = [record for file in records.record_files() if file['type'] in ('commitment', 'decision') for record in each(read_json(file['path']))]
        self.commitments = [c for c in kept if matches(field(c, 'type'), 'commitment', True) and matches(field(c, 'status'), 'open', True)]
        self.decisions = [d for d in kept if matches(field(d, 'type'), 'decision', True) and matches(field(d, 'status'), 'pending', True)]
        # The calendar snapshot when it was read today: one of an earlier day says nothing of today.
        self.calendar = notes.calendar_snapshot(r)
        if truthy(self.calendar) and not text_of(field(self.calendar, 'read_at')).startswith(r.today):
            self.calendar = None
        self.meetings = field(self.calendar, 'meetings')
        # The agent's file, state/morning.json: nothing when there is none or it is refused.
        self.notes = notes.morning_notes(r, self.meetings)
        self.items = self.notes.get('items')
        # The agent's open questions, state/questions.json: none when there is none or it is refused.
        self.asked = notes.open_questions(r)
        # The questions of the source set-up are the daily review's: the page counts them only.
        self.setup = len([q for q in self.asked['questions'] if truthy(field(q, 'readiness_id'))])
        self.asked['questions'] = [q for q in self.asked['questions'] if not truthy(field(q, 'readiness_id'))]
        # The agent's backlog alerts, state/backlog-alerts.json: none when there is none or it is refused.
        self.backlog = notes.backlog_alerts(r)
        # A commitment of the PO enters Start soon when its latest start falls within the lead; one
        # owed to the PO is nudged when it is due within three working days.
        self.lead_by = records.add_working_days(r.today, records.start_soon(r)['lead'])
        self.nudge_by = records.add_working_days(r.today, 3)
        # What morning prints after the counts: the tasks to start today, the reminders and nudges
        # offered, and the way out of a day that does not fit.
        self.start_today, self.offers, self.way_out = [], [], None
        # The steering committees of the calendar near enough to offer their pack.
        self.committees = notes.steering_committees(r)

    def say(self, name, *args, group=None):
        """A label of the page, its places filled when it is given what fills them."""
        found = text_of(field(field(self.words, group) if group else self.words, name))
        return ps_format(found, *args) if args else found

    def format_day(self, day):
        """Today, a weekday and its number within two weeks of today, or a full date further away."""
        when = parse_day(day)
        gap = (when - self.day).days
        if gap == 0:
            return self.say('today')
        return views.format_date(when, self.say('near_date' if abs(gap) <= 13 else 'far_date'), self.culture)

    def format_moment(self, timestamp):
        """The time of a moment of today, or its day and time, in the PO's time zone."""
        at = workspace_moment(self.r.settings, read_timestamp(text_of(timestamp))).at
        time, day = at.strftime('%H:%M'), at.date().isoformat()
        return time if day == self.r.today else f'{self.format_day(day)} {time}'

    def dated(self, day):
        day = text_of(day)
        if not day:
            return 'none'
        return 'late' if compare(day, self.r.today) < 0 else 'today' if matches(day, self.r.today) else 'week' if compare(day, self.sunday) <= 0 else 'later'

    def format_text(self, text):
        """A text of the agent as HTML: a record it cites between square brackets shows as its
        identifier, discreet, as the page shows identifiers."""
        return re.sub(r'\[([^\[\]]*)\]', lambda found: f'(<span class="id">{found[1]}</span>)' if views.cited(found[0]) else found[0],
                      html(text_of(text)))

    def late_by(self, day):
        days = records.days_since(self.r, day)
        return self.say('late_one') if days == 1 else self.say('late_many', days)

    # --- Lines and blocks -------------------------------------------------------------------------

    def format_act(self, identifier, button, ask):
        """The button of a line, or its pointer to the line higher up that holds the item."""
        at = self.placed.get(identifier.casefold()) if identifier else None
        if at:
            number = at.get('number')
            pick = f'<span class="pick" aria-hidden="true">{number}</span>' if number else ''
            number = f'<span class="sr">{html(self.say("number", number))}</span>' if number else ''
            return f'<a class="up" href="#{at["anchor"]}">{pick}<span>{html(self.say("pointer", at["block"]))}{number}</span>{icon("up")}</a>'
        return f'<button class="ask" type="button" data-ask="{html(ask)}">{icon("copy")}<span class="lbl">{html(button)}</span></button>'

    def new_line(self, day, identifier, title, who, subject, button, ask, effort=None):
        """One dated line of a block: its date, its title, who it concerns and its effort, its subject
        and its identifier, and its button."""
        day, identifier = text_of(day), text_of(identifier)
        dated = self.dated(day)
        if dated == 'late':
            when = f'{icon("alert")}<b>{html(self.format_day(day))}</b> <span class="lag">{html(self.late_by(day))}</span>'
        elif dated == 'today':
            when = f'{icon("clock")}<b>{html(self.say("today"))}</b>'
        elif dated == 'week':
            when = f'{icon("clock")}<b>{html(self.format_day(day))}</b> <span class="lag">{html(self.say("this_week"))}</span>'
        else:
            when = f'<b>{html(self.format_day(day))}</b>' if dated == 'later' else ''
        ref = f'<span class="subj">{html(text_of(subject))}</span> &middot; <span class="ref-id">{html(identifier)}</span>'
        return {'date': day, 'id': identifier, 'dated': dated,
                'html': self.new_row(DATED_CLASS.get(dated, ''), when, title, who, ref, button, ask, effort, identifier)}

    def new_row(self, kind, when, title, who, ref, button, ask, effort=None, identifier=''):
        """A line of a block, as HTML lines: one for the line, one per column."""
        who = ''.join(f' <span class="who">{html(part)}</span>' for part in (text_of(who), text_of(effort)) if part)
        return [f'<li class="row{kind}">', f'<span class="when">{text_of(when)}</span>',
                f'<span class="what"><span class="t">{html(text_of(title))}</span>{who}</span>', f'<span class="ref">{text_of(ref)}</span>',
                f'<span class="act">{self.format_act(text_of(identifier), text_of(button), text_of(ask))}</span>', '</li>']

    def format_lines(self, lines, short=SHORT_LIST):
        """The lines of a list, the earliest date first: the late, today and this-week lines shown,
        the others shown up to the short list, and the rest folded."""
        lines = sort_object(lines, lambda line: line['date'] if truthy(line['date']) else '9999-99-99', lambda line: line['id'])
        shown = max(len([line for line in lines if line['dated'] in ('late', 'today', 'week')]), short)
        out = ['<ul class="rows">', *(part for line in lines[:shown] for part in line['html']), '</ul>']
        rest = len(lines) - shown
        if rest > 0:
            out += ['<details class="more">',
                    f'<summary>{icon("chev", "i chev")}<span class="lbl-t"><span class="closed-label">{html(self.say("show_more", rest))}</span>'
                    f'<span class="open-label">{html(self.say("hide_more", rest))}</span></span></summary>',
                    '<ul class="rows">', *(part for line in lines[shown:] for part in line['html']), '</ul>', '</details>']
        return out

    def format_count(self, counts, lines, not_read=None):
        """The counts that open a block: those given, then its lines by date, then the sources not
        read: by default those the collects should read and the last one did not."""
        parts = [text_of(count) for count in counts]
        for dated, name, kind in (('late', 'count_late', 'late'), ('today', 'count_today', 'soon'), ('week', 'count_week', 'soon'),
                                  ('later', 'count_later', ''), ('none', 'count_no_date', '')):
            count = len([line for line in lines if line['dated'] == dated])
            if count:
                parts.append(f'<span class="{kind}">{html(self.say(name, count))}</span>' if kind else html(self.say(name, count)))
        if not truthy(parts):
            parts = [html(self.say('none'))]
        limits = self.format_source_limits(self.source_limits if not_read is None else not_read)
        if limits:
            parts.append(f'<span class="warn">{icon("warn")} {html(limits)}</span>')
        return ', '.join(parts)

    @staticmethod
    def format_block(identifier, heading, count, body):
        return [f'<section class="block" id="{identifier}" aria-labelledby="h-{identifier}">',
                f'<h2 id="h-{identifier}">{html(heading)} <span class="count">{count}</span></h2>', *(part for part in body if part), '</section>']

    def format_unwritten(self, key):
        """What a block of the agent's says when the agent's file gives it nothing: a warning when the
        file is refused, and that the agent wrote nothing for it when the file is absent or says
        nothing of it."""
        if self.notes['problems']:
            return f'<span class="warn">{icon("warn")} {html(self.say("refused_block"))}</span>'
        if self.items is None or field(self.items, key) is None:
            return html(self.say('not_written'))
        return None

    # --- The review header ------------------------------------------------------------------------

    def read_current_review(self):
        """The daily review prepared today, from state/daily-review.json; None when there is none, it
        cannot be read, or it was prepared on another day."""
        path = WORKSPACE / 'state' / 'daily-review.json'
        if not path.exists():
            return None
        try:
            review = read_json(path)
            cutoff = read_timestamp(text_of(field(review, 'preparation_cutoff')))
            now = read_timestamp(self.r.now)
            if (not cutoff or (cutoff.at, cutoff.ticks) > (now.at, now.ticks)
                    or workspace_moment(self.r.settings, cutoff).at.date().isoformat() != self.r.today
                    or not holds(['preparing', 'prepared', 'partial', 'complete'], field(review, 'status'), True)):
                return None
            return review
        except Exception:
            return None

    def source_name(self, source):
        fr = self.language == 'fr'
        return {'mail': 'Mail', 'chat': 'Chat', 'tracker': 'Tracker', 'documents': 'Documents', 'notes': 'Notes',
                'calendar': 'Agenda' if fr else 'Calendar'}.get(source, source)

    def format_source_status(self, source, status):
        fr = self.language == 'fr'
        detail = {
            'partial': 'partiellement vérifié ; collecte inachevée' if fr else 'partially checked; collection unfinished',
            'covered': 'vérifié dans le périmètre indiqué' if fr else 'checked within the stated scope',
            'unmapped': 'aucune source propre au projet configurée' if fr else 'no project-specific source configured',
            'unavailable': 'vérification indisponible ; couverture non confirmée' if fr else 'check unavailable; coverage unconfirmed',
            'off': 'désactivé' if fr else 'off',
        }.get(text_of(status), 'vérification en attente ; collecte inachevée' if fr else 'check pending; collection unfinished')
        return f'{self.source_name(text_of(source))}: {detail}'

    def format_source_limits(self, sources):
        coverage = views.coverage(self.r)
        parts = []
        for source in (text_of(source) for source in sources):
            if matches(field(field(self.r.connections, source), 'mode'), 'off', True):
                parts.append(self.format_source_status(source, 'off'))
                continue
            entry = [e for e in piped(field(self.current_review, 'coverage')) if matches(field(e, 'source'), source, True)]
            if len(entry) == 1:
                if differs(field(entry[0], 'status'), 'covered', True):
                    parts.append(self.format_source_status(source, field(entry[0], 'status')))
            elif not [c for c in coverage if matches(c['source'], source, True) and truthy(c['covered'])]:
                name = self.source_name(source)
                parts.append(f'{name}: non couvert par la dernière collecte validée ; vérification actuelle non confirmée' if self.language == 'fr'
                             else f'{name}: not covered by last settled collection; current check unconfirmed')
        return '; '.join(parts)

    def format_last_collect(self, timestamp, sources):
        names = ', '.join(self.source_name(text_of(source)) for source in sources)
        said = self.say('read').replace('{1}', self.format_moment(timestamp)).replace('{0}', names or '-')
        today = workspace_moment(self.r.settings, read_timestamp(text_of(timestamp))).at.date().isoformat() == self.r.today
        return said if today else f"{said} {self.say('read_again')}"

    def review_header(self):
        path = WORKSPACE / 'state' / 'daily-review.json'
        if not path.exists():
            return ['<p class="sources">Review preparation: not recorded. Collection metadata above describes the last settled collection.</p>']
        shown = lambda value: display_timestamp(self.r.settings, value)
        # What is written before a fault stays written, as a PowerShell function's output did.
        out = []
        try:
            review = read_json(path)
            get = lambda name: field(review, name)
            if not read_timestamp(text_of(get('preparation_cutoff'))) or not holds(['preparing', 'prepared', 'partial', 'complete'], get('status'), True):
                raise ValueError('Invalid review state')
            if not truthy(self.current_review):
                return ['<p class="sources warn">Earlier review preparation is not eligible for today; current source checks are unconfirmed.</p>']
            status = 'Complete review' if matches(get('status'), 'complete', True) else 'Partial review'
            since = shown(get('previous_preparation_cutoff')) if truthy(get('previous_preparation_cutoff')) else 'first bounded preparation'
            out.append(f'<p class="sources" data-review-status="{html(get("status"))}">{html(status)}; prepared through '
                       f'{html(shown(get("preparation_cutoff")))}; nominal window from {html(since)}.</p>')
            dialogue = 'completed ' + shown(get('completed_at')) if truthy(get('completed_at')) else 'not completed'
            out.append(f'<p class="sources">Dialogue {html(dialogue)}. Completion does not advance source cursors.</p>')
            coverage = []
            for entry in each(get('coverage')):
                interval = f" [{shown(field(entry, 'from'))} through {shown(field(entry, 'through'))}]" if truthy(field(entry, 'through')) else ''
                coverage.append(f"{html(self.format_source_status(field(entry, 'source'), field(entry, 'status')))}{web_encode(interval)} - "
                                f"{html(field(entry, 'detail'))}")
            out.append(f"<p class=\"sources\">Preparation coverage: {'; '.join(coverage) if coverage else 'not recorded'}</p>")
            proposal = WORKSPACE / 'state' / 'proposal.json'
            if proposal.exists():
                pending = []
                for line, operation in enumerate(each(field(read_json(proposal), 'operations')), 1):
                    title = field(field(operation, 'fields'), 'title')
                    pending.append(f"{line}. {html(title if truthy(title) else field(operation, 'id'))}")
                if pending:
                    out.append(f"<p class=\"sources\">Pending proposal (proposed only): {'; '.join(pending)}</p>")
        except Exception:
            out.append('<p class="sources fail">Review preparation unavailable or invalid; current source coverage is unconfirmed.</p>')
        return out

    def source_header(self):
        state = views.source_readiness()
        if not truthy(state):
            return ['<p class="sources">Source readiness: not prepared.</p>']
        out = []
        # The count of the set-up questions is the morning's own line, in the PO's language.
        for source in COLLECTED:
            if source == 'documents' and field(self.r.connections, source) is None:
                continue
            scopes = field(state, 'scopes')
            scopes = [scope for scope in scopes.values() if truthy(field(scope, 'active')) and matches(field(scope, 'source'), source, True)] \
                if isinstance(scopes, dict) else []
            known = field(field(field(state, 'connections'), source), 'capabilities')
            # No capabilities at all go through the check once, with no name and no status.
            proofs = list(known.items()) if isinstance(known, dict) else [(None, None)] if known is None else []
            limited = [f"{text_of(name)}: {text_of(field(proof, 'status'))}" for name, proof in proofs if differs(field(proof, 'status'), 'supported', True)]
            required = unique([field(scope, 'capability') for scope in scopes] + (['tracker_updates'] if source == 'tracker' and scopes else []))
            if known is None and required:
                # ponytail: the register tool in PowerShell ended the run here: an old fault, kept
                # until a ticket of its own corrects it.
                raise RuntimeError('Cannot index into a null array.')
            untested = [name for name in required if not (isinstance(known, dict) and any(key.casefold() == text_of(name).casefold() for key in known))]
            pending = [scope for scope in scopes if not truthy(field(scope, 'complete'))]
            if matches(field(field(self.r.connections, source), 'mode'), 'off', True):
                detail = 'off'
            elif not scopes:
                detail = 'no project-specific source configured'
            else:
                detail = f'{len(scopes)} watch entries; {len(pending)} catch-up/continuation pending'
            if truthy(limited):
                detail += '; searches skipped: ' + ', '.join(limited)
            if untested:
                detail += '; untested searches: ' + ', '.join(text_of(name) for name in untested)
            out.append(f'<p class="sources">Setup - {html(self.source_name(source))}: {html(detail)}.</p>')
        return out

    def backup_line(self):
        """What the top of the page says of the backup, and whether it is a warning: nothing when all is
        well, the PO wants none, or this is a practice workspace."""
        if is_practice():
            return {}
        if not trim(text_of(field(self.r.settings, 'backup_folder'))):
            answers = WORKSPACE / 'state' / 'install-questions.json'
            answer = field(field(read_json(answers), 'questions'), 'backup') if answers.exists() else None
            return {} if matches(field(answer, 'state'), 'declined', True) else {'text': self.say('no_backup'), 'failing': False}
        status = backup_status()
        if not status.get('failing'):
            left_out = not told_of_the_copies(WORKSPACE) and any(map(is_copied_message, files_of('raw')))
            return {'text': self.say('backup_without_copies'), 'failing': False} if left_out else {}
        last = status.get('last_good')
        asks_about = backup_waits_for(status)
        waits = [self.say('backup_waits', asks_about)] if asks_about else []
        last = [self.say('backup_last' if waits else 'backup_failing', views.format_date(parse_day(last[:10]), self.say('far_date'), self.culture)) if last
                else self.say('backup_none_yet' if waits else 'backup_never')]
        return {'text': ' '.join(waits + last), 'failing': True}

    # --- The blocks -------------------------------------------------------------------------------

    def first_block(self):
        """Do first: the three actions the agent recommends, each with one line of why and its
        button. A commitment of the PO whose latest start is today or past and that is not started is
        always among them: in the agent's words when its action names it, in the page's own
        otherwise, first. An action that names a record still awaited takes the button of that
        record; another gives its own, and one about a record no longer awaited that gives none takes
        a neutral button."""
        said = lambda name, *args: self.say(name, *args, group='first')
        musts = []
        for commitment in self.commitments:
            if records.is_po(field(commitment, 'owner')) and not trim(text_of(field(commitment, 'started_on'))):
                start = records.latest_start(self.r, commitment)
                if start and compare(start, self.r.today) <= 0:
                    musts.append({'start': start, 'record': commitment})
        musts = sort_object(musts, lambda must: must['start'], lambda must: field(must['record'], 'id'))
        self.start_today = [must['record'] for must in musts]
        must_ids = records.member(self.start_today, 'id')
        picked = [action for action in piped(field(self.items, 'first')) if action is not None]
        named = [trim(text_of(field(action, 'record'))) for action in picked]
        actions = []
        for must in musts:
            record = must['record']
            if holds(named, field(record, 'id'), True):
                continue
            effort = records.format_number(records.adjusted_effort(self.r, record)['adjusted'], 2, culture=self.culture)
            parts = [self.format_day(field(record, 'due_date')), self.say('days', effort, group='start')]
            why = (html(said('must_today', *parts)) if matches(must['start'], self.r.today)
                   else f'<span class="late">{icon("alert")} {html(said("must_late", *parts, self.format_day(must["start"])))}</span>')
            actions.append({'record': field(record, 'id'), 'title': html(field(record, 'title')), 'why': why, 'button': None, 'ask': None})
        actions += [{'record': trim(text_of(field(action, 'record'))), 'title': self.format_text(field(action, 'title')),
                     'why': self.format_text(field(action, 'why')), 'button': field(action, 'button'), 'ask': field(action, 'ask')} for action in picked]
        # Up to three actions, more only when more must start today.
        room = max(3, len(must_ids)) - len(must_ids)
        kept = []
        for action in actions:
            if holds(must_ids, action['record'], True):
                kept.append(action)
            elif room > 0:
                room -= 1
                kept.append(action)
        lines = []
        for number, action in enumerate(kept, 1):
            button, ask = action['button'], action['ask']
            if truthy(action['record']):
                found = records.find_record(text_of(action['record']))
                if found and (self.is_awaited(found['record']) or not trim(text_of(ask))):
                    button, ask = self.record_ask(found['record'])
            lines += [f'<li id="first-{number}">', f'<span class="pick" aria-hidden="true">{number}</span>',
                      f'<div><p class="a-title"><span class="sr">{number}. </span>{action["title"]}</p><p class="a-why">{action["why"]}</p></div>',
                      f'<button class="ask strong" type="button" data-ask="{html(ask)}">{icon("copy")}<span class="lbl">{html(button)}</span></button>', '</li>']
            if truthy(action['record']):
                self.placed[text_of(action['record']).casefold()] = {'anchor': f'first-{number}', 'block': said('heading'), 'number': number}
        counts = ([html(said('count', len(kept)))] if kept else []) + [part for part in [self.format_unwritten('first')] if part is not None]
        body = ['<ol class="actions">', *lines, '</ol>'] if lines else []
        # The steering pack of each committee near, until its deck exists, on a line of its own.
        for committee in self.committees:
            body += ['<div class="suggest">',
                     f'<p><b>{html(said("offer"))}</b> {html(said("offer_line", committee["title"], self.format_day(committee["date"])))}</p>',
                     f'<span class="btns"><button class="ask" type="button" data-ask="{html(said("ask_offer", committee["title"], committee["date"]))}">'
                     f'{icon("copy")}<span class="lbl">{html(said("offer_button"))}</span></button></span>', '</div>']
        if self.notes['problems']:
            body.append(f'<p class="refused warn">{icon("warn")} {html(self.say("refused", " ".join(self.notes["problems"])))}</p>')
        return self.format_block('first', said('heading'), self.format_count(counts, []), body)

    def format_duration(self, minutes):
        said = lambda name, *args: self.say(name, *args, group='meetings')
        hours = math.floor(minutes / 60)
        rest = int(math.fmod(minutes, 60))
        if not hours:
            return said('minutes', minutes)
        return said('hours_minutes', hours, two_digits(rest)) if rest else said('hours', hours)

    def scope_html(self, brief):
        """What the brief of a meeting says when its subjects are not confirmed: the candidates."""
        if brief['scope_basis'] != 'unconfirmed':
            return None
        label = 'Association au projet a confirmer' if self.language == 'fr' else 'Project association unconfirmed'
        titles = ', '.join(text_of(title) for title in records.member(brief['candidate_subjects'], 'title'))
        return f'<dt>{html(label)}</dt><dd>{html(titles if titles else label)}</dd>'

    def meetings_block(self):
        said = lambda name, *args: self.say(name, *args, group='meetings')
        if not truthy(self.calendar):
            return self.format_block('meetings', said('heading'), f'<span class="warn">{icon("warn")} {html(self.say("block_not_read", "calendar"))}</span>', [])
        meetings = notes.day_meetings(self.calendar, self.r.today)
        day_off = workload.is_absent(self.calendar, self.r.today)
        if not meetings and not day_off:
            return self.format_block('meetings', said('heading'), html(self.say('none')), [])
        all_records = records.every_record()
        booked = 0
        lines = []
        for meeting in meetings:
            get = lambda name: field(meeting, name)
            brief = meeting_context.meeting_brief(self.r, meeting, all_records, self.notes['notes'], self.meetings)
            note = brief['note']
            time = format_minutes(workload.minutes(get('start')))
            length = workload.minutes(get('end')) - workload.minutes(get('start'))
            booked += length
            clients = ''.join(f' <span class="client">{html(client)}</span>' for client in each(brief['clients']))
            tentative = matches(get('status'), 'tentative', True)
            duration = self.format_duration(length) + (f", {said('tentative')}" if tentative else '')
            lines += [f'<li class="mtg{" is-tentative" if tentative else ""}">', '<details>', '<summary>', f'<span class="t">{time}</span>',
                      f'<span class="opener">{icon("chev", "i chev")}</span>', '<span class="m">',
                      f'<span class="m-title">{html(get("title"))}{clients} <span class="dur">{html(duration)}</span></span>']
            if trim(text_of(field(note, 'key'))):
                lines.append(f'<span class="m-key">{self.format_text(field(note, "key"))}</span>')
            lines += ['</span>', '</summary>', '<dl class="brief">']
            if truthy(get('attendees')):
                lines.append(f'<dt>{html(said("with"))}</dt><dd>{html(get("attendees"))}</dd>')
            subjects = (', '.join(f"{html(field(s, 'title'))} <span class=\"id\">{html(field(s, 'id'))}</span>" for s in brief['subjects'])
                        if truthy(brief['subjects']) else html(said('no_subject')))
            lines.append(f'<dt>{html(said("subjects"))}</dt><dd>{subjects}</dd>')
            lines.append(self.scope_html(brief))
            if truthy(brief['commitments']):
                lines.append(f'<dt>{html(said("commitments"))}</dt><dd><ul>')
                for commitment in brief['commitments']:
                    of = lambda name: field(commitment, name)
                    who = said('owes', format_value(of('owner')), format_value(of('owed_to'))) if trim(text_of(of('owed_to'))) else format_value(of('owner'))
                    due = ''
                    if truthy(of('due_date')):
                        text = html(said('due', self.format_day(of('due_date'))))
                        due = (f', <span class="late">{icon("alert")} {text}, {html(self.late_by(of("due_date")))}</span>'
                               if compare(of('due_date'), self.r.today) < 0 else f', {text}')
                    lines.append(f'<li>{html(of("title"))} <span class="who">{html(who)}{due}</span> <span class="id">{html(of("id"))}</span></li>')
                lines.append('</ul></dd>')
            if truthy(brief['decisions']):
                lines.append(f'<dt>{html(said("decisions"))}</dt><dd><ul>')
                for decision in brief['decisions']:
                    of = lambda name: field(decision, name)
                    who = ', '.join(([said('from', format_value(of('needed_from')))] if trim(text_of(of('needed_from'))) else [])
                                    + ([said('by', self.format_day(of('needed_by')))] if truthy(of('needed_by')) else []))
                    lacks = trim(text_of(field(field(note, 'lacks'), text_of(of('id')))))
                    if lacks:
                        lacks = ' <span class="missing">' + ps_format(html(said('lacks')), self.format_text(lacks)) + '</span>'
                    lines.append(f'<li>{html(of("title"))} <span class="who">{html(who)}</span> <span class="id">{html(of("id"))}</span>{lacks}</li>')
                lines.append('</ul></dd>')
            lines += ['</dl>', '</details>', meeting_context.weekly_meeting_links(self.r, meeting, self.meetings, self.language),
                      f'<button class="ask" type="button" data-ask="{html(said("ask", time, format_value(get("title"))))}">{icon("copy")}'
                      f'<span class="lbl">{html(said("button"))}</span></button>', '</li>']
        free = workload.free_time(self.r, meetings)
        longest = sort_object(free, lambda stretch: stretch['start'] - stretch['end'])[0] if free else None
        stretches = ' &middot; '.join(f"{format_minutes(s['start'])}&ndash;{format_minutes(s['end'])}"
                                      + (', ' + html(said('longest')) if len(free) > 1 and s is longest else '') for s in free)
        count = html(said('count', len(meetings), self.format_duration(booked))) if meetings else html(self.say('none'))
        body = ['<ol class="tt">', *lines, '</ol>'] if lines else []
        if self.notes['problems']:
            body.append(f'<p class="refused warn">{icon("warn")} {html(said("refused", " ".join(self.notes["problems"])))}</p>')
        body.append(f'<p class="free"><b>{html(said("free"))}</b> {html(said("day_off")) if day_off else stretches if stretches else html(said("no_free"))}</p>')
        return self.format_block('meetings', said('heading'), count, body)

    def format_way_out(self, way):
        """The suggestion of the page, with its button, and the same sentence for morning to print."""
        if not way:
            return []
        said = lambda name, *args: self.say(name, *args, group='start')
        record = way['task']['record']
        title = format_value(field(record, 'title'))
        identifier = field(record, 'id')
        owner = trim(format_value(field(record, 'owed_to')))
        fits = self.format_day(way['day'])
        # The words of the sentence, None where it names the task, and its button.
        if way['kind'] == 'earlier':
            sentence, parts = said('earlier'), [None, self.format_day(way['task']['start']), fits]
            button, ask = said('earlier_button'), said('ask_earlier', identifier, title)
        elif way['kind'] == 'optional':
            sentence, parts = said('optional'), [None, fits]
            button, ask = said('optional_button'), said('ask_optional', identifier, title)
        else:
            due = self.format_day(way['due'])
            button = said('move_button')
            if owner:
                sentence, parts, ask = said('move'), [owner, None, due, fits], said('ask_move', owner, identifier, due)
            else:
                sentence, parts, ask = said('move_own'), [None, due, fits], said('ask_move_own', identifier, due)
        # What a record says fills the sentence, and is never read as a place to fill.
        self.way_out = f"{said('suggestion')} " + ps_format(sentence, *(f'{title} [{text_of(identifier)}]' if part is None else part for part in parts))
        sentence = ps_format(html(sentence), *(html(title) + ' <span class="id">' + html(identifier) + '</span>' if part is None else html(part)
                                               for part in parts))
        return ['<div class="suggest">', f'<p><b>{html(said("suggestion"))}</b> {sentence}</p>',
                f'<span class="btns"><button class="ask" type="button" data-ask="{html(ask)}">{icon("copy")}<span class="lbl">{html(button)}</span></button></span>',
                '</div>']

    def format_half_days(self, days):
        """An amount of days rounded to the half-day, in words. Some time never reads as nothing."""
        said = lambda name, *args: self.say(name, *args, group='start')
        half = max(workload.round_double(days * 2) / 2, 0.5 if days > 0 else 0)
        if half == 0:
            return said('nothing')
        if half == 0.5:
            return said('half_day')
        if half == 1:
            return said('one_day')
        return said('many_days', records.format_number(half, 1, culture=self.culture))

    def workload_view(self, days, room, plan, share):
        """The workload view: the ten days by week, one sentence each, one square per half-day of
        usable free time."""
        said = lambda name, *args: self.say(name, *args, group='start')
        count = lambda days: int(workload.round_double(days * 2))
        monday = lambda day: (lambda at: at - timedelta(days=at.weekday()))(parse_day(day))
        this_monday = monday(self.r.today)
        # The share as .NET writes it with the format P0: French puts a space before the sign.
        percent = records.format_number(records.to_decimal(share['share']) * 100, 0) + (' %' if self.culture == 'fr-FR' else '%')
        learned = said('share_learned') if share['learned'] else said('share_start')
        out = ['<div class="load" role="group" aria-labelledby="h-load">',
               f'<h3 id="h-load">{html(said("workload"))} <span class="note">{html(said("note", percent, learned) + (" " + said("note_kept") if truthy(field(self.r.settings, "protected_hours")) else ""))}</span></h3>', '<div class="weeks">']
        for name, week in records.group_object(days, lambda day: monday(day).isoformat()):
            weeks = round((monday(week[0]) - this_monday).days / 7)
            label = said('this_week') if weeks == 0 else said('next_week') if weeks == 1 else said('week_of', self.format_day(name))
            free = float(sum(room[day] for day in week))
            work = float(sum(plan['work'][day] for day in week))
            over = float(sum(plan['over'][day] for day in week))
            over_days = [day for day in week if plan['over'][day] > 0]
            sentence = ps_format(html(said('week')), f'<b>{html(label)}</b>',
                                 html(said('work', self.format_half_days(work + over)) if work + over > 0 else said('no_work')), html(self.format_half_days(free)))
            # A week with a day that does not fit says how many days do not fit, and which.
            fits = 'over_one' if len(over_days) == 1 else 'over_many'
            if over_days:
                sentence += f' <span class="late">{icon("alert")} {html(said(fits, len(over_days), ", ".join(self.format_day(day) for day in over_days)))}</span>'
            elif count(free - work):
                sentence += ' ' + html(said('open', self.format_half_days(free - work)))
            out += ['<div>', f'<p class="week-cap">{sentence}</p>', '<ol class="days">']
            for day in week:
                # A day with some free time, or some work planned, shows at least one square of it.
                squares = max(1, count(room[day])) if room[day] > 0 else 0
                planned = min(squares, max(1, count(plan['work'][day]))) if plan['work'][day] > 0 else 0
                beyond = max(1, count(plan['over'][day])) if plan['over'][day] > 0 else 0
                kind = ' '.join((['is-today'] if day == self.r.today else []) + (['over'] if beyond else []))
                if workload.is_absent(self.calendar, day) and not beyond:
                    cell = f'<span class="sq"><span class="none">{html(said("day_off"))}</span></span>'
                elif not squares and not beyond:
                    cell = f'<span class="sq"><span class="none">{html(said("no_free"))}</span></span>'
                else:
                    marks = ''.join(f'<i class="{mark}"></i>' for mark in ['p'] * planned + ['o'] * (squares - planned) + ['x'] * beyond)
                    cell = (f'<span class="sq" aria-hidden="true">{marks}</span><span class="sr">{html(said("sr_day", squares, planned))}'
                            f'{html(said("sr_over", beyond)) if beyond else ""}</span>')
                values = ''.join(f' data-{part}="{records.format_number(value, 2, 2)}"'
                                 for part, value in (('free', room[day]), ('work', plan['work'][day]), ('over', plan['over'][day])))
                shown = self.say('today') if day == self.r.today else self.format_day(day)
                mark = '<span class="late">' + icon('alert') + ' ' + html(said('does_not_fit')) + '</span>' if beyond else ''
                kind = ' class="' + kind + '"' if kind else ''
                out.append(f'<li{kind} data-day="{day}"{values}><span class="d">{html(shown)}</span>{mark}{cell}</li>')
            out += ['</ol>', '</div>']
        out += ['</div>', f'<p class="legend" aria-hidden="true"><span><i class="p"></i>{html(said("legend_planned"))}</span>'
                f'<span><i class="o"></i>{html(said("legend_open"))}</span><span><i class="x"></i>{html(said("legend_over"))}</span></p>', '</div>']
        return out

    @staticmethod
    def way_out_of(tasks, days, room, plan):
        """One way out of the first day that does not fit, tried in this order: begin today a task
        that waits for its latest start, drop or hand over a task marked optional, or move the due date
        of the task that does not fit to the first working day that lets it fit. A way out holds when
        no work is left over up to that day and the task that did not fit fits. None when none holds."""
        first = sort_object(plan['late'], lambda late: late['day'], lambda late: late['id'])[0]
        stuck = [task for task in tasks if matches(task['id'], first['id'])][0]
        holds_with = lambda changed: not [late for late in workload.plan(changed, days, room)['late']
                                          if compare(late['day'], first['day']) <= 0 or matches(late['id'], stuck['id'])]
        with_fields = lambda task, **fields: [dict(t, **fields) if matches(t['id'], task['id']) else t for t in tasks]
        for task in sort_object([t for t in tasks if compare(t['start'], days[0]) > 0], lambda t: t['due'], lambda t: t['id']):
            if holds_with(with_fields(task, start=days[0])):
                return {'kind': 'earlier', 'task': task, 'day': first['day']}
        for task in sort_object([t for t in tasks if views.equals_bool(field(t['record'], 'optional'), True)], lambda t: t['due'], lambda t: t['id']):
            if holds_with([t for t in tasks if differs(t['id'], task['id'])]):
                return {'kind': 'optional', 'task': task, 'day': first['day']}
        for later in range(1, 11):
            due = records.add_working_days(text_of(stuck['due']), later)
            if holds_with(with_fields(stuck, due=due, last=workload.latest(days[0], records.add_working_days(due, -1)))):
                return {'kind': 'move', 'task': stuck, 'day': first['day'], 'due': due}
        return None

    def start_ask(self, commitment):
        """The button of a commitment under Start soon, and its request."""
        button, ask = ('where', 'ask_where') if trim(text_of(field(commitment, 'started_on'))) else ('need', 'ask_need')
        return self.say(button, group='start'), self.say(ask, field(commitment, 'id'), format_value(field(commitment, 'title')), group='start')

    def owed_ask(self, commitment):
        """The button of a commitment owed to the PO, and its request: a reminder once it is late, a
        nudge when it is due within three working days with no sign of progress, a look otherwise."""
        said = lambda name, *args: self.say(name, *args, group='owed')
        due, identifier = field(commitment, 'due_date'), field(commitment, 'id')
        if self.dated(due) == 'late':
            return said('reminder'), said('ask_reminder', identifier)
        if truthy(due) and compare(due, self.nudge_by) <= 0 and not trim(text_of(field(field(self.items, 'progress'), text_of(identifier)))):
            return said('nudge'), said('ask_nudge', identifier)
        return said('show'), said('ask_show', identifier)

    def decision_ask(self, decision):
        """The button of a pending decision, and its request."""
        said = lambda name, *args: self.say(name, *args, group='decisions')
        identifier = field(decision, 'id')
        if records.is_po(field(decision, 'needed_from')):
            return said('prepare'), said('ask_prepare', identifier, format_value(field(decision, 'title')))
        button, ask = ('nudge', 'ask_nudge') if self.dated(field(decision, 'needed_by')) in ('late', 'today', 'week') else ('missing', 'ask_missing')
        return said(button), said(ask, identifier)

    @staticmethod
    def is_awaited(record):
        """Whether a record still waits for something: an open commitment, a pending decision."""
        get = lambda name: field(record, name)
        return ((matches(get('type'), 'commitment', True) and matches(get('status'), 'open', True))
                or (matches(get('type'), 'decision', True) and matches(get('status'), 'pending', True)))

    def record_ask(self, record):
        """The button a record has in its own block, and its request. A record no longer awaited has
        a neutral one, never one that says it still waits."""
        if not self.is_awaited(record):
            return self.say('show', group='first'), self.say('ask_show', field(record, 'id'), format_value(field(record, 'title')), group='first')
        if matches(field(record, 'type'), 'decision', True):
            return self.decision_ask(record)
        if not records.is_po(field(record, 'owner')):
            return self.owed_ask(record)
        start = records.latest_start(self.r, record)
        if start and compare(start, self.lead_by) <= 0:
            return self.start_ask(record)
        return self.say('button', group='owe'), self.say('ask', field(record, 'id'), format_value(field(record, 'title')), group='owe')

    def start_block(self):
        said = lambda name, *args: self.say(name, *args, group='start')
        lines = []
        for commitment in self.commitments:
            if not records.is_po(field(commitment, 'owner')):
                continue
            get = lambda name: field(commitment, name)
            start = records.latest_start(self.r, commitment)
            if not start or compare(start, self.lead_by) > 0:
                continue
            started = trim(text_of(get('started_on')))
            # A task started is never late to start, nor soon to start: only its due date can be late.
            dated = 'started' if started else self.dated(start)
            due = html(self.format_day(get('due_date')))
            if started and self.dated(get('due_date')) == 'late':
                due = f'<span class="due late"><span class="sr k">{html(said("due"))} </span>{icon("alert")}{due}, {html(self.late_by(get("due_date")))}</span>'
            else:
                due = f'<span class="due"><span class="sr k">{html(said("due"))} </span>{due}</span>'
            start_by = f'<span class="sr k">{html(said("start_by"))} </span>'
            if dated == 'late':
                when = f'{icon("alert")}{start_by}<b>{html(self.format_day(start))}</b> <span class="lag">{html(self.late_by(start))}</span>'
            elif dated == 'today':
                when = f'{icon("clock")}{start_by}<b>{html(self.say("today"))}</b>'
            else:
                when = (icon('clock') if dated == 'week' else '') + f'{start_by}<b>{html(self.format_day(start))}</b>'
            sign = trim(text_of(get('started_sign')))
            button, ask = self.start_ask(commitment)
            effort = records.format_number(records.adjusted_effort(self.r, commitment)['adjusted'], 2, culture=self.culture)
            status = said('started_with', sign) if started and sign else said('started') if started else said('not_started')
            lines.append({'date': start, 'id': text_of(get('id')), 'dated': dated, 'html': [
                f'<li class="row start{DATED_CLASS.get(dated, "")}" id="start-{html(get("id"))}">',
                f'<span class="when">{when}</span>',
                f'<span class="what"><span class="t">{html(get("title"))}</span> <span class="ref">{html(get("id"))}</span></span>',
                f'<span class="eff"><span class="sr k">{html(said("effort"))} </span><b>{html(said("days", effort))}</b> '
                f'<span class="adj">{html(records.format_effort(self.r, commitment, field(self.labels, "effort"), self.culture))}</span></span>',
                due,
                f'<span class="status"><span class="dot{" on" if started else ""}" aria-hidden="true"></span>{html(status)}</span>',
                f'<span class="act">{self.format_act(text_of(get("id")), button, ask)}</span>', '</li>']})
        for line in [line for line in lines if not self.placed.get(line['id'].casefold())]:
            self.placed[line['id'].casefold()] = {'anchor': f"start-{line['id']}", 'block': said('heading')}
        counts = []
        for dated, name, kind in ((('late',), 'count_late', 'late'), (('today',), 'count_today', 'soon'), (('week', 'later', 'started'), 'count_more', '')):
            count = len([line for line in lines if line['dated'] in dated])
            if count:
                counts.append(f'<span class="{kind}">{html(said(name, count))}</span>' if kind else html(said(name, count)))
        # The workload of the next ten working days, from the calendar snapshot of today: every open
        # commitment of the PO with an estimate and a due date, begun when it is started or its latest
        # start has come, on its latest start otherwise.
        planned = over_days = left_out = None
        if truthy(self.calendar):
            days = workload.working_days_ahead(self.r)
            share = workload.usable_share(self.r)
            room = {day: workload.free_days(self.r, self.calendar, day) * share['share'] for day in days}
            if days[0] == self.r.today:
                self.save_free_time(workload.free_days(self.r, self.calendar, self.r.today))
            tasks = workload.tasks(self.r, self.commitments, days)
            # The open commitments of the PO the plan cannot place, said with why.
            mine = [c for c in self.commitments if records.is_po(field(c, 'owner'))]
            no_estimate = len([c for c in mine if field(c, 'estimated_effort') is None])
            no_due = len([c for c in mine if field(c, 'estimated_effort') is not None and not truthy(field(c, 'due_date'))])
            left_out = ', '.join(([said('left_no_estimate', no_estimate)] if no_estimate else []) + ([said('left_no_due', no_due)] if no_due else []))
            plan = workload.plan(tasks, days, room)
            planned = [day for day in days if plan['work'][day] > 0 or plan['over'][day] > 0]
            over_days = [day for day in days if plan['over'][day] > 0]
            if over_days:
                counts.append(f'<span class="late">{icon("alert")} {html(said("count_over", ", ".join(self.format_day(day) for day in over_days)))}</span>')
        # The earliest starts first, every one shown: a task to start soon is never folded away.
        body = []
        if lines:
            body.append(f'<div class="cols start" aria-hidden="true"><span>{html(said("start_by"))}</span><span>{html(said("task"))}</span>'
                        f'<span>{html(said("effort"))}<span class="adj-h">{html(said("adjusted_from"))}</span></span><span>{html(said("due"))}</span>'
                        f'<span>{html(said("status"))}</span><span></span></div>')
            body += self.format_lines(lines, len(lines))
        if not truthy(self.calendar):
            body.append(f'<p class="free"><b>{html(said("workload_short"))}</b> <span class="warn">{icon("warn")} {html(self.say("block_not_read", "calendar"))}</span></p>')
        elif lines or planned:
            body += self.workload_view(days, room, plan, share)
        if left_out:
            body.append(f'<p class="free"><b>{html(said("left_out"))}</b> {html(left_out)}.</p>')
        if over_days:
            body += self.format_way_out(self.way_out_of(tasks, days, room, plan))
        return self.format_block('start', said('heading'), self.format_count(counts, []), body)

    def save_free_time(self, days):
        """Keeps the free time of today, before the usable share, in state/free-time.json."""
        path = WORKSPACE / 'state' / 'free-time.json'
        found = read_json(path) if path.exists() else None
        kept = {day: value for day, value in (found.items() if isinstance(found, dict) else ()) if day.casefold() != self.r.today.casefold()}
        kept[self.r.today] = workload.round_double(days, 2)
        write_json(path, {day: kept[day] for day in sort_object(list(kept), lambda day: day)})

    def owe_block(self):
        said = lambda name, *args: self.say(name, *args, group='owe')
        lines = []
        for commitment in (c for c in self.commitments if records.is_po(field(c, 'owner'))):
            get = lambda name: field(commitment, name)
            to = said('to', format_value(get('owed_to'))) if trim(text_of(get('owed_to'))) else None
            lines.append(self.new_line(get('due_date'), get('id'), get('title'), to, get('subject'), said('button'), said('ask', get('id'), format_value(get('title'))),
                                       records.format_effort(self.r, commitment, field(self.labels, 'effort'), self.culture)))
        return self.format_block('owe', said('heading'), self.format_count([], lines), self.format_lines(lines) if lines else [])

    def owed_block(self):
        said = lambda name, *args: self.say(name, *args, group='owed')
        lines = []
        for commitment in (c for c in self.commitments if records.is_po(field(c, 'owed_to')) and not records.is_po(field(c, 'owner'))):
            get = lambda name: field(commitment, name)
            source = said('from', format_value(get('owner'))) if trim(text_of(get('owner'))) else None
            sign = trim(text_of(field(field(self.items, 'progress'), text_of(get('id')))))
            if sign:
                source = ', '.join(part for part in (source, said('progress', sign)) if part)
            button, ask = self.owed_ask(commitment)
            # What morning prints: each reminder and nudge offered, for the agent to offer the PO.
            offered = 'Reminder' if button == said('reminder') else 'Nudge' if button == said('nudge') else None
            if offered:
                self.offers.append(f"{offered} to offer: {format_value(get('title'))} [{text_of(get('id'))}], {text_of(source)}, due {text_of(get('due_date'))}.")
            lines.append(self.new_line(get('due_date'), get('id'), get('title'), source, get('subject'), button, ask))
        return self.format_block('owed', said('heading'), self.format_count([], lines), self.format_lines(lines) if lines else [])

    def decisions_block(self):
        said = lambda name, *args: self.say(name, *args, group='decisions')
        from_you, from_others = [], []
        for decision in self.decisions:
            get = lambda name: field(decision, name)
            button, ask = self.decision_ask(decision)
            if records.is_po(get('needed_from')):
                from_you.append(self.new_line(get('needed_by'), get('id'), get('title'), '', get('subject'), button, ask))
            else:
                source = said('from', format_value(get('needed_from'))) if trim(text_of(get('needed_from'))) else None
                from_others.append(self.new_line(get('needed_by'), get('id'), get('title'), source, get('subject'), button, ask))
        counts = [html(said('count_from_you', len(from_you))), html(said('count_from_others', len(from_others)))] if from_you or from_others else []
        body = []
        if from_you or from_others:
            for heading, lines in ((said('from_you'), from_you), (said('from_others'), from_others)):
                body.append(f'<h3 class="grp">{html(heading)}</h3>')
                body += self.format_lines(lines) if lines else [f'<p class="grp-none">{html(self.say("none"))}</p>']
        return self.format_block('decisions', said('heading'), self.format_count(counts, from_you + from_others), body)

    def messages_block(self):
        """The messages within the watch lists that ask the PO something and have no answer from the
        PO, as the agent found them, the oldest first. Mail or chat not read by the last collect, off
        included, is said not read."""
        said = lambda name, *args: self.say(name, *args, group='messages')
        messages = [message for message in piped(field(self.items, 'messages')) if message is not None]
        lines = []
        for message in messages:
            get = lambda name: field(message, name)
            sent = text_of(get('sent')) if read_timestamp(text_of(get('sent'))) else None
            lines.append({'date': sent, 'id': '', 'dated': 'none', 'html': self.new_row(
                '', f'<b>{html(self.format_moment(sent))}</b>' if sent else '', get('text'), said('from_in', format_value(get('from')), format_value(get('where'))),
                html(get('source')), said('button'), said('ask', format_value(get('from')), format_value(get('where')), format_value(get('text'))))})
        counts = [html(said('count', count, source)) for source in ('mail', 'chat')
                  for count in [len([m for m in messages if matches(field(m, 'source'), source, True)])] if count]
        counts += [part for part in [self.format_unwritten('messages')] if part is not None]
        return self.format_block('messages', said('heading'), self.format_count(counts, [], ['mail', 'chat']), self.format_lines(lines) if lines else [])

    def backlog_block(self):
        """The backlog alerts of state/backlog-alerts.json: the tickets open for work a recorded
        decision dropped, a line each in red, then the duplicates, the tickets not ready for the
        refinement sessions near, shown only while one is near and counted against each of them, and
        the stale ones, folded. The tracker not read by the last collect, off included, is said not
        read."""
        said = lambda name, *args: self.say(name, *args, group='backlog')
        alerts = self.backlog.get('alerts')
        sessions = notes.refinement_sessions(self.r)
        listed = lambda name: [alert for alert in piped(field(alerts, name)) if alert is not None]
        against, twins, stale = listed('contradictions'), listed('duplicates'), listed('stale')
        not_ready = listed('not_ready') if sessions else []
        row = lambda ticket, why, button, ask: self.new_row('', f"<b>{html(field(ticket, 'ticket'))}</b>", field(ticket, 'title'), why, '', button, ask)
        # The date of a line sorts it: the contradictions first, then the duplicates, the tickets not
        # ready and the stale ones.
        lines = []
        for ticket in against:
            decision = records.find_record(trim(text_of(field(ticket, 'decision'))))
            lines.append({'date': '0', 'id': text_of(field(ticket, 'ticket')), 'dated': 'late', 'html': self.new_row(
                ' is-late', f"{icon('alert')}<b>{html(field(ticket, 'ticket'))}</b>", field(ticket, 'title'),
                said('against', field(ticket, 'decision'), format_value(field(ticket, 'why'))), html(field(field(decision, 'record'), 'subject')),
                said('show'), said('ask_show', field(ticket, 'ticket'), field(ticket, 'decision')))})
        for ticket in twins:
            lines.append({'date': '1', 'id': text_of(field(ticket, 'ticket')), 'dated': 'none', 'html': row(
                ticket, said('duplicate', field(ticket, 'same_as'), format_value(field(ticket, 'why'))), said('compare'),
                said('ask_compare', field(ticket, 'ticket'), field(ticket, 'same_as')))})
        for ticket in not_ready:
            lacks = ', '.join(ps_format(text_of(field(field(field(self.words, 'backlog'), 'missing'), text_of(missing))), field(ticket, 'waits_for'))
                              for missing in piped(field(ticket, 'missing')))
            lines.append({'date': '2', 'id': text_of(field(ticket, 'ticket')), 'dated': 'none', 'html': row(
                ticket, said('not_ready', lacks), said('need'), said('ask_need', field(ticket, 'ticket')))})
        for ticket in stale:
            lines.append({'date': '3', 'id': text_of(field(ticket, 'ticket')), 'dated': 'none', 'html': row(
                ticket, said('stale', said('no_update', records.days_since(self.r, field(ticket, 'updated')))), said('close'), said('ask_close', field(ticket, 'ticket')))})
        counts = []
        if against:
            counts.append(f'<span class="late">{html(said("count_against", len(against)))}</span>')
        if twins:
            counts.append(html(said('count_duplicates', len(twins))))
        if not_ready:
            counts.append(html(said('count_not_ready', len(not_ready), '; '.join(f"{text_of(s['title'])}, {self.format_day(s['date'])}" for s in sessions))))
        if stale:
            counts.append(html(said('count_stale', len(stale))))
        if self.backlog['problems']:
            counts.append(f'<span class="warn">{icon("warn")} {html(self.say("refused_block"))}</span>')
        elif alerts is None:
            counts.append(html(self.say('not_written')))
        return self.format_block('backlog', said('heading'), self.format_count(counts, [], ['tracker']), self.format_lines(lines, 0) if lines else [])

    def sort_block(self):
        said = lambda name, *args: self.say(name, *args, group='sort')
        counts, rows = [], []
        proposal = WORKSPACE / 'state' / 'proposal.json'
        if proposal.exists():
            try:
                operations = len([o for o in piped(records.member(read_json(proposal), 'operations')) if o is not None])
            except Exception:
                operations = 0
            counts.append(html(said('count_proposal')))
            rows += self.new_row('', f'<b>{html(said("proposal"))}</b>', said('proposal_lines', operations), '', '', said('review'), said('ask_review'))
        # An unclassified item is a line of the list as apply writes it: the date collected, the
        # source, the text.
        path = WORKSPACE / 'state' / 'unclassified.md'
        items = [line for line in text_lines(read_all_text(path)) if re.search(r'^- \d{4}-\d\d-\d\d \| .+ \| .+$', line)] if path.exists() else []
        if items:
            counts.append(html(said('count_unclassified', len(items))))
        for item in items:
            found = re.search(r'^- (\d{4}-\d\d-\d\d) \| (.+?) \| (.+)$', item)
            source, text = found[2], found[3]
            rows += self.new_row('', f'<b>{html(said("unclassified"))}</b>', text, source, html(said('collected', self.format_day(found[1]))),
                                 said('classify'), said('ask_classify', source, text))
        stale = [finding for finding in records.check_findings(self.r, self.labels) if matches(finding['rule'], 'subject_stale')]
        if stale:
            counts.append(html(said('count_stale', len(stale))))
        for subject in stale:
            rows += self.new_row('', f"<b>{html(said('stale_days', records.days_since(self.r, subject['updated'])))}</b>", subject['title'],
                                 said('stale', self.format_day(subject['updated'])), html(subject['id']), said('open'), said('ask_open', subject['id']))
        # The agent's open questions, the oldest first, each with its age in working days.
        questions = sort_object(self.asked['questions'], lambda q: text_of(field(q, 'added')))
        if questions:
            counts.append(html(said('count_questions', len(questions))))
        if self.asked['problems']:
            counts.append(f'<span class="warn">{icon("warn")} {html(said("questions_refused"))}</span>')
        for question in questions:
            get = lambda name: field(question, name)
            age = records.working_days_since(self.r, text_of(get('added')))
            rows += self.new_row('', f"<b>{html(said('question_days', age) if age else said('question_new'))}</b>", get('question'),
                                 said('recommended', format_value(get('recommended'))), html(get('about')), said('answer'), said('ask_answer', format_value(get('question'))))
        total = (1 if proposal.exists() else 0) + len(items) + len(stale) + len(questions)
        count = f'{total}: ' + self.format_count(counts, []) if total else self.format_count(counts, [])
        if not rows:
            return self.format_block('sort', said('heading'), count, [])
        # One count line that opens in place.
        return ['<section class="block" id="sort" aria-labelledby="h-sort">', '<details class="fold">', '<summary>',
                f'<h2 id="h-sort">{html(said("heading"))} <span class="count">{count}</span></h2>',
                f'<span class="tog">{icon("chev", "i chev")}<span class="closed-label">{html(said("show"))}</span><span class="open-label">{html(said("hide"))}</span></span>',
                '</summary>', '<ul class="rows">', *rows, '</ul>', '</details>', '</section>']

    # --- The page ---------------------------------------------------------------------------------

    def header(self):
        """The stamp of the page."""
        collect = WORKSPACE / 'state' / 'last-collect.json'
        sources = []
        if collect.exists():
            read = [entry['source'] for entry in views.coverage(self.r) if truthy(entry['covered'])]
            collected = field(read_json(collect), 'collected_at')
            sources.append(f'<span class="src">{icon("check")}{html(self.format_last_collect(collected, read))}</span>' if read
                           else f'<span class="src">{html(self.format_last_collect(collected, []))}</span>')
        else:
            sources.append(f'<span class="src fail">{icon("warn")}{html(self.say("no_collect"))}</span>')
        calendar = field(self.r.connections, 'calendar')
        if truthy(self.calendar):
            sources.append(f'<span class="src">{icon("check")}{html(self.say("calendar_read", self.format_moment(field(self.calendar, "read_at"))))}</span>')
        elif truthy(calendar) and differs(field(calendar, 'mode'), 'off', True):
            sources.append(f'<span class="src fail">{icon("warn")}{html(self.say("not_read", "calendar"))}</span>')
        off = [name for name, connection in (self.r.connections.items() if isinstance(self.r.connections, dict) else ())
               if matches(field(connection, 'mode'), 'off', True)]
        if off:
            sources.append(f'<span class="src">{html(self.say("off", ", ".join(off)))}</span>')
        sources.append(f'<span class="src">{html(self.say("register_state", " ".join(git("write-tree", "--prefix=register/"))[:12]))}</span>')
        written = html(self.say('written')).replace('{0}', f'<time datetime="{self.r.now}">{self.format_moment(self.r.now)}</time>')
        out = ['<header class="bar">', '<div class="wrap">',
               f'<h1>{html(views.format_date(self.day, self.say("long_date"), self.culture))} <span class="sub">{written}</span></h1>',
               f'<p class="sources">{" ".join(sources)}</p>', *self.review_header(), *self.source_header()]
        limits = self.format_source_limits(self.source_limits)
        if limits:
            out.append(f'<p class="sources">{html(limits)}</p>')
        # The questions of the source set-up wait for the daily review: the page counts them.
        if self.setup:
            out.append(f'<p class="sources"><span class="src">{html(self.say("setup_questions", self.setup))}</span></p>')
        return out + ['</div>', '</header>']

    def blocks(self):
        """The white sheet holds the day: the blocks of today side by side, then the ruled blocks
        below. The blocks are written in order, so that an item is placed in the highest one first."""
        return (['<div class="sheet">'] + self.first_block() + self.meetings_block() + ['</div>'] + self.start_block() + self.owe_block()
                + self.owed_block() + self.decisions_block() + self.messages_block() + self.backlog_block() + self.sort_block())

    def publish(self, page, blocks):
        """The day page: the agreed day plan, or the calendar's meetings, around these blocks, drawn by
        tools/morning/render.py. Gives what the calendar changed since the day plan was agreed, for
        morning to print."""
        sys.path.insert(0, str(TOOLS / 'morning'))
        import render
        meetings = notes.day_meetings(self.calendar, self.r.today) if truthy(self.calendar) else []
        all_records = records.every_record()
        briefs = []
        for meeting in meetings:
            get = lambda name: field(meeting, name)
            brief = meeting_context.meeting_brief(self.r, meeting, all_records, self.notes['notes'], self.meetings)
            identity = {'start': get('start'), 'end': get('end'), 'title': get('title')}
            if trim(text_of(get('id'))):
                identity['id'] = get('id')
            # An exact occurrence without a note of its own had an empty note, as the register tool in
            # PowerShell gave it to the render; one that is no exact occurrence, none.
            note = {} if brief['note'] is None and meeting_context.is_occurrence(meeting, self.meetings) else brief['note']
            briefs.append({'meeting': identity, 'scope_basis': brief['scope_basis'], 'subject_ids': records.member(brief['subjects'], 'id'),
                           'note': note, 'weekly_links': meeting_context.weekly_meeting_links(self.r, meeting, self.meetings, self.language) or ''})
        context = as_written({
            'version': 2, 'date': self.r.today, 'now': self.r.now, 'language': self.language, 'timezone': field(self.r.settings, 'timezone'),
            'backup': self.backup_line(), 'legacy_page': page, 'blocks_html': '\n'.join(blocks), 'meetings': meetings,
            # Only a snapshot read today can say what changed since the day plan was agreed (#58).
            'calendar_read': truthy(self.calendar), 'meeting_briefs': briefs,
            'day_off': truthy(self.calendar) and workload.is_absent(self.calendar, self.r.today)})
        try:
            view = render.publish(WORKSPACE.resolve(), context)
        except (ValueError, KeyError, OSError) as error:
            print(error, file=sys.stderr)
            stop(LAYOUT_FAILED)
        except Exception:
            traceback.print_exc()
            stop(LAYOUT_FAILED)
        return [text_of(change) for change in each(view.get('changes'))]


def run(r):
    # The stamp of the page names a committed register.
    assert_register_committed()
    language = ' '.join(r.arguments) if truthy(r.arguments) else text_of(field(field(r.settings, 'languages'), 'default'))
    # The day plan follows an event the agent booked and the PO moved, before the page is drawn from it.
    booked = load_command('bookings').for_the_page(r)
    morning = Morning(r, language)
    blocks = morning.blocks()
    far_date = views.format_date(morning.day, morning.say('far_date'), morning.culture)
    # What a record says goes in last, so that no text of a record is read as a place to fill.
    page = (read_all_text(TOOLS / 'templates' / 'morning.html').replace('{{language}}', language).replace('{{title}}', html(morning.say('title', far_date)))
            .replace('{{script}}', ps_json(field(morning.words, 'script'), True, 2)).replace('{{footer}}', html(morning.say('footer')))
            .replace('{{header}}', NEWLINE.join(morning.header())).replace('{{blocks}}', NEWLINE.join(blocks)))
    changes = morning.publish(page, blocks)

    said = [f"Day page written in '{language}': views\\morning.html"]
    for heading in re.finditer('<h2 id="h-[a-z]+">(.*?)</h2>', NEWLINE.join(blocks)):
        said.append(views.html_decode(trim(re.sub(f'{SPACE}+', ' ', re.sub('<[^>]+>', '', heading[1])))))
    said += booked + changes
    if morning.way_out:
        said.append(morning.way_out)
    said += [f"Start today: {format_value(field(task, 'title'))} [{text_of(field(task, 'id'))}]" for task in morning.start_today]
    said += morning.offers
    said += [f"Steering pack to offer: {text_of(committee['title'])} on {text_of(committee['date'])}." for committee in morning.committees]
    # Each open question for the daily review, the oldest first, with its age; once open five
    # working days, and until the agent has asked it, with the request to ask once whether to drop it.
    for question in sort_object(morning.asked['questions'], lambda q: text_of(field(q, 'added'))):
        get = lambda name: field(question, name)
        age = records.working_days_since(r, text_of(get('added')))
        about = trim(text_of(get('about')))
        on = f' on [{about}]' if about else ''
        drop = ' Ask once whether to drop it.' if age >= 5 and differs(get('drop_asked'), True) else ''
        said.append(f"Open question{on}, {f'open {age} working day(s)' if age else 'new today'}: {format_value(get('question'))} "
                    f"Recommended: {format_value(get('recommended'))}{drop}")
    if morning.setup:
        said.append(morning.say('setup_questions', morning.setup))
    said += notes.snapshot_not_verified(morning.calendar)
    for problems, name, what in ((morning.asked['problems'], 'questions', 'Your open questions'), (morning.notes['problems'], 'morning', 'Your notes'),
                                 (morning.backlog['problems'], 'backlog-alerts', 'Your backlog alerts')):
        if problems:
            said += [f'Not verified: state\\{name}.json. {what} are left off the page; correct them, then run morning again.', *(f'- {p}' for p in problems)]
    say(*said)
