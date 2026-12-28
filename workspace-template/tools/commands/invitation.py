"""invitation: the one way the agent invites other people to a meeting: one invitation at a time, after the PO's yes to its exact text.

    invitation                    how to write one, or what to look for when it is not known whether one was sent
    invitation show               the invitation as the people will get it, with its approval code, for the PO to read
    invitation send <code>        the PO gave this code back: what the agent creates in the calendar, once
    invitation sent <identifier> <start> <end> <title> <address> <address>
                                  it is in the calendar, as the event of this identifier, which holds this
    invitation absent             it is not: the agent looked for it there, or the calendar refused it

An invitation leaves at once and cannot be taken back. So a yes is worth one sending of one text: send refuses a code that is not
that of the draft, state/invitation-draft.json, as show last printed it, or that comes back too soon for the PO to have read it,
and each sending uses its code up. No program can tell who typed a code: that the PO gave it, in a message of theirs, is the agent's
to respect. The approval is that of the changes to the tracker (see backlog.py).

state/invitations.json, which only this command writes, keeps what was shown and what was sent. An invitation enters it before the
agent creates it, as a booking does (see bookings.py): one without a clear answer is looked for, never sent again. It is no booking:
the calendar snapshot counts it as the meeting it is, and nothing in the kit moves it, cancels it or answers it.

A restore brings back an older list, and writes when in its restored_at: no code from before is valid, and each invitation is looked
for in the calendar before it is shown, as one that may have been sent. "looked" keeps those already looked for.
"""
from datetime import timedelta
from functools import partial
import re
import unicodedata

from booked import UNSAID, alike, instant, kept
from commands.backlog import clients_in, fingerprint, plain
from commands.bookings import line, moment, record, save, the_calendar, waiting
import notes
import records
from register import (Moment, field, format_timestamp, is_practice, piped, ps_format, read_json, say, stop, text_of, trim, truthy, upper_text,
                      workspace_moment)
import views

DRAFT = 'state/invitation-draft.json'
# Under this time after it was shown, in seconds, the PO cannot have read it: the agent answered for them.
TOO_SOON = 20
# What the agent reads in the event, whatever it asked the calendar to create.
HAND_BACK = ('invitation sent "<its identifier>" <its start> <its end> "<its title>" <address> <address>, as the calendar gives them back, each time with its offset, '
             f"and the address of each person it invites, the PO's own left out, or nobody; {UNSAID}")
ADDRESS = re.compile(r'[^\s@<>,;:"()]+@[^\s@<>,;:"()]+\.[^\s@<>,;:"().]+')
TEXT, NEEDED = {'type': 'text'}, {'type': 'text', 'required': True}
DEFINITION = {'type': 'object', 'fields': {
    'title': NEEDED, 'start': NEEDED, 'end': NEEDED, 'online': {'type': 'boolean', 'required': True}, 'text': TEXT, 'subject': TEXT,
    'people': {'type': 'list', 'required': True, 'items': {'type': 'object', 'fields': {'who': NEEDED, 'address': NEEDED, 'from': NEEDED}}}}}
NEVER_GUESSED = ('An address is copied from the calendar, from a mail you may read or from what the PO said, and "from" says which. It is never made up, not even '
                 'on the model of another. When you find none, or two for one person, ask the PO and end your turn.')
HOW = (f'Write the invitation in {DRAFT}, as UTF-8, then run invitation show:',
       '{ "title": "Pilot scope", "start": "2026-03-05T14:00", "end": "2026-03-05T15:00", "online": true, "text": "Which branches open first.",',
       '  "people": [ { "who": "the tech lead", "address": "tech.lead@example.com", "from": "your meeting of Tuesday" } ] }',
       NEVER_GUESSED,
       'Propose what the PO did not say, as how long it lasts: they read it all before it leaves. "subject" is the identifier of the subject it serves, '
       'when it serves one. Its text holds no remark about a person and names no client but the one it is for.')


