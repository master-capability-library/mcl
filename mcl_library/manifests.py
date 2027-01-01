"""What a capability that is not a skill declares in its manifest (write side of the library). Standard library only.

skills_import.scan() finds the files and this module reads them: MCP servers, plugins, hooks, language servers and commands. Nothing is
executed, installed, downloaded or followed: a manifest is parsed as data, and an address or an order that it has is only text.

What the library keeps of each one is what it already keeps of a skill: name, description, version and license as its author wrote them,
digests, and codes of closed lists. Two lists tell them apart: `signals` (skills_import.MANIFEST_SIGNALS: what it would do or ask for) and
`declares` (DECLARES: what it works with and what it brings). The texts behind the codes (orders, addresses, names of variables) are not
stored. look() gives them again to whoever has the folder, as `facts`.

Keys in `facts`: what is told of an order depends on where it is and not on what it looks like. Its program, the names of its options, a
package and a short path are told. What follows an option or a "=", a header and any other loose word are ***. Of an address, its scheme and
its server. The value of a variable or of a header is never there. What this cannot promise: the text of a prompt, a name and a description
are sentences of the author, and in a sentence a password that is an ordinary word looks like any other word; what has the shape of a key,
or goes after "password:" and the like, is taken out.

Formats, read in their own documentation on 2026-12-30:
  server.json                   a server of the MCP registry (static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json)
  manifest.json                 an MCP bundle, .mcpb (MANIFEST.md of github.com/modelcontextprotocol/mcpb: manifest_version 0.3 and 0.4)
  .mcp.json                     the servers of a project of Claude Code (code.claude.com/docs/en/mcp)
  .claude-plugin/plugin.json    a plugin of Claude Code (code.claude.com/docs/en/plugins-reference, and channels). Its hooks, servers and monitors are told as part of it
  hooks/hooks.json              hooks without a plugin (code.claude.com/docs/en/hooks), and the modules of a mod (code.claude.com/docs/en/plugins/mods/reference)
  .lsp.json                     language servers (code.claude.com/docs/en/plugins-reference)
  .claude/commands/**/*.md      a command, with the frontmatter of a skill (code.claude.com/docs/en/skills)
These names are compared without capitals, as Windows opens them. A field that is not one of theirs, or that has another shape, is left out;
it is never guessed.
"""
import json
import os
import re
import stat
from pathlib import Path

from . import skills_import as si
from .exchange import StrictJSONError, strict_loads

PLUGIN, HOOKS, SERVERS, LANGUAGES, MONITORS = '.claude-plugin/plugin.json', 'hooks/hooks.json', '.mcp.json', '.lsp.json', 'monitors/monitors.json'
OTHERS_TOO = ('server.json', 'manifest.json')                   # names that many other programs use: until one is known to be of MCP, it is skipped and not refused
DECLARES = (   # what goes to `inspection` as "declares:<code>": an agent reads them there, and they are not signals of anything
    'claude_code_version', 'claude_desktop_version', 'contains_agents', 'contains_commands', 'contains_hooks', 'contains_lsp_servers',
    'contains_mcp_servers', 'contains_monitors', 'contains_output_styles', 'contains_programs', 'contains_skills', 'contains_workflows',
    'depends_on_others', 'description_only', 'parts_not_read', 'platform_linux', 'platform_macos', 'platform_windows', 'runtime_container',
    'runtime_dotnet', 'runtime_node', 'runtime_python', 'settings_requested')
FACTS = ('origin', 'installs', 'runs', 'connects', 'events', 'prompts', 'secrets', 'settings', 'tools', 'languages', 'contains', 'works_with', 'needs')
MOST, LONGEST = 40, 300         # of each fact, and of each text of it
LOOKED, LOOKED_IN_ALL = 20_000, 600_000                         # characters that are looked at to tell one text, and all the ones of a file
MOST_PARTS, MOST_PART_BYTES = 20, 1024 * 1024                   # files of one plugin that are read to say what it brings
HIDDEN = '***'                  # in place of what may be a key
_PLATFORM = {'win32': 'windows', 'darwin': 'macos', 'linux': 'linux'}
_REGISTRY = {'npm': 'node', 'pypi': 'python', 'oci': 'container', 'nuget': 'dotnet'}
_PROGRAM = {'node': 'node', 'npx': 'node', 'bunx': 'node', 'python': 'python', 'python3': 'python', 'py': 'python', 'uv': 'python', 'uvx': 'python',
            'docker': 'container', 'podman': 'container', 'dnx': 'dotnet', 'dotnet': 'dotnet'}
_TEXT_SIGNALS = {'static:shell_pipe_to_interpreter', 'static:destructive_command', 'static:encoded_command', 'static:prompt_injection_phrase'}


class Left(Exception):
    """This file is not taken. ``skipped`` when it is not a manifest of anything that MCL knows, or it only lists others."""

    def __init__(self, reason, skipped=False):
        super().__init__(reason)
        self.reason, self.skipped = reason, skipped


# ---- what may be a key is not told. `seen` gets something each time that one was written there

_SECRET_NAME = re.compile(r'(?i)(?<![a-z])(?:key|pass|pwd|pat|pin|auth|cookie|bearer|clave)(?![a-z])|(?:api|access|secret|private|licen[cs]e|auth|ssh|master)[_-]?key|token|secret|passw|'
                          r'passphrase|passcode|credential|credencial|authorization|contrase[ñn]a|(?-i:(?<=[a-z])(?:Key|Pass|Pwd|Pat|Pin|Auth)(?![a-z]))')
