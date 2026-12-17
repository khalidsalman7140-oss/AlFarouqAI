# Copyright (c) 2026 Khalid Salman. SPDX-License-Identifier: Apache-2.0
"""Offline, dependency-light evaluation, language, statistics and knowledge-base services (0.3.0a3).

Everything here is computed from the supplied data. Nothing is simulated and
nothing is downloaded. Heavy engines are imported only inside the handler that
needs them.
"""
from __future__ import annotations
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from .core import Result, ValidationError, require, fingerprint
from .local import read_csv, finite_number


# --------------------------------------------------------------------------- evaluation

def _columns(rows, *names):
    for name in names:
        if not isinstance(name, str) or name not in rows[0]:
            raise ValidationError(f'Existing column required, got {name!r}')
    if len(set(names)) != len(names):
        raise ValidationError('Columns must be distinct')


def eval_classification(*, data, true_column, pred_column, config, average='macro'):
    """Per-class precision/recall/F1, accuracy and confusion matrix from a labeled predictions CSV."""
    if average not in ('macro', 'weighted'):
        raise ValidationError("average must be 'macro' or 'weighted'")
    p, rows = read_csv(data, config)
    _columns(rows, true_column, pred_column)
    truth = [r[true_column].strip() for r in rows]
    pred = [r[pred_column].strip() for r in rows]
    if any(not v for v in truth) or any(not v for v in pred):
        raise ValidationError('Empty labels are not accepted in true/predicted columns')
    labels = sorted(set(truth) | set(pred))
    index = {label: i for i, label in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    for t, q in zip(truth, pred):
        matrix[index[t]][index[q]] += 1
    per_class, total = {}, len(truth)
    for label, i in index.items():
        tp = matrix[i][i]
        fp = sum(matrix[r][i] for r in range(len(labels))) - tp
        fn = sum(matrix[i]) - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {'precision': precision, 'recall': recall, 'f1': f1, 'support': sum(matrix[i])}
    if average == 'macro':
        weights = {label: 1 / len(labels) for label in labels}
    else:
        weights = {label: per_class[label]['support'] / total for label in labels}
    summary = {m: sum(per_class[label][m] * weights[label] for label in labels) for m in ('precision', 'recall', 'f1')}
    accuracy = sum(matrix[i][i] for i in range(len(labels))) / total
    return Result('eval.classification', {'rows_evaluated': total, 'accuracy': accuracy, 'average': average, 'summary': summary,
                                           'labels': labels, 'per_class': per_class, 'confusion_matrix': matrix},
                  'stdlib.classification-metrics',
                  ['Metrics describe only the supplied predictions. They say nothing about data leakage, class balance in production, or fairness.'],
                  {'input_sha256': fingerprint(p)})


def eval_regression(*, data, true_column, pred_column, config):
    """MAE/MSE/RMSE/R2/max error from a numeric predictions CSV."""
    p, rows = read_csv(data, config)
    _columns(rows, true_column, pred_column)
    y = [finite_number(r[true_column]) for r in rows]
    q = [finite_number(r[pred_column]) for r in rows]
    if any(v is None for v in y) or any(v is None for v in q):
        raise ValidationError('True and predicted columns must contain only finite numbers')
    n = len(y)
    errors = [a - b for a, b in zip(y, q)]
    mean_y = sum(y) / n
    ss_res = sum(e * e for e in errors)
    ss_tot = sum((a - mean_y) ** 2 for a in y)
    r2 = None if ss_tot == 0 else 1 - ss_res / ss_tot
    warnings = ['Metrics describe only the supplied predictions.']
    if r2 is None:
        warnings.append('R2 is undefined because the true values are constant.')
    return Result('eval.regression', {'rows_evaluated': n, 'mae': sum(abs(e) for e in errors) / n, 'mse': ss_res / n,
                                      'rmse': math.sqrt(ss_res / n), 'r2': r2, 'max_error': max(abs(e) for e in errors)},
                  'stdlib.regression-metrics', warnings, {'input_sha256': fingerprint(p)})


def ml_crossval(*, data, target, problem, config, folds=5, seed=42):
    """k-fold cross-validation where preprocessing is fitted inside each fold (no leakage)."""
    if problem not in ('classification', 'regression'):
        raise ValidationError('problem must explicitly be classification or regression')
    if type(folds) is not int or not 2 <= folds <= 10:
        raise ValidationError('folds must be an integer 2..10')
    pd = require('pandas', 'ml')
    require('sklearn', 'ml')
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.model_selection import KFold, StratifiedKFold, cross_validate
    p, rows = read_csv(data, config)
    if target not in rows[0] or len(rows[0]) < 2:
        raise ValidationError('target must exist and at least one feature is required')
    if len(rows) < folds * 3 or any(not r[target].strip() for r in rows):
        raise ValidationError('Need at least 3 rows per fold and no missing target labels')
    frame = pd.DataFrame(rows)
    X = frame.drop(columns=[target]).replace('', float('nan'))
    y = frame[target]
    numeric = [c for c in X.columns if X[c].dropna().size and all(finite_number(v) is not None for v in X[c].dropna())]
    for c in numeric:
        X[c] = pd.to_numeric(X[c])
    categorical = [c for c in X.columns if c not in numeric]
    if problem == 'regression':
        try:
            y = pd.to_numeric(y, errors='raise')
        except ValueError as exc:
            raise ValidationError('Regression target must be numeric') from exc
        splitter = KFold(folds, shuffle=True, random_state=seed)
        scoring = {'r2': 'r2', 'neg_mae': 'neg_mean_absolute_error'}
        estimator = RandomForestRegressor(n_estimators=60, random_state=seed, n_jobs=1)
    else:
        counts = y.value_counts()
        if len(counts) < 2 or counts.min() < folds:
            raise ValidationError('Classification needs >=2 classes and at least `folds` rows per class')
        splitter = StratifiedKFold(folds, shuffle=True, random_state=seed)
        scoring = {'accuracy': 'accuracy', 'f1_weighted': 'f1_weighted'}
        estimator = RandomForestClassifier(n_estimators=60, random_state=seed, n_jobs=1)
    steps = []
    if numeric:
        steps.append(('numbers', Pipeline([('impute', SimpleImputer(strategy='median')), ('scale', StandardScaler())]), numeric))
    if categorical:
        steps.append(('categories', Pipeline([('impute', SimpleImputer(strategy='most_frequent')), ('encode', OneHotEncoder(handle_unknown='ignore'))]), categorical))
    pipe = Pipeline([('preprocess', ColumnTransformer(steps)), ('estimator', estimator)])
    scores = cross_validate(pipe, X, y, cv=splitter, scoring=scoring, n_jobs=1)
    metrics = {}
    for name in scoring:
        values = [float(v) for v in scores['test_' + name]]
        if name == 'neg_mae':
            name, values = 'mae', [-v for v in values]
        mean = sum(values) / len(values)
        metrics[name] = {'mean': mean, 'std': math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)), 'folds': values}
    return Result('ml.crossval', {'problem': problem, 'target': target, 'folds': folds, 'rows': len(rows), 'metrics': metrics},
                  'scikit-learn.cross_validate+RandomForest',
                  ['Random k-fold. Unsuitable for time-ordered, grouped or repeated-subject data; use a domain-aware split for those.'],
                  {'input_sha256': fingerprint(p), 'seed': seed})


