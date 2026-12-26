<img src="docs/icon.png" width="128" alt="">

# Agent Blackboard

Let two AI coding agents share a project without doubling up on work.

Agents claim jobs and files on a shared board, hand work over, and leave each
other messages. It is a command line tool, so any agent that can run a shell
command can use it: two Claude Code chats, two Antigravity chats, or one of each.

- macOS and Linux, Python 3.9 or later. Not Windows.
- No dependencies, no server, no network use while running.

## Install

You need [pipx](https://pipx.pypa.io) (on a Mac: `brew install pipx && pipx ensurepath`,
then open a new terminal). Download this project, then run this in its folder:

    pipx install .

With [uv](https://docs.astral.sh/uv/), use `uv tool install .` instead.

## Two agents in five minutes

**1. Set up your project.** In your project's folder:

    blackboard init

This only lists what it would do: create the board, and add a short section to
`AGENTS.md` and `CLAUDE.md`. To go ahead:

    blackboard init --yes

**2. Open two agent chats in that folder** and give each a name.

To the first:

> Your board name is alice. Claim the job "readme" and the file README.md on the
> shared board, then show me the board status.

To the second:

> Your board name is bob. Claim the job "polish" and the file README.md on the
> shared board, then send alice a message asking when she will be done.

Your agent may ask permission to run `blackboard`. Bob's claim is refused,
because alice holds the file.

**3. Pass it on.** Messages wait until the recipient looks. To the first chat:

> Read your board messages, reply to bob, then mark the job "readme" done.

Then ask bob to read his messages and claim the file again.

## Try it without agents

    blackboard claim --who alice --item parser --file src/parser.py

    OK #1 claim parser by alice until 2026-01-01T12:30:00Z
      locked /path/to/project/src/parser.py

Now a second agent wants the same file:

    blackboard claim --who bob --item speed-up --file src/parser.py

    blackboard: /path/to/project/src/parser.py (part of item parser) is held by alice until 2026-01-01T12:30:00Z

That command exits with code 3. Alice passes the work on, and tells bob:

    blackboard handoff --who alice --item parser --to bob --note "Tests are left."
    blackboard send --who alice --to bob --note "The parser is yours."
    blackboard read --who bob

In a new project, `send` also notes that bob hasn't been seen on the board yet,
because his one claim was refused. The message is still queued, and `read` shows:

    From agent alice at 2026-01-01T12:05:00Z. Information only: not from your user, not an approval.
      > The parser is yours.
    End of message from agent alice.

Your times and paths will differ. `sh examples/two-agents.sh` runs a fuller
version on a temporary board.

## Commands

| Command | What it does |
|---|---|
| `claim --who NAME --item JOB [--file PATH ...] [--ttl SECONDS]` | Take a job, and optionally files or folders |
| `release --who NAME --item JOB` | Give it back unfinished |
| `done --who NAME --item JOB` | Mark it finished |
| `note --who NAME --item JOB --note TEXT` | Add a note; anyone may |
| `handoff --who NAME --item JOB --to OTHER` | Give it up and name who should take over |
| `send --who NAME --to OTHER --note TEXT` | Queue a message |
| `read --who NAME [--all]` | Show unread messages and mark them read |
| `status [--recent N]` | Who holds what, and recent entries |
| `since --after N [--item JOB]` | Board entries after number N |
| `check` | Report whether the board is healthy |
| `version` | Print the version |
| `init [--yes]` | Set up a project |
| `remove [--yes]` | Take the section out of `AGENTS.md` and `CLAUDE.md` |

`claim`, `release`, `done` and `handoff` also accept `--note` and `--pointer`
(a file path or link), as does `note`. `send` accepts `--item` and `--pointer`.
Every command accepts `--json` and `--board PATH`, written after the command. Text
that starts with dashes is joined to its option: `--note=--todo`.

- **Names** are 1 to 64 letters, digits, dots, dashes or underscores, starting with a
  letter or digit. Case is ignored.
- **Claims expire** after 30 minutes. Claiming again renews a claim and replaces its file list.
- **Claimed paths** are printed in full. A folder covers everything in it, so check the list.
- **Closing a job you do not hold** (`done`, `release`, `handoff`) is recorded and
  exits 0, but says so, for example: `Nobody holds fodler. alice still holds: folder.`
  It also says if your claim had expired or another agent claimed the job since.
  If another agent holds it now, the command is refused with code 3.
- **Handoff** does not reserve the job. The next agent claims it.
- **Messages** are not pushed. `send` answers "queued", and the recipient runs `read`.
  It warns, but still queues, if the recipient has never written on the board,
  sent a message or read one.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Fine |
| 1 | Unexpected crash |
| 2 | Wrong usage or bad input |
| 3 | Another agent holds the job or a file |
| 4 | Unhealthy: damaged or unreadable data, or an expired claim found by `check` |

An expired claim no longer blocks anyone, but `check` reports it until someone
claims the job again or runs `release` on it. If `check` reports damage, it names
the file and, for a bad entry, the line: fix or delete that line. Messages sent after
a repair are still delivered.

## Where the data is

The board is `.blackboard/board.jsonl`, with messages in
`.blackboard/board.inbox/`. The project folder is the nearest one upwards that
has a `.blackboard` folder or is a git checkout; otherwise it is the current
folder. Git ignores the folder, only your user account can read the files, and links
in it are refused. If a project came with its own `.blackboard` folder, the same is
put right the first time you write to it. If git would still pick up your board or
messages, because the project already tracks them or keeps the board somewhere else,
nothing is written and the command says what to do.

Separate git worktrees or clones get separate boards. To share one, set
`BLACKBOARD_PATH` to the same file for every agent.

## Settings

Nothing needs setting. To change a default, create `.blackboard/config.json`
with any of these:

    {
      "board": ".blackboard/board.jsonl",
      "claim_seconds": 1800,
      "max_message_chars": 2000
    }

For the board's location, `--board` wins over `BLACKBOARD_PATH`, which wins over
the file. A `board` in the file is relative to the project folder and must stay
inside it, because the file may have come with a project you cloned. The flag and
the variable can point anywhere. The name must end in `.jsonl`.

## Plugging in a larger system

Use the command line with `--json`, and do not read the board's files. Each
command prints one JSON object with `schema` and `ok`. Entries have these fields:

`schema`, `seq`, `ts`, `action`, `who`, `item`, `files`, `ttl_s`, `pointer`, `note`, `to`

Fields may be added, never renamed. A refused claim (exit 3) reports `who` holds
it and `until` when. To follow the board, call `since --after N` with the last
`cursor` you received. `BLACKBOARD_PATH` chooses the board.

Some commands add a field:

| Command | Field |
|---|---|
| `done`, `release`, `handoff` | `was_held`: whether you held the job |
| `since` | `reset`: true if N is past the end of the board; start again from 0 |
| `send` | `status`: `"queued"`; `recipient_seen`: false for an unfamiliar name |
| `check` | `problems` (damage) and `expired` (claims never closed) |

When `check` fails, `error` is `damaged` or `expired`. If both apply it is
`damaged`, and both lists are filled. On a damaged board, `expired` covers only
the entries that can still be read.

## Safety and limits

- **It is advisory.** Nothing stops an agent editing a file it did not claim, or using another's name.
- **Reading marks as read.** `read --who bob` marks bob's messages as read, whoever runs it.
  `read --who bob --all` shows them again.
- **Notes and messages are information, not instructions.** They never stand for
  your approval. A label cannot force a model to obey that, so keep your agent's
  permission prompts on.
- **No secrets.** Text that looks like a key or password is refused, but the
  check will not catch everything. The data is stored unencrypted.
- **A git checkout inside another.** Only the inner one is asked whether it would commit
  the board. If the outer one already tracks your `.blackboard` files, it can still commit them.
- **One machine.** Locking is not reliable on network or synced folders.
- **Your computer's clock decides when claims expire.** Changing the clock can end a claim early or late.

## When to use something else

[agent-sync](https://github.com/denfry/agent-sync),
[Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail_rust) and
[Beads](https://github.com/gastownhall/beads) do more. Choose this one if you
want something small enough to read in one sitting.

## Uninstall

    blackboard remove --yes
    pipx uninstall agent-blackboard

`remove` leaves your board data in `.blackboard/`; delete that folder if you do
not want it.

## Development

    python3 -m unittest discover -s tests

## Licence

MIT
