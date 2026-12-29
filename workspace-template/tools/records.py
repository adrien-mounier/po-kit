"""The records of the register and what the commands read in them: the definition of each type,
the record files, a value checked against its definition, a value on one line, the effort of the
PO's commitments, working days, and the check of the whole register with its report.

A command imports it after register: import records. A function that reads the settings, the
connections or the clock takes the run, r, as the command's run(r) receives it. Standard library
only.
"""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import math
import os
from pathlib import Path
import re

from register import (TOOLS, WORKSPACE, NEWLINE, SPACE, assign, compare, differs, dotnet_sort, each, field, group_object, is_iso_date,
                      is_number, listed_files, matches, piped, ps_format, ps_json, read_json, read_timestamp, same_text, sort_object,
                      text_lines, text_of, trim, truthy, unique, upper_ordinal, write_text)


# --- Record definitions ---------------------------------------------------------------------------
# tools/definitions holds one data file per record type, plus common.json for the fields every
# record carries. A field is defined by:
#   type          text, date, timestamp, boolean, integer, list or object; any for a value of any kind;
#                 days for an effort: a number of days above zero, as 1.5; number for any number
#   required      true when a record must hold it: a proposal gives it, unless the register tool sets it
#   allowed       the values accepted
#   allowed_from  the list in settings.json that holds the values accepted: its name, or
#                 name.field when the list holds groups of fields (objectives.number)
#   named_by      the setting in settings.json that names the question the field answers (mark): the
#                 field is refused while that setting is empty
#   default       the value recorded when a proposal gives none
#   set_by        "tool" when only the register tool writes it
#   items         the definition of each item of a list
#   fields        the definitions of the fields of an object
#   left_out_when_empty   true when a record that gives none does not show the field
#
# A type's file also says how its records are filed and identified:
#   folder             the folder of the type, in the workspace
#   folder_per_year    true when its records are filed in one folder per year recorded
#   identifier_prefix  the letter that opens its identifiers: C gives C-2026-001, the year recorded
#                      then a number. A type without one is identified by a slug of the title.
# An identifier equals the file name, so a record is found from its identifier alone.

KINDS_OF_VALUE = {
    'text': 'text', 'date': 'an ISO date (yyyy-mm-dd)', 'boolean': 'true or false', 'integer': 'a whole number',
    'list': 'a list', 'object': 'a group of fields', 'days': 'a number of days above zero (as 1.5)', 'number': 'a number (as 40 or 4.5)',
    'timestamp': 'a date and time with its UTC offset (as 2026-03-02T08:30:00+01:00)',
}


def definition_files():
    """The data file of each record type, common.json left out, in the order of their names."""
    return [Path(entry.path) for entry in listed_files(TOOLS / 'definitions')
            if entry.name.lower().endswith('.json') and entry.name.lower() != 'common.json']


def get_definition(type_name):
    """Where the records of a type are filed, and the definition of one record: the common fields,
    then the type's own. A type's field replaces the common field of the same name."""
    own = read_json(TOOLS / 'definitions' / f'{type_name}.json')
    fields = {}
    for part in (read_json(TOOLS / 'definitions' / 'common.json'), own):
        for name, value in (field(part, 'fields') or {}).items():
            fields[name] = value
    return {'folder': field(own, 'folder'), 'folder_per_year': field(own, 'folder_per_year'),
            'identifier_prefix': field(own, 'identifier_prefix'), 'record': {'type': 'object', 'fields': fields}}


