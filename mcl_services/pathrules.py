"""Rules for names inside an install plan (ADR-AUTH-001 section 6.4). Pure functions: no filesystem access.

A plan names files by relative path. The same plan must mean the same tree on every supported filesystem, so a
whole package is refused when any path is ambiguous or unsafe somewhere: absolute forms, drive letters and
alternate data streams (':'), backslashes, '.' and '..', control or invisible characters, characters Windows
forbids, a trailing dot or space (NTFS drops them silently), a leading space, Windows device names with or
without extension, text that is not NFC (NTFS keeps NFC and NFD as two names, other systems fold them), names
that differ only by case, and a name used both as a file and as a directory.

Reserved device names are refused as a portability policy: on the Windows build measured for this increment
`NUL.txt` was created as an ordinary file, on older builds it is the null device.
"""
import re
import unicodedata

MAX_PATH_CHARS = 240      # one relative path
MAX_COMPONENT = 100       # one name
MAX_FILE_DEPTH = 8        # components of a file path, the file name included
MAX_DIR_DEPTH = 4         # components of the destination directory under its root
MAX_ABS_PATH = 247        # root + destination + file path, in characters
ROOT_ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,31}')
_DIR_COMPONENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
_FORBIDDEN = frozenset('<>:"|?*\\')
_BAD_CATEGORIES = frozenset(('Cc', 'Cf', 'Cs', 'Co', 'Cn', 'Zl', 'Zp'))
_SUPER = '¹²³'
RESERVED = frozenset(['CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$']
                     + [p + d for p in ('COM', 'LPT') for d in '0123456789' + _SUPER])
CODES = ('PATH_NOT_STRING', 'PATH_EMPTY', 'PATH_TOO_LONG', 'PATH_ABSOLUTE', 'PATH_DRIVE_OR_STREAM', 'PATH_BACKSLASH',
         'PATH_EMPTY_COMPONENT', 'PATH_DOT_COMPONENT', 'PATH_CONTROL_CHAR', 'PATH_FORBIDDEN_CHAR',
         'PATH_TRAILING_DOT_OR_SPACE', 'PATH_LEADING_SPACE', 'PATH_RESERVED_NAME', 'PATH_NOT_NFC',
         'PATH_COMPONENT_TOO_LONG', 'PATH_TOO_DEEP', 'PATH_COLLISION', 'PATH_FILE_DIR_CONFLICT',
         'DIR_NOT_STRING', 'DIR_GRAMMAR', 'DIR_TOO_DEEP', 'DIR_RESERVED_NAME', 'DIR_TOO_LONG', 'ROOT_ID_GRAMMAR',
         'ABSOLUTE_PATH_TOO_LONG')


class PathRefused(ValueError):
    """A path refused by these rules. ``code`` is one of CODES; the offending text is never in the message."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def is_reserved(component):
    """True for a Windows device name, with or without extension, whatever the case ('nul', 'COM1.txt', 'aux.h')."""
    base = component.split('.', 1)[0].rstrip(' ').upper()
    return base in RESERVED


def check_component(name):
    if name == '':
        raise PathRefused('PATH_EMPTY_COMPONENT')
    if name in ('.', '..'):
        raise PathRefused('PATH_DOT_COMPONENT')
    if len(name) > MAX_COMPONENT:
        raise PathRefused('PATH_COMPONENT_TOO_LONG')
    for ch in name:
        if ch == ':':
            raise PathRefused('PATH_DRIVE_OR_STREAM')
        if ch == '\\':
            raise PathRefused('PATH_BACKSLASH')
        if ch in _FORBIDDEN:
            raise PathRefused('PATH_FORBIDDEN_CHAR')
        if unicodedata.category(ch) in _BAD_CATEGORIES:
            raise PathRefused('PATH_CONTROL_CHAR')
    if name[-1] in '. ':
        raise PathRefused('PATH_TRAILING_DOT_OR_SPACE')
    if name[0] == ' ':
        raise PathRefused('PATH_LEADING_SPACE')
    if is_reserved(name):
        raise PathRefused('PATH_RESERVED_NAME')
    if unicodedata.normalize('NFC', name) != name:
        raise PathRefused('PATH_NOT_NFC')


def check_relative_path(path):
    """One file path of a plan: 'dir/sub/file.ext' with '/' only. Returns its components."""
    if not isinstance(path, str):
        raise PathRefused('PATH_NOT_STRING')
    if path == '':
        raise PathRefused('PATH_EMPTY')
    if len(path) > MAX_PATH_CHARS:
        raise PathRefused('PATH_TOO_LONG')
    if path[0] in '/\\' or path[0] == '~':
        raise PathRefused('PATH_ABSOLUTE')
    if len(path) >= 2 and path[1] == ':':
        raise PathRefused('PATH_DRIVE_OR_STREAM')
    parts = path.split('/')
    if len(parts) > MAX_FILE_DEPTH:
        raise PathRefused('PATH_TOO_DEEP')
    for name in parts:
        check_component(name)
    return parts


def _keys(parts):
    """Two keys per path: names that differ only by case collide under at least one of them (casefold is what
    Unicode calls caseless matching; upper() is closer to what NTFS does)."""
    return '/'.join(p.casefold() for p in parts), '/'.join(p.upper() for p in parts)


def check_file_set(paths):
    """The whole list at once: every path valid, no two paths equal ignoring case, no directory spelled two ways
    and no name that is a file in one path and a directory in another. Returns the paths sorted by code point."""
    files, dirs = {}, {}
    for path in paths:
        parts = check_relative_path(path)
        for key in _keys(parts):
            if key in files:
                raise PathRefused('PATH_COLLISION')
        for key in _keys(parts):
            files[key] = path
        for n in range(1, len(parts)):
            prefix = '/'.join(parts[:n])
            for key in _keys(parts[:n]):
                if dirs.setdefault(key, prefix) != prefix:
                    raise PathRefused('PATH_COLLISION')        # 'Docs/a' and 'docs/b': one directory, two spellings
    for key in dirs:
        if key in files:
            raise PathRefused('PATH_FILE_DIR_CONFLICT')
    return sorted(paths)


def check_relative_dir(rel):
    """The destination directory under its root: 1 to MAX_DIR_DEPTH plain ASCII components joined by '/'.
    Narrower than file names on purpose: it is typed by a person and shown in structured fields."""
    if not isinstance(rel, str):
        raise PathRefused('DIR_NOT_STRING')
    if not rel or len(rel) > MAX_PATH_CHARS:
        raise PathRefused('DIR_TOO_LONG' if rel else 'DIR_GRAMMAR')
    parts = rel.split('/')
    if len(parts) > MAX_DIR_DEPTH:
        raise PathRefused('DIR_TOO_DEEP')
    for name in parts:
        if not _DIR_COMPONENT.fullmatch(name) or name[-1] == '.':
            raise PathRefused('DIR_GRAMMAR')
        if is_reserved(name):
            raise PathRefused('DIR_RESERVED_NAME')
    return parts


def check_root_id(root_id):
    if not isinstance(root_id, str) or not ROOT_ID.fullmatch(root_id):
        raise PathRefused('ROOT_ID_GRAMMAR')
    return root_id


def check_absolute_length(root_text, relative_dir, paths):
    """root + '/' + relative_dir + '/' + longest file path must fit the classic Windows limit."""
    longest = max((len(p) for p in paths), default=0)
    if len(root_text) + 1 + len(relative_dir) + 1 + longest > MAX_ABS_PATH:
        raise PathRefused('ABSOLUTE_PATH_TOO_LONG')
