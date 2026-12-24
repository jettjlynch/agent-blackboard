# Changelog

## 0.1.0 (not yet released)

First version.

- Board: `claim`, `release`, `done`, `note`, `handoff`, `status`, `since`, `check`, `version`.
- Inbox: `send`, `read`.
- Project setup: `init` and `remove`, which list their changes until given `--yes`.
- `--json` on every command, and fixed exit codes.
- Plain warnings: closing a job you do not hold, sending to an unfamiliar name,
  reading past the end of the board and mistyped options are all named.
- `claim` lists the full paths it locked.
- `check` says whether the trouble is damage or expired claims.
- Data is private to your user account. Links are refused, and a cloned project
  cannot choose a board or an instruction file outside itself.
- A write that fails part way, as on a full disk, is undone.
- Nothing is written where git would commit it.