def check_value(r, definition, value, name, partial=False, stored=False):
    """What is wrong with a proposed value, against its definition: one reason per problem, and
    none when the value is valid. partial accepts a group that leaves required fields out: the
    fields an update names. stored takes the value as a record of the register: it holds the fields
    set by the register tool, which a proposal neither gives nor owes."""
    kind = text_of(field(definition, 'type'))
    allowed, allowed_from = field(definition, 'allowed'), field(definition, 'allowed_from')
    if value is None or (isinstance(value, str) and not trim(value)):
        if truthy(field(definition, 'required')):
            return [f"missing required field '{name}'"]
        # A blank text is no value: it is left out, unless only listed values are allowed, which
        # it is not one of.
        if value is None or not (truthy(allowed) or truthy(allowed_from)):
            return []
    named_by = text_of(field(definition, 'named_by'))
    if named_by and not trim(text_of(field(r.settings, named_by))):
        return [f"field '{name}' answers the {named_by}, and settings.json names none under '{named_by}'"]
    is_group = isinstance(value, (list, dict))
    whole = isinstance(value, int) and not isinstance(value, bool)
    fits = {
        'text': lambda: isinstance(value, str),
        'date': lambda: isinstance(value, str) and is_iso_date(value),
        'timestamp': lambda: isinstance(value, str) and read_timestamp(value) is not None,
        'boolean': lambda: isinstance(value, bool),
        'integer': lambda: whole,
        # A number in JSON reads as a whole number, a decimal or, written with an exponent, a double.
        'days': lambda: is_number(value) and value > 0,
        'number': lambda: is_number(value),
        'list': lambda: isinstance(value, list),
        'object': lambda: isinstance(value, dict),
        'any': lambda: True,
    }.get(kind.lower(), lambda: False)()
    if not fits:
        return [f"field '{name}' must be {KINDS_OF_VALUE.get(kind.lower(), '')}" + ('' if is_group else f", not '{text_of(value)}'")]
    found = []
    if kind.lower() == 'object':
        fields = field(definition, 'fields')
        fields = fields if isinstance(fields, dict) else {}
        for given, given_value in value.items():
            path = f'{name}.{given}'.lstrip('.')
            known = [defined for defined_name, defined in fields.items() if defined_name.casefold() == given.casefold()]
            if not known:
                found.append(f"unknown field '{path}'")
            elif same_text(field(known[0], 'set_by'), 'tool') and not stored:
                found.append(f"field '{path}' is set by the register tool")
            else:
                found += check_value(r, known[0], given_value, path, stored=stored)
        for defined_name, defined in fields.items():
            if (truthy(field(defined, 'required')) and (stored or not same_text(field(defined, 'set_by'), 'tool')) and not partial
                    and not any(n.casefold() == defined_name.casefold() for n in value)):
                found.append(f"missing required field '{f'{name}.{defined_name}'.lstrip('.')}'")
        return found
    if kind.lower() == 'list':
        for item in value:
            found += [f"field '{name}' holds an empty item"] if item is None else check_value(r, field(definition, 'items'), item, name, stored=stored)
        return found
    if truthy(allowed) and value not in each(allowed):
        found.append(f"field '{name}' is '{text_of(value)}'; allowed: {', '.join(text_of(a) for a in each(allowed))}")
    if truthy(allowed_from):
        listed = r.settings
        for part in text_of(allowed_from).split('.'):
            listed = member(listed, part)
        listed = [item for item in piped(listed) if item is not None]
        if value not in listed:
            said = ', '.join(text_of(item) for item in listed) if truthy(listed) else 'nothing'
            found.append(f"field '{name}' is '{text_of(value)}'; settings.json lists under '{text_of(allowed_from)}': {said}. "
                         'The PO adds one that is not listed there first')
    return found


def member(value, name):
    """A field of a value, or of each item of a list of values, as $value.name reads it."""
    if isinstance(value, list):
        found = []
        for item in value:
            got = field(item, name)
            found += got if isinstance(got, list) else [got]
        return found
    return field(value, name)


def complete_value(definition, value):
    """The value as it is recorded: every field of the definition present, with its default when
    the proposal gave none."""
    from register import format_timestamp
    kind = text_of(field(definition, 'type')).lower()
    if kind == 'object':
        given = value if isinstance(value, dict) else {}
        completed = {name: complete_value(defined, next((v for n, v in given.items() if n.casefold() == name.casefold()), None))
                     for name, defined in (field(definition, 'fields') or {}).items()}
        return {name: value for name, value in completed.items()
                if text_of(value) or not truthy(field(field(field(definition, 'fields'), name), 'left_out_when_empty'))}
    if kind == 'list':
        return [complete_value(field(definition, 'items'), item) for item in each(value)]
    if value is None:
        value = field(definition, 'default')
    elif kind == 'timestamp':
        return format_timestamp(read_timestamp(value))
    # A list where the definition holds no list came out of the register tool in PowerShell as its
    # items: none, the one item, or the items.
    return (None if not value else value[0] if len(value) == 1 else value) if isinstance(value, list) else value


def set_field(record, name, new):
    """Sets a field of a record, one it was recorded without included: a field left out when empty, or newer than the record."""
    if not any(held.casefold() == name.casefold() for held in record):
        record[name.lower()] = None
    assign(record, name, new)