def run(r):
    if is_practice():
        say('This is the example: nobody is ever invited from it. Tell the PO.')
        return
    held = {'asked': 0, 'invitations': [], **kept(r.workspace, 'invitations')}
    sent = held['invitations']
    awaited = waiting(r, sent)
    verb, words = (r.arguments[0], [word.strip() for word in r.arguments[1:]]) if r.arguments else ('', [])
    if verb == 'sent' and sent:
        asked, people = (awaited or sent[-1:])[0], words[4:]
        if len(words) < 5 or None in map(instant, words[1:3]) or people != ['nobody'] and not all(map(ADDRESS.fullmatch, people)):
            stop(f"Open the event again and hand back what it holds, its times as {asked['start']}: {HAND_BACK}. Nothing was recorded.")
        if asked['event'] == words[0]:
            say('It was recorded already: there is nothing new to tell the PO.')
            return
        record(r, sent, asked['block'], words[0])
        save(r, held, 'invitations')
        if awaited and is_draft_of(r, asked):
            (r.workspace / DRAFT).unlink()
        if wrong := differences(r, asked, *words[1:4], [] if people == ['nobody'] else people):
            say('Recorded. It was sent before the workspace was restored, and holds something else than what the PO asks now:' if asked['asked_at'] == held.get('restored_at')
                else 'Recorded, but what went out is not what the PO approved:', *wrong,
                "Tell the PO at once, first thing in your answer, each of these, in this order, and that they correct it in their calendar themselves. "
                'You move, cancel and send nothing, and offer none of it.')
            return
        say(f"Recorded. Tell the PO in one line that the invitation is sent, to {', '.join(asked['people'])}, for {at(r, asked['start'])}. "
            'From now on it is a meeting like the others: moving it, '
            'cancelling it or inviting somebody else to it is theirs, in their calendar.')
    elif verb == 'absent' and not words and awaited:
        sent.remove(awaited[0])
        save(r, held, 'invitations')
        say('Recorded as not sent. Tell the PO, and that sending it takes a new yes: run invitation show, which gives another code.')
    elif verb == 'sent' or verb == 'absent' and not words:
        stop('No invitation waits for an answer of the calendar. Nothing was recorded.')
    elif verb not in ('', 'show', 'send') or len(words) > (verb == 'send'):
        stop('invitation takes nothing, show, send <code>, sent <identifier> <start> <end> <title> <addresses> or absent. Nothing was done.')
    elif awaited:
        (stop if verb else say)(*look_for(r, awaited))
    elif verb == 'show':
        show(r, held)
    elif verb == 'send':
        send(r, held, ''.join(words))
    else:
        say(*HOW)


def show(r, held):
    draft = drafted(r)
    text, word = text_shown(r, draft), words_of(r)
    above = 'Give the PO all that stands above this line, word for word'
    if field(field(r.connections, 'calendar'), 'mode') != 'connector':
        say(text, '', word('paste'), '', f'No calendar is connected: you cannot send it. {above}.')
        return
    about = fingerprint(f"{draft['title']}\n{draft['start'][:10]}\n{held.get('restored_at')}")
    if held.get('restored_at') and about not in held.setdefault('looked', []):
        held['looked'].append(about)
        ask(r, held, draft, held['restored_at'])
        stop(*look_for(r, held['invitations'][-1:]))
    stands = approved(held, text)
    # Shown again as it was, it keeps the time the PO first had it: an agent that has their code may look once more before it sends.
    already = (held.get('shown') or {}).get('fingerprint') == stands
    if not already:
        held['shown'] = {'fingerprint': stands, 'at': r.now}
        save(r, held, 'invitations')
    say(text, '', word('code', stands[:6].upper()), '',
        *(['This text was already shown to the PO. When their last message gives this code, run invitation send <code> now. Otherwise:'] if already else []),
        f'{above}, then end your turn. Only that code, in their next message, sends it: invitation send <code>. '
        f"When none of your tools can invite people, give them this in place of the code: {word('paste')}")