# How a variable is named: in a file of Claude Code or a bundle (and in the ones of other clients), in a shell or the headers of a hook, in the registry.
_CONFIG = re.compile(r'\$\{(?:(?:env|input):[\w-]{1,100}|\w{1,100}(?:\.[\w-]{1,100}){0,4})(?::?[-=+?])?\}|\$[A-Z_][A-Z0-9_]{0,99}(?!\w)|%[A-Z_][A-Z0-9_]{0,99}%')
_SHELL = re.compile(_CONFIG.pattern + r'|\$[A-Za-z_]\w{0,99}|\$[\d@*#?]')
_CURLY = re.compile(r'\{[\w.-]{1,100}\}')
_HOLE = re.compile(r'<[A-Za-z][A-Za-z _-]{0,60}>|(?<!\w)(?i:your|tu)[_-][A-Za-z_-]{1,60}(?!\w)|\*{3,}|\.{3}')         # <YOUR_API_KEY>: somebody has to fill it
_DEFAULT = re.compile(r'\$\{(\w{1,100}):?[-=+?](?!\.?\})([^}]{0,2000})\}?')
_PIECE = re.compile(r'[^\s"\'`/:=,;@?&()<>|{}$\\]+')
_USUAL = re.compile(r'[^\W\d_]{1,24}\d{0,4}|v?\d{1,8}[^\W\d_]{0,3}|\d{1,4}[^\W\d_]{1,12}')      # a word, perhaps with a number, or a number
_KNOWN = re.compile(r'(?<![A-Za-z0-9])(?:(?:sk-|[prs]k_|gh[opusr]_|github_pat_|glpat-|xox[abeprs]-|hf_|npm_|pypi-|AKIA|ASIA|AIza)(?=[A-Za-z0-9_.-]{0,200}\d)[A-Za-z0-9_.-]{12,}'
                    r'|eyJ[A-Za-z0-9_-]{10,4000}\.[A-Za-z0-9_.-]{10,})')
_URL = re.compile(r'(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]{0,30}://[^\s"\'`<>]*')
_WHO = re.compile(r'[^\s/:@]*:(?!\d{1,5}(?:/|$))[^\s@]*@|[^\s/@]*@')                            # user:password@
_BESIDE = re.compile(r'(?i)((?:key|token|secrete?o?|passw(?:or)?d|pwd|credential|credencial|authorization|contrase[ñn]a|clave)["\']?\s{0,3}(?:[=:]\s{0,3}|(?:es|is)\s{1,3})["\']?'
                     r'(?:(?:bearer|basic)\s{1,3})?)([^\s"\'$<{%*][^\s"\']*)')
_MAIL = re.compile(r'<?[^\s<>@]{1,100}@[^\s<>@]{1,200}>?')


def _written(value, names):
    """Whether a value has something of its own, and not only the name of a variable or a hole to fill: ${TOKEN}, Bearer ${TOKEN}, <YOUR_KEY>."""
    return bool(re.sub(r'(?i)^\s*(?:bearer|basic|token)(?!\S)', '', _HOLE.sub('', names.sub('', value))).strip())


def _is_key(piece):
    """Whether it has the shape of a key: one of the known beginnings, or letters and digits in no order. A digest is not one."""
    if len(piece) < 12:
        return False
    if _KNOWN.search(piece):
        return True
    for run in re.findall(r'[A-Za-z0-9]{12,}', piece):
        kinds = [c.isdigit() + 2 * c.isupper() for c in run]
        if 1 in kinds and sum(a != b for a, b in zip(kinds, kinds[1:])) >= 5 and not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', run):
            return True
    return False


def _usual(piece):
    """Whether a piece of text is plainly harmless: ordinary words and numbers, and no more than one short thing of another shape (k8s)."""
    odd = 0
    for part in re.split(r'[\W_]+', piece):
        humps = 1 + sum(a.islower() and b.isupper() for a, b in zip(part, part[1:]))
        if part and not (_USUAL.fullmatch(part) and (humps == 1 or len(part) >= 3 * humps)):
            odd += 1
            if len(part) > 5 or odd > 1:
                return False
    return not _KNOWN.search(piece)


def _pieces(text, seen, strict=True):
    """The text without the pieces that have the shape of a key and, if `strict`, without any piece that is not plainly harmless."""
    def one(m):
        if strict and _usual(m[0]) or text[max(0, m.start() - 7):m.start()] == 'sha256:' and re.fullmatch('[0-9a-f]{64}', m[0]):
            return m[0]
        if _is_key(m[0]):
            seen.append(m[0])
            return HIDDEN
        return HIDDEN if strict else m[0]
    return _PIECE.sub(one, text)


def _named(name, value, seen):
    """A value that is not told: a key was written there if its name, its shape or something inside it says so."""
    if value and (_SECRET_NAME.search(name) or _BESIDE.search(value) or any(_is_key(p) for p in _PIECE.findall(value))):
        seen.append(name)


def _no_user(rest, seen):
    """(an address after its ://, without who enters; whether somebody was there)."""
    who = _WHO.match(rest)
    if who and _written(who[0].strip('@').replace(':', ''), _SHELL):
        seen.append(who[0])
    return (rest[who.end():], True) if who else (rest, False)


def _server(text, seen, path=False):
    """The scheme and the server of an address, and with `path` its path if it is made of ordinary words. Who enters and what goes after ? never."""
    begins = re.match(r'\s*(?:[A-Za-z][A-Za-z0-9+.-]{0,30}://)?', text).end()
    rest = re.split(r'[?#;&]', _no_user(text[begins:], seen)[0], maxsplit=1)
    host, slash, more = rest[0].partition('/')
    for pair in re.split(r'[?#;&]', rest[1]) if len(rest) > 1 else ():
        name, _, value = pair.partition('=')
        _named(name, value if _written(value, _SHELL) else '', seen)
        _named('', name, seen)
    host, more = '.'.join(_pieces(x, seen) for x in host.split('.')), _pieces(more, seen)
    return text[:begins] + (host if '@' not in host else HIDDEN) + (slash + more if path else '')


def _place(text, seen):
    return _server(text, seen, path=True)


def _texts(text, seen):
    out, at = [], 0
    for m in _URL.finditer(text):
        out += (_pieces(text[at:m.start()], seen), _server(m[0], seen))
        at = m.end()
    return ''.join(out) + _pieces(text[at:], seen)


def _sentence(text, seen):
    def one(m):
        seen.append(m[1])
        return m[1] + HIDDEN
    return _texts(_BESIDE.sub(one, text), seen)


def _who(text, seen):
    """The name of an author without the address of their mail."""
    return _texts(_MAIL.sub('', text), seen)


def without_keys(text, seen=None):
    """A text of the author with what has the shape of a key taken out, and the rest as it is. It does not see every key."""
    seen = [] if seen is None else seen

    def address(m):
        head, _, rest = m[0].partition('://')
        rest, somebody = _no_user(rest, seen)
        return head + '://' + (HIDDEN + '@' if somebody else '') + rest

    def beside(m):
        if m[2] == HIDDEN or '=' not in m[1] and not re.search(r'\d', m[2]):       # "clave: la da el taller" is a sentence
            return m[0]
        seen.append(m[1])
        return m[1] + HIDDEN
    return _pieces(_BESIDE.sub(beside, _URL.sub(address, _without_defaults(text, seen))), seen, strict=False)


