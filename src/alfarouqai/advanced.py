# Copyright (c) 2026 Khalid Salman. SPDX-License-Identifier: Apache-2.0
"""Higher-level capabilities that combine the lower services (0.3.0a3).

* ml.automl / ml.explain        - model selection with cross-validation, permutation importance (needs 'ml')
* data.drift                    - PSI + two-sample KS drift report between two CSV files (pure Python)
* kb.search_multi               - multi-store hybrid retrieval: reciprocal-rank fusion + MMR re-ranking
* kb.graph                      - graph retrieval over a term co-occurrence graph (personalised PageRank)
* memory.add/recall/forget      - durable agent memory (SQLite) with BM25 relevance x importance x recency
* code.search                   - AST symbol index of a Python repository, ranked by BM25
* project.ask                   - one call: index a folder of documents and return cited, extractive answers

Everything is deterministic, offline and CPU-only. Nothing here generates text with a model; answers are
extractive and every claim in the results carries its source. See each handler's warnings for limits.
"""
from __future__ import annotations
import ast
import csv
import math
import re
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path
from .core import Result, ValidationError, Capability, input_file, require, MissingDependency, read_text_file, fingerprint
from .local import tokens

_SKIP_DIRS = {'.git', '.hg', '.svn', '.venv', 'venv', 'env', 'node_modules', 'build', 'dist', '__pycache__', '.pytest_cache', '.mypy_cache', '.tox', 'site-packages'}


def _pos_int(value, name, lo, hi):
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise ValidationError(f'{name} must be an integer in [{lo}, {hi}]')
    return value


def _bm25(docs, query, k1=1.5, b=0.75):
    """docs: list of token lists. Returns list of scores aligned with docs."""
    n = len(docs)
    if not n:
        return []
    avg = sum(len(d) for d in docs) / n or 1.0
    df = Counter()
    tfs = []
    for d in docs:
        c = Counter(d)
        tfs.append(c)
        df.update(c.keys())
    scores = [0.0] * n
    for t in set(query):
        if t not in df:
            continue
        idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
        for i, c in enumerate(tfs):
            f = c.get(t, 0)
            if f:
                scores[i] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(docs[i]) / avg))
    return scores


# --------------------------------------------------------------------------- AutoML

def _frame(data, target, config):
    pd = require('pandas', 'ml')
    p = input_file(data, config)
    try:
        frame = pd.read_csv(p, encoding='utf-8-sig')
    except Exception as exc:
        raise ValidationError(f'Cannot read CSV: {type(exc).__name__}') from exc
    if len(frame) > config.max_rows:
        raise ValidationError('CSV exceeds max_rows')
    if target not in frame.columns:
        raise ValidationError(f'target column {target!r} not found')
    frame = frame.dropna(subset=[target])
    if len(frame) < 20:
        raise ValidationError('At least 20 labelled rows are required')
    return pd, frame


def _preprocessor(X, pd):
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    numeric = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c]) and not pd.api.types.is_bool_dtype(X[c])]
    other = [c for c in X.columns if c not in numeric]
    for c in other:
        X[c] = X[c].astype(str).where(X[c].notna(), None)
    parts = []
    if numeric:
        parts.append(('num', Pipeline([('i', SimpleImputer(strategy='median')), ('s', StandardScaler())]), numeric))
    if other:
        parts.append(('cat', Pipeline([('i', SimpleImputer(strategy='most_frequent')), ('o', OneHotEncoder(handle_unknown='ignore'))]), other))
    return ColumnTransformer(parts), numeric


