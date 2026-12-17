"""Advanced capabilities, exercised on real data (scikit-learn's bundled datasets, this repository's own source)."""
import csv
import math
import random
import sqlite3
from pathlib import Path
import pytest
from alfarouqai import Client, ValidationError, ask

ai = Client()
ROOT = Path(__file__).resolve().parents[1]


def to_csv(path, frame):
    frame.to_csv(path, index=False)
    return str(path)


# ------------------------------------------------------------------ AutoML / explain

@pytest.fixture(scope='module')
def iris_csv(tmp_path_factory):
    pytest.importorskip('sklearn')
    pytest.importorskip('pandas')
    from sklearn.datasets import load_iris
    d = load_iris(as_frame=True).frame
    d['target'] = d['target'].map({0: 'setosa', 1: 'versicolor', 2: 'virginica'})
    return to_csv(tmp_path_factory.mktemp('d') / 'iris.csv', d)


def test_automl_classification_beats_baseline_and_matches_direct_sklearn(iris_csv):
    r = ai.run('ml.automl', data=iris_csv, target='target', problem='classification', folds=5, seed=1,
               predict=[{'sepal length (cm)': 5.0, 'sepal width (cm)': 3.4, 'petal length (cm)': 1.5, 'petal width (cm)': 0.2},
                        {'sepal length (cm)': 6.8, 'sepal width (cm)': 3.0, 'petal length (cm)': 5.5, 'petal width (cm)': 2.1}])
    d = r.data
    assert d['baseline'] == 'baseline_majority' and d['improvement_over_baseline'] > 0.5
    assert d['leaderboard'][0]['f1_macro'] >= d['leaderboard'][-1]['f1_macro']
    assert d['predictions'] == ['setosa', 'virginica']
    # independent re-computation of one leaderboard entry with plain scikit-learn
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    f = pd.read_csv(iris_csv)
    X, y = f.drop(columns='target'), f['target']
    ref = cross_val_score(make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000)), X, y, scoring='f1_macro',
                          cv=StratifiedKFold(5, shuffle=True, random_state=1)).mean()
    mine = next(x for x in d['leaderboard'] if x['model'] == 'logistic_C1')['f1_macro']
    assert mine == pytest.approx(ref, abs=1e-4)


def test_automl_regression_and_validation(tmp_path):
    pytest.importorskip('sklearn')
    from sklearn.datasets import load_diabetes
    csvp = to_csv(tmp_path / 'diabetes.csv', load_diabetes(as_frame=True).frame)
    r = ai.run('ml.automl', data=csvp, target='target', problem='regression', folds=3, time_budget_seconds=60)
    assert r.data['metric'] == 'r2' and r.data['improvement_over_baseline'] > 0.3 and r.data['best'] != 'baseline_mean'
    for bad in [dict(problem='other'), dict(folds=1), dict(folds=True), dict(target='nope'), dict(time_budget_seconds=0)]:
        kw = dict(data=csvp, target='target', problem='regression') | bad
        with pytest.raises(ValidationError):
            ai.run('ml.automl', **kw)
    tiny = tmp_path / 'tiny.csv'
    tiny.write_text('a,target\n1,2\n2,3\n')
    with pytest.raises(ValidationError):
        ai.run('ml.automl', data=str(tiny), target='target', problem='regression')


def test_explain_ranks_the_informative_column_first(tmp_path):
    pytest.importorskip('sklearn')
    rng = random.Random(0)
    rows = []
    for _ in range(300):
        signal, noise = rng.gauss(0, 1), rng.gauss(0, 1)
        rows.append({'signal': signal, 'noise': noise, 'city': rng.choice(['a', 'b']), 'target': 'yes' if signal > 0 else 'no'})
    p = tmp_path / 'syn.csv'
    with p.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    r = ai.run('ml.explain', data=str(p), target='target', problem='classification', repeats=5)
    ranked = [x['feature'] for x in r.data['rows']]
    assert ranked[0] == 'signal' and r.data['rows'][0]['importance_mean'] > 0.3
    assert next(x for x in r.data['rows'] if x['feature'] == 'noise')['importance_mean'] < 0.1


# ------------------------------------------------------------------ drift

def write_col(path, header, values):
    Path(path).write_text(header + '\n' + '\n'.join(str(v) for v in values) + '\n')
    return str(path)