def _without_defaults(text, seen):
    """${TOKEN:-value} without the value."""
    def one(m):
        _named(m[1], m[2], seen)
        return '${%s:-%s}' % (m[1], HIDDEN)
    return _DEFAULT.sub(one, text)


def _short(text):
    """The beginning of a long text, cut between two pieces: half a key does not look like one."""
    if len(text) <= LOOKED:
        return text
    end = LOOKED
    while end and _PIECE.match(text[end - 1]):
        end -= 1
    return text[:end] + HIDDEN


# ---- an order, told by the place of each word

_WORD = re.compile(r'(?:[A-Za-z][A-Za-z0-9+.-]{0,30}://[^\s"\'`<>]*|"(?:\\.|[^"\\])*"?|\'[^\']*\'?|\\.|[^\s"\'\\;|&()<>])+', re.S)
_PAIR = re.compile(r'((?:--)?[^\W\d][\w.-]{0,80})=(.*)', re.S)
_OPTION = re.compile(r'--[A-Za-z][\w-]{0,80}|-[A-Za-z]{1,2}|-(?:jar|NoProfile|NonInteractive|ExecutionPolicy|File|Command|EncodedCommand)')
_PATH = re.compile(r'(?:\.{0,2}|~|[A-Za-z]:|"?(?:\$\{?\w{1,100}\}?|%\w{1,100}%)"?)[\\/][\w./\\~:${}"%@+ -]*|[\w./\\@+-]+\.(?:[cm]?js|ts|py|sh|ps1|cmd|bat|exe|jar|dll|json|toml|ya?ml|md|txt)', re.I)
_PACKAGE = re.compile(r'(?:@[\w.-]{1,100}/)?[\w.-]{1,100}(?:/[\w.-]{1,100}){0,4}(?:\[[\w,-]{1,60}\])?(?:(?:@|:|==)[\w.^~*-]{1,60})?(?:@sha256:[0-9a-f]{64})?')
_ALONE = {'-y', '--yes', '-i', '-it', '-t', '--rm', '--init', '--stdio', '-q', '--quiet', '-NoProfile', '-NonInteractive'}      # options that take no value: what goes after them is looked at
_ALONE_OF = {'python': {'-u', '-B', '-I'}, 'python3': {'-u', '-B', '-I'}, 'py': {'-u', '-B', '-I'}}
_PACKAGE_AFTER = {'python': {'-m'}, 'python3': {'-m'}, 'py': {'-m'}, 'npx': {'-p', '--package'}, 'uvx': {'--from'}, 'java': {'-jar'}, 'powershell': {'-File'}, 'pwsh': {'-File'}}
_RUNS_A_PACKAGE, _CONTAINER, _BEFORE_IT = {'npx', 'bunx', 'uvx', 'dnx', 'pipx'}, {'docker', 'podman'}, {'cmd', 'env', 'sudo', 'xargs'}
_VERBS = set('run exec start serve install dlx tool mcp stdio compose build test lint format check dev watch add commit status diff log push pull fetch checkout branch show list view pr issue'.split())
_SHELLS = {'sh': '-c', 'bash': '-c', 'zsh': '-c', 'powershell': '-Command', 'pwsh': '-Command'}      # what goes after it is another order


def _is_path(word):
    """A short path. Its only colon is the one of a drive: after another one there may be anything (./user:password@server)."""
    return _PATH.fullmatch(word) and ':' not in re.sub(r'^"?[A-Za-z]:(?=[\\/])', '', word)


def _base(word):
    return re.split(r'[\\/]', word.strip('"\''))[-1].lower().removesuffix('.exe').removesuffix('.cmd')


def _of_words(words, names, seen, depth=0):
    """What is told of an order. `words` are (what goes before it, the word, whether another order begins with it).

    Told: the program, the names of the options and of the variables, the package, a short path, the server of an address. The rest is ***:
    what follows an option or a "=" always, and a loose word that is none of those. Limit: a word written as a path of several pieces or with an
    extension (/x/word, ./word, /word.x) is told, because nothing tells it from one."""
    out, program, waits, package = [], None, '', False
    for before, word, begins in words:
        if begins:
            program, waits, package = None, '', False
        quote = word[0] if len(word) > 1 and word[0] in '"\'' and word[-1] == word[0] else ''
        body = word[1:-1] if quote else word
        pair, option = _PAIR.fullmatch(body), _OPTION.fullmatch(body) and _usual(body)
        told, after, waits = HIDDEN, waits, ''
        if not names.sub('', body).strip():                         # a variable and nothing else
            told, program = _pieces(body, seen), program or '$'
        elif after and after == _SHELLS.get(program) and depth < 3:
            told = _order(body, seen, depth + 1)
        elif after and not (option and body.startswith('--') and not _SECRET_NAME.search(after)):
            name, sep, value = body.partition(':') if after in ('-H', '--header') else body.partition('=')
            if after in ('-H', '--header', '-e', '--env') and (sep or after[-1] in 'ev' and re.fullmatch('[A-Z][A-Z0-9_]*', body)):
                told = _pieces(name, seen) + (sep + (' ' if value[:1] == ' ' else '') + HIDDEN if sep else '')
                _named(name, value if _written(value, names) else '', seen)
            elif _written(body, names):
                _named('key' if after in ('-p', '-k', '-P') and not re.fullmatch(r'[\d.:]+|.*/.*', body) else after, body, seen)
        elif option:
            told = body
            if body in _PACKAGE_AFTER.get(program, ()):
                package = True
            elif body not in _ALONE and body not in _ALONE_OF.get(program, ()):
                waits = body
        elif body.startswith('-') and not pair:                     # -pPASSWORD
            told = body[:2] + HIDDEN if re.match('-[A-Za-z]', body) else HIDDEN
            _named('key' if body[:2] in ('-p', '-P') and program != 'find' and re.search(r'\d', body) else '', body, seen)
        elif pair:
            told = _pieces(pair[1], seen) + '=' + (HIDDEN if names.sub('', pair[2]).strip('"\' ') else _pieces(pair[2], seen))
            _named(pair[1], pair[2] if _written(pair[2].strip('"\''), names) else '', seen)
        elif program and (m := re.fullmatch(r'(//?[A-Za-z?][\w-]{0,40})[:=](.*)', body, re.S)):      # /password:VALUE, an option of Windows; // in Git Bash
            told = _pieces(m[1], seen) + body[m.end(1)] + HIDDEN
            _named(m[1], m[2], seen)
        elif program and (m := re.match(r'(//?([A-Za-z]{1,40}))[\\/+%-]', body)) and _SECRET_NAME.search(m[2]):      # /pass/VALUE, /pass-VALUE
            told = m[1] + body[m.end(1)] + HIDDEN
            _named(m[1], body[m.end():], seen)
        elif program and re.fullmatch(r'//?[^\\/.${}%]{3,}', body):  # /pVALUE: one piece without an extension may be an option with its value. /F and /IM have no room for one
            told = re.match('//?', body)[0] + HIDDEN
        elif program and re.match(r'[\\/]{2}.*@', body):            # who enters, in an address without its scheme
            _named('key', body, seen)
        elif program is None:
            if body.lower() in ('/c', '/s', '/d'):
                told = body
            else:
                told = _pieces(body, seen) if re.fullmatch(r'[\w.-]+(?::\*)?', body) or _is_path(body) else HIDDEN
                program = None if _base(body) in _BEFORE_IT else _base(body)
                package = program in _RUNS_A_PACKAGE
                _named('', body if told == HIDDEN else '', seen)
        elif body.removesuffix(':*') in _VERBS or re.fullmatch(r'[*.]+', body):
            told, package = body, package or program in _CONTAINER and body in ('run', 'exec')
        elif _URL.fullmatch(body):
            told = _server(body, seen)
        elif package and _PACKAGE.fullmatch(body) or body.startswith('@') and '/' in body and _PACKAGE.fullmatch(body) or len(body) <= 160 and _is_path(body):
            told, package = _pieces(body, seen), False
        elif _written(body, names):
            _named('', body, seen)
        out += (before, quote + told + quote)
    return ''.join(out)


