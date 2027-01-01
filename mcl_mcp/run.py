"""Launcher for isolated mode: python -I -B <repo>/mcl_mcp/run.py   (with MCL_DB in the environment).

CANDIDATE for F-07 (option E of docs/proposals/F07_LAUNCHER_PYCACHE.md), not ratified. The server is made of the files listed in
MODULES and of nothing else of the repository: each one is read from its .py next to this one and compiled here. A .pyc, a .pyd or
a folder with the name of a module is never looked at, and the repository root is not added to sys.path, so no file of it can take
the place of a module of the standard library. A file that is missing, or that is a link to another place, stops the start.

It trusts whoever can change these sources (Git shows that change) and the installation of Python, and it only covers this
command: `python -m mcl_...` does not pass through here.
"""
import sys
import time
from importlib.machinery import SourceFileLoader
from importlib.util import spec_from_file_location
from os.path import dirname, isfile, join, normcase, realpath

MODULES = {'mcl_core': ('__init__', 'cursor', 'engine', 'errors', 'ids', 'ranking', 'readonly', 'semantics', 'text'),
           'mcl_mcp': ('__init__', '__main__', 'activity', 'protocol', 'schema', 'tools')}


class NotOurs(ImportError):
    """A source of MODULES that is missing or is not in its place. The message is its name in the repository, never a path."""


def sources():
    """{module: file}, all of them checked before anything runs."""
    root, found = dirname(dirname(realpath(__file__))), {}
    for package, names in MODULES.items():
        for name in names:
            file = join(root, package, name + '.py')
            if not isfile(file) or normcase(realpath(file)) != normcase(file):
                raise NotOurs(f'{package}/{name}.py')
            found[package if name == '__init__' else f'{package}.{name}'] = file
    return found


class Source(SourceFileLoader):
    def get_code(self, fullname):
        """The code of the .py, always: the inherited method would run a .pyc that looks newer or equal."""
        return self.source_to_code(self.get_data(self.path), self.path)


class Finder:
    """First in sys.meta_path. For the two packages it is also the last one: no other finder is asked."""

    def __init__(self, found):
        self.found = found

    def find_spec(self, name, path=None, target=None):
        package = name.partition('.')[0]
        if package not in MODULES:
            return None
        if name not in self.found:
            raise ModuleNotFoundError('not a module of the MCP server', name=name)
        file = self.found[name]
        return spec_from_file_location(name, file, loader=Source(name, file), submodule_search_locations=[] if name == package else None)


def refuse(why):
    try:
        sys.stderr.write(f'mcl-mcp {time.strftime("%H:%M:%S")} startup_error {why}\n')
        sys.stderr.flush()
    except OSError:
        pass
    return 2


def start():
    try:
        sys.meta_path.insert(0, Finder(sources()))
        from mcl_mcp.__main__ import main
    except NotOurs as ex:
        return refuse(f'SOURCE {ex}')
    except Exception as ex:  # a source that cannot be read or compiled: its traceback would show local paths
        return refuse(f'INTERNAL {type(ex).__name__}')
    return main()


if __name__ == '__main__':
    sys.exit(start())