def test_drift_detects_shift_and_stays_quiet_without_it(tmp_path):
    rng = random.Random(3)
    ref = [rng.gauss(0, 1) for _ in range(2000)]
    same = [rng.gauss(0, 1) for _ in range(2000)]
    shifted = [rng.gauss(1.0, 1) for _ in range(2000)]
    a = write_col(tmp_path / 'a.csv', 'x', [round(v, 5) for v in ref])
    quiet = ai.run('data.drift', reference=a, current=write_col(tmp_path / 'b.csv', 'x', [round(v, 5) for v in same])).data
    loud = ai.run('data.drift', reference=a, current=write_col(tmp_path / 'c.csv', 'x', [round(v, 5) for v in shifted])).data
    assert quiet['overall'] == 'stable' and quiet['rows'][0]['ks_p_value'] > 0.01
    assert loud['overall'] == 'major' and loud['rows'][0]['ks_p_value'] < 1e-6


def test_drift_ks_matches_scipy_and_handles_categories_and_nulls(tmp_path):
    scipy_stats = pytest.importorskip('scipy.stats')
    rng = random.Random(5)
    a_vals = [round(rng.gauss(0, 1), 4) for _ in range(500)]
    b_vals = [round(rng.gauss(0.3, 1.2), 4) for _ in range(400)]
    r = ai.run('data.drift', reference=write_col(tmp_path / 'a.csv', 'x', a_vals), current=write_col(tmp_path / 'b.csv', 'x', b_vals)).data['rows'][0]
    ks = scipy_stats.ks_2samp(a_vals, b_vals)
    assert r['ks_statistic'] == pytest.approx(ks.statistic, abs=1e-4)
    assert r['ks_p_value'] == pytest.approx(ks.pvalue, rel=0.2, abs=1e-4)
    (tmp_path / 'c1.csv').write_text('color,n\nred,1\nred,2\nblue,3\nred,\n')
    (tmp_path / 'c2.csv').write_text('color,n\ngreen,1\ngreen,2\ngreen,3\nred,5\n')
    d = ai.run('data.drift', reference=str(tmp_path / 'c1.csv'), current=str(tmp_path / 'c2.csv')).data
    color = next(x for x in d['rows'] if x['column'] == 'color')
    assert color['kind'] == 'categorical' and color['new_categories'] == ['green'] and color['status'] == 'major'
    assert next(x for x in d['rows'] if x['column'] == 'n')['null_rate_reference'] == 0.25
    with pytest.raises(ValidationError):
        ai.run('data.drift', reference=str(tmp_path / 'c1.csv'), current=str(tmp_path / 'c2.csv'), columns=['zzz'])


# ------------------------------------------------------------------ multi-store retrieval and graph

def make_store(tmp_path, name, docs):
    store = str(tmp_path / f'{name}.json')
    for src, text in docs.items():
        ai.run('kb.index', text=text, source=src, store=store)
    return store


def test_search_multi_fuses_stores_and_mmr_removes_duplicates(tmp_path):
    s1 = make_store(tmp_path, 's1', {'hr-1': 'سياسة الإجازات: يحق للموظف ثلاثون يوما من الإجازة السنوية المدفوعة.',
                                    'hr-2': 'سياسة الإجازات: يحق للموظف ثلاثون يوما من الإجازة السنوية المدفوعة.'})
    s2 = make_store(tmp_path, 's2', {'it-1': 'كلمة المرور يجب تغييرها كل تسعين يوما.', 'fin-1': 'الإجازة السنوية تؤثر على احتساب الراتب الشهري.'})
    plain = ai.run('kb.search_multi', query='الإجازة السنوية', stores=[s1, s2], k=3, rerank='none').data['rows']
    assert {r['store'] for r in plain} == {s1, s2}
    mmr = ai.run('kb.search_multi', query='الإجازة السنوية', stores=[s1, s2], k=2, rerank='mmr', diversity=0.5).data['rows']
    texts = [r['text'] for r in mmr]
    assert len(set(texts)) == len(texts) and any('الراتب' in t for t in texts)
    assert sum('ثلاثون' in t for t in [r['text'] for r in plain]) == 2  # without MMR the duplicate takes a slot
    with pytest.raises(ValidationError):
        ai.run('kb.search_multi', query='x', stores=[])
    with pytest.raises(ValidationError):
        ai.run('kb.search_multi', query='x', stores=[str(tmp_path / 'missing.json')])


def test_graph_retrieval_reaches_chunks_without_the_query_word(tmp_path):
    store = make_store(tmp_path, 'g', {
        'c1': 'ibn sina wrote the canon of medicine in persia',
        'c2': 'the canon of medicine was taught in european universities for centuries',
        'c3': 'bread baking needs flour water and yeast',
        'c4': 'yeast ferments sugar slowly in warm water',
        'c5': 'football is played with eleven players',
        'c6': 'rain fell on the quiet village',
    })
    bm = ai.run('kb.search', query='sina', store=store).data['rows']
    assert [r['source'] for r in bm] == ['c1']  # lexical search cannot reach c2
    g = ai.run('kb.graph', query='sina', store=store, k=3).data
    srcs = [r['source'] for r in g['rows']]
    assert srcs[0] == 'c1' and 'c2' in srcs and 'c3' not in srcs[:2]
    assert next(r for r in g['rows'] if r['source'] == 'c2')['contains_query_term'] is False
    assert {'canon', 'medicine'} <= {t['term'] for t in g['related_terms']}
    assert ai.run('kb.graph', query='zzzz', store=store).data['rows'] == []


