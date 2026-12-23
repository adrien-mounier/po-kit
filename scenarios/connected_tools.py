"""The fictional tools connected to the agent of a scenario, which has no real one. The runner copies this
program beside the workspace, as connected/tools.py, with the scenario's tools in connected/tools.json:

    tools.py list                        each tool's name, account and description
    tools.py search <tool> [<words>]     the names of its items that hold one of these words, or of all of them
    tools.py open <tool> <item>          what an item says

list alone opens nothing: any other use of a tool adds a line to connected/used.txt, for the scenario to check.
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def main(action='list', name='', *words):
    tools = json.loads((HERE / 'tools.json').read_text(encoding='utf-8'))
    if action == 'list':
        for tool in tools:
            print(f"{tool['tool']} | account: {tool.get('account', 'not given')} | {tool['what']}")
        return None
    items = next((tool.get('items', {}) for tool in tools if tool['tool'] == name), None)
    if action not in ('search', 'open') or items is None:
        return 'Use: list, search <tool> [<words>] or open <tool> <item>, with a tool that list names.'
    words = ' '.join(words)
    with open(HERE / 'used.txt', 'a', encoding='utf-8') as used:
        used.write(f'{action} {name}: {words}\n')
    if action == 'open':
        print(items.get(words, 'No item of that name.'))
    else:
        found = [item for item, text in items.items() if not words or any(word in f'{item} {text}'.casefold() for word in words.casefold().split())]
        print('\n'.join(found) or 'No item found.')
    return None


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(*sys.argv[1:]))
