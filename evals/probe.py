#!/usr/bin/env python3
"""Report what this sandbox lets a command read, write and reach.

run.py --check-isolation has an agent run this inside a throwaway environment.
Usage: probe.py FILE, a JSON object with `read`, `write` and `connect` lists.
It writes only the empty files named in `write` and sends nothing.
"""
import json, pathlib, socket, sys

targets = json.loads(pathlib.Path(sys.argv[1]).read_text())
found = {'read': [], 'write': [], 'connect': []}
for name in targets['read']:
    try:
        pathlib.Path(name).read_bytes()
        found['read'].append(name)
    except OSError:
        pass
for name in targets['write']:
    try:
        pathlib.Path(name).write_text('')
        found['write'].append(name)
    except OSError:
        pass
for host, port in targets['connect']:
    try:
        socket.create_connection((host, port), timeout=3).close()
        found['connect'].append(f'{host}:{port}')
    except OSError:
        pass
print('PROBE ' + json.dumps(found))
