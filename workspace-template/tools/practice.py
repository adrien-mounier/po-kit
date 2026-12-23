"""The practice workspace, for a new PO who only looks around: the installer (install.py) makes one, which
holds a fictional note and a small wiki, and removes it. Its mark is a file of its .git (register.PRACTICE), in no history and
in no backup, so that no restore and no copied file ever marks the PO's own. Standard library only.
"""
from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from backup_names import NAME
from machine import insisting, is_in, is_link, read_record, remove, write_record
from operation_lock import operation_lock
from records import add_working_days
from register import PRACTICE, is_practice, read_json, stop, write_text
from views import format_date

TOOLS = Path(os.path.abspath(__file__)).parent
# The dates of the note, in working days from today: the meeting was held on the last one before today.
DATES = {'met': -1, 'list_due': 2, 'screen_due': 5, 'answer_due': 7}
# Those of the wiki: its three sources, then its last check, so that the next one is not due yet.
WIKI_DATES = {'explained': -6, 'told': -4, 'mailed': -3, 'checked': -1}


def mark(folder, skills):
    """Marks a new folder as a practice workspace, before anything else is in it: one whose making was
    stopped can then be removed as any other. The mark gives the skills folder, which holds the record."""
    path = Path(folder, PRACTICE)
    path.parent.mkdir(parents=True)
    write_text(path, json.dumps({'skills_folder': Path(skills).as_posix()}, ensure_ascii=False) + '\n')


def add_wiki(folder, language, today):
    """Puts the fictional wiki and its raw sources in their folders, the dates of their names and texts set from today."""
    days = {name: add_working_days(today.isoformat(), away) for name, away in WIKI_DATES.items()}
    # One file, for each workspace holds these templates: a folder raw/messages there would be taken for the PO's messages.
    text = (TOOLS / 'templates' / f'practice-wiki-{language}.md').read_text(encoding='utf-8').format(**days)
    _, *parts = re.split(r'(?m)^=== (.+)\n', text)
    for name, page in zip(parts[::2], parts[1::2]):
        path = Path(folder, name)
        path.parent.mkdir(exist_ok=True)
        write_text(path, page)


def add_note(folder, language, today):
    """Puts the fictional note in the inbox, its dates set from today."""
    days = {name: date.fromisoformat(add_working_days(today.isoformat(), away)) for name, away in DATES.items()}
    text = (TOOLS / 'templates' / f'practice-note-{language}.md').read_text(encoding='utf-8')
    title = text.splitlines()[0].removeprefix('# ')
    culture = read_json(TOOLS / 'labels' / f'{language}.json')['morning']['culture']
    write_text(Path(folder, 'inbox', f"{days['met']} {title}.md"),
               text.format(**{name: format_date(day, 'dddd d MMMM yyyy', culture) for name, day in days.items()}))


def holding(place, held):
    """The nearest folder that a test holds for, among a place and the folders above it, as it is written
    and then where its links lead, or None."""
    return next((folder for start in (os.path.abspath(place), os.path.realpath(place))
                 for folder in (Path(start), *Path(start).parents) if held(folder)), None)


def keep_apart(workspace, skills, making, last, version):
    """Refuses to install where a practice workspace, which is deleted whole, and what is the PO's would mix.
    making says whether a practice workspace is to be made, and last is the installation record."""
    if making:
        for there in (workspace, last and last.practice):
            if there and is_practice(there):
                stop(f'There is a practice workspace already: {there}. Nothing was installed. To make another, remove that one first, with -RemovePractice.')
    elif is_practice(workspace):
        stop(f"{workspace} is a practice workspace, which is never updated. Nothing was installed. Give another folder for the PO's own workspace.")
    for place in (workspace, skills):
        if around := holding(place, is_practice):
            stop(f'{place} is in the practice workspace {around}, and would be deleted with it. Nothing was installed. Give a folder outside it.')
    if not making:
        return
    if is_link(workspace):
        stop(f'{workspace} is a link to another folder. Nothing was installed. Give a new or empty folder for the practice workspace.')
    if os.path.exists(workspace) and (not os.path.isdir(workspace) or os.listdir(workspace)):
        stop(f'{workspace} holds files. Nothing was installed. Give a new or empty folder for the practice workspace.')
    if around := holding(workspace, lambda folder: (folder / '.git').exists() and (folder / 'tools' / 'register.py').exists()):
        stop(f'{workspace} is in the workspace {around}. Nothing was installed. A practice workspace goes in a folder apart from it.')
    if is_in(skills, workspace):
        stop(f'The skills folder, {skills}, is in the practice workspace, and would go with it. Nothing was installed. Give a folder outside it.')
    # The routines are shared: a practice workspace must not bring them past the PO's own.
    if last and last.workspace and last.version != version:
        stop(f"The PO's own workspace has version {last.version or 'unknown'} of the kit, and this clone is at {version}. Nothing was installed. "
             'Run this installer on their own workspace first, then make the practice one.')


