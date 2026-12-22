"""Whether a folder is synced to a cloud: OneDrive, iCloud, Google Drive or Dropbox. On Windows and on
a Mac, from what the machine says, with nothing written. Standard library only.

    synced_by('C:/Users/po/OneDrive/work')    # ('OneDrive', the synced folder), or None

The folder need not exist. It is synced when it is, or is under, whatever the case and through a link
or a junction:
  what the system itself says is synced: on Windows, a folder registered with it for its files on
    demand; on a Mac, a folder marked as a service's, as the Documents and the Desktop are when
    iCloud holds them;
  a folder a service names: OneDrive in the environment, Dropbox in its info.json;
  a folder that holds what Google Drive leaves at the top of the one it syncs;
  a folder in its usual place: on a Mac, ~/Library/CloudStorage and ~/Library/Mobile Documents; the
    default folder of each service, by its exact name in the home folder.
"""
import ctypes
import json
import os
from pathlib import Path
import sys

# How each service is named in what the system says, in lower case.
SERVICES = {'onedrive': 'OneDrive', 'icloud': 'iCloud', 'clouddocs': 'iCloud', 'google': 'Google Drive', 'dropbox': 'Dropbox'}
USUAL_FOLDERS = {'OneDrive': 'OneDrive', 'iCloudDrive': 'iCloud', 'Library/Mobile Documents': 'iCloud', 'Google Drive': 'Google Drive',
                 'My Drive': 'Google Drive', 'Dropbox': 'Dropbox'}
LEFT_BY_GOOGLE_DRIVE = ('.tmp.drivedownload', '.tmp.driveupload', '.shortcut-targets-by-id')


def synced_by(folder):
    """The service that syncs a folder and the synced folder it is in, or None."""
    folder = os.path.abspath(folder)
    # From the top, so that the first one synced is the folder of the service. As given and as it
    # really is: a link leads in, and a service may follow one that leads out.
    around = [place for start in dict.fromkeys((folder, os.path.realpath(folder)))
              for place in reversed((Path(start), *Path(start).parents)) if os.path.exists(place)]
    named = [(service, root) for service, root in named_folders() if os.path.isdir(root)]
    for place in around:
        for service, root in named:
            if os.path.samefile(place, root):
                return service, place
        if any(os.path.exists(place / left) for left in LEFT_BY_GOOGLE_DRIVE):
            return 'Google Drive', place
        if service := service_in(said_by_the_system(place)):
            return service, place
    return None


def service_in(text):
    return next((service for word, service in SERVICES.items() if word in text.casefold()), None)


def named_folders():
    """Each folder the machine gives as a service's, there or not."""
    home = Path(os.path.expanduser('~'))
    for name, value in os.environ.items():
        if name.upper() in ('ONEDRIVE', 'ONEDRIVECONSUMER', 'ONEDRIVECOMMERCIAL') and value:
            yield 'OneDrive', value
    for base in (os.environ.get('APPDATA'), os.environ.get('LOCALAPPDATA')):
        if base:
            yield from dropbox_folders(Path(base) / 'Dropbox')
    yield from dropbox_folders(home / '.dropbox')
    try:
        clouds = os.listdir(home / 'Library' / 'CloudStorage')
    except OSError:
        clouds = []
    for name in clouds:
        if service := service_in(name):
            yield service, home / 'Library' / 'CloudStorage' / name
    for name, service in USUAL_FOLDERS.items():
        yield service, home / name
    # One setting of iCloud holds both, and its mark is surest on the Desktop.
    if service_in(said_by_the_system(home / 'Desktop')) == 'iCloud':
        yield 'iCloud', home / 'Documents'


def dropbox_folders(settings):
    """The folders of the accounts of Dropbox, from the file it keeps for other programs."""
    try:
        accounts = json.loads((settings / 'info.json').read_text(encoding='utf-8'))
        return [('Dropbox', account['path']) for account in accounts.values()]
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return []


if sys.platform == 'win32':
    class Provider(ctypes.Structure):
        """CF_SYNC_ROOT_PROVIDER_INFO"""
        _fields_ = [('status', ctypes.c_uint32), ('name', ctypes.c_wchar * 256), ('version', ctypes.c_wchar * 256)]

    def said_by_the_system(folder):
        """The service Windows says syncs a folder, in its own words, or ''."""
        found = Provider()
        try:
            ctypes.windll.cldapi.CfGetSyncRootInfoByPath(ctypes.c_wchar_p(str(folder)), 2, ctypes.byref(found), ctypes.sizeof(found), None)
        except (OSError, AttributeError):
            # A Windows without files on demand.
            return ''
        return found.name
elif sys.platform == 'darwin':
    def said_by_the_system(folder):
        """The service a Mac marks a folder with, in its own words, or ''. The first mark is of macOS
        15 on, whose value names the service; the second, before it, is iCloud's alone."""
        read = ctypes.CDLL(None).getxattr
        read.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
        read.restype = ctypes.c_ssize_t
        for mark in (b'com.apple.file-provider-domain-id', b'com.apple.icloud.desktop'):
            value = ctypes.create_string_buffer(1024)
            size = read(os.fsencode(folder), mark, value, len(value), 0, 0)
            if size >= 0:
                return 'iCloud' if mark.endswith(b'desktop') else value.raw[:size].decode('utf-8', 'replace')
        return ''
else:
    def said_by_the_system(folder):
        return ''
