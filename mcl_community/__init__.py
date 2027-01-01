"""Voluntary contributions, prepared on this computer: mcl-contribution/0.1 (candidate contract, not ratified).

MCL prepares ONE file with what a person chose piece by piece, and stops there: nothing here sends, uploads, opens a page or
starts a program. Whoever wants to share the file does it by their own means.

  privacy.py   what must not leave: paths, e-mail addresses, keys, private names
  package.py   the file: one canonical form, so that whoever receives it can rebuild it and compare
  flow.py      prepare, export, verify, receive, unpack

What a contribution holds is what the library knows (name, description, declared license, signals, hashes), never the files
of a capability: MCL does not keep them. The experience store is not read. Standard library only.
"""
FORMAT = 'mcl-contribution/0.1'
NOTICE = 'MCL puede cometer errores. Verifica la información importante y revisa las capacidades antes de utilizarlas.'


class CommunityError(Exception):
    """`code` is fixed; the message never repeats text of a package, of a record or of a private name."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