def _order(text, seen, depth=0):
    """A line for a shell. What a << brings is not looked at: it is not an order."""
    text, cut, _ = re.sub(r'\\\r?\n', ' ', text).partition('<<')
    words, at = [], 0
    for m in _WORD.finditer(text):
        before = text[at:m.start()]
        words.append((before, m[0], bool(re.search(r'[;|&(\n]', before) and re.search(r'\s', before) or before[-1:] == '(')))
        at = m.end()
    return _of_words(words, _SHELL, seen, depth) + text[at:] + (cut and '<< ' + HIDDEN)


def tools_told(text):
    """The `allowed-tools` of a skill or a command, as it may be shown."""
    return _tools(_without_defaults(_short(text), []), [])


def _tools(text, seen):
    """The tools that a command may use: Read, Bash(git add *). What is between the parentheses is an order."""
    out, at = [], 0
    while (start := text.find('(', at)) >= 0:
        depth, end = 1, start + 1
        while end < len(text) and depth:
            depth += {'(': 1, ')': -1}.get(text[end], 0)
            end += 1
        inside = text[start + 1:end - (not depth)]
        out += (_pieces(text[at:start], seen), '(', 'domain:' + _server(inside[7:], seen) if inside.startswith('domain:') else _order(inside, seen), ')')
        at = end
    return ''.join(out) + _pieces(text[at:], seen)


class _Found:
    """What one manifest says, while it is read."""

    def __init__(self):
        self.signals, self.declares, self.facts, self.orders, self.left = set(), set(), {}, [], LOOKED_IN_ALL

    def fact(self, key, *values, how=_texts):
        said = self.facts.setdefault(key, [])
        for v in values:
            if not isinstance(v, str) or self.left <= 0:
                continue
            v, seen = _short(v), []
            self.left -= len(v) + 1
            text = how(_without_defaults(v, seen), seen)
            if seen:
                self.signals.add('static:secret_value_written')
            if len(said) < MOST:
                text = si.clean(text, LONGEST)
                if text and text not in said:
                    said.append(text)

    def runs(self, command, args=None):
        """An order: never run, only told. The command is a line for a shell; each one of `args` is one word, whatever it has."""
        if not isinstance(command, str) or not command.strip():
            return
        args = [a for a in _list(args) if isinstance(a, str)]
        self.signals.add('static:program_declared')
        self.orders.append(' '.join([command, *args]))
        self.left -= sum(map(len, args))

        def told(text, seen):
            if not args:
                return _order(text, seen)
            words = [(' ' if n else '', _without_defaults(_short(a), seen), False) for n, a in enumerate(args[:200], 1) if a]
            first = text.strip()
            if re.search(r'\s', first) and not re.match(r'(?:[A-Za-z]:|"|\.{0,2}[\\/])', first):       # an order where the name of a program goes
                return ' '.join([_order(first, seen), *(HIDDEN for _ in words)])
            return _of_words([('', first, True), *words], _CONFIG, seen)
        self.fact('runs', command, how=told)
        for word in self.orders[-1][:LOOKED].split()[:6]:
            name = _base(word)
            if name in _PROGRAM:
                self.declares.add('runtime_' + _PROGRAM[name])
            if name not in _BEFORE_IT and name not in ('c', 'sh', 'bash', '-c') and not _PAIR.fullmatch(word):
                break

    def connects(self, address):
        if isinstance(address, str) and address.strip():
            self.signals.add('static:remote_address_declared')
            self.fact('connects', address, how=_server)

    def asks(self, name, secret=None, value=None, names=_CONFIG):
        """The name of something that it wants to be told. `value` is only looked at to say that it is there; it is not kept."""
        if not isinstance(name, str) or not name.strip():
            return
        value = str(value) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ''
        value = _short(value) if _written(value[:LOOKED], names) else ''
        holds = []
        _named('', value, holds)
        if secret or holds or _SECRET_NAME.search(name[:LOOKED]):
            self.signals.add('static:secret_requested')
            if value:
                self.signals.add('static:secret_value_written')
            self.fact('secrets', name)
        else:
            self.declares.add('settings_requested')
            self.fact('settings', name)

    def works_with(self, what, wanted=''):
        if isinstance(what, str):
            self.fact('works_with', (what + ' ' + wanted).strip() if isinstance(wanted, str) else what)