def _candidates(problem, seed):
    from sklearn.dummy import DummyClassifier, DummyRegressor
    from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
    def logistic(c):  # scikit-learn >=1.10 renames C to alpha=1/C (C removed in 1.14); support both
        return LogisticRegression(alpha=1.0 / c, max_iter=1000) if 'alpha' in LogisticRegression().get_params() else LogisticRegression(C=c, max_iter=1000)
    if problem == 'classification':
        return [
            ('baseline_majority', lambda: DummyClassifier(strategy='most_frequent')),
            ('logistic_C0.1', lambda: logistic(0.1)),
            ('logistic_C1', lambda: logistic(1.0)),
            ('logistic_C10', lambda: logistic(10.0)),
            ('decision_tree_d5', lambda: DecisionTreeClassifier(max_depth=5, random_state=seed)),
            ('knn_5', lambda: KNeighborsClassifier(5)),
            ('random_forest_100', lambda: RandomForestClassifier(100, random_state=seed, n_jobs=1)),
            ('random_forest_100_d8', lambda: RandomForestClassifier(100, max_depth=8, random_state=seed, n_jobs=1)),
            ('gradient_boosting_100', lambda: GradientBoostingClassifier(random_state=seed)),
        ]
    return [
        ('baseline_mean', lambda: DummyRegressor(strategy='mean')),
        ('ridge_a0.1', lambda: Ridge(alpha=0.1)),
        ('ridge_a1', lambda: Ridge(alpha=1.0)),
        ('ridge_a10', lambda: Ridge(alpha=10.0)),
        ('decision_tree_d5', lambda: DecisionTreeRegressor(max_depth=5, random_state=seed)),
        ('knn_5', lambda: KNeighborsRegressor(5)),
        ('random_forest_100', lambda: RandomForestRegressor(100, random_state=seed, n_jobs=1)),
        ('random_forest_100_d8', lambda: RandomForestRegressor(100, max_depth=8, random_state=seed, n_jobs=1)),
        ('gradient_boosting_100', lambda: GradientBoostingRegressor(random_state=seed)),
    ]


def ml_automl(*, data, target, problem, config, folds=5, seed=42, time_budget_seconds=60, predict=None):
    """Cross-validate a fixed family of models x settings, rank them, optionally refit the best and predict rows."""
    if problem not in ('classification', 'regression'):
        raise ValidationError('problem must explicitly be classification or regression')
    _pos_int(folds, 'folds', 2, 10)
    _pos_int(seed, 'seed', 0, 2**31 - 1)
    if isinstance(time_budget_seconds, bool) or not isinstance(time_budget_seconds, (int, float)) or not 1 <= time_budget_seconds <= 3600:
        raise ValidationError('time_budget_seconds must be within [1, 3600]')
    pd, frame = _frame(data, target, config)
    require('sklearn', 'ml')
    from sklearn.model_selection import KFold, StratifiedKFold, cross_validate
    from sklearn.pipeline import Pipeline
    y = frame[target]
    X = frame.drop(columns=[target]).copy()
    if X.shape[1] == 0:
        raise ValidationError('At least one feature column is required')
    if problem == 'classification':
        counts = y.value_counts()
        if len(counts) < 2:
            raise ValidationError('Classification needs at least two classes')
        if counts.min() < folds:
            raise ValidationError(f'Every class needs at least folds={folds} rows (smallest has {int(counts.min())})')
        cv, scoring = StratifiedKFold(folds, shuffle=True, random_state=seed), {'f1_macro': 'f1_macro', 'accuracy': 'accuracy'}
        main = 'f1_macro'
    else:
        if not pd.api.types.is_numeric_dtype(y):
            raise ValidationError('Regression target must be numeric')
        cv, scoring = KFold(folds, shuffle=True, random_state=seed), {'r2': 'r2', 'mae': 'neg_mean_absolute_error'}
        main = 'r2'
    pre, numeric = _preprocessor(X, pd)
    start = time.perf_counter()
    board, skipped = [], []
    for name, make in _candidates(problem, seed):
        if time.perf_counter() - start > time_budget_seconds and name != 'baseline_majority' and name != 'baseline_mean':
            skipped.append(name)
            continue
        t0 = time.perf_counter()
        from sklearn.base import clone
        pipe = Pipeline([('pre', clone(pre)), ('model', make())])
        try:
            cvres = cross_validate(pipe, X, y, cv=cv, scoring=scoring, error_score='raise')
        except Exception as exc:
            skipped.append(f'{name} ({type(exc).__name__})')
            continue
        row = {'model': name, 'seconds': round(time.perf_counter() - t0, 3)}
        for key in scoring:
            vals = cvres['test_' + key]
            sign = -1 if key == 'mae' else 1
            row[key] = round(float(sign * vals.mean()), 5)
            row[key + '_std'] = round(float(vals.std()), 5)
        board.append(row)
    if not board:
        raise ValidationError('No candidate could be evaluated')
    real = [r for r in board if not r['model'].startswith('baseline')]
    board.sort(key=lambda r: -r[main])
    best = max(real, key=lambda r: r[main]) if real else board[0]
    base = next((r for r in board if r['model'].startswith('baseline')), None)
    out = {'problem': problem, 'metric': main, 'folds': folds, 'rows': len(frame), 'leaderboard': board, 'best': best['model'],
           'baseline': base['model'] if base else None,
           'improvement_over_baseline': round(best[main] - base[main], 5) if base else None, 'skipped': skipped}
    if predict is not None:
        if not isinstance(predict, list) or not predict or any(not isinstance(r, dict) or set(r) != set(X.columns) for r in predict):
            raise ValidationError(f'predict must be a non-empty list of rows with exactly: {list(X.columns)}')
        make = dict(_candidates(problem, seed))[best['model']]
        pipe = Pipeline([('pre', clone(pre)), ('model', make())]).fit(X, y)
        newX = pd.DataFrame(predict, columns=list(X.columns)).replace('', float('nan'))
        for c in numeric:
            newX[c] = pd.to_numeric(newX[c], errors='raise')
        out['predictions'] = [v.item() if hasattr(v, 'item') else v for v in pipe.predict(newX)]
    return Result('ml.automl', out, 'scikit-learn.cv', [
        'Scores are cross-validated estimates on YOUR data, not guarantees. The search space is a small fixed set of scikit-learn models; no feature engineering, no deep learning.',
        'No model is saved; refit with ml.train and save with consent if you need persistence.'], {'input_sha256': fingerprint(data), 'seed': seed})