# --------------------------------------------------------------------------- language / statistics

_SCRIPTS = (('arabic', (0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)),
            ('latin', (0x0041, 0x005A), (0x0061, 0x007A), (0x00C0, 0x024F)),
            ('cyrillic', (0x0400, 0x04FF)),
            ('cjk', (0x4E00, 0x9FFF), (0x3040, 0x30FF), (0xAC00, 0xD7AF)),
            ('hebrew', (0x0590, 0x05FF)),
            ('devanagari', (0x0900, 0x097F)))
_ARABIC_DIGITS = re.compile('[٠-٩۰-۹]')


def text_language(*, text, config):
    """Unicode-script profile. Detects scripts, not languages: Arabic script also covers Persian/Urdu."""
    if not isinstance(text, str) or len(text.encode('utf-8')) > config.max_input_bytes:
        raise ValidationError('Text must be a string within the input limit')
    counts = Counter()
    for ch in text:
        if not ch.isalpha():
            continue
        code = ord(ch)
        for name, *ranges in _SCRIPTS:
            if any(lo <= code <= hi for lo, hi in ranges):
                counts[name] += 1
                break
        else:
            counts['other'] += 1
    letters = sum(counts.values())
    ratios = {k: v / letters for k, v in counts.most_common()} if letters else {}
    dominant = next(iter(ratios), None)
    mixed = len([r for r in ratios.values() if r >= 0.1]) > 1
    return Result('text.language', {'letters': letters, 'script_ratios': ratios, 'dominant_script': dominant, 'mixed': mixed,
                                    'direction': 'rtl' if dominant in ('arabic', 'hebrew') else 'ltr' if dominant else None,
                                    'arabic_diacritics': len(re.findall('[ً-ٰٟ]', text)),
                                    'arabic_indic_digits': len(_ARABIC_DIGITS.findall(text)),
                                    'normalized_nfkc_changes': sum(1 for a, b in zip(text, unicodedata.normalize('NFKC', text)) if a != b)},
                  'stdlib.unicode-scripts',
                  ['Script detection only. It cannot separate Arabic from Persian/Urdu or English from other Latin-script languages, and it does not detect dialect.'])


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks, i = [0.0] * len(values), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    if sa == 0 or sb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def data_correlate(*, data, config, columns=None, method='pearson'):
    """Pairwise Pearson or Spearman correlation between numeric CSV columns."""
    if method not in ('pearson', 'spearman'):
        raise ValidationError("method must be 'pearson' or 'spearman'")
    p, rows = read_csv(data, config)
    if len(rows) < 3:
        raise ValidationError('At least three rows are required')
    if columns is None:
        columns = [c for c in rows[0] if all(finite_number(r[c]) is not None for r in rows)]
    if not isinstance(columns, list) or len(columns) < 2 or len(set(columns)) != len(columns):
        raise ValidationError('Provide >=2 distinct numeric columns (or none to auto-select)')
    series = {}
    for c in columns:
        if c not in rows[0]:
            raise ValidationError(f'Unknown column: {c}')
        values = [finite_number(r[c]) for r in rows]
        if any(v is None for v in values):
            raise ValidationError(f'Column {c!r} must contain only finite numbers')
        series[c] = _ranks(values) if method == 'spearman' else values
    matrix = [[1.0 if a == b else _pearson(series[a], series[b]) for b in columns] for a in columns]
    pairs = [{'a': a, 'b': b, 'correlation': matrix[i][j]} for i, a in enumerate(columns) for j, b in enumerate(columns) if j > i]
    pairs.sort(key=lambda x: (x['correlation'] is None, -abs(x['correlation'] or 0)))
    return Result('data.correlate', {'method': method, 'columns': columns, 'matrix': matrix, 'rows': pairs, 'observations': len(rows)},
                  'stdlib.' + method, ['Correlation is not causation; constant columns yield null. Outliers strongly affect Pearson.'],
                  {'input_sha256': fingerprint(p)})