def _list(value):
    return value if isinstance(value, list) else []


def _dict(value):
    return value if isinstance(value, dict) else {}


def _dicts(value):
    return [v for v in _list(value) if isinstance(v, dict)]


def _some(*values):
    return ' '.join(v for v in values if isinstance(v, str))


def _strings(value):
    """Every text of a parsed document, names included: an escape such as \\u200b hides nothing here."""
    out, stack = [], [value]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            stack += [*v.keys(), *v.values()]
        elif isinstance(v, list):
            stack += v
    return out


# ---- one function for each format. Each one gets the document and gives (name, description, version, license)

def _origin(found, doc):
    """Who and where it says that it comes from. The address of a mail is not taken."""
    author, repository = doc.get('author'), doc.get('repository')
    found.fact('origin', author if isinstance(author, str) else _dict(author).get('name'), how=_who)
    found.fact('origin', repository if isinstance(repository, str) else _dict(repository).get('url'), doc.get('homepage'), doc.get('websiteUrl'), how=_place)


def _input(found, name, given):
    """One thing that the registry says that has to be given: a variable, a header or an argument, and the variables of its template."""
    given = _dict(given)
    found.asks(name, given.get('isSecret') is True, given.get('value') or given.get('default'), _CURLY)
    for inner, v in _dict(given.get('variables')).items():
        found.asks(inner, _dict(v).get('isSecret') is True, _dict(v).get('value') or _dict(v).get('default'), _CURLY)


def _transport(found, given):
    given = _dict(given)
    found.connects(given.get('url'))
    for v in _dicts(given.get('headers')):
        _input(found, v.get('name'), v)
    for name, v in _dict(given.get('variables')).items():
        _input(found, name, v)


def _registry(found, doc):
    name, schema = doc.get('name'), doc.get('$schema')
    known = isinstance(schema, str) and 'modelcontextprotocol' in schema or \
        isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9.-]{1,200}/[A-Za-z0-9._-]{1,200}', name) and (_dicts(doc.get('packages')) or _dicts(doc.get('remotes')))
    if not known or not isinstance(name, str):
        raise Left('NOT_A_KNOWN_MANIFEST', True)
    _origin(found, doc)
    for p in _dicts(doc.get('packages')):
        kind, hint, what = p.get('registryType'), p.get('runtimeHint'), p.get('identifier')
        found.signals.add('static:program_declared')                # it is installed and run on the computer of whoever uses it
        found.fact('installs', _some(kind, what, p.get('version')))
        runtime = isinstance(kind, str) and _REGISTRY.get(kind) or isinstance(hint, str) and _PROGRAM.get(hint)
        if runtime:
            found.declares.add('runtime_' + runtime)
        for v in _dicts(p.get('environmentVariables')):
            _input(found, v.get('name'), v)
        for a in _dicts(p.get('runtimeArguments')) + _dicts(p.get('packageArguments')):
            if a.get('isSecret') is True or a.get('variables'):         # the others are how it is called, and nobody is asked for them
                _input(found, a.get('name') or a.get('valueHint'), a)
        _transport(found, p.get('transport'))
    for r in _dicts(doc.get('remotes')):
        _transport(found, r)
    return name, doc.get('description'), doc.get('version'), None


def _bundle(found, doc):
    server = _dict(doc.get('server'))
    if not server or not isinstance(doc.get('manifest_version', doc.get('dxt_version')), str):
        raise Left('NOT_A_KNOWN_MANIFEST', True)                     # manifest.json is also the name of what other programs use
    _origin(found, doc)
    kind = server.get('type')
    if kind in ('node', 'python', 'uv'):
        found.declares.add('runtime_' + ('python' if kind == 'uv' else kind))
    found.signals.add('static:program_declared')
    config = _dict(server.get('mcp_config'))
    others = _dict(config.get('platform_overrides'))
    _servers(found, [config, *({'command': config.get('command'), **_dict(others[p])} for p in _PLATFORM if p in others)])
    fits = _dict(doc.get('compatibility'))
    for name, wanted in fits.items():
        if name not in ('platforms', 'runtimes') and isinstance(wanted, str):
            if name == 'claude_desktop':
                found.declares.add('claude_desktop_version')
            found.works_with({'claude_desktop': 'Claude Desktop'}.get(name, name), wanted)
    for p in _list(fits.get('platforms')):
        if isinstance(p, str) and p in _PLATFORM:
            found.declares.add('platform_' + _PLATFORM[p])
            found.works_with({'windows': 'Windows', 'macos': 'macOS', 'linux': 'Linux'}[_PLATFORM[p]])
    for name, wanted in _dict(fits.get('runtimes')).items():
        if name in ('node', 'python'):
            found.declares.add('runtime_' + name)
        found.works_with({'node': 'Node.js', 'python': 'Python'}.get(name, name), wanted)
    _options(found, doc.get('user_config'))
    found.fact('tools', *(t.get('name') for t in _dicts(doc.get('tools'))))
    found.fact('prompts', *(p.get('text') for p in _dicts(doc.get('prompts'))), how=_sentence)
    return doc.get('name'), doc.get('description'), doc.get('version'), doc.get('license')


def _options(found, options):
    for name, o in _dict(options).items():
        found.asks(name, _dict(o).get('sensitive') is True, _dict(o).get('default'))


def _servers(found, servers):
    """The servers of an .mcp.json: a program of this computer, or an address. -> how many said one of the two"""
    good = 0
    for server in map(_dict, servers):
        good += any(isinstance(server.get(k), str) and server[k].strip() != '' for k in ('command', 'url'))
        found.runs(server.get('command'), server.get('args'))
        found.connects(server.get('url'))
        found.runs(server.get('headersHelper'))
        for where in ('env', 'headers'):
            for name, value in _dict(server.get(where)).items():
                found.asks(name, None, value)
        sign_in = _dict(server.get('oauth'))
        found.connects(sign_in.get('authServerMetadataUrl'))
        for name, value in sign_in.items():
            if _SECRET_NAME.search(name):                            # the format has no place for it, and somebody may write it all the same
                found.asks(name, True, value)
    return good