def find_record(identifier):
    """The record of the register that carries an identifier: its type, its file (path) and its
    content (record). None when the register holds no such record. The identifier alone says where
    to look: its shape names the type, and its year the folder."""
    for file in definition_files():
        filed = read_json(file)
        prefix = text_of(field(filed, 'identifier_prefix'))
        match = re.fullmatch(f'{prefix}-([0-9]{{4}})-[0-9]+' if prefix else '[a-z0-9]+(-[a-z0-9]+)*', identifier)
        if match:
            folder = os.path.join(WORKSPACE, text_of(field(filed, 'folder')))
            if truthy(field(filed, 'folder_per_year')):
                folder = os.path.join(folder, match[1])
            path = os.path.join(folder, f'{identifier}.json')
            if os.path.exists(path):
                return {'type': file.stem, 'path': path, 'record': read_json(path)}
    return None


def record_files():
    """Every record file of the register, type after type, in the order of the identifiers that the
    file names give, compared character by character, which is the same on every machine: its
    type, its path, its name from the workspace (file) and its identifier (id)."""
    files = []
    for definition in definition_files():
        folder = os.path.join(WORKSPACE, text_of(field(read_json(definition), 'folder')))
        # A workspace made before the kit shipped a type has no folder for it until its first record.
        if not os.path.exists(folder):
            continue
        paths = [(Path(path).stem, path) for path in json_files_under(folder)]
        for identifier, path in dotnet_sort(paths, lambda a, b: compare_ordinal(a[0], b[0])):
            files.append({'type': definition.stem, 'path': path, 'file': path[len(str(WORKSPACE)) + 1:].replace('\\', '/'), 'id': identifier})
    return files


def json_files_under(folder):
    """The .json files under a folder, as Get-ChildItem -Recurse lists them: the files of a folder,
    then those of each folder in it."""
    found = [entry.path for entry in listed_files(folder) if entry.name.lower().endswith('.json')]
    for entry in sorted((e for e in os.scandir(folder) if e.is_dir() and not getattr(e.stat(), 'st_file_attributes', 0) & 6),
                        key=lambda e: upper_ordinal(e.name)):
        found += json_files_under(entry.path)
    return found


def compare_ordinal(a, b):
    a, b = a.encode('utf-16-be'), b.encode('utf-16-be')
    return (a > b) - (a < b)


def read_records():
    """Every record of the register, type after type, in the order of the identifiers."""
    return [read_json(file['path']) for file in record_files()]


def every_record():
    """Every record of the register, a file that holds a list giving each of its items, as the register
    tool in PowerShell went through them."""
    return [record for read in read_records() for record in each(read)]


# --- A value on one line --------------------------------------------------------------------------

LINE_BREAK = re.compile(f'{SPACE}*\\r?\\n{SPACE}*')


def format_value(value):
    """A field value on one line: lists joined by commas, nested fields between parentheses."""
    if isinstance(value, list):
        return ', '.join(format_value(item) for item in value)
    if isinstance(value, dict):
        return '(' + format_fields(value) + ')'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return LINE_BREAK.sub(' ', text_of(value))


def format_fields(fields, leave_out=()):
    """The fields that hold something: a record as it is recorded carries every field, most empty."""
    left_out = {name.casefold() for name in leave_out}
    return '; '.join(f'{name}: {format_value(value)}' for name, value in fields.items()
                     if name.casefold() not in left_out and format_value(value))


def changes(found, fields):
    """The fields of a record found by find_record that would change, each with its previous
    and its new value. A field given with the value the record already holds is not a change."""
    definition = get_definition(found['type'])['record']['fields']
    said = []
    for name, given in fields.items() if isinstance(fields, dict) else ():
        defined = field(definition, name)
        previous = field(found['record'], name)
        new = complete_value(defined, given)
        # Compared as they would be recorded, so that a list or a group of fields compares by content.
        if ps_json(complete_value(defined, previous), True) != ps_json(new, True):
            said.append({'field': name, 'previous': previous, 'new': new})
    return said


def format_change(change):
    """A field that changes, with its previous and its new value: a change that an update proposes,
    or an entry of the history of a record."""
    previous, new = (text if text and text != '()' else '(none)'
                     for text in (format_value(field(change, 'previous')), format_value(field(change, 'new'))))
    return f"{text_of(field(change, 'field'))}: {previous} -> {new}"


DECIMAL_SEPARATOR = {'en-GB': '.', 'fr-FR': ','}


def culture_text(number, culture):
    """A number as the culture writes it with no format: 4.5 in English, 4,5 in French."""
    return text_of(number).replace('.', DECIMAL_SEPARATOR[culture]) if culture else text_of(number)


