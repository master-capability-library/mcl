"""Makes the invented library of the window in a folder of yours, so that an agent can ask by MCP the same library that the window shows:

    python -B mcl_desktop/example.py <a folder that does not exist>

It prints the file to put in MCL_DB. The records have the same identifiers as the ones of the window. Nothing of it is real.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from mcl_desktop.bridge.fixtures import library  # noqa: E402


def main(argv):
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    folder = Path(argv[0]).absolute()
    try:
        folder.mkdir()                                          # one that existed is never used
    except OSError as e:
        sys.stderr.write(f'example: the folder could not be made ({type(e).__name__}): give the name of one that does not exist, inside one that does\n')
        return 2
    print(library.build(SimpleNamespace(folder=folder)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