def _project(found, doc):
    servers = _dict(doc.get('mcpServers'))
    if not _servers(found, servers.values()):
        raise Left('NO_SERVERS_DECLARED')
    found.fact('contains', *servers)
    return (next(iter(servers)) if len(servers) == 1 else None), None, None, None


def _held(doc, key):
    """What a file has below its key, or the document itself: inside plugin.json it is written without the key."""
    return doc[key] if isinstance(doc.get(key), dict) else doc


def _events(found, doc):
    """{hooks: {event: [{matcher, hooks: [{type, ...}]}]}, modules: [path]} -> how many hooks and modules there are"""
    modules = [m for m in _list(doc.get('modules')) if isinstance(m, str) and m.strip()]
    if modules:                                                     # code of a mod, that Claude Code loads and calls when something happens
        found.signals.add('static:program_declared')
        found.fact('runs', *modules, how=_order)
    count = len(modules)
    for event, groups in _held(doc, 'hooks').items():
        for group in _dicts(groups):
            when = group.get('matcher')
            found.fact('events', f'{event} ({when})' if isinstance(when, str) and when.strip() not in ('', '*') else event)
            for h in _dicts(group.get('hooks')):
                count += 1
                found.runs(h.get('command'), h.get('args'))
                found.connects(h.get('url'))
                found.fact('prompts', h.get('prompt'), how=_sentence)
                if h.get('type') == 'mcp_tool':
                    found.fact('needs', _some(h.get('server'), h.get('tool')))
                for name, value in _dict(h.get('headers')).items():
                    found.asks(name, None, value, _SHELL)
                for name in _list(h.get('allowedEnvVars')):
                    found.asks(name)
    return count


def _hooks(found, doc):
    if not _events(found, {'hooks': _dict(doc.get('hooks')), 'modules': doc.get('modules')}):
        raise Left('NO_HOOKS_DECLARED')
    found.signals.add('static:acts_on_events')
    return None, doc.get('description'), None, None


def _language_servers(found, servers):
    """-> how many of them say their program"""
    good = [s for s in map(_dict, _dict(servers).values()) if isinstance(s.get('command'), str) and s['command'].strip()]
    for s in good:
        found.runs(s['command'], s.get('args'))
        found.fact('languages', *(f'{ext} ({lang})' for ext, lang in _dict(s.get('extensionToLanguage')).items()))
        for name, value in _dict(s.get('env')).items():
            found.asks(name, None, value)
    return len(good)


def _languages(found, doc):
    if not _language_servers(found, doc):
        raise Left('NO_SERVERS_DECLARED')
    found.fact('contains', *(name for name, s in doc.items() if isinstance(_dict(s).get('command'), str)))
    return (next(iter(doc)) if len(doc) == 1 else None), None, None, None


def _monitors(found, listed):
    """Orders that go on in the background for as long as the plugin is in use."""
    for m in listed:
        found.runs(_dict(m).get('command'))
    return sum(isinstance(_dict(m).get('command'), str) for m in listed)


# ---- a plugin

_PARTS = (   # what a plugin brings as files: the code, its key in plugin.json, its usual place, and whether a path of its own is instead of that place
    ('skills', 'skills', r'(?:skills/[^/]+/)?SKILL\.md', False), ('commands', 'commands', r'commands/.+\.md', True), ('agents', 'agents', r'agents/.+\.md', True),
    ('output_styles', 'outputStyles', r'output-styles/.+\.md', True), ('workflows', 'workflows', r'workflows/.+\.js', True), ('programs', None, r'bin/.+', False))
_READ = (    # and what it brings in a document that is read: the code, its key, its usual file, and who reads it
    ('hooks', 'hooks', HOOKS, _events), ('mcp_servers', 'mcpServers', SERVERS, lambda found, d: _servers(found, _held(d, 'mcpServers').values())),
    ('lsp_servers', 'lspServers', LANGUAGES, _language_servers), ('monitors', 'monitors', MONITORS, _monitors))


def _own_path(path):
    """A path that plugin.json gives, as the name of a file of the package ('' is the plugin itself), or None: it does not stay inside."""
    if not isinstance(path, str):
        return None
    path = path.removeprefix('${CLAUDE_PLUGIN_ROOT}/')
    steps = [x for x in path.split('/') if x not in ('', '.')]
    return None if path.startswith('/') or not path.strip() or '..' in steps or re.search(r'[\\:\x00]', path) else '/'.join(steps)


