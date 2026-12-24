#!/bin/sh
# Two agents, "alice" and "bob", sharing a temporary board.
# This starts no AI agents and leaves your project alone.
set -eu

demo=$(mktemp -d)
trap 'rm -rf "$demo"' EXIT
cd "$demo"
export BLACKBOARD_PATH="$demo/board.jsonl"

run() {
    printf '\n$ blackboard %s\n' "$*"
    status=0
    blackboard "$@" || status=$?
    [ "$status" -eq 0 ] || echo "(exit code $status)"
}

run claim --who alice --item parser --file src/parser.py
run claim --who bob --item speed-up --file src/parser.py
run claim --who bob --item docs --file README.md
run handoff --who alice --item parser --to bob --note "Parser works. Tests are left."
run send --who alice --to bob --note "The parser is yours."
run read --who bob
run claim --who bob --item parser --file src/parser.py
run done --who bob --item parser
run done --who bob --item docs
run check
