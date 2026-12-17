"""Enterprise assistant in ~25 lines: documents + memory + data health + automatic modelling + code lookup.

Run:  PYTHONPATH=src python examples/projects/enterprise_assistant.py [WORKDIR]
Needs: the 'ml' extra for the AUTOML step (everything else is core, offline, no model download).
"""
import csv, random, sys, tempfile
from pathlib import Path
from alfarouqai import Client, ask

work = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
docs = work / 'docs'; docs.mkdir(parents=True, exist_ok=True)
(docs / 'refunds.md').write_text('Customers may request a refund within 30 days of purchase. Refunds go to the original payment method.\n')
(docs / 'leave.txt').write_text('يحق لكل موظف ثلاثون يوما إجازة سنوية مدفوعة. تُقدَّم الطلبات قبل أسبوعين.\n')
ai = Client()

# 1. ask your documents (cited, extractive)
r = ask(docs, 'How long do customers have to request a refund?').data
print('ANSWER:', r['answer'], '| source:', r['evidence'][0]['source'])

# 2. remember what the user prefers, recall by relevance and recency
mem = str(work / 'memory.db')
ai.run('memory.add', text='User wants monthly reports as Excel', store=mem, tags=['prefs'])
print('MEMORY:', ai.run('memory.recall', query='monthly reports', store=mem).data['rows'][0]['text'])

# 3. check that this month's data still looks like last month's
rng = random.Random(1)
for name, mu in (('last.csv', 0.0), ('this.csv', 1.2)):
    with (work / name).open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['basket', 'segment'])
        for _ in range(500):
            w.writerow([round(rng.gauss(mu, 1), 4), rng.choice(['a', 'b'])])
d = ai.run('data.drift', reference=str(work / 'last.csv'), current=str(work / 'this.csv')).data
print('DRIFT:', d['overall'], [(x['column'], x['status']) for x in d['rows']])

# 4. let the library pick a model for a labelled table
with (work / 'churn.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['tenure', 'tickets', 'churn'])
    for _ in range(300):
        t, k = rng.uniform(0, 60), rng.randint(0, 8)
        w.writerow([round(t, 2), k, 'yes' if k > 4 or t < 6 else 'no'])
a = ai.run('ml.automl', data=str(work / 'churn.csv'), target='churn', problem='classification', folds=3).data
print('AUTOML:', a['best'], 'f1=%.3f' % a['leaderboard'][0]['f1_macro'], 'baseline=%.3f' % next(x for x in a['leaderboard'] if x['model'] == a['baseline'])['f1_macro'])

# 5. find where something lives in the codebase
c = ai.run('code.search', path=str(Path(__file__).resolve().parents[2] / 'src'), query='sentence segmentation', k=1).data['rows'][0]
print('CODE:', c['name'], c['file'], c['line'])
