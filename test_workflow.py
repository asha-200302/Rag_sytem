import json, urllib.request

data = json.dumps({"query": "what is abstraction", "workflow_type": "General RAG workflow"}).encode('utf-8')
req = urllib.request.Request('http://127.0.0.1:5000/workflow', data=data, headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(req, timeout=15) as resp:
    print(resp.getcode())
    body = resp.read().decode('utf-8')
    try:
        parsed = json.loads(body)
        print(json.dumps(parsed, indent=2)[:4000])
    except Exception:
        print(body)
