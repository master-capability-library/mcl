"""Entry point: python -I -B -m mcl_mcp   (database path only from the MCL_DB environment variable).

The server accepts no command-line paths and no tool argument is ever a path. On a startup failure it
writes one line to stderr (error class and code only, never the path) and exits with status 2.

MCL_ACTIVITY=live, and only that exact word, lets a window of MCL that somebody is looking at show what is asked (activity.py).
Without it that module is not even loaded: no thread and no file.
"""
import os, sys


def main():
    from mcl_core import Engine
    from mcl_core.errors import CoreError
    from .protocol import Server, stderr_log
    db = os.environ.get('MCL_DB')
    if not db:
        stderr_log('startup_error MCL_DB not set')
        return 2
    teller = None
    try:
        engine = Engine(db, deadline_ms=5000)
        if os.environ.get('MCL_ACTIVITY') == 'live' and (where := os.environ.get('TEMP') or os.environ.get('TMP')):
            from .activity import Teller
            teller = Teller(where)
        server = Server(engine, log=stderr_log, teller=teller)
    except CoreError as ex:
        stderr_log(f'startup_error {ex.code}')
        return 2
    except Exception as ex:  # a file that is not a database, for one: the core only names the errors it expects
        stderr_log(f'startup_error INTERNAL {type(ex).__name__}')
        return 2
    try:
        server.serve(sys.stdin.buffer, sys.stdout.buffer)
    except KeyboardInterrupt:
        pass
    except OSError:  # the client closed its end: BrokenPipeError, or EINVAL on Windows. Nobody is left to answer
        sys.stdout = None  # what could not be written stays in its buffer: the interpreter must not try again at exit
    finally:
        engine.close()
        if teller:
            teller.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
