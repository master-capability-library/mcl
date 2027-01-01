# Master Capability Library (MCL)

*A living library for AI agents.*

MCL is a **local library of agent capabilities**: Agent Skills, MCP servers, plugins, hooks, language servers and commands. You import the ones you already have on disk. MCL records what each one declares and where it came from, and lets you or your AI agent search them. Agents can only read it.

**MCL catalogues and answers questions about capabilities. It does not install, run, approve or audit them**, and it is not designed to use the network. The reasoning is left to your agent.

> **First Developer Preview, version 0.1.0-alpha.1: experimental.** Tested on one Windows 11 computer with Python 3.12.7. Other systems and versions have not been checked. MCL can make mistakes: review a capability before you use it.

![The dashboard of the MCL window: a pixel-art library campus above the number of records, a ring chart of records by collection, and a panel saying that none of them has a security review in the catalogue.](docs/images/dashboard-light.png)

*The experimental desktop window. It shows a library invented for the demo, not real capabilities. Its interface is in Spanish.*

## Who it is for

- **People who use coding agents** and have capabilities scattered over several folders, with copies and versions they no longer remember.
- **Agents** that need to answer "is there something here for this task?" without reading every folder.

## What an agent gets

MCL includes an MCP server that talks over standard input and output. It opens no ports and has five tools, all read-only:

| Tool | What it answers |
|---|---|
| `mcl_search` | Which records match these words. Filters by kind, among others. Without words, it walks through the library |
| `mcl_get_observation` | Everything known about one record |
| `mcl_get_versions` | Declared versions, digests and recorded changes of one record |
| `mcl_get_location` | The records of one repository path, side by side. Local imports have no repository path, so it has nothing to compare for them |
| `mcl_stats` | How many records there are, which filters exist, and the limits of the library |

Three things make the answers useful to an agent:

- **Unknown stays unknown.** Each record lists what is missing (`uncertainty`), and `audit_status` is always `NOT_CHECKED`.
- **Text written by third parties is kept apart**, under a key called `untrusted`, without hidden characters and with signals when it looks like an instruction. The exception is the location of a record.
- **Records are identified by content.** A changed file is a new version in the same place, and copies are reported instead of merged.

## What MCL does not do

- It does not install or run capabilities, connect to the MCP servers it lists, or download anything.
- It does not say that a capability is safe, good or compatible. A record without warnings has not been approved.
- It does not stop an agent that decides to follow a malicious text. That control belongs to your client, its permissions and you.

## What it catalogues

| Kind | Recognised by |
|---|---|
| `skill` | `SKILL.md` |
| `mcp_server` | `server.json` (MCP registry), `manifest.json` (an unpacked `.mcpb` bundle), `.mcp.json` |
| `plugin` | `.claude-plugin/plugin.json` |
| `hook` | `hooks/hooks.json` outside a plugin |
| `lsp_server` | `.lsp.json` outside a plugin |
| `command` | `.claude/commands/**/*.md` |

`server.json` and `manifest.json` are also names that other programs use. Those are left out, and the preview says why.

Manifests are read as data. MCL keeps codes for what they declare (runs a program, asks for a secret, acts on events) and does not store the commands, the addresses or the value of any variable or header.

Not recognised on their own: subagents, workflows, output styles, `settings.json`, marketplaces, a plugin without its `plugin.json`, packed `.mcpb` or `.zip` files, and configuration of other clients. Details, in Spanish: [docs/ECOSYSTEM_TYPES.md](docs/ECOSYSTEM_TYPES.md).

## Quick start

You need Python 3.12 or later. There are no dependencies and nothing to install: MCL runs from its folder.

Open a terminal in the folder that contains this file. The commands are the same in PowerShell and in Bash. Your data goes to another folder, so that you can replace the program without touching it.

```
mkdir "../mcl-data"
python -B -m mcl_library demo "../mcl-data/demo.sqlite"
python -B -m mcl_core --db "../mcl-data/demo.sqlite" search "release notes"
```

`demo` creates a library with eight synthetic skills. The search prints JSON with two results, both called `changelog-from-commits`: one is a copy of the other, and MCL shows both. To see all of one, use its `id`:

```
python -B -m mcl_core --db "../mcl-data/demo.sqlite" get OBS_ID
```

Search matches words, not meaning. Two to five words that may appear in the name or the description work best.

### Import your own

Create an empty library and preview the import. The preview writes nothing:

```
python -B -m mcl_library init "../mcl-data/library.sqlite"
python -B -m mcl_library import "examples/demo_skills/pdf-table-extraction" --library "../mcl-data/library.sqlite"
```

