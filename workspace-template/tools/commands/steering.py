"""steering: writes the steering pack of a steering committee, views\\steering\\<date>.html: one
self-contained HTML deck of six slides, one A4 landscape page each, that the PO presents and prints
to PDF from the browser.

    steering              names each steering committee whose pack to offer, as the morning page
                          does, and the day its decisions are taken since, then the subjects kept
                          for each committee. It writes nothing.
    steering 2026-03-09   writes the deck of the committee of that date, replacing the last one, on
                          the subjects kept for that committee, or on all when none are
    steering 2026-03-09 mobile-onboarding checkout-redesign
                          the same on these active subjects alone, and keeps them for the next
                          committee of that title; steering 2026-03-09 all covers all, and keeps none

What a committee covers is kept in state\\committees.json, which only this command writes, by the
title the calendar gives the meeting: { "committees": [ { "title": "...", "subjects": [ "..." ] } ] }.
A deck on chosen subjects holds nothing of another: a record is on it when every subject it names is
chosen, and no text it shows names a subject left out nor a record of one. A record that names no
subject is left out too. The commentary is held to the same, and refused otherwise.

The slides, in this order: the title, with the meeting and its date as the calendar snapshot names
them, and the stamp; the portfolio ranked as view ranking ranks it, with risk, the mark when named and
whether the work changes beside the score; each benefit open or achieved against its target; the
decisions taken since the last committee and those awaited, from the committee first; the open
risks and the commitments late; the next steps. The labels are those of the sponsor's language,
languages.sponsor of settings.json, as for the weekly synthesis. Nothing is left out: a list longer
than its slide holds goes on over the slides after it, under the same title marked as continued.

The last committee is the latest deck of the same title in views\\steering before that date, or four
weeks before it when there is none. The agent's commentary is state\\steering.json, written as UTF-8 without a byte
order mark:
  { "headline": "...", "portfolio": "...", "value": "...", "decisions": "...", "risks": "...",
    "next_steps": [ "...", "..." ] }
one sentence for the title slide and for each slide named, then the next steps. Each cites the
records it speaks of as a view does, [identifier]; one that cites a record missing or superseded is
refused, and nothing is written. The deck itself is checked as verify checks it before it is
written: one that would fail, as when the text of a record cites a superseded one, is not.

The deck is written from a template: templates\\steering.html in the workspace when the organisation
has its own, otherwise the kit's, tools\\templates\\steering.html. Its {{language}}, {{title}} and
{{slides}} are replaced, in one pass; a template that leaves one out is refused, and so is one that
holds a script or calls the network.
"""
from datetime import timedelta
import math
import os
import re

from register import (NEWLINE, SPACE, WORKSPACE, assert_register_committed, compare, field, holds, is_iso_date, listed_files, matches,
                      parse_day, piped, plain_letters, ps_format, read_all_text, read_json, sort_object, stop, text_of, trim, truthy, unique,
                      write_json, write_text)
import booked
import notes
import records
from records import format_value
import views
from views import html_encode as html

ICON = {
    'warn': '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5.5"/><path d="M12 16.5v.01"/></svg>',
    'alert': '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l9.5 16.5h-19z"/><path d="M12 10v4.5"/><path d="M12 17.5v.01"/></svg>',
    'check': '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
}

# The height of what a slide shows, estimated in pixels of the slide of 1123 x 794 from its text.
# Measured in the browser, on screen and printed: the body of a slide is 626 high under its
# heading; a line is 21.75 at 15 px, 18.85 at 13 px, 26.6 at 19 px and 26.1 at 18 px. The
# characters a line of a column holds were calibrated against the lines texts really took, in
# English and French: each is set below the least that was measured, and the room below 626, so
# that a slide is estimated fuller than it is and the body's clip, kept as a safety net, is never
# reached.
ROOM = 580

# .NET's \s, inside a class of characters.
WHITE = SPACE[1:-1]


def get_lines(text, per_line):
    """The lines the text of a piece of HTML takes in a column that holds per_line characters a line,
    its words wrapped as a browser wraps them: a word that does not fit goes to the next line whole,
    and one longer than a line is broken over as many lines as it fills, counted as if a line held
    two thirds of its characters: such a run, a link or an identifier, is often of capitals and
    digits, wider than the letters of a sentence."""
    lines, used = 1, 0
    for word in (w for w in re.split(SPACE + '+', views.html_decode(re.sub('<[^>]+>', ' ', text_of(text)))) if w):
        length = views.width(word)
        if used and used + 1 + length > per_line:
            lines, used = lines + 1, 0
        if length > per_line:
            lines += math.ceil(length * 1.5 / per_line) - 1
            used = per_line
            continue
        used += (1 if used else 0) + length
    return lines


