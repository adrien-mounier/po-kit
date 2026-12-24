"""wiki: saves the wiki and its raw sources in the history of the workspace, and says what does not hold together.

    wiki save    saves raw/ and wiki/, and only them, then says what wiki check finds. A fault there never stops
                 the save; a raw source changed or deleted since it was saved does, and so does a page that gains
                 a password or a remark the PO's rules leave out, or a new raw source that holds a password: nothing is saved.
    wiki check   writes nothing, and says: the links that lead nowhere, the pages missing from the list, the pages
                 no other page links to, two pages whose names hold the same words, the pages without a raw source, the
                 raw sources that neither a page nor the log names, which are items left halfway, the
                 decisions whose page is not there, does not cite them or does not say what replaced them, the
                 dates a page repeats from a record it cites, and the raw sources changed or deleted since they were
                 saved. It ends with a failure code for these last only.
                 It says too whether the PO's rules keep the remarks about people, and when the weekly check, which the agent makes when the PO asks, is due: a week after the last entry
                 "check" of the log, or after its first entry when it has none.
    wiki forget  shows what the PO takes back, by the request state/forget.json, and writes nothing; followed by the
                 fingerprint it printed, takes it out of the raw sources for good (tools/forget.py).
    wiki older   says how many notes filed before the wiki are left to take in, and gives the next ones; followed by the
                 folder of an older wiki, copies its text among the raw sources and gives its first ones; followed by
                 count, only counts (tools/older.py).

What the two folders hold, and what does not hold together, is in tools/wiki_folders.py, for every program that reads them.
"""
import copies
from records import every_record
from register import WORKSPACE, field, get_labels, git, ps_format, say, stop
from wiki_folders import (A_REPOSITORY, FOLDERS, RULES, assert_folders, commit, give_folders, how_to_put_back, look_in, mark_of_a_cut, marks,
                          not_saved, on_these, page_of, page_text, pages_there, remarks_kept, report, rewritten, starting_files, text_before, text_in,
                          waiting, weekly_check)


def remarks_added(names):
    """The pages among these files that hold marked remarks, when they hold more of them than at the last save."""
    names = [name for name in names if name.casefold().endswith('.md')]
    now = {name: len(marks().private.findall(page_text(name))) for name in names if (WORKSPACE / name).is_file()}
    if sum(now.values()) <= sum(len(marks().private.findall(text_before(name, 'HEAD'))) for name in names):
        return []
    return [name for name, held in now.items() if held]


def secrets_added(names):
    """Each password or access key that a page among these files gained since the last save, but for one that moved from a page to
    another: the page, and the words before it."""
    names = [name for name in names if name.casefold().endswith('.md')]
    before = {name: copies.secrets_in(text_before(name, 'HEAD')) for name in names}
    now = {name: copies.secrets_in(page_text(name)) for name in names if (WORKSPACE / name).is_file()}

    def pages_with(secret, held):
        return sum(secret in secrets for secrets in held.values())
    return [(name, words) for name in now for secret in sorted(now[name] - before[name], key=page_text(name).find)
            if pages_with(secret, now) > pages_with(secret, before) for words in copies.words_before(page_text(name), secret)]


def secrets_in_new(sources):
    """The same for the raw sources not saved yet. One saved already stays as it is."""
    texts = {name: held[1] for name, happened in sources.items() if happened == 'A' and (held := text_in(name))}
    return [(name, words) for name, text in texts.items() for secret in sorted(copies.secrets_in(text), key=text.find) for words in copies.words_before(text, secret)]