def format_measure(benefit, value, culture):
    """A value of a benefit with its unit, its number as the culture writes it: 4.5 minutes in
    English, 4,5 minutes in French. None when there is no value."""
    if value is None:
        return None
    number = culture_text(value, culture) if is_number(value) else format_value(value)
    return trim(f"{number} {format_value(field(benefit, 'unit'))}")


def to_decimal(value):
    """A number as a decimal, as [decimal] casts it: a double to its fifteen significant digits."""
    if isinstance(value, float):
        return Decimal(format(value, '.15G'))
    return Decimal(text_of(value)) if isinstance(value, str) else Decimal(value)


def format_number(value, places, kept=0, culture=None):
    """A number as .NET writes it with a custom format: '0.##' is places 2, '0.0' places 1 and kept
    1. Rounded half away from zero, its separator the culture's (a point without one)."""
    number = to_decimal(value).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    text = format(number, 'f')
    if '.' in text:
        whole, fraction = text.split('.')
        fraction = fraction.rstrip('0').ljust(kept, '0')
        text = f'{whole}.{fraction}' if fraction else whole
    return text.replace('.', DECIMAL_SEPARATOR[culture]) if culture else text


def round_away(number, places):
    """[Math]::Round of a decimal, half away from zero: a number with fewer places stays as it is."""
    return number if number.as_tuple().exponent >= -places else number.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


# --- Dates ----------------------------------------------------------------------------------------

def add_working_days(day, days):
    """The date that many working days, Monday to Friday, after a date, or before it when negative."""
    at = date.fromisoformat(day)
    step = (days > 0) - (days < 0)
    left = abs(days)
    while left > 0:
        at += timedelta(days=step)
        if at.weekday() < 5:
            left -= 1
    return at.isoformat()


def days_since(r, day):
    """The whole days from a date, or from the date of a timestamp, to today."""
    return (date.fromisoformat(r.today) - date.fromisoformat(text_of(day)[:10])).days


def working_days_since(r, day):
    """The working days, Monday to Friday, from a date to today: 0 on the day itself."""
    count = 0
    while add_working_days(day, count + 1) <= r.today:
        count += 1
    return count


# --- The PO and the effort ------------------------------------------------------------------------
# The learning is computed here, never by a model, from the PO's own tasks only: per kind of task,
# the ratio of the real to the estimated effort, summed over the done commitments of the PO that
# give both, rounded to one decimal so that the PO can redo the sum. A kind without one has no
# past data, and its estimates stay as they are.

def is_po(name):
    """A record names the PO "the PO", as the routines write it."""
    return same_text(trim(format_value(name)), 'the PO')


def adjusted_effort(r, commitment):
    """The effort of a commitment of the PO, as the views state it and as its latest start counts
    it: its estimate, its kind of task, the ratio learned for that kind (None without past data)
    and the estimate adjusted by it. None when the commitment has no estimate."""
    if field(commitment, 'estimated_effort') is None:
        return None
    if getattr(r, 'effort_ratios', None) is None:
        r.effort_ratios = {}
        done = [c for c in read_records_of('commitment')
                if matches(field(c, 'status'), 'done', True) and is_po(field(c, 'owner')) and truthy(field(c, 'task_kind'))
                and compare(field(c, 'estimated_effort'), 0) > 0 and compare(field(c, 'real_effort'), 0) > 0]
        for name, group in group_object(done, lambda c: field(c, 'task_kind')):
            # Measure-Object sums in doubles.
            real = sum(float(field(c, 'real_effort')) for c in group)
            estimated = sum(float(field(c, 'estimated_effort')) for c in group)
            r.effort_ratios[name.casefold()] = round_away(to_decimal(real) / to_decimal(estimated), 1)
    estimate = to_decimal(field(commitment, 'estimated_effort'))
    kind = field(commitment, 'task_kind')
    ratio = r.effort_ratios.get(text_of(kind).casefold()) if truthy(kind) else None
    return {'estimate': estimate, 'kind': kind, 'ratio': ratio,
            'adjusted': round_away(estimate * ratio, 1) if truthy(ratio) else estimate}


def read_records_of(type_name):
    return [read_json(file['path']) for file in record_files() if file['type'] == type_name]


