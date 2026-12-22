"""The client banks become clients: the settings' list, each subject's, and the placeholder of the organisation's intake card templates."""
from migration import rename


def named(value):
    return [item for item in value if item] if isinstance(value, list) else []


def move(w):
    said = []
    if rename(w.settings, 'banks', 'clients') and named(w.settings['clients']):
        clients = named(w.settings['clients'])
        said.append(f"{len(clients)} client bank{'s are' if len(clients) > 1 else ' is'} now client{'s' if len(clients) > 1 else ''}: "
                    f"{', '.join(map(str, clients))}.")
    moved = sum(1 for record in w.subjects if rename(record, 'banks', 'clients') and named(record['clients']))
    if moved:
        said.append(f"The client banks of {moved} subject{'s are now their' if moved > 1 else ' are now its'} clients.")
    for path in sorted((w.folder / 'templates').glob('intake-*.md')):
        name = f'templates/{path.name}'
        text = w.read(name)
        if '{banks}' in text:
            w.write(name, text.replace('{banks}', '{clients}'))
            said.append(f'{name}: its placeholder {{banks}} is now {{clients}}.')
    return said