def send(r, held, code):
    draft, shown = drafted(r), held.get('shown')
    again = 'Nothing was sent. Run invitation show, give the PO what it prints and end your turn.'
    if not shown:
        stop(f'The PO was shown no invitation that waits for their yes. {again}')
    if shown['fingerprint'] != approved(held, text_shown(r, draft)):
        stop(f'The invitation is not the one the PO was shown: any change needs a new yes. {again}')
    if not code:
        stop(f'The PO approves an invitation by giving back its code. {again}')
    if upper_text(code) != shown['fingerprint'][:6].upper():
        stop(f'{code} is not the code of the invitation as it stands. {again}')
    # Used up, whatever comes next.
    del held['shown']
    if (instant(r.now) - instant(shown['at'])).total_seconds() < TOO_SOON:
        save(r, held, 'invitations')
        stop(f'It was shown a few seconds ago, and the PO cannot have read it: the yes is theirs, in their next message. {again}')
    asked = ask(r, held, draft, r.now)
    say('This is the code of the invitation as it stands, and a program can check no more: go on only if the PO gave it in their last message. '
        'If you typed it yourself, create nothing and run invitation absent.',
        f'Create this one event in their {the_calendar(r)}, through your calendar connection, once: it leaves at once and cannot be taken back.',
        f"- title: {asked['title']}", f"- start: {asked['start']}", f"- end: {asked['end']}", f"- invite: {' '.join(asked['people'])}",
        f"- online meeting: {'yes' if draft['online'] else 'no'}", *(['- text, word for word:', said_in(draft)] if said_in(draft) else ['- text: none']), '',
        f"Give the times with their offset, {asked['start'][-6:]}, as they are written here, or with the time zone it belongs to: without it, the calendar may take another hour.",
        f'Then open it by the identifier the calendar gave, and hand back what it holds, not what you asked for: {HAND_BACK}. Without a clear answer, it may have been sent: do not '
        'create it again, run invitation, which says what to look for. When the calendar refuses it, run invitation absent.')


def ask(r, held, draft, asked_at):
    """Puts the invitation in the list, as one that may be in the calendar: before it is printed, see the head of this file."""
    held['asked'] += 1
    held['invitations'].append({
        'block': f"invitation-{held['asked']}", 'title': trim(draft['title']), 'start': moment(r, draft['start']), 'end': moment(r, draft['end']),
        'people': [person['address'] for person in draft['people']], 'event': None, 'asked_at': asked_at, 'booked_at': None})
    save(r, held, 'invitations')
    return held['invitations'][-1]


def look_for(r, awaited):
    first, last = instant(awaited[0]['start']) - timedelta(days=1), instant(awaited[0]['end']) + timedelta(days=1)
    return ("This invitation may have been sent already: never create it again. Read the events of the PO's "
            f"{the_calendar(r)} between {first.isoformat()} and {last.isoformat()}, every page, and look for:", *map(line, awaited),
            f'An event of this title that invites other people is there, even at another hour: run {HAND_BACK}. None is: run invitation absent. '
            'Two are: record the first, touch neither, and tell the PO.')


def is_draft_of(r, asked):
    """Whether the draft is still the one an invitation was made from: the agent may have written the next one since."""
    try:
        draft = read_json(r.workspace / DRAFT)
        return ([trim(draft['title']), moment(r, draft['start']), [person['address'] for person in draft['people']]] ==
                [asked['title'], asked['start'], asked['people']])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def differences(r, asked, start, end, title, people):
    """What the event holds that is not what was approved, one line each, what cannot be repaired first."""
    there, wanted = ([address.casefold() for address in addresses] for addresses in (people, asked['people']))
    more, less = [address for address in people if address.casefold() not in wanted], [address for address in asked['people'] if address.casefold() not in there]
    return [*([f"- WRONG ADDRESS: it went to {', '.join(more)}, whom the PO did not approve."] if more else []),
            *([f"- NOT INVITED, though the PO approved them: {', '.join(less)}."] if less else []),
            *([f"- WRONG HOUR: sent for {at(r, start)}, agreed for {at(r, asked['start'])}, in the PO's time."] if instant(start) != instant(asked['start']) else []),
            *([f"- WRONG END: it ends {at(r, end)}, agreed until {at(r, asked['end'])}, in the PO's time."] if instant(end) != instant(asked['end']) else []),
            *([f'- WRONG TITLE: "{title}", agreed as "{asked["title"]}".'] if not alike(title, asked['title']) else [])]


def at(r, text):
    there = format_timestamp(workspace_moment(r.settings, Moment(instant(text))))
    return f'{views.day_in_words(r, there)} at {there[11:16]}'


def approved(held, text):
    """The fingerprint a yes stands for: that of this text, for this sending. The same text sent again, or after a restore, takes another code."""
    return fingerprint('\n'.join(filter(None, [text, str(held['asked']), held.get('restored_at')])))


# --- The draft ------------------------------------------------------------------------------------