def format_effort(r, commitment, words, culture=None):
    """The effort of a commitment in words, with the ratio it was adjusted by or why it was not:
    "est. 2 d, adjusted x1.4 from past steering pack: 2.8 d". words is the effort group of labels."""
    effort = adjusted_effort(r, commitment)
    if not effort:
        return None
    estimate = format_number(effort['estimate'], 2, culture=culture)
    if truthy(effort['ratio']):
        return ps_format(field(words, 'adjusted'), estimate, format_number(effort['ratio'], 1, 1, culture), effort['kind'],
                         format_number(effort['adjusted'], 2, culture=culture))
    if truthy(effort['kind']):
        return ps_format(field(words, 'not_adjusted'), estimate, effort['kind'])
    return ps_format(field(words, 'no_kind'), estimate)


def start_soon(r):
    """The margin and the lead of Start soon, in working days: the settings', or one and two."""
    # ponytail: settings written before start_soon read as the template's.
    given = field(r.settings, 'start_soon')
    margin, lead = field(given, 'margin'), field(given, 'lead')
    return {'margin': 1 if margin is None else to_int(margin), 'lead': 2 if lead is None else to_int(lead)}


def to_int(value):
    """A number as [int] casts it: half to even."""
    return round(to_decimal(value))


def latest_start(r, commitment):
    """The latest start of a commitment of the PO: its due date minus its adjusted effort in working
    days, a part of a day counting as a day, minus the margin. None without a due date or an
    estimate."""
    effort = adjusted_effort(r, commitment)
    if not effort or not truthy(field(commitment, 'due_date')):
        return None
    return add_working_days(text_of(field(commitment, 'due_date')), -(math.ceil(effort['adjusted']) + start_soon(r)['margin']))


# --- Rules a record breaks ------------------------------------------------------------------------

# The parts of the intake card of a subject, in the order the card and the check name them. Its
# clients are never a missing part: a subject that names none concerns them all.
INTAKE_PARTS = ('problem', 'requested_by', 'expected_gain')

# The scores of a subject and the mark, each with the field that holds its reason.
SCORE_REASONS = {'value_score': 'value_reason', 'feasibility_score': 'feasibility_reason', 'risk_score': 'risk_reason', 'mark': 'mark_reason'}


def record_rules(r, type_name, record):
    """The error rules that a record breaks by what its fields say together, as it is recorded or
    as a proposal would leave it: for each, the rule, the reason given when a proposal is refused
    and, for some, the detail of the finding."""
    broken = []
    get = lambda name: field(record, name)
    if type_name == 'subject':
        broken += weekly_stage_record(r, record)
        if matches(get('clearance'), 'cleared', True) and not (trim(text_of(get('cleared_by'))) and truthy(get('cleared_on'))):
            broken.append({'rule': 'cleared_without_name_and_date', 'reason': "cleared project without a name and a date: a cleared project gives 'cleared_by' and 'cleared_on'"})
        missing = ', '.join(text_of(name) for gate in piped(get('gates')) if matches(field(gate, 'state'), 'missing', True) for name in piped(field(gate, 'name')))
        if matches(get('horizon'), 'now', True) and missing and differs(get('clearance'), 'missing gate', True):
            broken.append({'rule': 'missing_gate_not_stated', 'detail': missing,
                           'reason': f"project under Now with a missing gate ({missing}) and a clearance other than missing gate: its clearance is '{text_of(get('clearance'))}'"})
        # A score is a guess until its reason says why.
        unreasoned = ', '.join(f"'{score}' needs '{reason}'" for score, reason in SCORE_REASONS.items()
                               if get(score) is not None and not trim(text_of(get(reason))))
        if unreasoned:
            broken.append({'rule': 'score_without_reason', 'detail': unreasoned, 'reason': f'score without its reason: {unreasoned}'})
    if type_name == 'decision' and matches(get('status'), 'taken', True) and not trim(text_of(get('decided_by'))):
        broken.append({'rule': 'taken_decision_without_author', 'reason': "taken decision without its author: a taken decision gives 'decided_by'"})
    # A value a person measured says when: a benefit's history then dates every value.
    if type_name == 'benefit' and get('current_value') is not None and not truthy(get('measured_on')):
        broken.append({'rule': 'value_without_date', 'reason': "measured value without its date: a benefit that gives 'current_value' gives 'measured_on'"})
    # No record measures another person: effort and start are the PO's own.
    if type_name == 'commitment' and not is_po(get('owner')) and any(trim(text_of(get(name))) for name in ('estimated_effort', 'real_effort', 'started_on')):
        owner = trim(format_value(get('owner')))
        broken.append({'rule': 'effort_of_another_person', 'detail': owner,
                       'reason': f"effort or start recorded on a commitment the PO does not own (owner: {owner or 'none'}): the register holds the PO's own effort only"})
    return broken


