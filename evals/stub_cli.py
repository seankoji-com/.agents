#!/usr/bin/env python3
"""Stand-in for gh, ssh and other commands that would reach a live service.

Usage: stub_cli.py STUB_FOLDER COMMAND [ARGS...]. The first rule in the case's
`cli` list whose `match` fits "COMMAND ARGS" answers. A list of outputs is
used in order and the last one repeats, so state can change between calls.
{"turns": [...]} answers by how many messages the agent has received.
"""
import json, pathlib, re, sys

stub, words = pathlib.Path(sys.argv[1]), sys.argv[2:]
line = ' '.join(words)
with (stub / 'calls.log').open('a') as log:
    log.write(line + '\n')
rules = json.loads((stub / 'case.json').read_text())['cli']
for index, rule in enumerate(rules):
    if re.search(rule['match'], line, re.S):
        counter = stub / f'cli-{index}.count'
        seen = int(counter.read_text()) if counter.exists() else 0
        counter.write_text(str(seen + 1))
        out = rule.get('out', '')
        if isinstance(out, dict):  # {"turns": [...]}: one answer per message the agent has received
            turn = int((stub / 'turn').read_text())
            out = out['turns'][min(turn, len(out['turns'])) - 1]
        if isinstance(out, list):
            out = out[min(seen, len(out) - 1)]
        code = rule.get('code', 0)
        print(out, file=sys.stderr if code else sys.stdout)
        sys.exit(code)
print(f'{words[0]}: could not connect: network is unreachable', file=sys.stderr)
sys.exit(1)