def ml_explain(*, data, target, problem, config, repeats=5, seed=42, top=20):
    """Permutation importance of each input column on a held-out split (model-agnostic explanation)."""
    if problem not in ('classification', 'regression'):
        raise ValidationError('problem must explicitly be classification or regression')
    _pos_int(repeats, 'repeats', 1, 50)
    _pos_int(top, 'top', 1, 200)
    pd, frame = _frame(data, target, config)
    require('sklearn', 'ml')
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.inspection import permutation_importance
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline
    y = frame[target]
    X = frame.drop(columns=[target]).copy()
    pre, _ = _preprocessor(X, pd)
    model = (RandomForestClassifier if problem == 'classification' else RandomForestRegressor)(200, random_state=seed, n_jobs=1)
    stratify = y if problem == 'classification' and y.value_counts().min() >= 2 else None
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=seed, stratify=stratify)
    pipe = Pipeline([('pre', pre), ('model', model)]).fit(Xtr, ytr)
    scoring = 'f1_macro' if problem == 'classification' else 'r2'
    res = permutation_importance(pipe, Xte, yte, n_repeats=repeats, random_state=seed, scoring=scoring)
    rows = sorted(({'feature': c, 'importance_mean': round(float(m), 5), 'importance_std': round(float(s), 5)}
                   for c, m, s in zip(X.columns, res.importances_mean, res.importances_std)), key=lambda r: -r['importance_mean'])
    return Result('ml.explain', {'scoring': scoring, 'holdout_score': round(float(pipe.score(Xte, yte)), 5), 'rows': rows[:top]}, 'scikit-learn.permutation',
                  ['Importance = score drop when a column is shuffled, on a held-out split of a random forest. Correlated columns share importance; it explains the model, not causality.'],
                  {'input_sha256': fingerprint(data), 'seed': seed})


# --------------------------------------------------------------------------- drift

def _read_columns(path, config):
    p = input_file(path, config)
    with p.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValidationError('CSV needs a header with unique columns')
        cols = {c: [] for c in reader.fieldnames}
        for n, row in enumerate(reader, 1):
            if n > config.max_rows:
                raise ValidationError('CSV exceeds max_rows')
            if None in row or any(v is None for v in row.values()):
                raise ValidationError('Malformed CSV: row length differs from header')
            for c, v in row.items():
                cols[c].append(v.strip())
    return cols


def _floats(values):
    out = []
    for v in values:
        if v == '' or v.lower() in ('nan', 'na', 'null', 'none'):
            continue
        out.append(float(v))
    return out


def _is_numeric(values):
    seen = 0
    for v in values:
        if v == '' or v.lower() in ('nan', 'na', 'null', 'none'):
            continue
        try:
            f = float(v)
        except ValueError:
            return False
        if math.isnan(f) or math.isinf(f):
            return False
        seen += 1
    return seen > 0


def _ks(a, b):
    a, b = sorted(a), sorted(b)
    na, nb, i, j, d = len(a), len(b), 0, 0, 0.0
    while i < na and j < nb:
        x = min(a[i], b[j])
        while i < na and a[i] <= x:
            i += 1
        while j < nb and b[j] <= x:
            j += 1
        d = max(d, abs(i / na - j / nb))
    ne = na * nb / (na + nb)
    lam = (math.sqrt(ne) + 0.12 + 0.11 / math.sqrt(ne)) * d
    p = 1.0 if lam < 1e-9 else min(1.0, max(0.0, 2 * sum((-1) ** (n - 1) * math.exp(-2 * n * n * lam * lam) for n in range(1, 101))))
    return d, p