def drafted(r):
    """The draft, checked whole, or the run ends with what is wrong with it."""
    try:
        draft = read_json(r.workspace / DRAFT)
    except FileNotFoundError:
        stop(f'No invitation is written: {DRAFT} does not exist. Nothing was sent.', *HOW)
    except (OSError, ValueError):
        stop(f'{DRAFT} cannot be read: it must hold JSON, saved as UTF-8. Nothing was sent.')
    problems = records.check_value(r, DEFINITION, draft, '') + notes.check_kept_out(draft) or problems_of(r, draft)
    if problems:
        stop('Invitation refused. Nothing was sent. Correct it, then run invitation show.', *(f"- {problem.rstrip('.')}." for problem in problems), NEVER_GUESSED)
    return draft


def problems_of(r, draft):
    people, subject, found = draft['people'], text_of(field(draft, 'subject')), []
    if not people:
        found.append('it invites nobody')
    for name, value in [('title', draft['title']), *((name, person[name]) for person in people for name in ('who', 'address', 'from'))]:
        if not value.isprintable():
            found.append(f"'{name}' is one line, with no hidden character")
    if any(unicodedata.category(c) in ('Cc', 'Cf', 'Cn', 'Co', 'Cs') and c not in '\n\r\t' for c in said_in(draft)):
        found.append("'text' holds a hidden character, which the PO cannot read")
    addresses = [person['address'] for person in people]
    found += [f"'{address}' is no address" for address in addresses if not ADDRESS.fullmatch(address)]
    found += [f"'{address}' holds a letter that may look like another: copy the address again from where it was found" for address in addresses if not address.isascii()]
    folded = [address.casefold() for address in addresses]
    found += [f"'{address}' is invited twice" for address in dict.fromkeys(folded) if folded.count(address) > 1]
    if subject and (records.find_record(subject) or {}).get('type') != 'subject':
        found.append(f"'{subject}' is no subject of the register")
    try:
        if not all(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d', draft[part]) for part in ('start', 'end')):
            raise ValueError
        start, end = (instant(moment(r, draft[part])) for part in ('start', 'end'))
        found += [f"there is no such hour as '{draft[part]}': the clocks go forward then" for part, at in (('start', start), ('end', end))
                  if format_timestamp(workspace_moment(r.settings, Moment(at)))[:16] != draft[part]]
    except ValueError:
        return [*found, "'start' and 'end' are times of the PO's own day, as 2026-03-05T14:00"]
    if end <= start:
        found.append('it ends before it starts')
    elif start <= instant(r.now):
        found.append('its start has passed')
    return found


def said_in(draft):
    return trim(text_of(field(draft, 'text')))


def words_of(r):
    labels = field(views.get_labels(field(field(r.settings, 'languages'), 'default')), 'invitation')
    return lambda name, *args: ps_format(text_of(field(labels, name)), *args)


def text_shown(r, draft):
    """The invitation whole, as the PO reads it, with a warning when it names a client it is not for."""
    word, (start, end), day = words_of(r), (draft['start'], draft['end']), partial(views.day_in_words, r)
    zone = ', '.join(filter(None, [text_of(field(r.settings, 'timezone')).strip(), f'UTC{moment(r, start)[-6:]}']))
    lines = [word('title', trim(draft['title'])),
             word('when', day(start), start[11:], end[11:] if end[:10] == start[:10] else f'{day(end)}, {end[11:]}', zone), word('people'),
             *(word('person', person['who'], person['address'], person['from']) for person in draft['people']),
             word('online' if draft['online'] else 'not_online'), *([word('text'), said_in(draft)] if said_in(draft) else [word('no_text')])]
    subject = records.find_record(text_of(field(draft, 'subject'))) or {}
    own = [text_of(client) for client in piped(field(field(subject, 'record'), 'clients')) if truthy(client)]
    said = f"{draft['title']} {said_in(draft)}"
    read = [client for client in clients_in(r, said) if plain(client) not in map(plain, own)]
    # Those invited meet: two clients may be there, though the text names none.
    others = [client for client in clients_in(r, ' '.join([said, *(person['who'] for person in draft['people'])])) if plain(client) not in map(plain, own)]
    if own and others:
        lines += ['', word('other_client', ', '.join(own), ', '.join(others))]
    elif len(others) > 1:
        lines += ['', word('several_clients', ', '.join(others))]
    elif read:
        lines += ['', word('one_client', read[0])]
    return '\n'.join(lines)
