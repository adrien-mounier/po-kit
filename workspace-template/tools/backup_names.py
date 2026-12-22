"""The names of the backups, by which alone they are told apart: made here and read here.

    po-kit-backup-<workspace>-<day>.zip                               the backup of a day
    po-kit-backup-<workspace>-<day>-<time>-before-<day>-<time>.zip    the state before a restore: its own day
                                                                      and time, then those of the backup restored
    po-kit-backup-<workspace>-<day>-before-update-<version>[-2].zip   the state before an update; a number
                                                                      ends it when the name was taken

The days kept count and delete the first kind alone.
"""
import re

NAME = re.compile(r'po-kit-backup-(?P<workspace>[0-9a-f]{32})-(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})'
                  r'(-(?P<time>[0-9]{6})-before-(?P<to>[0-9]{4}-[0-9]{2}-[0-9]{2})-(?P<at>[0-9]{4})'
                  r'|-before-update-(?P<version>[0-9.]+|[0-9a-f]{7,40})(-[0-9]+)?)?\.zip')


def of_the_day(workspace, day):
    return f'po-kit-backup-{workspace}-{day}.zip'


def before_restore(workspace, day, time, restored):
    """restored is the moment of the backup that is restored."""
    return f'po-kit-backup-{workspace}-{day}-{time}-before-{restored:%Y-%m-%d-%H%M}.zip'


def before_update(workspace, day, version, place):
    """A name that is free in the place: the copy made before an update that was killed is never replaced."""
    start, number = f'po-kit-backup-{workspace}-{day}-before-update-{version}', 1
    while (place / (name := f'{start}{f"-{number}" if number > 1 else ""}.zip')).exists():
        number += 1
    return name