def to_int32(value):
    """A number as [int] casts it, half to even: one beyond its range stops the run, as the cast did."""
    number = records.to_int(value)
    if not -2 ** 31 <= number < 2 ** 31:
        raise OverflowError('Value was either too large or too small for an Int32.')
    return number


def is_of(deck, title):
    """Whether a deck is of the committee of that title, as its title slide says; one that says none counts for all."""
    said = re.search('<h1 id="h-title">(.*?)</h1>', read_all_text(deck), re.S)
    return title is None or not said or booked.alike(views.html_decode(said[1]), title)


def get_since(day, title):
    """The day the last committee of that title met: its latest deck before this one, or four weeks before. The decks of another
    committee do not count: they may cover other projects, whose decisions this one never saw. title is None for any."""
    folder = WORKSPACE / 'views' / 'steering'
    before = sort_object([entry.name[:-5] for entry in (listed_files(folder) if folder.is_dir() else []) if entry.name.lower().endswith('.html')
                          and is_iso_date(entry.name[:-5]) and compare(entry.name[:-5], day) < 0 and is_of(entry, title)], lambda name: name)
    return before[-1] if before else (parse_day(day) - timedelta(days=28)).isoformat()


# --- What a committee covers ----------------------------------------------------------------------

COMMITTEES = WORKSPACE / 'state' / 'committees.json'


def key(identifier):
    return text_of(identifier).casefold()


def kept_choices():
    """The subjects kept for each committee. A file that does not hold them is refused: taken for an empty one, it would show all."""
    if not COMMITTEES.exists():
        return []
    try:
        entries = field(read_json(COMMITTEES), 'committees')
    except (OSError, ValueError):
        entries = None
    if not isinstance(entries, list) or not all(isinstance(field(entry, 'title'), str) and isinstance(field(entry, 'subjects'), list)
                                                and field(entry, 'subjects') for entry in entries):
        stop('state\\committees.json, the projects each committee covers, cannot be read. Nothing was written. Delete it, then name the projects again: '
             'steering 2026-03-09 <identifier> <identifier>')
    return entries


def covered_subjects(chosen, title):
    """The identifiers of the active subjects the deck covers, those given or else those kept for the committee of that title; None
    for all. title is None when the calendar names no committee that day."""
    active = {key(field(subject, 'id')): field(subject, 'id') for subject in views.active_subjects()}
    choices = kept_choices()
    if [key(word) for word in chosen] == ['all'] and 'all' not in active:
        return None
    if chosen:
        wrong = [word for word in chosen if key(word) not in active]
        if wrong:
            subjects = {key(field(subject, 'id')) for subject in records.read_records_of('subject')}
            stop('A deck covers active projects, each by its identifier. Nothing was written.',
                 *[f"- {word} is {'closed' if key(word) in subjects else 'no project of the register'}." for word in wrong],
                 f"The active ones: {', '.join(active.values()) or 'none'}.")
        return unique([active[key(word)] for word in chosen])
    if choices and title is None:
        stop('The calendar snapshot names no steering committee on that day, so which list to use is not known. Nothing was written. '
             'Name the projects it covers, or all.', *[kept_line(entry, active) for entry in choices])
    kept = next((field(entry, 'subjects') for entry in choices if booked.alike(field(entry, 'title'), title)), None)
    if kept is None:
        return None
    still = [active[key(identifier)] for identifier in kept if key(identifier) in active]
    if not still:
        stop(f'No project kept for {title} is still active. Nothing was written. Name those it covers now, or all: steering 2026-03-09 <identifier> <identifier>')
    return still


def kept_line(entry, active):
    subjects = [text_of(identifier) for identifier in field(entry, 'subjects')]
    closed = [identifier for identifier in subjects if key(identifier) not in active]
    return (f"Kept for {field(entry, 'title')}: {', '.join(i for i in subjects if i not in closed) or 'none still active'}."
            + (f" No longer active, so left out: {', '.join(closed)}." if closed else ''))


def keep_choice(title, covered):
    """Keeps what a committee covers for the next one of that title; None, for all, keeps nothing."""
    before = kept_choices()
    after = [entry for entry in before if not booked.alike(field(entry, 'title'), title)] + ([{'title': title, 'subjects': covered}] if covered else [])
    if after != before:
        write_json(COMMITTEES, {'committees': after})


# The texts of a record that a slide shows.
SHOWN = ('title', 'metric', 'unit', 'owner', 'decided_by', 'needed_from')


