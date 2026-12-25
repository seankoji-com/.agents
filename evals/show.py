#!/usr/bin/env python3
"""Print what an agent did in one run: python3 evals/show.py OUT/ARM/CASE/REP [CHARS]

The `folder` in results.jsonl works too: OUT/run-<hash>."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run

named, width = pathlib.Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 300
folder = named if (named / 'stream.jsonl').is_file() else named.parents[2] / run.folder_name(*named.parts[-3:])
record = run.parse((folder / 'stream.jsonl').read_text())
print('folder', folder / 'world/repo')
print('model', record['init'].get('model'), '| login', record['init'].get('apiKeySource'),
      '| servers', [(s['name'], s['status']) for s in record['init'].get('mcp_servers', [])])
for call in record['calls']:
    print('>', run.call_text(call)[:width])
    print('   ', ('ERROR ' if call['error'] else '') + call['result'][:width].replace('\n', '\n    '))
print('\nFINAL\n' + ((record['final'] or {}).get('result') or '(none)'))