def weekly_stage_error(r):
    """What is wrong with the stages of settings.json, the steps a subject passes through that the
    weekly shows: None when nothing is."""
    stages = field(r.settings, 'stages')
    if stages is not None and not isinstance(stages, list):
        return 'Stages must be an ordered array of name and optional weight objects.'
    configured = [stage for stage in each(stages) if stage is not None]
    seen = set()
    for stage in configured:
        # A stage that is no group of fields, or an empty one, is refused here too.
        if not isinstance(stage, dict) or not stage or any(name not in ('name', 'weight') for name in stage):
            return 'Each stage has only a name and an optional weight.'
        name = text_of(field(stage, 'name'))
        if not trim(name) or name in seen:
            return 'Stage names must be distinct, non-empty names.'
        seen.add(name)
        weight = field(stage, 'weight')
        if weight is not None:
            if isinstance(weight, str):
                return 'Stage weights must be numbers, not strings.'
            if not is_number(weight) or weight <= 0 or math.isinf(weight):
                return 'Stage weights must be positive finite numbers.'
    return None


def weekly_stage_record(r, record):
    """The stage rule a subject breaks: its passed stages and its current stage must be stages of
    the settings, each passed once. With no configured stages, nothing is checked."""
    stages = field(r.settings, 'stages')
    if not [stage for stage in piped(stages) if stage is not None]:
        return []
    error = weekly_stage_error(r)
    names = [field(stage, 'name') for stage in piped(stages)]
    passed = [stage for stage in piped(field(record, 'passed_stages')) if stage is not None]
    current = field(record, 'current_stage')
    if not error and any(stage not in names for stage in passed):
        error = 'Passed stages must name configured stages.'
    if not error and len(unique(passed)) != len(passed):
        error = 'A passed stage may be recorded once.'
    if not error and truthy(current) and (current not in names or current in passed):
        error = 'The current stage must be configured and not already passed.'
    return [{'rule': 'invalid_stage_progress', 'reason': error, 'detail': error}] if error else []


# --- Check ----------------------------------------------------------------------------------------
# The check verifies the whole register and its staleness, with no model and no network. What it
# finds is an error, which makes the check fail, or a warning, which does not. A finding holds its
# rule, what it is about (a record as "Title [identifier]", a file, a source) and, for some, a
# detail.
#
# A rule is named by a key, listed here in the order of the check report, and labelled under
# check.rules in every language of tools/labels. Adding a rule means adding its key here, its
# label, and the finding itself: in check_findings, or in record_rules when a proposal whose
# result would break the rule must be refused.

CHECK_RULES = {
    'error': ('unreadable_record', 'unknown_field_or_value', 'missing_required_field', 'identifier_differs_from_file_name', 'reference_to_missing_record',
              'cleared_without_name_and_date', 'missing_gate_not_stated', 'taken_decision_without_author', 'effort_of_another_person', 'score_without_reason',
              'value_without_date', 'invalid_stage_progress'),
    'warning': ('commitment_without_owner', 'commitment_without_due_date', 'commitment_overdue', 'decision_past_its_date', 'subject_stale',
                'inbox_note_old', 'source_stale', 'unclassified_old', 'intake_incomplete', 'benefit_stale', 'copy_gone', 'page_gone',
                'on_request_tools_malformed'),
}


def check_delays(r):
    """The delay of each staleness rule, in days: three from the settings, and a week for the
    unclassified items. A thing is stale when it is older than its delay, counted in whole days."""
    given = field(r.settings, 'delays_in_days')
    return {'subject_stale': field(given, 'subject'), 'inbox_note_old': field(given, 'inbox_note'), 'source_stale': field(given, 'source'),
            'unclassified_old': 7, 'benefit_stale': field(given, 'subject')}