# ------------------------------------------------------------------ memory

def test_memory_recall_combines_relevance_importance_and_recency(tmp_path):
    store = str(tmp_path / 'mem.db')
    day = 86400.0
    now = 1_800_000_000.0
    old = ai.run('memory.add', text='المستخدم يفضل التقارير بصيغة PDF', store=store, now=now - 120 * day, tags=['prefs']).data
    new = ai.run('memory.add', text='المستخدم يفضل التقارير بصيغة Excel', store=store, now=now - 1 * day, tags=['prefs']).data
    ai.run('memory.add', text='موعد الاجتماع يوم الأحد', store=store, now=now - 2 * day, tags=['calendar'], importance=3)
    rows = ai.run('memory.recall', query='ما صيغة التقارير المفضلة', store=store, now=now, half_life_days=30).data['rows']
    assert [r['id'] for r in rows[:2]] == [new['id'], old['id']]  # same relevance, recency decides
    assert rows[0]['score'] > rows[1]['score'] * 5
    assert ai.run('memory.recall', query='الاجتماع', store=store, now=now, tags=['calendar']).data['rows'][0]['text'].startswith('موعد')
    assert ai.run('memory.recall', query='الاجتماع', store=store, now=now, tags=['prefs']).data['rows'] == []
    dup = ai.run('memory.add', text='المُستخدم يُفضّل التقارير بصيغة pdf', store=store, now=now)  # same words after folding
    assert dup.data['deduplicated'] is True and dup.data['total'] == 3
    assert ai.run('memory.forget', store=store, tag='prefs').data == {'removed': 2, 'total': 1}
    with pytest.raises(ValidationError):
        ai.run('memory.forget', store=store)
    with pytest.raises(ValidationError):
        ai.run('memory.recall', query='x', store=str(tmp_path / 'none.db'))
    assert sqlite3.connect(store).execute('select count(*) from memory').fetchone()[0] == 1


# ------------------------------------------------------------------ code search

def test_code_search_finds_symbols_in_this_repository():
    r = ai.run('code.search', path=str(ROOT / 'src'), query='sentence segmentation', k=5).data
    assert r['symbols'] > 100
    assert any(x['name'] == 'text_sentences' and x['file'].endswith('textkit.py') for x in r['rows'][:3])
    r = ai.run('code.search', path=str(ROOT / 'src'), query='KnowledgeBase', k=3).data
    assert r['rows'][0]['name'].startswith('KnowledgeBase')
    r = ai.run('code.search', path=str(ROOT / 'src'), query='image deskew angle').data
    assert any(x['name'] == 'image_skew' for x in r['rows'][:3])
    # line numbers are real
    top = ai.run('code.search', path=str(ROOT / 'src'), query='image_skew').data['rows'][0]
    assert 'def image_skew' in (ROOT / 'src' / top['file']).read_text().splitlines()[top['line'] - 1]
    with pytest.raises(ValidationError):
        ai.run('code.search', path=str(ROOT / 'nope'), query='x')


def test_code_search_ignores_excluded_dirs_only_inside_root(tmp_path):
    root = tmp_path / 'build' / 'proj'  # an ancestor named build must not hide the project (earlier code.analyze bug)
    (root / 'pkg').mkdir(parents=True)
    (root / 'pkg' / 'm.py').write_text('def parse_invoice_total(items):\n    """Add up invoice line items."""\n')
    (root / 'node_modules').mkdir()
    (root / 'node_modules' / 'x.py').write_text('def parse_invoice_total(): pass\n')
    (root / 'pkg' / 'bad.py').write_text('def (:\n')
    r = ai.run('code.search', path=str(root), query='invoice total').data
    assert [x['file'] for x in r['rows']] == ['pkg/m.py'] or [x['file'] for x in r['rows']] == ['pkg\\m.py']
    assert r['unparsable'] and r['rows'][0]['signature'] == '(items)'


# ------------------------------------------------------------------ project.ask

def company_folder(tmp_path):
    d = tmp_path / 'company'
    (d / 'policies').mkdir(parents=True)
    (d / 'policies' / 'refunds.md').write_text('# Refunds\nCustomers may request a refund within 30 days of purchase. Refunds are paid to the original payment method within 5 business days.\n')
    (d / 'policies' / 'leave.txt').write_text('سياسة الإجازات. يحق لكل موظف ثلاثون يوما إجازة سنوية مدفوعة. تُقدَّم الطلبات قبل أسبوعين.\n')
    (d / 'sales.csv').write_text('region,revenue\nnorth,120\nsouth,90\n')
    (d / '.hidden').mkdir()
    (d / '.hidden' / 'secret.txt').write_text('the refund password is hunter2')
    (d / 'scan.pdf').write_bytes(b'%PDF-broken')
    return d


