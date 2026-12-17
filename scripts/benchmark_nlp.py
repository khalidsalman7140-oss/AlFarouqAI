"""Reproducible Arabic retrieval benchmark: AlFarouqAI KnowledgeBase vs scikit-learn TF-IDF.

Data: the Arabic text of the Universal Declaration of Human Rights from NLTK's `udhr` corpus
(download: https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/udhr.zip, file
udhr/Arabic_Alarabia-Arabic, encoded cp1256: convert to UTF-8 first). Documents = sentences found by AlFarouqAI `text.sentences`.
Queries are SYNTHETIC perturbations of each document (seeded): keep ~50 % of the words, then apply, per
variant, (a) nothing, (b) harakat added to every word, (c) alef/ya/ta-marbuta spelling variants, (d) both.
Metric: recall@1 and MRR@10 (the source sentence is the single relevant document).
Usage: python scripts/benchmark_nlp.py PATH_TO_ARABIC_FILE [--out reports/benchmark-nlp-0.3.0a3.json]
Needs scikit-learn (extra 'ml'). Numbers describe this corpus/perturbation only; they are not general claims.
"""
import argparse, json, random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from alfarouqai import Client, KnowledgeBase

HARAKAT = ['َ', 'ُ', 'ِ', 'ّ', 'ْ']
SWAPS = {'ا': 'أ', 'ي': 'ى', 'ه': 'ة', 'ة': 'ه', 'ى': 'ي', 'أ': 'ا'}


def perturb(words, rng, mode):
    keep = [w for w in words if rng.random() < 0.5] or words[:3]
    if mode == 'article':  # toggle the definite article on each word: a very common query/document mismatch
        return ' '.join(w[2:] if w.startswith('ال') and len(w) > 4 else 'ال' + w for w in keep)
    out = []
    for w in keep:
        if mode in ('harakat', 'both'):
            w = ''.join(c + (rng.choice(HARAKAT) if 'ء' <= c <= 'ي' else '') for c in w)
        if mode in ('variants', 'both'):
            w = ''.join(SWAPS.get(c, c) if rng.random() < 0.7 else c for c in w)
        out.append(w)
    return ' '.join(out)


def metrics(rankings, truth):
    r1 = sum(r[:1] == [t] for r, t in zip(rankings, truth)) / len(truth)
    mrr = sum((1 / (r[:10].index(t) + 1)) if t in r[:10] else 0 for r, t in zip(rankings, truth)) / len(truth)
    return {'recall@1': round(r1, 3), 'mrr@10': round(mrr, 3)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('corpus'); ap.add_argument('--out', default='reports/benchmark-nlp-0.3.0a3.json'); a = ap.parse_args()
    from sklearn.feature_extraction.text import TfidfVectorizer
    import numpy as np
    text = Path(a.corpus).read_text(encoding='utf-8')
    ai = Client()
    docs = [r['text'] for r in ai.run('text.sentences', text=text).data['rows'] if len(r['text'].split()) >= 6]
    rng = random.Random(7)
    report = {'documents': len(docs), 'corpus_chars': len(text), 'variants': {}}
    kbs = {}
    t0 = time.perf_counter()
    kb = KnowledgeBase(chunk_size=5000, overlap=0)
    for i, d in enumerate(docs): kb.add(d, source=str(i))
    kbs = KnowledgeBase(chunk_size=5000, overlap=0, stem=True)
    for i, d in enumerate(docs): kbs.add(d, source=str(i))
    report['kb_build_seconds'] = round(time.perf_counter() - t0, 4)
    sk = {'sklearn_word_tfidf': TfidfVectorizer(), 'sklearn_char_wb_2-4': TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4))}
    mats = {k: v.fit_transform(docs) for k, v in sk.items()}
    for mode in ('plain', 'harakat', 'variants', 'both', 'article'):
        queries = [perturb(d.split(), rng, mode) for d in docs]
        truth = list(range(len(docs)))
        res = {}
        for method in ('bm25', 'tfidf'):
            t = time.perf_counter()
            rk = [[int(x['source']) for x in kb.search(q, k=10, method=method).data['rows']] for q in queries]
            res['alfarouqai_' + method] = {**metrics(rk, truth), 'seconds': round(time.perf_counter() - t, 4)}
        t = time.perf_counter()
        rk = [[int(x['source']) for x in kbs.search(q, k=10, method='bm25').data['rows']] for q in queries]
        res['alfarouqai_bm25_stem'] = {**metrics(rk, truth), 'seconds': round(time.perf_counter() - t, 4)}
        for name, vec in sk.items():
            t = time.perf_counter()
            qm = vec.transform(queries)
            sims = (qm @ mats[name].T).toarray()
            rk = [list(np.argsort(-row, kind='stable')[:10]) for row in sims]
            rk = [[int(i) for i in r] for r in rk]
            res[name] = {**metrics(rk, truth), 'seconds': round(time.perf_counter() - t, 4)}
        report['variants'][mode] = res
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
