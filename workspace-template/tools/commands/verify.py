"""verify: checks a stored view against the register, so that it cites no record that is missing
or superseded. It writes nothing.

    verify views/weekly/2026-03-10.md    the path of the view, from the workspace or absolute

A view is verified when both hold:
- it carries the stamp, whole, as the register tool gives it in one of its languages. export
  prints the stamp of the view to write from it;
- every record it cites is in the register and is not superseded. A record that is done, dropped
  or closed is still a record to cite.

A view cites a record by its identifier in square brackets, as views.cited reads it: Title
[identifier]. The agent's notes on the meetings, which the morning page shows, are checked the
same way. With --historical, it checks an old view against the register as it stood when the view
was written, and says nothing of the register now.

A view that is not verified ends the run with a failure code, and one line per problem: the stamp,
then each identifier concerned, once.
"""
import os
import re

from register import assert_register_committed, read_all_text, stop
import views


def run(r):
    # The verdict is on a committed register, the one a stamp names.
    assert_register_committed()
    historical = '--historical' in r.arguments
    given = next((argument for argument in r.arguments if argument != '--historical'), '')
    # On Windows a path is absolute when it names its drive, as Split-Path -IsAbsolute read it: any
    # other, one that starts with a slash included, is from the workspace.
    absolute = re.match('[A-Za-z]:', given) if os.name == 'nt' else given.startswith('/')
    path = given if absolute else os.path.join(r.workspace, given.lstrip('\\/'))
    if not os.path.isfile(path):
        stop('verify takes the path of a stored view, from the workspace or absolute'
             + (f", and there is no file at '{given}'" if given else '') + ': verify views\\weekly\\2026-03-10.md')
    text = read_all_text(path)
    # A deck, views/steering/<date>.html, is read as its reader sees it, as views.test_view says.
    html = re.search(r'\.html$', path, re.I) is not None
    problems = views.test_view(text, html=html, require_current=not historical, historical=historical)
    if problems:
        stop(f'Not verified: {given}', *(f'- {problem}' for problem in problems))
    if html:
        text = views.as_read(text)
    if historical:
        print(f'Historical references verified: {given} against its recorded register tree. This is not a current draft or a check of its prose.')
    else:
        print(f'Verified: {given} carries its stamp, and the {len(views.cited(text))} record(s) it cites are in the register and not superseded.')
