"""The client banks become clients: the settings' list, each subject's, and the placeholder of the organisation's intake card templates."""


def rename(fields, old, new):
    """Renames a field where it stands, whatever its case: True when the fields held it."""
    if not any(name.casefold() == old for name in fields):
        return False
    items = list(fields.items())
    fields.clear()
    fields.update((new if name.casefold() == old else name, value) for name, value in items)
    return True


def named(value):
    return [item for item in value if item] if isinstance(value, list) else []


def move(w):
    said = []
    if rename(w.settings, 'banks', 'clients') and named(w.settings['clients']):
        clients = named(w.settings['clients'])
        said.append(f"{len(clients)} client bank{'s are' if len(clients) > 1 else ' is'} now client{'s' if len(clients) > 1 else ''}: "
                    f"{', '.join(map(str, clients))}.")
    subjects = [record for path, record in w.records.items() if path.startswith('register/subjects/') and isinstance(record, dict)]
    moved = sum(1 for record in subjects if rename(record, 'banks', 'clients') and named(record['clients']))
    if moved:
        said.append(f"The client banks of {moved} subject{'s are now their' if moved > 1 else ' are now its'} clients.")
    for path in sorted((w.folder / 'templates').glob('intake-*.md')):
        name = f'templates/{path.name}'
        text = w.read(name)
        if '{banks}' in text:
            w.write(name, text.replace('{banks}', '{clients}'))
            said.append(f'{name}: its placeholder {{banks}} is now {{clients}}.')
    return said