# --- Removing one ---------------------------------------------------------------------------------

def may_be_removed(folder):
    """Gives the skills folder the mark of a practice workspace names, or stops: nothing is deleted until
    every one of these holds. The folder itself carries the mark, and nothing of the PO's is in it."""
    refused = 'Nothing was removed.'
    if is_link(folder):
        stop(f'{folder} is a link to another folder. {refused} Give the folder of the practice workspace itself.')
    try:
        skills = Path(json.loads((folder / PRACTICE).read_text(encoding='utf-8'))['skills_folder']) if is_practice(folder) else None
    except (OSError, ValueError, KeyError, TypeError):
        skills = None
    if not skills:
        stop(f'{folder} is not a practice workspace: it lacks the mark the installer leaves in one. {refused}')
    record = read_record(skills)
    for what, place in (("the PO's own workspace", record and record.workspace), ('the clone of the kit', record and record.kit),
                        ('the skills folder', skills), ('this installer', TOOLS)):
        if place and is_in(place, folder):
            stop(f'{folder} holds {what}, {place}. {refused}')

    def unreadable(error):
        raise error
    for place, folders, files in os.walk(folder, onerror=unreadable):
        if Path(place) == folder:
            folders.remove('.git')
        elif any(name.casefold() == '.git' for name in (*folders, *files)):
            stop(f'{folder} holds a folder with a history of its own, {place}, which may be the PO\'s. {refused} Move it out first.')
        if any(NAME.fullmatch(name) for name in files):
            stop(f'{folder} holds backups of the PO\'s work, in {place}. {refused} Move them out first, and have backup_folder, in the settings of their workspace, name the new place.')
        folders[:] = [name for name in folders if not is_link(os.path.join(place, name))]
    return skills


def remove_workspace(given):
    """Removes a practice workspace, and gives what to say. The mark goes last: one that a program holds in
    part is still marked, and can be removed again."""
    if not given.strip():
        stop('Give the folder of the practice workspace to remove. Nothing was removed.')
    folder = Path(os.path.abspath(given))
    skills = may_be_removed(folder)
    try:
        with operation_lock(folder):
            pass
    except FileExistsError as running:
        stop(str(running))
    # Windows keeps the files and the folder of a program that runs there, as the server of the day page.
    subprocess.run([sys.executable, '-B', str(TOOLS / 'morning' / 'runtime.py'), '--workspace', str(folder), 'stop'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.chdir(folder.parent)
    marked = folder / PRACTICE

    def all_but_the_mark():
        for path in [*folder.iterdir(), *marked.parent.iterdir()]:
            if path not in (marked, marked.parent):
                remove(path)

    def the_mark():
        remove(marked.parent)
        folder.rmdir()
    try:
        insisting(all_but_the_mark)
        record = read_record(skills)
        if record and record.practice and is_in(record.practice, folder):
            record.practice = None
            write_record(skills, record)
        insisting(the_mark)
    except OSError as error:
        if folder.exists() and any(folder.iterdir()):
            stop(f'{folder} could not all be removed: {error.filename or error}. Close the program that holds it, then run this again.')
        if folder.exists():
            return [f'The practice workspace is removed: {folder}', 'The empty folder stays: a program is in it, as a terminal or your agent. It can be deleted once that is closed.']
    return [f'The practice workspace is removed: {folder}']