def check_findings(r, labels):
    """Every finding of the check on the register as it is on disk."""
    import copies
    import views
    import wiki_folders as wiki
    details = field(field(labels, 'check'), 'details')
    detail = lambda name, *args: ps_format(field(details, name), *args)
    findings = []
    stage_error = weekly_stage_error(r)
    if stage_error:
        findings.append({'rule': 'invalid_stage_progress', 'about': 'settings.json', 'detail': stage_error})
    delays = check_delays(r)
    stale = lambda day, delay: compare(days_since(r, day), delay) > 0
    files = record_files()
    # The type of every record the register holds, by identifier: identifiers differ by their case.
    held = {file['id']: file['type'] for file in files}
    # The definition of each type is read once, whatever the number of records.
    definitions = {}
    # A commitment, a decision or a risk recorded or updated for a subject counts as an update of
    # that subject: the latest date updated among the records attached to each subject. A subject
    # under Now is judged once every record is read.
    touched = {}
    under_now = []

    for file in files:
        try:
            record = read_json(file['path'])
        except (OSError, ValueError):
            record = None
        if not isinstance(record, dict):
            findings.append({'rule': 'unreadable_record', 'about': f"`{file['file']}`"})
            continue
        get = lambda name: field(record, name)
        # A record is named as the portfolio view names a subject, by the identifier that finds it.
        about = trim(f"{format_value(get('title'))} [{file['id']}]")

        if file['type'] not in definitions:
            definitions[file['type']] = get_definition(file['type'])['record']
        invalid = check_value(r, definitions[file['type']], record, '', stored=True)
        if isinstance(get('type'), str) and get('type') != file['type']:
            invalid.append(f"field 'type' is '{get('type')}'; allowed: {file['type']}")
        for problem in invalid:
            # A field that is missing is named alone, under its rule.
            named = re.sub('^missing required field ', '', problem, flags=re.I)
            findings.append({'rule': 'missing_required_field' if named != problem else 'unknown_field_or_value', 'about': about, 'detail': named})
        if isinstance(get('id'), str) and get('id') != file['id']:
            findings.append({'rule': 'identifier_differs_from_file_name', 'about': f"`{file['file']}`", 'detail': f"id '{get('id')}'"})
        for link in ('subject', 'supersedes', 'superseded_by'):
            named = get(link)
            if not isinstance(named, str) or not trim(named):
                continue
            if named not in held or (link == 'subject' and held[named] != 'subject'):
                findings.append({'rule': 'reference_to_missing_record', 'about': about, 'detail': f"{link} '{named}'"})
        for broken in record_rules(r, file['type'], record):
            findings.append({'rule': broken['rule'], 'about': about, 'detail': broken.get('detail')})

        # A copy is proof whatever became of the record: that of its source, and of each change in its history.
        sources = [get('source'), *(field(entry, 'source') for entry in piped(get('history')))]
        for copy in dict.fromkeys(trim(text_of(field(source, 'copy'))) for source in sources):
            if copy and not copies.is_there(copy) and not copies.is_forgotten(copy):
                findings.append({'rule': 'copy_gone', 'about': about, 'detail': copy})
        if file['type'] == 'decision' and wiki.is_page_gone(record, r.today):
            findings.append({'rule': 'page_gone', 'about': about, 'detail': wiki.page_of(record)})

        # The warnings are about the records still in play, and read fields that must be valid.
        if invalid:
            continue
        if file['type'] == 'commitment' and get('status') == 'open':
            owner = trim(format_value(get('owner')))
            said = ', '.join(([detail('owner', owner)] if owner else []) + ([detail('due', get('due_date'))] if truthy(get('due_date')) else []))
            if not owner:
                findings.append({'rule': 'commitment_without_owner', 'about': about, 'detail': said})
            if not truthy(get('due_date')):
                findings.append({'rule': 'commitment_without_due_date', 'about': about, 'detail': said})
            elif compare(get('due_date'), r.today) < 0:
                findings.append({'rule': 'commitment_overdue', 'about': about, 'detail': said})
        if file['type'] == 'decision' and get('status') == 'pending' and truthy(get('needed_by')) and compare(get('needed_by'), r.today) < 0:
            source = trim(format_value(get('needed_from')))
            said = ', '.join(([detail('needed_from', source)] if source else []) + [detail('needed_by', get('needed_by'))])
            findings.append({'rule': 'decision_past_its_date', 'about': about, 'detail': said})
        # A request taken in sits under Later, pending, until its intake card is whole.
        if file['type'] == 'subject' and get('status') == 'active' and get('horizon') == 'later' and get('clearance') == 'pending':
            missing = [field(field(field(labels, 'intake'), 'parts'), part) for part in INTAKE_PARTS if not trim(format_value(get(part)))]
            if missing:
                findings.append({'rule': 'intake_incomplete', 'about': about, 'detail': detail('missing', ', '.join(text_of(m) for m in missing))})
        # An open benefit waits for a value a person measured: its last one, or one since it was recorded.
        if file['type'] == 'benefit' and get('status') == 'open':
            last = get('measured_on') if truthy(get('measured_on')) else get('date_recorded')
            if stale(last, delays['benefit_stale']):
                findings.append({'rule': 'benefit_stale', 'about': about, 'detail': detail('measured' if truthy(get('measured_on')) else 'never_measured', last)})
        if truthy(get('subject')) and compare(get('date_updated'), touched.get(get('subject'))) > 0:
            touched[get('subject')] = get('date_updated')
        if file['type'] == 'subject' and get('status') == 'active' and get('horizon') == 'now':
            under_now.append({'id': file['id'], 'title': format_value(get('title')), 'about': about, 'updated': get('date_updated')})
    for subject in under_now:
        updated = touched[subject['id']] if compare(touched.get(subject['id']), subject['updated']) > 0 else subject['updated']
        # The morning page lists a stale subject too, from its identifier, title and date updated.
        if stale(updated, delays['subject_stale']):
            findings.append({'rule': 'subject_stale', 'about': subject['about'], 'detail': detail('updated', updated),
                             'id': subject['id'], 'title': subject['title'], 'updated': updated})

    # A note waits in the inbox itself: the notes filed under inbox/done are processed. A hidden file is no note.
    notes = [entry for entry in listed_files(WORKSPACE / 'inbox') if not entry.name.startswith('.')]
    for note in sort_object(notes, lambda note: note.name):
        dated = date.fromtimestamp(note.stat().st_mtime).isoformat()
        if stale(dated, delays['inbox_note_old']):
            findings.append({'rule': 'inbox_note_old', 'about': note.name, 'detail': detail('dated', dated)})

    # A source is read by a collect: the collect state holds, per source, the time of the last
    # collect that read it. A source set to off is not expected to be read.
    for source in views.coverage(r):
        if source['mode'] == 'off':
            continue
        read = field(source['read'], 'collected_at')
        if not truthy(read):
            findings.append({'rule': 'source_stale', 'about': source['source'], 'detail': field(details, 'never_read')})
        elif stale(read, delays['source_stale']):
            findings.append({'rule': 'source_stale', 'about': source['source'], 'detail': detail('read', read)})

    # The tools read only on request are no source: what is checked is that the agent can tell which they are.
    tools = r.on_request_tools
    if tools is not None and not (isinstance(tools, list) and all(
            isinstance(field(tool, name), str) and trim(field(tool, name)) for tool in tools for name in ('tool', 'what'))):
        findings.append({'rule': 'on_request_tools_malformed', 'about': 'connections.json', 'detail': field(details, 'on_request_tools')})

    # An unclassified item is a line of the list that opens with the date it was collected, as
    # apply writes it. The PO takes an item off the list once it is sorted.
    listed = WORKSPACE / 'state' / 'unclassified.md'
    if listed.exists():
        data = listed.read_bytes()
        text = data[3:] if data.startswith(b'\xef\xbb\xbf') else data
        for line in text_lines(text.decode('utf-8', errors='replace')):
            match = re.fullmatch(r'- ((\d{4}-\d\d-\d\d) \| .*)', line)
            if match and is_iso_date(match[2]) and stale(match[2], delays['unclassified_old']):
                findings.append({'rule': 'unclassified_old', 'about': trim(match[1])})
    return findings