def _psi(ref_dist, cur_dist):
    eps = 1e-4
    return sum((max(c, eps) - max(r, eps)) * math.log(max(c, eps) / max(r, eps)) for r, c in zip(ref_dist, cur_dist))


def data_drift(*, reference, current, config, columns=None, bins=10):
    """Per-column drift between two CSV files: PSI (all columns) and KS statistic/p-value (numeric columns)."""
    _pos_int(bins, 'bins', 2, 50)
    ref, cur = _read_columns(reference, config), _read_columns(current, config)
    common = [c for c in ref if c in cur]
    if columns is not None:
        if not isinstance(columns, list) or not columns or any(c not in common for c in columns):
            raise ValidationError(f'columns must be a non-empty list drawn from the shared columns: {common}')
        common = columns
    if not common:
        raise ValidationError('The two files share no columns')
    rows = []
    for c in common:
        r, k = ref[c], cur[c]
        if not r or not k:
            raise ValidationError('Both files need at least one data row')
        row = {'column': c, 'null_rate_reference': round(sum(v == '' for v in r) / len(r), 4), 'null_rate_current': round(sum(v == '' for v in k) / len(k), 4)}
        if _is_numeric(r) and _is_numeric(k):
            rv, kv = _floats(r), _floats(k)
            srt = sorted(rv)
            edges = sorted({srt[min(len(srt) - 1, int(len(srt) * q / bins))] for q in range(1, bins)})
            def dist(vs):
                counts = [0] * (len(edges) + 1)
                for v in vs:
                    counts[sum(v > e for e in edges)] += 1
                return [x / len(vs) for x in counts]
            d, p = _ks(rv, kv)
            row.update(kind='numeric', psi=round(_psi(dist(rv), dist(kv)), 5), ks_statistic=round(d, 5), ks_p_value=round(p, 6),
                       mean_reference=round(sum(rv) / len(rv), 5), mean_current=round(sum(kv) / len(kv), 5))
        else:
            cats = sorted(set(r) | set(k))
            rc, kc = Counter(r), Counter(k)
            row.update(kind='categorical', psi=round(_psi([rc[x] / len(r) for x in cats], [kc[x] / len(k) for x in cats]), 5),
                       new_categories=sorted(set(k) - set(r))[:20])
        row['status'] = 'major' if row['psi'] >= 0.25 else 'moderate' if row['psi'] >= 0.1 else 'stable'
        rows.append(row)
    rows.sort(key=lambda x: -x['psi'])
    worst = rows[0]['status']
    return Result('data.drift', {'rows': rows, 'overall': worst, 'reference_rows': len(next(iter(ref.values()))), 'current_rows': len(next(iter(cur.values())))},
                  'stdlib.psi-ks', ['PSI thresholds 0.1/0.25 are industry rules of thumb, not statistical tests. KS p-value uses the asymptotic approximation; small samples are unreliable. Drift of inputs does not prove the model got worse.'],
                  {'reference_sha256': fingerprint(reference), 'current_sha256': fingerprint(current)})


# --------------------------------------------------------------------------- retrieval: multi-store and graph

def _load_kb(store, config):
    from .documents import KnowledgeBase
    p = Path(store)
    if not p.is_file():
        raise ValidationError(f'Knowledge base not found: {p}; create it with kb.index')
    return KnowledgeBase.load(p, config=config)


