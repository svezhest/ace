"""BR9: каждый отказ bash/edit из описей (кроме BR1–BR8) и следующий ход модели. Запуск из корня nrhsi:
python3 probes/1201/refusals.py writer > out.txt; python3 probes/1201/refusals.py reviewer > out.txt"""
import glob, json, re, sys

WRITER = {'T4': r"^Error: unknown tool", 'B7': r"did not end within", 'N8': r"macOS/BSD utilities",
          'D5': r"unbalanced quotes", 'D12': r"here-document delimiter",
          'D16': r"the directory is read-only and nothing can be written", 'D24': r"is not allowed\. Allowed programs",
          'D32': r"diff can only compare", 'E7': r"must all be strings", 'E8': r"is not a file in src/",
          'E9': r"is the connection to the benchmark", 'E11': r"are the same, so there is nothing",
          'E15': r"Even its beginning does not occur", 'E16': r"characters match the file at line",
          'E18': r"would not parse as Python"}
REVIEWER = {'R7': r"^Error: unknown tool", 'R13': r"is not allowed\. Allowed programs", 'R14': r"sed -i is not allowed",
            'R15': r"only scratch/ can be written", 'R16': r"^Error: unbalanced quotes", 'R17': r"unbalanced \$\(\(",
            'R18': r"here-document delimiter", 'R75': r"macOS/BSD utilities", 'R111': r"is in scratch/ \(written",
            'R117': r"^Not finished yet: a report call"}


def files(role):
    if role == 'writer':
        return [f for f in sorted(glob.glob('runs/evw_1113/logs/*.jsonl'))
                if any(f'_{t}_' in f for t in ('q9c', 'q9h', 'h9t', 'h9n', 'p27h'))]
    return sorted(glob.glob('runs/res_1124/rv[2-5]*/9b/logs/*.jsonl'))


def main(role):
    pats = WRITER if role == 'writer' else REVIEWER
    for f in files(role):
        T = [r for r in (json.loads(l) for l in open(f)) if r.get('type') == 'turn']
        for j, t in enumerate(T):
            for k, res in enumerate(t.get('results') or []):
                sh = res.get('shown') or ''
                if sh == '(= output_head)' and res.get('output_head'):
                    sh = res['output_head']
                for code, p in pats.items():
                    if not re.search(p, sh):
                        continue
                    call = res.get('arguments') or (t['tool_calls'][k].get('arguments') if k < len(t.get('tool_calls') or []) else '')
                    print(f"#### {code} {f} turn {t.get('i')}")
                    print("CALL:", str(call)[:300].replace('\n', '\\n'))
                    print("REFUSAL:", sh[:250].replace('\n', '\\n'))
                    nxt = T[j + 1] if j + 1 < len(T) else None
                    if nxt:
                        print("NEXT TEXT:", ((nxt.get('content') or '') + ' | R: ' + (nxt.get('reasoning') or '')[-400:])[:600].replace('\n', ' '))
                        for c in (nxt.get('tool_calls') or [])[:2]:
                            a = c.get('arguments') if 'arguments' in c else c.get('function', {}).get('arguments', '')
                            print("NEXT CALL:", c.get('name') or c.get('function', {}).get('name'), str(a)[:300].replace('\n', '\\n'))
                    print()


if __name__ == '__main__':
    main(sys.argv[1])