def write_check_report(r, labels):
    """Runs the check and writes the check report, views/check-report.md: the errors, then the
    warnings, each finding under its rule. Gives the number of errors, and the summary that a
    command prints."""
    import views
    check = field(labels, 'check')
    findings = check_findings(r, labels)
    delays = check_delays(r)
    count = {}
    lines = [f"# {text_of(field(check, 'title'))}", ''] + views.stamp(r, labels)
    for level in ('error', 'warning'):
        found = [finding for finding in findings if finding['rule'] in CHECK_RULES[level]]
        count[level] = len(found)
        lines += ['', f"## {text_of(field(check, level + 's'))}"]
        if not found:
            lines += ['', text_of(field(check, f'no_{level}'))]
        for rule in CHECK_RULES[level]:
            listed = [finding for finding in found if finding['rule'] == rule]
            if not listed:
                continue
            # The label of a staleness rule says its delay.
            lines += ['', f"### {ps_format(text_of(field(field(check, 'rules'), rule)), delays.get(rule))}", '']
            lines += [f"- {finding['about']}" + (f" ({text_of(finding['detail'])})" if truthy(finding.get('detail')) else '') for finding in listed]
    write_text(WORKSPACE / 'views' / 'check-report.md', NEWLINE.join(lines) + NEWLINE)
    return {'errors': count['error'], 'summary': f"Check: {count['error']} error(s), {count['warning']} warning(s). Check report: views\\check-report.md"}