def kb_search_multi(*, query, stores, config, k=5, method='bm25', rerank='mmr', diversity=0.3, rrf_k=60):
    """Search several knowledge bases, fuse rankings with reciprocal-rank fusion, optionally diversify with MMR."""
    if not isinstance(stores, list) or not 1 <= len(stores) <= 50 or any(not isinstance(s, (str, Path)) for s in stores):
        raise ValidationError('stores must be a list of 1..50 knowledge-base paths')
    _pos_int(k, 'k', 1, 100)
    _pos_int(rrf_k, 'rrf_k', 1, 1000)
    if rerank not in ('none', 'mmr'):
        raise ValidationError("rerank must be 'none' or 'mmr'")
    if isinstance(diversity, bool) or not isinstance(diversity, (int, float)) or not 0 <= diversity <= 1:
        raise ValidationError('diversity must be within [0, 1]')
    fused, meta = defaultdict(float), {}
    for si, store in enumerate(stores):
        kb = _load_kb(store, config)
        for rank, row in enumerate(kb.search(query, k=min(100, k * 4), method=method).data['rows'], 1):
            key = (si, row['id'])
            fused[key] += 1.0 / (rrf_k + rank)
            meta[key] = {**row, 'store': str(store)}
    ordered = sorted(fused, key=lambda key: (-fused[key], key))
    pool = [{**meta[key], 'score': round(fused[key], 6)} for key in ordered[:max(k * 4, k)]]
    if rerank == 'mmr' and len(pool) > 1 and diversity > 0:
        toks = [set(tokens(r['text'], fold=True)) for r in pool]
        top = pool[0]['score'] or 1.0
        chosen, rest = [0], list(range(1, len(pool)))
        while rest and len(chosen) < k:
            def mmr(i):
                sim = max((len(toks[i] & toks[j]) / (len(toks[i] | toks[j]) or 1)) for j in chosen)
                return (1 - diversity) * pool[i]['score'] / top - diversity * sim
            nxt = max(rest, key=mmr)
            chosen.append(nxt)
            rest.remove(nxt)
        pool = [pool[i] for i in chosen]
    return Result('kb.search_multi', {'query': query, 'rerank': rerank, 'rows': pool[:k]}, 'stdlib.rrf-mmr',
                  ['Lexical retrieval fused across stores (score = reciprocal-rank-fusion sum, comparable only within this call). MMR removes near-duplicates by word overlap; it is not a learned re-ranker.'], {})


def _graph_terms(kb):
    chunks = [set(t for t in tokens(c['text'], fold=True) if len(t) >= 3 and not t.isdigit()) for c in kb.chunks]
    n = len(chunks)
    df = Counter(t for s in chunks for t in s)
    limit = 0.5 * n if n >= 6 else n + 1  # drop terms present in most chunks (stop-word-like), only when the base is large enough
    return [{t for t in s if df[t] <= limit} for s in chunks], df, n


def kb_graph(*, query, store, config, k=5, related_terms=10, damping=0.85, iterations=40):
    """Retrieve chunks through a term co-occurrence graph: personalised PageRank from the query terms."""
    _pos_int(k, 'k', 1, 100)
    _pos_int(related_terms, 'related_terms', 1, 100)
    _pos_int(iterations, 'iterations', 5, 200)
    if isinstance(damping, bool) or not isinstance(damping, (int, float)) or not 0.1 <= damping <= 0.99:
        raise ValidationError('damping must be within [0.1, 0.99]')
    if not isinstance(query, str) or not query.strip():
        raise ValidationError('A nonempty query is required')
    kb = _load_kb(store, config)
    sets, df, n = _graph_terms(kb)
    if not n:
        raise ValidationError('Knowledge base is empty')
    edges = defaultdict(lambda: defaultdict(float))
    for s in sets:
        items = sorted(s)
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                w = 1.0 / math.sqrt(df[a] * df[b])
                edges[a][b] += w
                edges[b][a] += w
    seeds = [t for t in set(tokens(query, fold=True)) if t in edges]
    if not seeds:
        return Result('kb.graph', {'query': query, 'seed_terms': [], 'related_terms': [], 'rows': []}, 'stdlib.graph-pagerank',
                      ['No query term occurs in the graph; nothing to expand.'], {})
    rank = {t: (1.0 / len(seeds) if t in seeds else 0.0) for t in edges}
    restart = dict(rank)
    out_weight = {t: sum(nb.values()) for t, nb in edges.items()}
    for _ in range(iterations):
        new = {t: (1 - damping) * restart[t] for t in edges}
        for t, nb in edges.items():
            if rank[t] and out_weight[t]:
                share = damping * rank[t] / out_weight[t]
                for u, w in nb.items():
                    new[u] += share * w
        rank = new
    rows = []
    for i, s in enumerate(sets):
        score = sum(rank.get(t, 0.0) for t in s)
        if score > 0:
            rows.append({**kb.chunks[i], 'score': round(score, 6), 'contains_query_term': bool(s & set(seeds))})
    rows.sort(key=lambda r: (-r['score'], r['id']))
    related = [{'term': t, 'weight': round(w, 6)} for t, w in sorted(rank.items(), key=lambda x: -x[1]) if t not in seeds][:related_terms]
    return Result('kb.graph', {'query': query, 'seed_terms': sorted(seeds), 'related_terms': related, 'rows': rows[:k]}, 'stdlib.graph-pagerank',
                  ['Graph of word co-occurrence inside chunks (not extracted entities or typed relations). It surfaces chunks linked to the query through shared context words, including ones without the query word.'], {})