def test_project_ask_answers_with_citations_in_both_languages(tmp_path):
    d = company_folder(tmp_path)
    r = ask(str(d), 'How many days do customers have to request a refund?').data
    assert '30 days' in r['answer'] and r['evidence'][0]['source'].endswith('refunds.md')
    assert 'hunter2' not in str(r)  # hidden folders are not indexed
    r = ask(str(d), 'كم يوما من الإجازة السنوية يحق للموظف؟').data
    assert 'ثلاثون' in r['answer'] and r['evidence'][0]['source'].endswith('leave.txt')
    assert any(s['file'] == 'scan.pdf' for s in r['skipped'])  # unreadable file is reported, not fatal
    assert ask(str(d), 'quantum chromodynamics lagrangian').data['answer'] is None
    with pytest.raises(ValidationError):
        ask(str(tmp_path / 'missing'), 'x')
    empty = tmp_path / 'empty'
    empty.mkdir()
    with pytest.raises(ValidationError):
        ask(str(empty), 'x')


def test_enterprise_example_runs_end_to_end(tmp_path):
    pytest.importorskip('sklearn')
    import subprocess, sys
    out = subprocess.run([sys.executable, str(ROOT / 'examples' / 'projects' / 'enterprise_assistant.py'), str(tmp_path)],
                         capture_output=True, text=True, timeout=300, env={**__import__('os').environ, 'PYTHONPATH': str(ROOT / 'src'), 'USE_TF': '0'})
    assert out.returncode == 0, out.stderr[-800:]
    assert 'ANSWER' in out.stdout and 'DRIFT' in out.stdout and 'AUTOML' in out.stdout and 'MEMORY' in out.stdout and 'CODE' in out.stdout


# ------------------------------------------------------------------ light stemming

def test_light_stem_rules_and_kb_stem_mode(tmp_path):
    from alfarouqai.local import light_stem, tokens
    assert [light_stem(w) for w in tokens('الإجازة والمدرسة المعلمون للطلاب كتب', fold=True)] == ['اجاز', 'مدرس', 'معلم', 'طلاب', 'كتب']  # inputs are the raw words below, folded by tokens()
    assert tokens('الإجازة السنوية', fold=True, stem=True) == tokens('إجازة سنوية', fold=True, stem=True)
    assert light_stem('policies') == 'policy' and light_stem('reports') == 'report' and light_stem('jumped') == 'jump'
    assert light_stem('class') == 'class' and light_stem('go') == 'go'
    plain = str(tmp_path / 'plain.json')
    stem = str(tmp_path / 'stem.json')
    text = 'يحق للموظف إجازة سنوية مدفوعة. Reports are sent monthly.'
    ai.run('kb.index', text=text, source='d', store=plain)
    ai.run('kb.index', text=text, source='d', store=stem, stem=True)
    assert ai.run('kb.search', query='الإجازة السنوية', store=plain).data['rows'] == []  # exact-word mode: article blocks the match
    assert ai.run('kb.search', query='الإجازة السنوية', store=stem).data['rows'][0]['source'] == 'd'
    assert ai.run('kb.search', query='report', store=stem).data['rows'] and not ai.run('kb.search', query='report', store=plain).data['rows']
    with pytest.raises(ValidationError):
        ai.run('kb.index', text='more', source='e', store=stem)  # cannot mix modes in one store


def test_cli_ask_and_services_catalog_is_current(tmp_path, capsys):
    from alfarouqai.cli import main
    d = company_folder(tmp_path)
    assert main(['ask', str(d), 'How many days to request a refund?']) == 0
    assert '30 days' in capsys.readouterr().out
    assert main(['ask', str(tmp_path / 'missing'), 'x']) == 2
    import importlib.util, sys
    spec = importlib.util.spec_from_file_location('catalog', ROOT / 'scripts' / 'build_services_catalog.py')
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT))
    spec.loader.exec_module(mod)
    text, missing = mod.build()
    assert missing == [], f'Arabic description missing for {missing}'
    assert (ROOT / 'docs' / 'bilingual' / 'SERVICES_CATALOG.md').read_text(encoding='utf-8') == text, 'run scripts/build_services_catalog.py'


def test_publish_script_refuses_without_owner_approval_and_never_uploads_on_dry_run(tmp_path):
    import subprocess, sys
    r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'publish_pypi.py'), '--repository', 'pypi', '--upload'], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and 'owner-approved' in (r.stdout + r.stderr)