def _plugin(found, doc, files, part):
    """`files` are the ones of the package, with their digests; `part` reads one of them, and only as it was when it got its digest."""
    _origin(found, doc)
    for name, wanted in _dict(doc.get('engines')).items():
        if name == 'claude-code':
            found.declares.add('claude_code_version')
        found.works_with('Claude Code' if name == 'claude-code' else name, wanted)
    for d in _list(doc.get('dependencies')):
        found.declares.add('depends_on_others')
        found.fact('needs', d if isinstance(d, str) else _some(_dict(d).get('name'), _dict(d).get('version')))
    for host in _list(_dict(doc.get('network')).get('hosts')):
        found.connects(host)
    _options(found, doc.get('userConfig'))
    channels, servers = _dicts(doc.get('channels')), []
    for channel in channels:                                        # one of its servers pushes messages into a session, and the agent reacts to them
        found.signals.add('static:acts_on_events')
        found.fact('events', _some('channel', channel.get('server')))
        _options(found, channel.get('userConfig'))
    names, read = {}, [doc]                                         # {the path without capitals: [the files that have it, with their size]}
    for f in files:
        names.setdefault(f[0].lower(), []).append((f[0], f[1]))

    def brings(code, n):
        found.declares.add('contains_' + code)
        found.fact('contains', f'{code} {n}' if n else code)
    for code, key, usual, instead in _PARTS:
        own = doc.get(key) if key else None
        there, inline, ends = set(), 0, '.js' if key == 'workflows' else 'skill.md' if key == 'skills' else '.md'
        for item in (own if isinstance(own, list) else [own] if own else [])[:MOST]:
            path = _own_path(item)
            hits = {n for n in names if path is not None and n.endswith(ends) and (path == '' or n == path.lower() or n.startswith(path.lower() + '/'))}
            there |= hits
            inline += len(_dict(item))                              # commands may be a map with their text
            if not hits and not _dict(item):
                found.declares.add('parts_not_read')
        if not (own and instead):
            there |= {n for n in names if re.fullmatch(usual, n, re.I)}
        if there or own:
            brings(code, len(there) + inline)
    left = [MOST_PARTS, MOST_PART_BYTES]

    def take(path, shape):
        """The document in a file of the package, or None: what is not there, is there twice, is too much or cannot be read is not guessed."""
        its = names.get(path.lower(), []) if path else []
        if len(its) != 1 or not left[0] or its[0][1] > left[1]:
            return None
        left[0], left[1] = left[0] - 1, left[1] - its[0][1]
        try:
            return part(its[0][0], shape)
        except Left as e:
            if e.reason == 'UNREADABLE_PACKAGE':                    # it is not what was hashed any more: nothing is told of this plugin
                raise
            return None
    for code, key, usual, reader in _READ:
        own, shape = doc.get(key), dict
        if key == 'monitors':
            own, shape = _dict(doc.get('experimental')).get(key, own), list
        whole = isinstance(own, shape) and own and (shape is dict or all(isinstance(x, dict) for x in own))      # a list of monitors is one thing, not many
        holds = lambda d: d if shape is list else _held(d, key) or d.get('modules')
        given = [own] if whole else own if isinstance(own, list) else [own] if own else []
        docs = []
        if usual in names and not (own and key == 'monitors'):
            docs.append(take(usual, shape))
            if key == 'mcpServers' and docs[0] is not None and 'mcpServers' not in docs[0]:
                docs[0] = None                                      # its documentation does not say that this file may go without it
            docs = [d for d in docs if d is None or holds(d)]       # an empty one brings nothing, and that is known
        for item in given:
            docs.append(item if isinstance(item, shape) else take(_own_path(item), shape))
            if key == 'mcpServers' and isinstance(item, str) and '://' in item:
                found.connects(item)                                # a bundle that Claude Code downloads
        if not docs:
            continue
        found.signals.add('static:acts_on_events' if code == 'hooks' else 'static:program_declared')
        counts = [reader(found, d) if d is not None else 0 for d in docs]
        servers += [name for d in docs if d and key == 'mcpServers' for name in _held(d, key)]
        if any(d is None or not n and holds(d) for d, n in zip(docs, counts)):
            found.declares.add('parts_not_read')
        brings(code, sum(counts) if all(counts) else 0)
        read += [d for d in docs if d is not None]
    if any(channel.get('server') not in servers for channel in channels):
        found.declares.add('parts_not_read')
    if 'contains_programs' in found.declares:
        found.signals.add('static:program_declared')
    return (doc.get('name'), doc.get('description'), doc.get('version'), doc.get('license')), read


# ---- one file

def _one_name(name):
    """Refuses what is not the name of one thing inside a folder: another folder, a drive, or a stream of a file of Windows."""
    if not isinstance(name, str) or name in ('', '.', '..') or re.search(r'[\\/:\x00]' if os.name == 'nt' else r'[/\x00]', name):
        raise Left('UNREADABLE_FILE')


def _inside(root, names):
    """The path of `names` below `root`, or Left. Each folder on the way has to be a real one: a link or a junction is not followed."""
    at = Path(root)
    for n in (None, *names):
        if n is not None:
            _one_name(n)
            at = at / n
        try:
            st = os.lstat(at)
        except (OSError, ValueError):
            raise Left('UNREADABLE_FILE') from None
        if si._is_link_or_reparse(st) or not stat.S_ISDIR(st.st_mode):
            raise Left('UNREADABLE_FILE')
    return at


def _bytes(path):
    """The bytes of a regular file, or Left. A link is not followed."""
    try:
        st = os.stat(path, follow_symlinks=False)
        if si._is_link_or_reparse(st) or not stat.S_ISREG(st.st_mode):
            raise Left('UNREADABLE_FILE')
        if st.st_size > si.MAX_SKILL_BYTES:
            raise Left('MANIFEST_TOO_LARGE')
        with open(path, 'rb') as f:
            raw = f.read(si.MAX_SKILL_BYTES + 1)
    except OSError:
        raise Left('UNREADABLE_FILE') from None
    if len(raw) > si.MAX_SKILL_BYTES:
        raise Left('MANIFEST_TOO_LARGE')
    return raw


def _document(raw, shape=dict):
    """One object of JSON, parsed as strictly as an exchange: nesting, repeated keys, numbers without end and broken text are refused."""
    try:
        doc = strict_loads(raw[3:] if raw.startswith(b'\xef\xbb\xbf') else raw)
    except StrictJSONError as e:
        raise Left(e.code) from None
    if not isinstance(doc, shape):
        raise Left('NOT_AN_OBJECT')
    return doc


def _command(found, raw):
    """A command: the frontmatter of a skill, and the orders that run when somebody calls it, before anybody reads the text."""
    try:
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeDecodeError:
        raise Left('NOT_UTF8') from None
    if '\x00' in text:
        raise Left('BINARY_CONTENT')
    meta, body, error = si.parse_frontmatter(text)
    if error and error != 'FRONTMATTER_MISSING':
        raise Left(error)
    found.signals |= {code for code, rx in si.SIGNALS if rx.search(text)}
    key = ''
    for line in () if error else text[:len(text) - len(body)].split('\n'):      # what parse_frontmatter leaves out: a list of tools, and what is below `hooks`
        if line[:1].strip() and not line.startswith('- '):
            key = line.partition(':')[0].strip().lower()
        elif key == 'allowed-tools' and line.strip().startswith('- '):
            found.fact('tools', line.strip()[2:], how=_tools)
        elif key == 'hooks':
            name, _, value = line.strip().removeprefix('- ').partition(':')
            if name == 'command':
                found.runs(value.strip())
            elif name[:1].isupper() and not value.strip():
                found.fact('events', name)
    if 'hooks' in meta:
        found.signals.add('static:acts_on_events')
    fence = None
    for line in body.split('\n'):
        if line.strip().startswith('```'):
            fence = line.strip() if fence is None else None
        elif fence == '```!':
            found.runs(line)
        elif fence is None and '!`' in line:
            for order in re.findall(r'(?:^|(?<=\s))!`([^`]+)`', line):
                found.runs(order)
    found.fact('tools', meta.get('allowed-tools'), how=_tools)
    found.works_with(meta.get('compatibility'))
    return (None, meta.get('description'), meta.get('version'), meta.get('license')), text