The answer includes a `plan_sha256`. Run the same command with that value in place of `PLAN_SHA` to apply exactly what you reviewed. If a file changed in the meantime, MCL refuses.

```
python -B -m mcl_library import "examples/demo_skills/pdf-table-extraction" --library "../mcl-data/library.sqlite" --apply --plan-sha PLAN_SHA
python -B -m mcl_core --db "../mcl-data/library.sqlite" search "pdf tables"
python -B -m mcl_library doctor "../mcl-data/library.sqlite"
```

Replace the example folder with yours. Importing reads the folder and stores descriptions and digests. It does not copy the files or run anything.

### Connect your agent

First, check the server without any client:

```
python -B examples/ask_mcp.py . "../mcl-data/demo.sqlite" release notes
```

It starts the server, asks two questions and prints the five tools and two records.

For a client that reads `.mcp.json`, such as Claude Code, add this to the file of your project, with full paths and `/` as the separator:

```json
{"mcpServers": {"mcl": {
  "type": "stdio",
  "command": "python",
  "args": ["-I", "-B", "PATH_TO_MCL/mcl_mcp/run.py"],
  "env": {"MCL_DB": "PATH_TO_YOUR_DATA/library.sqlite"}
}}}
```

To disconnect it, remove that entry. The server speaks MCP version 2026-07-28 and has only been tried with Claude Code 2.1.341 and 2.1.358; a client that only speaks earlier versions cannot connect. Reference, in Spanish: [docs/MCP_SERVER.md](docs/MCP_SERVER.md). [skills/mcl/SKILL.md](skills/mcl/SKILL.md) is an optional skill that tells an agent how to query MCL.

What your agent reads from MCL may be sent to its provider, like anything else it reads.

## Living Library: the desktop window (experimental)

A desktop window for Windows with a dashboard, a catalogue and a 3D library you can walk through, where collections are bookcases and, at the smallest scale, each book is a record.

![Living Library: an isometric reading room whose bookcases are labelled with the names of three collections, next to the list of the same records.](docs/images/library-light.png)

![The campus of Living Library in autumn: three buildings, a fountain, a pond and three market stalls, one for each collection.](docs/images/campus-light.png)

![The card of one record in the dark theme: its text, its two versions, its declared licence and a list of what is not known about it.](docs/images/record-dark.png)

Read this before building it:

- **It only opens its own invented library.** It cannot show yours yet, and what you do in it is deleted when you close it.
- There is no installer, no signed program and no download. You build it from source.
- Its smoothness was measured on one computer only: integrated Intel UHD graphics and a 60 Hz screen, two runs for each place. While a visiting agent walked, the window drew 59 to 60 frames per second in the House, the Great library and the Campus, with single waits of up to 67 ms. Without a graphics card, the House gave 4 to 5. Other computers have not been measured. Every view also works as a plain list, without 3D.
- It has not been tried with a person who uses a screen reader, on a second computer or on mixed-DPI displays.

### Build it from source

Windows 11 with Microsoft Edge WebView2, Node.js 24, Rust 1.101.0 (MSVC), Visual Studio Build Tools 2022 (it has its own licence terms, which ask for a Visual Studio licence in most cases), the Windows 11 SDK and the Python from above. In PowerShell:

```powershell
npm pack three@0.187.0
node mcl_desktop/web/build.mjs three-0.187.0.tgz
$env:MCL_PYTHON = (Get-Command python).Source
cargo build --release --locked --manifest-path mcl_desktop/host/Cargo.toml --target-dir build/host
./build/host/release/mcl-desktop.exe
```

The second step stops if the Three.js package is not, byte for byte, the published one. The program has been built on one computer only, with every package already downloaded; the first and fourth commands have not been tried from an empty cache. More in [mcl_desktop/README.md](mcl_desktop/README.md) (Spanish).

### Agent Live (experimental, off by default)

With `MCL_ACTIVITY=live` in the environment of the MCP server and the campus open, the window shows, in words and in the room, that an agent asked something and which books it got. To try it, make a copy of the window's library, use the path it prints as `MCL_DB`, and add `"MCL_ACTIVITY": "live"` next to it:

```
python -B mcl_desktop/example.py "../mcl-data/example"
```

The same folder has an example of every kind MCL recognises.

![The House view of Living Library: a small walking card cabinet, which stands for an agent, in front of the bookcase. The book it opened is marked on the shelf, and a panel says in words what the agent did.](docs/images/agent-live.png)

*The visitor in this picture is a small test client that asks MCL over MCP, not an AI agent. The window shows the name that the client gives itself.*

Set it for one server or one console, never for your whole account, and only with the example library. MCL does not check either of these.