def left_out_of(every, covered):
    """What a deck on some subjects leaves out: the identifiers of every record not on it; the records among them that its subjects do
    not explain, as they name none or a text of theirs names one left out; and the function that gives what a text names of the
    subjects left out, by their titles, their identifiers and those of their records.
    ponytail: a subject is known by its whole title, not by a short form or a clue."""
    covered = {key(identifier) for identifier in covered}
    words = lambda text: tuple(re.findall(r'[^\W_]+', plain_letters(text_of(text))))
    own, others, outside = set(), {}, set()
    for record in every:
        identifier = key(field(record, 'id'))
        if matches(field(record, 'type'), 'subject', True):
            names = {words(field(record, 'title')), words(identifier)} - {()}
            if identifier in covered:
                own |= names
            else:
                outside.add(identifier)
                others.update(dict.fromkeys(names, text_of(field(record, 'title'))))
        elif not (named := [key(subject) for subject in piped(field(record, 'subject')) if truthy(subject)]) or not covered.issuperset(named):
            outside.add(identifier)
    # The longest name first, those covered among them: "Mobile onboarding" does not name a subject called "Onboarding".
    sought = '|'.join(r'[\W_]+'.join(name) for name in sorted(own | set(others), key=lambda name: len(' '.join(name)), reverse=True)) or '(?!)'
    sought = re.compile(rf'(?<![^\W_])(?:{sought})(?![^\W_])')

    def names_left_out(text, beyond=outside):
        found = [words(match[0]) for match in sought.finditer(plain_letters(text))]
        return unique([others[name] for name in found if name in others and name not in own]
                      + [name for name in re.findall('(?<![A-Za-z0-9-])[A-Za-z]+-[0-9]{4}-[0-9]+(?![A-Za-z0-9-])', text) if key(name) in beyond])
    unsure = [record for record in every if not matches(field(record, 'type'), 'subject', True) and (
        not truthy(field(record, 'subject')) or key(field(record, 'id')) not in outside
        and names_left_out('\n'.join(text_of(field(record, name)) for name in SHOWN)))]
    return outside | {key(field(record, 'id')) for record in unsure}, unsure, names_left_out


def reaches_out(page):
    """Whether a template could run a script or reach anything outside the deck, the network or a
    file share, whoever wrote it. What may load is allowed, not what may not: an image or a font
    embedded as data, or a place in the page. Every way of hiding an address is refused outright: a
    backslash (a CSS escape, a file share) and a character reference other than the six plain ones.
    The attributes are found anywhere in the text, inside a tag or not, so that no quoting trick
    hides one. image-set() is refused whole: it takes an address as a plain string, which a variable
    or a comment hides from any scan; url() embeds a logo as well."""
    embedded = '^(?:data:(?:image|font)/|#)'
    # A frame shows an embedded image as a page of its own, which runs; a link may read an embedded
    # image as a style sheet, which loads; attr() may turn an attribute into an address: all refused.
    refused = (r'<(?:script|i?frame|frameset|object|embed|link|portal|fencedframe)\b|attr\(|[' + WHITE + r'''/"'](?:on[a-z]+|http-equiv)'''
               + SPACE + r'''*=|\\|&(?!(?:amp|lt|gt|quot|apos|nbsp);)[#a-z]|@import|image-set\(|attributename''' + SPACE + '*=' + SPACE
               + r'''*["']?''' + SPACE + r'''*(?:xlink:)?href|(?:url|src)\(''' + SPACE + r'''*(?!["']?''' + SPACE + r'''*(?:data:(?:image|font)/|#))''')
    if re.search(refused, page, re.I):
        return True
    loads = (r'''(?<=[''' + WHITE + r'''/"'])(src|href|srcset|imagesrcset|data|action|formaction|poster|background|xlink:href|ping|cite|manifest)'''
             + SPACE + '*=' + SPACE + r'''*("[^"]*"|'[^']*'|[^''' + WHITE + '>]*)')
    for found in re.finditer(loads, page, re.I):
        # Only the white space a browser strips from an address is trimmed.
        value = found[2].strip('"\'').strip(' \t\n\r\f')
        # srcset, imagesrcset and ping hold a list: each address of it, with its descriptors.
        if re.search('srcset|ping', found[1], re.I):
            if [part for part in re.split(SPACE + '+', value) if part and not re.search(r'^(?:,*data:(?:image|font)/|\d+(?:\.\d+)?[wxh],*$)', part, re.I)]:
                return True
        elif value and not re.search(embedded, value, re.I):
            return True
    return False


