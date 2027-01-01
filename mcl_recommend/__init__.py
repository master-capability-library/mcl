"""Explainable recommendations over an MCL library (R07, candidate contract mcl-recommendation/0.1).

A recommendation says what somebody needs, which capabilities of the library could serve, why, what speaks against each one,
what nobody knows, and a conclusion that may be to abstain. No model, no embeddings, no score: the order comes from the
rules written in build.ORDER_STEPS. Every reason is a citation (source, field and value) that anybody can look up again:
`check` does it for a record written by this package, by an agent or by a person.

Text that this package did not write itself (the need, the words searched, names, descriptions, the text of an agent) goes
only under a key named `untrusted`. Everything else is a code of a closed list, an id, a hash or a number.

Nothing here installs, runs or connects to anything, and nothing is written except the file somebody asks for with --out.
"""
FORMAT = 'mcl-recommendation/0.1'