# --------------------------------------------------------------------------- persistent offline knowledge base

def _load_or_new(store, config, stem=False):
    from .documents import KnowledgeBase
    path = Path(store)
    return KnowledgeBase.load(path, config=config) if path.exists() else KnowledgeBase(stem=stem)


def kb_index(*, store, config, document=None, text=None, source=None, replace=False, chunk_size=800, overlap=100, stem=False):
    """Index a document (or raw text, e.g. OCR output) into a persistent lexical, Arabic-aware knowledge base file."""
    from .documents import document_read, KnowledgeBase
    if (document is None) == (text is None):
        raise ValidationError('Provide exactly one of document= or text=')
    if text is not None:
        if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > config.max_input_bytes or not isinstance(source, str) or not source.strip():
            raise ValidationError('text= needs a nonempty string within the input limit and a nonempty source= name')
        doc = Result('document.read', {'text': text}, 'inline', provenance={})
    else:
        doc = document_read(document=document, config=config)
    KnowledgeBase(chunk_size=chunk_size, overlap=overlap)  # validates parameters before touching the store
    kb = _load_or_new(store, config, stem=stem)
    if bool(stem) != kb.stem:
        raise ValidationError(f'This store was created with stem={kb.stem}; one store cannot mix stemming modes')
    kb.chunk_size, kb.overlap = chunk_size, overlap
    source = source if text is not None else str(document)
    existing = [c for c in kb.chunks if c['source'] == source]
    if existing and not replace:
        raise ValidationError(f'Source already indexed: {source}. Pass replace=True to re-index it.')
    if existing:
        kb.chunks = [c for c in kb.chunks if c['source'] != source]
        for i, c in enumerate(kb.chunks):
            c['id'] = i
    added = kb.add(doc.data['text'], source=source)
    kb.save(store, overwrite=True)
    return Result('kb.index', {'chunks_added': added, 'total_chunks': len(kb.chunks), 'sources': sorted({c['source'] for c in kb.chunks}), 'store': str(store)},
                  'stdlib.lexical-kb', ['Lexical index: finds shared words (with Arabic diacritic/alef folding), not synonyms. Use rag.index for semantic embeddings.'],
                  {'input_sha256': doc.provenance.get('input_sha256')})


def kb_search(*, query, store, config, k=4, method='bm25'):
    """Search a persisted lexical knowledge base."""
    from .documents import KnowledgeBase
    path = Path(store)
    if not path.is_file():
        raise ValidationError(f'Knowledge base not found: {path}; create it with kb.index')
    result = KnowledgeBase.load(path, config=config).search(query, k=k, method=method)
    result.task = 'kb.search'
    return result


def register_toolkit(registry):
    from .core import Capability
    definitions = [
        ('eval.classification', eval_classification, 'Precision/recall/F1, accuracy and confusion matrix from a predictions CSV', ('data', 'true_column', 'pred_column'), None),
        ('eval.regression', eval_regression, 'MAE/MSE/RMSE/R2 from a numeric predictions CSV', ('data', 'true_column', 'pred_column'), None),
        ('ml.crossval', ml_crossval, 'Leakage-safe k-fold cross-validation for a RandomForest baseline', ('data', 'target', 'problem'), 'ml'),
        ('text.language', text_language, 'Unicode script profile (Arabic/Latin/mixed, direction, diacritics)', ('text',), None),
        ('data.correlate', data_correlate, 'Pearson/Spearman correlation matrix for numeric CSV columns', ('data',), None),
        ('kb.index', kb_index, 'Index a document or raw text into a persistent offline Arabic-aware lexical knowledge base', ('store',), None),
        ('kb.search', kb_search, 'Search a persistent offline lexical knowledge base (BM25 or TF-IDF) with source offsets', ('query', 'store'), None),
    ]
    for name, handler, description, required, extra in definitions:
        registry.register(Capability(name, handler, description, required, extra))