def save(settings):
    """Saves the two folders, and gives the commit they were in before."""
    since = ''.join(git('rev-parse', 'HEAD'))
    made, taken = give_folders(WORKSPACE)
    if taken:
        stop('Nothing was saved.', waiting(taken))
    if made:
        commit('Make the folders of the wiki', starting_files(made))
        say(f'Made: {" and ".join(made)}.')
    if repositories := [name for folder in FOLDERS for name in look_in(folder).repositories]:
        stop('Nothing was saved.', *(f'{name} {A_REPOSITORY}' for name in repositories), 'Then run wiki save again.')
    refused = rewritten()
    if refused:
        stop('Nothing was saved.', *(f'- {line}' for line in refused), *how_to_put_back(), 'Then run wiki save again.')
    changed = not_saved()
    if not any(changed.values()):
        say('Nothing new to save.')
        return since
    marked = [] if remarks_kept() else remarks_added(changed['wiki'])
    if marked:
        stop(f"Nothing was saved. The PO's rules do not keep remarks about a person's performance or career, and there is a new one in {', '.join(marked)}. "
             f'Take it out of the page and, when its raw source is not saved yet, put there {mark_of_a_cut(settings)} in its place, then run wiki save again.')
    if secrets := secrets_added(changed['wiki']) + secrets_in_new(changed['raw']):
        words = field(get_labels(field(field(settings, 'languages'), 'default')), 'copied_message')
        stop('Nothing was saved. A password or an access key is kept nowhere, and there is one at each of these places:',
             *(f'- {name}, after "{before}"' for name, before in secrets),
             f'Put {ps_format(field(words, "cut"), field(words, "secret"))} in place of each, in the page and in a raw source not saved yet, then run wiki save again.')
    cut = [name for name, happened in changed['raw'].items() if happened == 'M']  # rewritten lets no other change pass.
    sources, pages = map(len, changed.values())
    commit(f'Save the wiki: {sources} raw source(s), {pages} file(s) of the wiki', [name for names in changed.values() for name in names])
    if left := [name for names in not_saved().values() for name in names]:
        on_these(left, 'reset', '-q')
        stop('The save failed: git left files out of it.', *(f'- {name} is not in the history as it is here.' for name in left),
             'Nothing of them is lost. Look for what leaves them out, as a hook of git or a name that another file has, then run wiki save again.')
    say(f'Saved: {sources} raw source(s) and {pages} file(s) of the wiki.',
        *(f'Cut from {name}: a remark about a person. Tell the PO that one was left out, never what it said; the history still holds it.' for name in cut))
    return since


def check(today):
    assert_folders()
    changed = rewritten()
    if changed:
        say(*(f'- {line}' for line in changed), *how_to_put_back())
    due = weekly_check(today)
    if due and due <= today:
        # First, and with the number of pages: an agent took the faults below for the whole check, and read no other page.
        pages = len(pages_there())
        say(f'The weekly check of the wiki is due, since {due}, for when the PO says "check the wiki". What follows is only what a program sees: '
            f'to find what pages contradict, you read all {pages}, side by side. Its entry in the log opens with `## [{today}] check | `.')
    report()
    if any(page_of(record) and field(record, 'status') != 'pending' for record in every_record()):
        say('Positions that disagree on the page of a decision already taken are its story, whole as it is: no contradiction, and no doubt for the PO.')
    if remarks_kept():
        say(f"Remarks about people are kept, by the PO's line in {RULES}.")
    if due and due > today:
        say(f'The next weekly check of the wiki is due on {due}.')
    return 1 if changed else 0


def run(r):
    if r.arguments == ['check']:
        return check(r.today)
    if r.arguments[:1] == ['forget'] and len(r.arguments) < 3:
        from forget import forget
        return forget(r, *r.arguments[1:])
    given = r.arguments[1:]
    counting = given[-1:] == ['count']  # An older wiki in a folder of that name is given as ./count.
    if r.arguments[:1] == ['older'] and len(given) - counting < 2:
        from older import older
        return older(r, *given[:len(given) - counting], counting=counting)
    if r.arguments != ['save']:
        stop('wiki takes save, check, forget, alone or with the fingerprint it printed, or older, alone or with the folder of an older wiki, and count to only count. Nothing was done.')
    report(save(r.settings))