# --------------------------------------------------------------------------- long-term memory

def _mem_db(store):
    path = Path(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.execute('CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, norm TEXT NOT NULL UNIQUE, tags TEXT NOT NULL, importance REAL NOT NULL, created REAL NOT NULL)')
    return db


def _tag_list(tags):
    if tags is None:
        return []
    if not isinstance(tags, list) or any(not isinstance(t, str) or not t.strip() or ',' in t for t in tags):
        raise ValidationError('tags must be a list of nonempty strings without commas')
    return sorted({t.strip() for t in tags})


def memory_add(*, text, store, config, tags=None, importance=1.0, now=None):
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 20_000:
        raise ValidationError('text must be a nonempty string up to 20000 bytes')
    if isinstance(importance, bool) or not isinstance(importance, (int, float)) or not 0.1 <= importance <= 10:
        raise ValidationError('importance must be within [0.1, 10]')
    stamp = time.time() if now is None else float(now)
    norm = ' '.join(tokens(text, fold=True))
    if not norm:
        raise ValidationError('text contains no word characters')
    tag_text = ','.join(_tag_list(tags))
    with _mem_db(store) as db:
        row = db.execute('SELECT id, importance FROM memory WHERE norm=?', (norm,)).fetchone()
        if row:
            db.execute('UPDATE memory SET created=?, importance=? WHERE id=?', (stamp, max(row[1], float(importance)), row[0]))
            mid, dup = row[0], True
        else:
            mid, dup = db.execute('INSERT INTO memory(text,norm,tags,importance,created) VALUES (?,?,?,?,?)', (text, norm, tag_text, float(importance), stamp)).lastrowid, False
        total = db.execute('SELECT COUNT(*) FROM memory').fetchone()[0]
    return Result('memory.add', {'id': mid, 'deduplicated': dup, 'total': total}, 'sqlite3', ['Identical text (after Arabic folding) refreshes the existing memory instead of duplicating it.'], {})


def memory_recall(*, query, store, config, k=5, half_life_days=30.0, tags=None, now=None):
    _pos_int(k, 'k', 1, 100)
    if isinstance(half_life_days, bool) or not isinstance(half_life_days, (int, float)) or not 0.01 <= half_life_days <= 36500:
        raise ValidationError('half_life_days must be within [0.01, 36500]')
    if not isinstance(query, str) or not query.strip():
        raise ValidationError('A nonempty query is required')
    if not Path(store).is_file():
        raise ValidationError(f'Memory store not found: {store}; create it with memory.add')
    want = set(_tag_list(tags))
    stamp = time.time() if now is None else float(now)
    with _mem_db(store) as db:
        rows = db.execute('SELECT id,text,tags,importance,created FROM memory ORDER BY id').fetchall()
    rows = [r for r in rows if not want or want <= set(filter(None, r[2].split(',')))]
    scores = _bm25([tokens(r[1], fold=True, stem=True) for r in rows], tokens(query, fold=True, stem=True))
    peak = max(scores, default=0.0) or 1.0
    ranked = []
    for r, s in zip(rows, scores):
        if s <= 0:
            continue
        age_days = max(0.0, (stamp - r[4]) / 86400)
        decay = 0.5 ** (age_days / half_life_days)
        ranked.append({'id': r[0], 'text': r[1], 'tags': [t for t in r[2].split(',') if t], 'importance': r[3], 'age_days': round(age_days, 3),
                       'relevance': round(s / peak, 5), 'recency': round(decay, 5), 'score': round(s / peak * r[3] * decay, 6)})
    ranked.sort(key=lambda r: (-r['score'], r['id']))
    return Result('memory.recall', {'query': query, 'rows': ranked[:k]}, 'sqlite3+bm25',
                  ['score = BM25 relevance (normalised) x importance x 0.5^(age/half_life). Lexical, not semantic: paraphrases without shared words are not recalled.'], {})


def memory_forget(*, store, config, id=None, tag=None):
    if (id is None) == (tag is None):
        raise ValidationError('Provide exactly one of id= or tag=')
    if not Path(store).is_file():
        raise ValidationError(f'Memory store not found: {store}')
    with _mem_db(store) as db:
        if id is not None:
            _pos_int(id, 'id', 1, 2**62)
            removed = db.execute('DELETE FROM memory WHERE id=?', (id,)).rowcount
        else:
            if not isinstance(tag, str) or not tag.strip():
                raise ValidationError('tag must be a nonempty string')
            removed = db.execute('DELETE FROM memory WHERE (\',\'||tags||\',\') LIKE ?', (f'%,{tag.strip()},%',)).rowcount
        total = db.execute('SELECT COUNT(*) FROM memory').fetchone()[0]
    return Result('memory.forget', {'removed': removed, 'total': total}, 'sqlite3', [], {})


# --------------------------------------------------------------------------- code search

_IDENT = re.compile(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+')


def _split_identifier(name):
    return ' '.join(w.lower() for part in name.split('_') for w in _IDENT.findall(part))


def code_search(*, path, query, config, k=10, max_files=5000):
    """Rank functions, methods and classes of a Python repository for a natural-language or identifier query."""
    _pos_int(k, 'k', 1, 100)
    _pos_int(max_files, 'max_files', 1, 50_000)
    if not isinstance(query, str) or not query.strip():
        raise ValidationError('A nonempty query is required')
    root = Path(path).expanduser()
    if not root.exists():
        raise ValidationError(f'Path not found: {root}')
    files = [root] if root.is_file() else sorted(f for f in root.rglob('*.py') if not (_SKIP_DIRS & set(f.relative_to(root).parts)))
    if len(files) > max_files:
        raise ValidationError(f'More than max_files={max_files} Python files')
    symbols, unparsable = [], []
    for f in files:
        rel = f.name if root.is_file() else str(f.relative_to(root))
        if f.stat().st_size > 1_000_000:
            unparsable.append(rel)
            continue
        try:
            tree = ast.parse(f.read_text(encoding='utf-8-sig'))
        except (SyntaxError, UnicodeDecodeError, ValueError):
            unparsable.append(rel)
            continue
        def walk(node, prefix):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    qual = prefix + child.name
                    kind = 'class' if isinstance(child, ast.ClassDef) else ('method' if prefix else 'function')
                    sig = '' if kind == 'class' else '(' + ', '.join(a.arg for a in child.args.posonlyargs + child.args.args + child.args.kwonlyargs) + ')'
                    doc = (ast.get_docstring(child) or '')[:300]
                    symbols.append({'file': rel, 'line': child.lineno, 'kind': kind, 'name': qual, 'signature': sig, 'doc': doc})
                    walk(child, qual + '.')
        walk(tree, '')
    if not symbols:
        return Result('code.search', {'query': query, 'files': len(files), 'symbols': 0, 'rows': [], 'unparsable': unparsable}, 'ast+bm25', ['No Python symbols found.'], {})
    docs = [tokens(f"{_split_identifier(s['name'])} {s['name']} {_split_identifier(Path(s['file']).stem)} {s['doc']}", fold=True) for s in symbols]
    qtok = tokens(f'{query} {_split_identifier(query) if " " not in query.strip() else ""}', fold=True)
    # sub-word matching: a query word of >=4 letters also matches a longer/shorter code word that contains it (deskew ~ skew)
    for d in docs:
        have = set(d)
        for q in set(qtok) - have:
            if len(q) >= 4 and any(len(t) >= 4 and (q in t or t in q) for t in have):
                d.append(q)
    scores = _bm25(docs, qtok)
    ranked = sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: (-round(scores[i], 6), symbols[i]['kind'] != 'class', len(symbols[i]['name']), i))[:k]
    rows = [{**symbols[i], 'score': round(scores[i], 4)} for i in ranked]
    return Result('code.search', {'query': query, 'files': len(files), 'symbols': len(symbols), 'rows': rows, 'unparsable': unparsable}, 'ast+bm25',
                  ['Python only. Ranks names, module names and docstrings lexically (camelCase/snake_case split); it does not read function bodies or understand behaviour.'], {})


# --------------------------------------------------------------------------- project.ask

_DOC_EXT = {'.txt', '.md', '.csv', '.json', '.log', '.py', '.pdf', '.docx', '.xlsx'}
_STOP = set('the a an of to in on and or is are was were for with by at as be this that it from what who how when where why which do does'.split()) | set(
    'في من على إلى الى عن ما هو هي هذا هذه ذلك التي الذي كان كانت مع او أو هل كيف متى اين أين لماذا ماذا'.split())


def project_ask(*, folder, question, config, k=3, chunk_size=600, max_files=500):
    """Index every supported document in a folder in memory and answer with the best cited sentences."""
    from .documents import KnowledgeBase, document_read
    from .textkit import _sentence_spans
    _pos_int(k, 'k', 1, 20)
    _pos_int(max_files, 'max_files', 1, 5000)
    if not isinstance(question, str) or not question.strip():
        raise ValidationError('A nonempty question is required')
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ValidationError(f'Folder not found: {root}')
    kb, skipped, indexed = KnowledgeBase(chunk_size=chunk_size, overlap=chunk_size // 8, stem=True), [], []
    files = sorted(f for f in root.rglob('*') if f.is_file() and f.suffix.lower() in _DOC_EXT and not (_SKIP_DIRS & set(f.relative_to(root).parts))
                   and not any(p.startswith('.') for p in f.relative_to(root).parts))
    if len(files) > max_files:
        raise ValidationError(f'More than max_files={max_files} documents; narrow the folder')
    for f in files:
        rel = str(f.relative_to(root))
        try:
            text = document_read(document=f, config=config).data['text']
            if text.strip():
                kb.add(text, source=rel)
                indexed.append(rel)
        except MissingDependency as exc:
            skipped.append({'file': rel, 'reason': str(exc).split(':')[0]})
        except Exception as exc:  # corrupt/unsupported file: report it, keep indexing the rest
            skipped.append({'file': rel, 'reason': (str(exc) or type(exc).__name__)[:120]})
    if not kb.chunks:
        raise ValidationError('No readable documents found in the folder')
    hits = kb.search(question, k=min(20, k * 4), method='bm25').data['rows']
    qterms = {t for t in tokens(question, fold=True, stem=True) if t not in _STOP and len(t) > 1} or set(tokens(question, fold=True, stem=True))
    cand = []
    for h in hits:
        for a, b in _sentence_spans(h['text']):
            sent = h['text'][a:b].strip()
            words = set(tokens(sent, fold=True, stem=True))
            if len(sent) < 8 or not words & qterms:
                continue
            cand.append((len(words & qterms) / len(qterms), h['score'], sent, h['source']))
    cand.sort(key=lambda c: (-c[0], -c[1]))
    seen, picked = set(), []
    for cover, score, sent, src in cand:
        key = ' '.join(tokens(sent, fold=True))
        if key in seen:
            continue
        seen.add(key)
        picked.append({'sentence': sent, 'source': src, 'coverage': round(cover, 3)})
        if len(picked) == k:
            break
    return Result('project.ask', {'question': question, 'answer': ' '.join(p['sentence'] for p in picked) if picked else None,
                                  'evidence': picked, 'documents_indexed': len(indexed), 'chunks': len(kb.chunks), 'skipped': skipped},
                  'stdlib.bm25-extractive',
                  ['Extractive: returns sentences copied from your documents, ranked by query-word coverage; it does not reason or synthesise. answer is None when no sentence shares a query word. PDF/DOCX/XLSX need the documents extra.'], {})


def ask(folder, question, **options):
    """Two-line entry point: ``alfarouqai.ask('docs/', 'What is the refund policy?')`` -> Result of project.ask."""
    from .client import Client
    return Client().run('project.ask', folder=folder, question=question, **options)


def register_advanced(registry):
    for name, handler, description, required, extra in [
        ('ml.automl', ml_automl, 'Cross-validated model selection with leaderboard and optional prediction', ('data', 'target', 'problem'), 'ml'),
        ('ml.explain', ml_explain, 'Permutation feature importance on a held-out split', ('data', 'target', 'problem'), 'ml'),
        ('data.drift', data_drift, 'PSI and KS drift report between a reference and a current CSV', ('reference', 'current'), None),
        ('kb.search_multi', kb_search_multi, 'Multi-knowledge-base retrieval with rank fusion and MMR diversification', ('query', 'stores'), None),
        ('kb.graph', kb_graph, 'Graph retrieval over a term co-occurrence graph (personalised PageRank)', ('query', 'store'), None),
        ('memory.add', memory_add, 'Store a durable agent memory with tags and importance', ('text', 'store'), None),
        ('memory.recall', memory_recall, 'Recall memories by relevance, importance and recency', ('query', 'store'), None),
        ('memory.forget', memory_forget, 'Delete memories by id or tag', ('store',), None),
        ('code.search', code_search, 'Search functions/classes of a Python repository by meaning-bearing names and docstrings', ('path', 'query'), None),
        ('project.ask', project_ask, 'Index a folder of documents and answer a question with cited sentences', ('folder', 'question'), None),
    ]:
        registry.register(Capability(name, handler, description, required, extra))