def run(r):
    # The stamp of the deck names a committed register.
    assert_register_committed()
    sponsor = field(field(r.settings, 'languages'), 'sponsor')
    labels = views.get_labels(sponsor)
    words = field(labels, 'steering')
    say = lambda name, *args: ps_format(text_of(field(words, name)), *args) if args else field(words, name)
    culture = text_of(field(field(labels, 'morning'), 'culture'))
    day = text_of(r.arguments[0]) if r.arguments else ''

    if not day:
        committees = notes.steering_committees(r)
        if not committees:
            print('No steering committee of the calendar snapshot of today, within five working days, lacks its pack. To write one for another date: steering 2026-03-09')
        for committee in committees:
            print(f"Steering committee to prepare: {committee['title']} on {committee['date']}, decisions taken since {get_since(committee['date'], committee['title'])}. "
                  f"Write its deck with: steering {committee['date']}")
        active = {key(field(subject, 'id')) for subject in views.active_subjects()}
        for entry in kept_choices():
            print(kept_line(entry, active))
        return
    if not is_iso_date(day):
        stop(f"steering takes the date of the committee, as an ISO date (yyyy-mm-dd), not '{day}'. Nothing was written: steering 2026-03-09")

    # The meeting as the calendar snapshot names it, or in the deck's own words, and the subjects it covers.
    snapshot = notes.calendar_snapshot(r)
    committee = next((text_of(field(m, 'title')) for m in notes.day_meetings(snapshot, day) if notes.is_steering_title(r, text_of(field(m, 'title')))), None)
    meeting = committee or say('meeting')
    since = get_since(day, committee)
    chosen = [word for given in r.arguments[1:] for word in re.split('[,' + WHITE + ']+', text_of(given)) if word]
    covered = covered_subjects(chosen, committee)
    every = records.every_record()
    left_out, unsure, names_left_out = left_out_of(every, covered) if covered else (set(), [], None)

    # The agent's commentary, verified as verify checks a view, and held to the subjects covered.
    notes_path = WORKSPACE / 'state' / 'steering.json'
    said = None
    if notes_path.exists():
        try:
            said = read_json(notes_path)
        except (OSError, ValueError):
            stop('state\\steering.json cannot be read: it must hold JSON, saved as UTF-8. Nothing was written.')
        problems = views.check_cited(views.cited('\n'.join(notes.texts(said)))) + notes.check_kept_out(said)
        if covered:
            problems += [f'It speaks of {name}, which is not among what this committee covers.' for name in names_left_out('\n'.join(notes.texts(said)), left_out)]
        if problems:
            stop('Not verified: state\\steering.json. Nothing was written; correct it, then run steering again.', *[f'- {problem}' for problem in problems])

    when = views.format_date(parse_day(day), text_of(say('date')), culture)

    format_day = lambda text: views.format_date(parse_day(text), text_of(field(field(labels, 'morning'), 'far_date')), culture)
    cited = lambda record: f"{html(field(record, 'title'))} <span class=\"id\">[{html(field(record, 'id'))}]</span>"

    def format_note(text):
        # A text of the agent as HTML: a record it cites keeps its brackets, discreet, so that verify
        # reads it in the deck.
        return re.sub(r'\[([^\[\]]*)\]', lambda found: f'<span class="id">{found[0]}</span>' if views.cited(found[0]) else found[0], html(text_of(text)))

    def format_key(name):
        key = trim(text_of(field(said, name)))
        return [f'<p class="key">{format_note(key)}</p>'] if key else []

    def measure_item(item):
        # An item of a column, its tag and title over its line below, with its estimated height.
        item['h'] = 20 + 21.75 * get_lines(item.get('tag', '') + item['title'], 60) + 18.85 * get_lines(item['meta'], 60)
        return item

    def format_items(items):
        # A list of items, each its title and a line below.
        if not items:
            return [f"<p class=\"none\">{html(say('none'))}</p>"]
        return (['<ul class="items">'] + [f"<li>{item.get('tag', '')}<span class=\"t\">{item['title']}</span><span class=\"meta\">{item['meta']}</span></li>"
                                          for item in items] + ['</ul>'])

    number = [0]

    def new_slide(identifier, heading, body, kind=''):
        number[0] += 1
        lines = [f'<section class="slide{kind}" id="slide-{identifier}" aria-labelledby="h-{identifier}">']
        if heading:
            lines.append(f'<header class="s-head"><h2 id="h-{identifier}">{html(heading)}</h2></header>')
        lines += [line for line in body if line]
        # The number of slides is known once they are all built: the mark takes it then.
        lines.append(f"<footer class=\"s-foot\"><span>{html(meeting)} &middot; {html(when)}</span><span>{ps_format(html(say('page')), number[0], '<!--slides-->')}</span></footer>")
        lines.append('</section>')
        return lines

    def list_slides(identifier, heading, lists, body):
        # The slides of lists: what a slide cannot hold goes on over the slides after it, under the
        # same title marked as continued, so that nothing is left out. Each list holds its items,
        # each with its estimated height h; the column it stands in, a column showing its lists one
        # under the other; the height of its heading; and whether the first slide shows it, with
        # "None.", when it is empty (always). A slide holds the items their heights allow, under the
        # commentary of the slide on the first. body builds the body of one slide from the part of
        # each list it holds, in order, and whether it is the first of these slides.
        key = trim(text_of(field(said, identifier)))
        upto = [0] * len(lists)
        pages = []
        while True:
            first = not pages
            parts = [[] for _ in lists]
            for column in unique([entry['column'] for entry in lists]):
                left = ROOM - (16 + 26.6 * get_lines(key, 106) if first and key else 0)
                placed = False
                for i, entry in enumerate(lists):
                    items = entry['items']
                    if entry['column'] != column:
                        continue
                    if upto[i] >= len(items):
                        if first and entry.get('always'):
                            left -= entry['head'] + 41
                        continue
                    # The first item of a column goes on its slide whatever its height, so that the
                    # slides come to an end.
                    used, take = entry['head'], 0
                    while upto[i] + take < len(items) and (not placed or used + items[upto[i] + take]['h'] <= left):
                        used += items[upto[i] + take]['h']
                        take += 1
                        placed = True
                    if take:
                        parts[i] = items[upto[i]:upto[i] + take]
                        upto[i] += take
                        left -= used
                    # A list goes on over the next slide: the lists under it wait for it.
                    if upto[i] < len(items):
                        break
            pages.append(parts)
            if all(upto[i] >= len(entry['items']) for i, entry in enumerate(lists)):
                break
        slides = []
        for page, parts in enumerate(pages):
            title = ps_format(text_of(say('continued')), heading, page + 1, len(pages)) if len(pages) > 1 else heading
            slides += new_slide(f'{identifier}-{page + 1}' if page else identifier, title, (format_key(identifier) if not page else []) + body(parts, page == 0))
        return slides

    every = [record for record in every if key(field(record, 'id')) not in left_out]
    of = lambda type_name: [record for record in every if matches(field(record, 'type'), type_name, True)]
    active = [field(subject, 'id') for subject in of('subject') if matches(field(subject, 'status'), 'active', True)]
    titles = {}
    for subject in of('subject'):
        # ponytail: the register tool in PowerShell stopped here on a subject without identifier, as
        # it indexed its titles by it; kept until a ticket of its own fixes it.
        if field(subject, 'id') is None:
            raise RuntimeError('Index operation failed; the array index evaluated to null.')
        titles[text_of(field(subject, 'id')).casefold()] = format_value(field(subject, 'title'))
    title_of = lambda identifier: titles.get(text_of(identifier).casefold())

    # --- The title --------------------------------------------------------------------------------
    cover = [f"<p class=\"kicker\">{html(say('kicker'))}</p>", f'<h1 id="h-title">{html(meeting)}</h1>', f'<p class="when">{html(when)}</p>']
    if covered and len(covered) < len(views.active_subjects()):
        only = say('covers', ', '.join(title_of(identifier) for identifier in covered))
        # A list too long for the title slide is the portfolio's, which goes on over as many slides as it takes.
        cover.append(f"<p class=\"when\">{html(only if get_lines(html(only), 80) <= 4 else say('covers_many', len(covered)))}</p>")
    if trim(text_of(field(said, 'headline'))):
        cover.append(f"<p class=\"headline\">{format_note(field(said, 'headline'))}</p>")
    cover += ['<div class="stamp">', f"<h3>{html(say('stamp'))}</h3>"] + [f'<p>{html(line[2:])}</p>' for line in views.stamp(r, labels)] + ['</div>']
    slides = new_slide('title', '', cover, ' cover')

    # --- The portfolio, ranked --------------------------------------------------------------------
    ranked = {part: [subject for subject in subjects if key(field(subject, 'id')) not in left_out] for part, subjects in views.ranked_subjects().items()}
    given = lambda value: html(value) if value is not None else html(say('not_given'))
    # The mark has its column, under the name the settings give it, only when they name one.
    mark_name = views.mark_name(r)
    rows = []
    for rank, subject in enumerate(ranked['scored'], 1):
        score = views.score(subject)
        clients = ''.join(f'<span class="client">{html(client)}</span>' for client in piped(field(subject, 'clients')) if truthy(client))
        mark = views.format_mark(subject, f"<span class=\"mark\">{ICON['warn']} {html(say('mark_yes'))}</span>", html(say('mark_no')), html(say('not_given')))
        work_changes = field(subject, 'work_changes')
        changes = html(field(field(field(labels, 'intake'), 'work_changes'), text_of(work_changes))) if truthy(work_changes) else html(say('not_given'))
        named = f'{cited(subject)}{clients}'
        rows.append({'h': 24.5 + 21.75 * get_lines(named, 47), 'html': NEWLINE.join([
            '<tr>',
            f'<td><span class="rank">{rank}</span></td>',
            f'<td class="t">{named}</td>',
            f'<td><span class="score">{html(score)}<span class="gauge" aria-hidden="true"><i style="width: {to_int32(score * 4)}%"></i></span></span></td>',
            f"<td class=\"n\">{html(field(subject, 'value_score'))}</td><td class=\"n\">{html(field(subject, 'feasibility_score'))}</td><td class=\"n\">{given(field(subject, 'risk_score'))}</td>",
            (f'<td>{mark}</td>' if mark_name else '') + f'<td>{changes}</td>',
            '</tr>'])})
    # The notes under the ranking follow its last row.
    portfolio_notes = ([f"<p class=\"note\">{html(say('not_scored')).replace('{0}', ', '.join(cited(s) for s in ranked['others']))}</p>"] if truthy(ranked['others']) else []) \
        + [f"<p class=\"note\">{html(say('portfolio_note', f', {mark_name}' if mark_name else ''))}</p>"]

    def portfolio_body(parts, first):
        body = ['<div class="s-body">']
        if parts[0]:
            body += ['<table class="tbl">',
                     f"<thead><tr><th>{html(say('rank'))}</th><th>{html(say('subject'))}</th><th>{html(say('score'))}</th><th class=\"n\">{html(say('value'))}</th>"
                     f"<th class=\"n\">{html(say('feasibility'))}</th><th class=\"n\">{html(say('risk'))}</th>{f'<th>{html(mark_name)}</th>' if mark_name else ''}<th>{html(say('work_changes'))}</th></tr></thead>",
                     '<tbody>'] + [row['html'] for row in parts[0]] + ['</tbody></table>']
        elif first:
            body.append(f"<p class=\"none\">{html(say('none'))}</p>")
        return body + [note['html'] for note in parts[1]] + ['</div>']
    slides += list_slides('portfolio', say('portfolio'), [{'items': rows, 'column': 0, 'head': 26, 'always': True},
                                                          {'items': [{'h': 10 + 18.85 * get_lines(note, 134), 'html': note} for note in portfolio_notes], 'column': 0, 'head': 0}],
                          portfolio_body)

    # --- Value delivered against target -----------------------------------------------------------
    measure = lambda benefit, value: records.format_measure(benefit, value, culture)
    # A difference of numbers as PowerShell takes it: exact, unless one of them is a double.
    minus = lambda a, b: float(a) - float(b) if isinstance(a, float) or isinstance(b, float) else a - b
    benefits = sort_object([b for b in of('benefit') if holds(['open', 'achieved'], field(b, 'status'), True) and holds(active, field(b, 'subject'), True)],
                           lambda b: title_of(field(b, 'subject')), lambda b: field(b, 'id'))
    rows = []
    for benefit in benefits:
        get = lambda name: field(benefit, name)
        current, baseline, target = get('current_value'), get('baseline'), get('target')
        latest = (f"<b>{html(measure(benefit, current))}</b><span class=\"sub\">{html(say('measured_on', format_day(get('measured_on'))))}</span>"
                  if current is not None else f"<span class=\"sub\">{html(say('not_measured'))}</span>")
        # How far the latest value stands from the baseline towards the target, as a bar only.
        bar = ''
        if matches(get('status'), 'achieved', True):
            bar = f"<span class=\"done\">{ICON['check']} {html(say('achieved'))}</span>"
        elif current is not None and baseline is not None and target is not None and compare(target, baseline) != 0:
            share = max(0.0, min(1.0, float(minus(current, baseline)) / float(minus(target, baseline))))
            bar = f'<span class="track" aria-hidden="true"><i style="width: {round(share * 100)}%"></i></span>'
        owner = html(get('owner')) if trim(text_of(get('owner'))) else html(say('not_given'))
        # The title over its line of subject and metric, beside who measures it, in a narrow column.
        rows.append({'h': 19 + max(21.75 * get_lines(cited(benefit), 40) + 18.85, 21.75 * get_lines(owner, 20)), 'html': NEWLINE.join([
            '<tr>',
            f"<td class=\"t\">{cited(benefit)}<span class=\"sub one\">{html(title_of(get('subject')))} &middot; {html(get('metric'))}</span></td>",
            f"<td class=\"nw\">{html(measure(benefit, baseline)) if baseline is not None else html(say('not_given'))}</td>",
            f'<td class="nw">{latest}</td>',
            f"<td class=\"nw\">{html(measure(benefit, target)) if target is not None else html(say('not_given'))}</td>",
            f'<td>{bar}</td>',
            f'<td>{owner}</td>',
            '</tr>'])})

    def value_body(parts, first):
        if not parts[0]:
            return ['<div class="s-body">', f"<p class=\"none\">{html(say('none'))}</p>", '</div>']
        return (['<div class="s-body">',
                 '<table class="tbl fixed"><colgroup><col style="width: 34%"><col style="width: 11%"><col style="width: 14%"><col style="width: 11%">'
                 '<col style="width: 13%"><col style="width: 17%"></colgroup>',
                 f"<thead><tr><th>{html(say('benefit'))}</th><th>{html(say('baseline'))}</th><th>{html(say('latest'))}</th><th>{html(say('target'))}</th>"
                 f"<th></th><th>{html(say('measured_by'))}</th></tr></thead>",
                 '<tbody>'] + [row['html'] for row in parts[0]] + ['</tbody></table>', '</div>'])
    slides += list_slides('value', say('value_heading'), [{'items': rows, 'column': 0, 'head': 26, 'always': True}], value_body)

    # --- Decisions --------------------------------------------------------------------------------
    taken = sort_object([d for d in of('decision') if matches(field(d, 'status'), 'taken', True) and compare(field(d, 'date_of_fact'), since) >= 0
                         and compare(field(d, 'date_of_fact'), day) <= 0 and holds(active, field(d, 'subject'), True)],
                        lambda d: field(d, 'date_of_fact'), lambda d: field(d, 'id'))
    taken = [{'title': cited(d), 'meta': html(say('decided', format_value(field(d, 'decided_by')) if trim(text_of(field(d, 'decided_by'))) else say('not_given'),
                                                  format_day(field(d, 'date_of_fact'))))} for d in taken]
    pending = sort_object([d for d in of('decision') if matches(field(d, 'status'), 'pending', True)],
                          lambda d: field(d, 'needed_by') if truthy(field(d, 'needed_by')) else '9999', lambda d: field(d, 'id'))

    def awaited(decisions):
        items = []
        for decision in decisions:
            meta = []
            if trim(text_of(field(decision, 'needed_from'))):
                meta.append(html(say('from', format_value(field(decision, 'needed_from')))))
            needed_by = field(decision, 'needed_by')
            if truthy(needed_by):
                by = say('by', format_day(needed_by))
                meta.append(f"<span class=\"late\">{ICON['alert']} {html(say('overdue', by))}</span>" if compare(needed_by, r.today) < 0 else html(by))
            items.append({'title': cited(decision), 'meta': ', '.join(meta)})
        return items
    # A decision is awaited from the committee when who it is needed from names it: "committee" or a
    # word of steering_words, as a whole word, whatever the case.
    committee_words = r'\b(?:' + '|'.join(['committee'] + [re.escape(trim(text_of(word))) for word in piped(field(r.settings, 'steering_words'))
                                                           if trim(text_of(word))]) + r')\b'
    from_committee = [d for d in pending if re.search(committee_words, text_of(field(d, 'needed_from')), re.I)]
    from_others = [d for d in pending if not re.search(committee_words, text_of(field(d, 'needed_from')), re.I)]

    # Two columns: the decisions taken, then those awaited from the committee over those from others,
    # the heading of a list under another set apart from it. A list the slides before have shown
    # whole is not repeated on the next.
    def decisions_body(parts, first):
        body = ['<div class="s-body cols">', '<div>']
        if first or parts[0]:
            body += [f"<h3>{html(say('taken', format_day(since)))}</h3>"] + format_items(parts[0])
        body += ['</div>', '<div>']
        if first or parts[1]:
            body += [f"<h3>{html(say('awaited'))}</h3>"] + format_items(parts[1])
        if parts[2]:
            body += [f"<h3>{html(say('awaited_others'))}</h3>"] + format_items(parts[2])
        return body + ['</div>', '</div>']
    slides += list_slides('decisions', say('decisions_heading'), [
        {'items': [measure_item(item) for item in taken], 'column': 0, 'head': 28, 'always': True},
        {'items': [measure_item(item) for item in awaited(from_committee)], 'column': 1, 'head': 28, 'always': True},
        {'items': [measure_item(item) for item in awaited(from_others)], 'column': 1, 'head': 50}], decisions_body)

    # --- Risks and commitments late ---------------------------------------------------------------
    risks = []
    for urgent in (True, False):
        # A severity that is a list is in neither group.
        for risk in (k for k in of('risk') if matches(field(k, 'status'), 'open', True) and not isinstance(field(k, 'severity'), list)
                     and matches(field(k, 'severity'), 'urgent', True) == urgent):
            owner = format_value(field(risk, 'owner')) if trim(text_of(field(risk, 'owner'))) else None
            risks.append({'tag': f"<span class=\"tag{' strong' if urgent else ''}\">{html(say(text_of(field(risk, 'severity'))))}</span>", 'title': cited(risk),
                          'meta': html(' - '.join(part for part in (title_of(field(risk, 'subject')), owner) if part))})
    late = []
    for commitment in sort_object([c for c in of('commitment') if matches(field(c, 'status'), 'open', True) and truthy(field(c, 'due_date'))
                                   and compare(field(c, 'due_date'), r.today) < 0], lambda c: field(c, 'due_date'), lambda c: field(c, 'id')):
        owner = html(say('owner', format_value(field(commitment, 'owner')))) + ', ' if trim(text_of(field(commitment, 'owner'))) else ''
        due = field(commitment, 'due_date')
        late.append({'title': cited(commitment),
                     'meta': f"{owner}<span class=\"late\">{ICON['alert']} {html(say('late_by', format_day(due), records.days_since(r, text_of(due))))}</span>"})

    def risks_body(parts, first):
        body = ['<div class="s-body cols">', '<div>']
        if first or parts[0]:
            body += [f"<h3>{html(say('risks'))}</h3>"] + format_items(parts[0])
        body += ['</div>', '<div>']
        if first or parts[1]:
            body += [f"<h3>{html(say('late'))}</h3>"] + format_items(parts[1])
        return body + ['</div>', '</div>']
    slides += list_slides('risks', say('risks_heading'), [{'items': [measure_item(item) for item in risks], 'column': 0, 'head': 28, 'always': True},
                                                          {'items': [measure_item(item) for item in late], 'column': 1, 'head': 28, 'always': True}], risks_body)

    # --- Next steps -------------------------------------------------------------------------------
    steps = [{'h': 25 + max(30, 26.1 * get_lines(step, 100)), 'html': f'<li><span class="rank">{n}</span><span>{format_note(step)}</span></li>'}
             for n, step in enumerate((s for s in piped(field(said, 'next_steps')) if trim(text_of(s))), 1)]

    def next_body(parts, first):
        if parts[0]:
            return ['<div class="s-body">', '<ol class="steps">'] + [step['html'] for step in parts[0]] + ['</ol>', '</div>']
        return ['<div class="s-body">', f"<p class=\"none\">{html(say('none'))}</p>", '</div>']
    slides += list_slides('next', say('next_heading'), [{'items': steps, 'column': 0, 'head': 0, 'always': True}], next_body)

    # --- The deck ---------------------------------------------------------------------------------
    name = 'templates\\steering.html'
    template = WORKSPACE / 'templates' / 'steering.html'
    if not os.path.exists(template):
        name, template = 'tools\\' + name, WORKSPACE / 'tools' / 'templates' / 'steering.html'
    page = read_all_text(template)
    lacking = [place for place in ('{{language}}', '{{title}}', '{{slides}}') if place not in page]
    if lacking:
        stop(f"The template {name} lacks {', '.join(lacking)}. Nothing was written. A deck template holds each of {{{{language}}}}, {{{{title}}}} and {{{{slides}}}}.")
    if reaches_out(page):
        stop(f'The template {name} holds a script or calls the network. Nothing was written. A deck template holds no <script>, <iframe>, <frame>, <frameset>, '
             '<object>, <embed>, <link> or <meta http-equiv>, no on... attribute, no @import, no image-set(), no attr(), no backslash, and no character reference '
             'but &amp; &lt; &gt; &quot; &apos; and &nbsp;; each address it holds, in src, href, srcset or another attribute that loads something, or in url(), '
             'is an image or a font embedded as data:image/... or data:font/..., or a place in the page, #...: the deck is read with no script, no network and no file share.')
    # In one pass, so that a text of a record or of the calendar holding a place to fill is left as it is.
    values = {'language': text_of(sponsor), 'title': html(say('title', meeting, when)), 'slides': NEWLINE.join(slides).replace('<!--slides-->', str(number[0]))}
    page = re.sub(r'\{\{(language|title|slides)\}\}', lambda found: values[found[1]], page)
    # A deck that verify would fail is never written: the morning page offers the pack until one is.
    problems = views.check_view(page, html=True)
    if problems:
        stop(f'Not verified: views\\steering\\{day}.html. Nothing was written: the deck would fail verify, for what follows. A record whose text names another '
             'is corrected through a proposal, then steering runs again.', *[f'- {problem}' for problem in problems])
    os.makedirs(WORKSPACE / 'views' / 'steering', exist_ok=True)
    write_text(WORKSPACE / 'views' / 'steering' / f'{day}.html', page)
    print(f"Steering pack written in '{text_of(sponsor)}': views\\steering\\{day}.html, for {meeting} on {day}, with the decisions taken since {since}.")
    if covered:
        print(f"It covers {', '.join(covered)} alone.")
    unsure = [record for record in unsure if holds(['open', 'pending', 'taken', 'achieved'], field(record, 'status'), True)]
    if unsure:
        print('Not in the deck, as each names no project, or also speaks of one the committee does not cover: '
              + ', '.join(f"{format_value(field(record, 'title'))} [{text_of(field(record, 'id'))}]" for record in unsure) + '. Tell the PO.')
    if chosen and committee:
        keep_choice(committee, covered)
        print(f'Kept for the next {committee}.' if covered else f'Nothing is kept for the next {committee}: it covers all.')
    elif chosen:
        print('What it covers is not kept: the calendar snapshot names no steering committee on that day.')