To turn it off, delete the `MCL_ACTIVITY` line from the `env` of your `.mcp.json` and restart the client. Clearing the variable in your console is not enough if the file still has it. A client may also hand its own variables down to the server: if in doubt, write `"MCL_ACTIVITY": "off"` in the file. Only the exact word `live` turns it on.

What you see is a picture of a question that MCL answered. It does not show that the agent ran, installed or approved a capability.

It says which tool answered and which records it returned. It never says what the agent asked, but whoever reads the ids and has the library can guess the subject. While a window is looking, the server leaves small files in the temporary folder of that window, which reads and deletes them; otherwise it writes nothing. No history is kept. The name of a client is what the client says about itself. Any program running under your account could read, fake or block these notices, so treat them as a picture, not as evidence.

What has been tried: a few sessions of one real client (Claude Code 2.1.358), on one computer and with the invented library; the last one, with a window built from this version. The window told the number of records of each search, the record that was opened and the end, as the client had received them. You will rarely read "is searching", because MCL answers in milliseconds. With the example library, turning this on added 0.1 to 0.2 ms to each question; a large library has not been measured.

## Known limitations

- **Search is by words.** In an internal test, a request phrased with other words found the right record among the first ten in 10 of 20 cases ([docs/AVISO_LIMITACIONES.md](docs/AVISO_LIMITACIONES.md), Spanish).
- **Asking for a kind that the library does not have is an error**, `INVALID_ARGUMENT`, and not an empty list. `mcl_stats` says which kinds there are.
- **The kinds other than `skill` are new.** Their tests go from the folder to a review, always with invented manifests. Nobody has checked that a client can load those examples, or that a real server does what its manifest says.
- **A key or a password can be kept if it is in the wrong place.** MCL does not store the commands, the addresses or the values of a manifest, but it does store names and descriptions, and an agent that searches reads them. In a description, MCL hides what looks like a key, and what follows words such as "password:" only when it has a digit. A key written as a name is stored as it is. An ordinary word used as a password is not recognised.
- **The card hides more than it needs to.** Of a command it shows the program, the names of its options, a package and a short path of several pieces. What follows an option or an `=`, and any other loose word, shows as `***` even when it is harmless. It can still show a password that looks like such a path, for example `/x/mypassword`.
- **Warnings are pattern matching**, mostly in English. They miss other wordings and other languages.
- **The administration commands** (`import`, `versions`, `demo`) print third-party text next to what MCL says. Do not pass that output to an agent as if MCL had written it. The option `--strict-text`, placed before the command, keeps it apart; it is still a candidate.
- **The library file is not encrypted.** Anyone who can read your data folder can read it.
- **Backups and exports keep** the text of what you later remove from the library.
- **An old copy brings back what you removed.** If you put an old copy of a data file back by hand, deleted records and withdrawn decisions return, and MCL does not detect it.
- **The program trusts its own folder.** Keep MCL in a folder where only you can write: a file planted there can run when you use the commands.
- **Languages.** The notices of the commands and most of the documentation are in Spanish.
- **No external security audit** has been done.

What MCL protects and what it does not is in [SECURITY.md](SECURITY.md), which also says how to report a problem.

## What is in this repository

| Folder | Contents |
|---|---|
| `mcl_core/` | Read-only search engine |
| `mcl_library/` | Create, import, export, back up and diagnose libraries |
| `mcl_mcp/` | MCP server |
| `mcl_services/`, `mcl_experience/` | Projects and plans, and an opt-in memory of experiences. Nothing here installs a capability |
| `mcl_desktop/` | The experimental window |
| `mcl_community/`, `mcl_evaluation/`, `mcl_recommend/`, `mcl_records/`, `mcl_trust/` | Candidate parts that the window demonstrates. Their formats may change |
| `code/` | Database schema, migrations and backup |
| `examples/`, `skills/mcl/` | Synthetic skills, a minimal MCP client and the optional skill |
| `tests/` | The part of the test suite that needs nothing private or unpublished |

```
python -B -m unittest discover -s tests
```

The rest of the suite builds its data with a private research importer and is not published. Neither is the research catalogue that MCL grew from: it holds third-party text whose redistribution has not been reviewed.

## Contributing

Code contributions are not accepted yet: the terms for them have not been decided. To report a problem, see [SECURITY.md](SECURITY.md).

MCL is an independent project. **MCL Maintainer** is the alias of whoever looks after it; it is not a statement about who holds the rights.

## Licence

The original work of MCL is under the Apache License 2.0, see [LICENSE](LICENSE). More about licences is in [LICENSES.md](LICENSES.md). Capabilities that you import keep their own licences; MCL shows the one their author declares and does not verify it.