def look(root, label, rel, name):
    """(entry, facts) of the manifest `name` in the folder `rel` (a tuple of names) of `root`, or Left. Pure read.

    An error that nobody expected is a defect of this module, and it leaves out this file and not the folder: one bad manifest used to stop
    the import of everything beside it. The reason is a fixed code; the error may quote the file, and it is not told."""
    try:
        return _look(root, label, tuple(rel), name)
    except (Left, MemoryError):                                       # no memory is not something of this file
        raise
    except Exception:
        raise Left('UNREADABLE_MANIFEST', str(name).lower() in OTHERS_TOO) from None


def _look(root, label, rel, name):
    """What look() gives. `entry` is what scan() gives and apply() writes. What it says of the parts of a package comes from bytes with the
    digest that the package was given: a file that somebody changes in the middle is refused, and never told as part of what was hashed."""
    _one_name(name)
    kind, found, flags, low, path = si.kind_of('/'.join((label, *rel, name))), _Found(), [], name.lower(), '/'.join((*rel, name))
    if kind in (None, 'skill'):
        raise Left('NOT_A_KNOWN_MANIFEST', True)
    whole = kind in ('plugin', 'hook') or low == 'manifest.json'      # the others only describe: what they describe is somewhere else
    base = rel[:-1] if kind in ('plugin', 'hook') else rel
    try:
        raw = _bytes(_inside(root, rel) / name)
        doc = None if kind == 'command' else _document(raw)
    except Left as e:
        raise Left(e.reason, low in OTHERS_TOO) from None             # it may be of another program, and nobody asked MCL for it
    if kind == 'command':
        said, text = _command(found, raw)
        texts = [text]
    else:
        if kind == 'plugin':
            if not isinstance(doc.get('name'), str):
                raise Left('PLUGIN_WITHOUT_NAME')
        else:
            said = {'server.json': _registry, 'manifest.json': _bundle, SERVERS: _project, 'hooks.json': _hooks, LANGUAGES: _languages}[low](found, doc)
        texts = [doc]
    if whole:
        folder = _inside(root, base)
        try:
            files, seen, problem = si._package(folder)
        except OSError:
            raise Left('UNREADABLE_PACKAGE') from None
        if problem:
            raise Left(problem)
        found.signals |= seen
        digests = {f[0]: f[2] for f in files}

        def part(path, shape):
            *steps, last = path.split('/')
            data = _bytes(_inside(folder, steps) / last)
            if si._sha(data) != digests[path]:
                raise Left('UNREADABLE_PACKAGE')
            return _document(data, shape)
        if si._sha(raw) != digests.get('/'.join((*rel[len(base):], name))):
            raise Left('UNREADABLE_PACKAGE')
        if kind == 'plugin':
            said, texts = _plugin(found, doc, files, part)
    else:
        files = [(name, len(raw), si._sha(raw))]
        if kind != 'command':
            found.declares.add('description_only')
    text = '\n'.join([*(t if isinstance(t, str) else '\n'.join(_strings(t)) for t in texts), *found.orders])
    found.signals |= {code for code, rx in si.SIGNALS if code in _TEXT_SIGNALS and rx.search(text)}
    if si._HIDDEN.search(si._EMOJI_FORM.sub(r'\1', text)):
        found.signals.add('static:hidden_unicode')
    title, about, version, license = (x if isinstance(x, str) else '' for x in said)
    title, seen = si.clean(title, si.MAX_NAME), []
    if not title:
        under = [x.lower() for x in rel]
        inside = next((k + 2 for k in range(len(under) - 1) if under[k:k + 2] == ['.claude', 'commands']), 0)      # commands/web/pagina.md is /web:pagina
        title = si.clean(':'.join((*rel[inside:], name[:-3])) if kind == 'command' else base[-1] if base else label, si.MAX_NAME)
        flags.append('NAME_FROM_FILE' if kind == 'command' else 'NAME_FROM_DIRECTORY')
    about, license = (si.clean(without_keys(si.clean(x, n), seen), n) for x, n in ((about, si.MAX_SUMMARY), (license, 200)))
    if seen:
        found.signals.add('static:secret_value_written')
    if not about:
        flags.append('DESCRIPTION_MISSING')
    version = version.strip()
    pkg, key = si._sha(json.dumps(files, separators=(',', ':')).encode()), f'local:{label}/{path}'.lower()
    return ({'locator': f'{label}/{path}', 'original_key': key, 'source_id': 'L-' + si._sha((key + '\0' + pkg).encode())[:24], 'kind': kind,
             'name': title, 'summary': about, 'license': license or 'UNKNOWN', 'declared_ref': version if si._TOKEN.fullmatch(version) and not _is_key(version) else '',
             'skill_md_sha256': si._sha(raw), 'package_sha256': pkg, 'package_files': len(files), 'package_bytes': sum(f[1] for f in files),
             'signals': sorted(found.signals), 'declares': sorted(found.declares), 'flags': flags},
            {k: found.facts[k] for k in FACTS if found.facts.get(k)})


def scan(root, label, candidates, report):
    """Add to the report of skills_import.scan() what each candidate (rel, name) is."""
    places, plugins = {}, set()
    for rel, name in candidates:
        places.setdefault('/'.join((*rel, name)).lower(), []).append(name)
    for rel, name in sorted(candidates, key=lambda c: c[1].lower() != 'plugin.json'):      # the plugins first: a part is told by its plugin, if that one came in
        locator, low = '/'.join((label, *rel, name)), name.lower()
        kind = si.kind_of(locator)
        if (rel[:-1] if kind == 'hook' else rel) in plugins and (kind in ('hook', 'lsp_server') or low == SERVERS):
            continue
        if low == 'marketplace.json':
            report['skipped'].append({'locator': locator, 'reason': 'LIST_OF_OTHER_PLUGINS'})      # MCL does not go and get them
            continue
        try:
            if len(places['/'.join((*rel, name)).lower()]) > 1:       # one place for the library and two files for the folder: nobody says which one counts
                raise Left('SAME_NAME_IN_OTHER_CAPITALS', low in OTHERS_TOO)
            report['accepted'].append(look(root, label, rel, name)[0])
            if kind == 'plugin':
                plugins.add(rel[:-1])
        except Left as e:
            report['skipped' if e.skipped else 'rejected'].append({'locator': locator, 'reason': e.reason})
