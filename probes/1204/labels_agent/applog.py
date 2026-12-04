import json, pathlib, re
FULL_CODE = r"```python\n(.*?)```"
PARTIAL_CODE = r".*```python\n(.*)"
def extract_code(text):
    m = re.search(FULL_CODE, text, flags=re.DOTALL)
    if m: return m.group(1).strip()
    m = re.match(PARTIAL_CODE, text, flags=re.DOTALL)
    if m: return m.group(1).strip()
    return ""
def events(logs, run):
    return [json.loads(l) for l in open(pathlib.Path(logs)/f'run_{run}.jsonl')]
def steps(logs, run):
    """list of (code, output, line_of_execute) for executed steps"""
    ev = events(logs, run); out=[]; pending=None
    for i,e in enumerate(ev,1):
        if e['event']=='bridge' and e.get('call')=='execute':
            pending=(e['code'], i)
        elif e['event']=='env' and pending:
            c=e['message']['content']
            o=c[len("Output:\n```\n"):] if c.startswith("Output:\n```\n") else c
            o=o.rsplit("```",1)[0]
            out.append((pending[0], o, pending[1])); pending=None
    return out
def results(logs):
    return {json.loads(l)['run']: json.loads(l) for l in open(pathlib.Path(logs)/'results.jsonl')}
