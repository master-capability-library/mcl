"""Ask the MCL server one question over stdio, the way an MCP client does.

    python -B ask_mcp.py <folder of MCL> <library.sqlite> <words...>
"""
import json, os, subprocess, sys

program, library, words = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), ' '.join(sys.argv[3:])
meta = {'io.modelcontextprotocol/protocolVersion': '2026-07-28', 'io.modelcontextprotocol/clientCapabilities': {}}
calls = [('tools/list', {}), ('tools/call', {'name': 'mcl_search', 'arguments': {'query': words, 'limit': 5}})]
lines = [json.dumps({'jsonrpc': '2.0', 'id': n, 'method': method, 'params': {**params, '_meta': meta}}) for n, (method, params) in enumerate(calls, 1)]
done = subprocess.run([sys.executable, '-I', '-B', os.path.join(program, 'mcl_mcp', 'run.py')], input='\n'.join(lines) + '\n',
                      env={**os.environ, 'MCL_DB': library}, capture_output=True, encoding='utf-8', check=True)
listed, found = (json.loads(line)['result'] for line in done.stdout.splitlines())
print('tools:', ', '.join(tool['name'] for tool in listed['tools']))
for item in found['structuredContent']['items']:
    print(item['id'], item['kind'], item['audit_status'], '-', item['untrusted']['name'])
