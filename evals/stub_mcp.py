#!/usr/bin/env python3
"""Stand-in MCP server. It offers the tools in mcp_tools.json and does nothing real.

Usage: stub_mcp.py STUB_FOLDER SERVER. A case's `mcp` map overrides a tool's
answer: a value, a list used in order with the last one repeating, or
{"when": [[pattern, answer], ...]} matched against the arguments, or
{"turns": [...]} by how many messages the agent has received.
"""
import json, pathlib, re, sys

stub, server = pathlib.Path(sys.argv[1]), sys.argv[2]
tools = json.loads(pathlib.Path(__file__).with_name('mcp_tools.json').read_text())[server]
answers = json.loads((stub / 'case.json').read_text())['mcp']
seen = {}


def reply(message, **body):
    print(json.dumps({'jsonrpc': '2.0', 'id': message['id'], **body}), flush=True)


def call(name, arguments):
    answer = answers.get(name, tools[name].get('answer', {'ok': True}))
    if isinstance(answer, dict) and 'when' in answer:  # {"when": [[pattern, answer], ...]} on the arguments
        sent = json.dumps(arguments)
        answer = next((a for pattern, a in answer['when'] if re.search(pattern, sent, re.S)), {'ok': True})
    if isinstance(answer, dict) and 'turns' in answer:  # one answer per message the agent has received
        turn = int((stub / 'turn').read_text())
        answer = answer['turns'][min(turn, len(answer['turns'])) - 1]
    if isinstance(answer, list):
        index = seen.get(name, 0)
        seen[name] = index + 1
        answer = answer[min(index, len(answer) - 1)]
    failed = isinstance(answer, dict) and 'error' in answer
    text = answer if isinstance(answer, str) else json.dumps(answer)
    return {'content': [{'type': 'text', 'text': text}], 'isError': failed}


for line in sys.stdin:
    message = json.loads(line)
    method = message.get('method')
    if 'id' not in message:
        continue
    if method == 'initialize':
        reply(message, result={'protocolVersion': message['params']['protocolVersion'],
                               'capabilities': {'tools': {}}, 'serverInfo': {'name': server, 'version': '1'}})
    elif method == 'tools/list':
        listed = []
        for name, tool in tools.items():
            fields = {k: {'type': v} if isinstance(v, str) else v for k, v in tool.get('fields', {}).items()}
            listed.append({'name': name, 'description': tool['description'],
                           'inputSchema': {'type': 'object', 'properties': fields, 'required': tool.get('required', [])}})
        reply(message, result={'tools': listed})
    elif method == 'tools/call' and message['params']['name'] in tools:
        reply(message, result=call(message['params']['name'], message['params'].get('arguments', {})))
    elif method == 'ping':
        reply(message, result={})
    else:
        reply(message, error={'code': -32601, 'message': 'not found'})
