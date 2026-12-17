"""Arabic/English text services: normalisation, sentences, chunks, spelling, BM25 retrieval. Pure Python, offline."""
import pytest
from alfarouqai import Client, KnowledgeBase, ValidationError

ai = Client()


def run(task, **kw):
    return ai.run(task, **kw)


# ------------------------------------------------------------------ normalize

def test_normalize_defaults_remove_diacritics_and_tatweel_only():
    r = run('text.normalize', text='الْعِلْمُ  نُـــورٌ')
    assert r.data['text'] == 'العلم نور'
    assert r.data['changes']['tatweel_removed'] == 3 and r.data['changes']['diacritics_removed'] == 6


def test_normalize_unification_and_digits_are_opt_in():
    text = 'إبراهيم وأحمد وآمنة في المدرسة ١٢٣ مصطفى'
    assert run('text.normalize', text=text).data['text'] == text  # nothing lossy by default
    r = run('text.normalize', text=text, unify_alef=True, unify_ta_marbuta=True, unify_ya=True, digits='latin')
    assert r.data['text'] == 'ابراهيم واحمد وامنه في المدرسه 123 مصطفي'
    assert run('text.normalize', text='room 42', digits='arabic').data['text'] == 'room ٤٢'


def test_normalize_nfkc_presentation_forms_and_punctuation():
    assert run('text.normalize', text='ﻻ ﺍﻟﻣﺳﺎ').data['text'] == 'لا المسا'
    assert run('text.normalize', text='Hello, world! مرحبا، يا عالم؟', strip_punctuation=True).data['text'] == 'Hello world مرحبا يا عالم'
    with pytest.raises(ValidationError):
        run('text.normalize', text='x', digits='roman')
    with pytest.raises(ValidationError):
        run('text.normalize', text='   ')


def test_normalize_is_idempotent():
    once = run('text.normalize', text='الْقُرْآنُ الكريمُ ١٢', unify_alef=True, digits='latin').data['text']
    assert run('text.normalize', text=once, unify_alef=True, digits='latin').data['text'] == once


# ------------------------------------------------------------------ sentences

GOLD = [
    ('ذهب أحمد إلى المدرسة. هل رأيت الكتاب؟ نعم! سأقرؤه غدًا.', ['ذهب أحمد إلى المدرسة.', 'هل رأيت الكتاب؟', 'نعم!', 'سأقرؤه غدًا.']),
    ('Dr. Smith paid $3.14 for it. Was it worth it? Yes!', ['Dr. Smith paid $3.14 for it.', 'Was it worth it?', 'Yes!']),
    ('قال المعلم: "ادرس جيدًا." ثم خرج. وعاد بعد ساعة؛ فوجد الباب مفتوحًا.', ['قال المعلم: "ادرس جيدًا."', 'ثم خرج.', 'وعاد بعد ساعة؛ فوجد الباب مفتوحًا.']),
    ('Open file.txt now. See www.example.com for more.', ['Open file.txt now.', 'See www.example.com for more.']),
    ('J. Smith met Mr. Jones at 5 p.m. today. They left.', ['J. Smith met Mr. Jones at 5 p.m. today.', 'They left.']),
    ('الفقرة الأولى\n\nالفقرة الثانية بلا نقطة', ['الفقرة الأولى', 'الفقرة الثانية بلا نقطة']),
    ('Wait... what? Really?!', ['Wait...', 'what?', 'Really?!']),
]


@pytest.mark.parametrize('text,expected', GOLD)
def test_sentences_gold(text, expected):
    r = run('text.sentences', text=text)
    assert [row['text'] for row in r.data['rows']] == expected
    for row in r.data['rows']:  # offsets must index the original text
        assert text[row['start']:row['end']].strip() == row['text']


# ------------------------------------------------------------------ chunk

def test_chunk_respects_limit_overlap_and_offsets():
    text = ' '.join(f'هذه الجملة رقم {i} في النص الطويل.' for i in range(60))
    r = run('text.chunk', text=text, max_chars=200, overlap_sentences=1)
    rows = r.data['rows']
    assert len(rows) > 5 and all(len(x['text']) <= 200 for x in rows)
    for prev, cur in zip(rows, rows[1:]):
        assert cur['start'] < prev['end']  # one-sentence overlap
    assert all(text[x['start']:x['end']].strip() == x['text'] for x in rows)
    covered = set()
    for x in rows:
        covered.update(range(x['start'], x['end']))
    assert all(i in covered for i, ch in enumerate(text) if not ch.isspace())


def test_chunk_splits_overlong_sentence_without_cutting_words():
    text = ' '.join(['كلمة'] * 400) + '.'
    rows = run('text.chunk', text=text, max_chars=100, overlap_sentences=0).data['rows']
    assert all(len(x['text']) <= 100 for x in rows)
    assert all(w == 'كلمة' for x in rows for w in x['text'].rstrip('.').split())
    with pytest.raises(ValidationError):
        run('text.chunk', text='abc', max_chars=10)


# ------------------------------------------------------------------ spelling

VOCAB = {'المكتبة': 50, 'الكتاب': 40, 'مدرسة': 30, 'يقرأ': 20, 'hello': 10, 'world': 9, 'library': 8, 'receive': 5, 'believe': 4}


def test_spell_corrects_typos_and_accepts_orthographic_variants():
    r = run('text.spell', text='ذهب إلى المكتبه ليقرا الكتاب', vocabulary=VOCAB)
    words = {c['word']: c['suggestion'] for c in r.data['corrections']}
    assert words.get('المكتبه') is None  # ta-marbuta/ha variant is folded: treated as known, not flagged
    r = run('text.spell', text='the libarry and helo wrold', vocabulary=VOCAB)
    fixed = {c['word']: c['suggestion'] for c in r.data['corrections'] if c['suggestion']}
    assert fixed == {'libarry': 'library', 'helo': 'hello', 'wrold': 'world'}  # incl. a transposition
    assert r.data['corrected_text'] == 'the library and hello world'


def test_spell_distance_ranking_prefers_frequency_on_ties_and_reports_unknowns():
    r = run('text.spell', text='recieve zzzzqq', vocabulary=VOCAB)
    by = {c['word']: c for c in r.data['corrections']}
    assert by['recieve']['suggestion'] == 'receive' and by['recieve']['distance'] == 1
    assert by['zzzzqq']['suggestion'] is None and by['zzzzqq']['candidates'] == []
    assert r.data['corrected_text'] == 'receive zzzzqq'


def test_spell_vocabulary_from_corpus_and_knowledge_base(tmp_path):
    r = run('text.spell', text='المكتبه والمكتبت', corpus='المكتبة العامة تفتح صباحا والمكتبة كبيرة')
    assert r.data['vocabulary_size'] > 3
    run('kb.index', text='الذكاء الاصطناعي يغير العالم', source='note', store=str(tmp_path / 'kb.json'))
    r = run('text.spell', text='الذكاء الاصطناعى يغيير', vocabulary_store=str(tmp_path / 'kb.json'))
    assert r.data['corrected_text'].split()[-1] == 'يغير'
    with pytest.raises(ValidationError):
        run('text.spell', text='سلام')  # no vocabulary: no invented lexicon


# ------------------------------------------------------------------ retrieval

DOCS = {
    'a': 'المكتبة العامة تفتح أبوابها صباحا وتغلق مساء. يقرأ الطلاب الكتب في المكتبة.',
    'b': 'الذكاء الاصطناعي يغير مجال الطب والتعليم والصناعة بسرعة كبيرة.',
    'c': 'كرة القدم رياضة شعبية يشاهدها الملايين حول العالم في البطولات الكبرى.',
}


def build_kb():
    kb = KnowledgeBase(chunk_size=200, overlap=20)
    for name, text in DOCS.items():
        kb.add(text, source=name)
    return kb


@pytest.mark.parametrize('method', ['tfidf', 'bm25'])
def test_search_methods_rank_relevant_document_first_with_arabic_variants(method):
    kb = build_kb()
    assert kb.search('الذكاء الاصطناعي في الطب', method=method).data['rows'][0]['source'] == 'b'
    assert kb.search('المَكْتَبَه', method=method).data['rows'][0]['source'] == 'a'  # diacritics + ta marbuta
    assert kb.search('البطولات', method=method).data['rows'][0]['source'] == 'c'
    assert kb.search('zzz', method=method).data['rows'] == []
    with pytest.raises(ValidationError):
        kb.search('x', method='semantic')


def test_inverted_index_tfidf_equals_bruteforce_reference():
    """The cached inverted index must reproduce the original per-query brute-force cosine exactly."""
    import math
    from collections import Counter
    from alfarouqai.local import tokens
    kb = build_kb()
    for query in ['المكتبة الكتب', 'الذكاء العالم', 'كرة القدم الملايين']:
        counts = [Counter(tokens(c['text'], fold=True)) for c in kb.chunks]
        qc, n = Counter(tokens(query, fold=True)), len(counts)
        vocab = set(qc).union(*[set(c) for c in counts])
        idf = {t: math.log((1 + n) / (1 + sum(t in c for c in counts))) + 1 for t in vocab}
        def vec(c):
            raw = {t: (1 + math.log(v)) * idf[t] for t, v in c.items()}
            norm = math.sqrt(sum(v * v for v in raw.values())) or 1
            return {t: v / norm for t, v in raw.items()}
        q = vec(qc)
        expected = sorted(((sum(w * vec(c).get(t, 0) for t, w in q.items()), i) for i, c in enumerate(counts)), key=lambda x: (-x[0], x[1]))
        expected = [(s, i) for s, i in expected if s > 0]
        got = [(r['score'], r['id']) for r in kb.search(query, k=10).data['rows']]
        assert [i for _, i in got] == [i for _, i in expected]
        assert [s for s, _ in got] == pytest.approx([s for s, _ in expected])


def test_index_is_rebuilt_after_add_and_never_cuts_words():
    kb = KnowledgeBase(chunk_size=60, overlap=15)
    kb.add('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma', source='s')
    assert kb.search('omicron').data['rows']
    kb.add('uniqueterm appears later', source='t')
    assert kb.search('uniqueterm').data['rows'][0]['source'] == 't'
    words = set('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma'.split())
    for chunk in kb.chunks:
        if chunk['source'] == 's':
            assert set(chunk['text'].split()) <= words, chunk['text']  # no truncated words


def test_kb_index_text_input_and_method(tmp_path):
    store = str(tmp_path / 'kb.json')
    ai.run('kb.index', text='نص من التعرف الضوئي عن المكتبة الوطنية', source='scan-1', store=store)
    with pytest.raises(ValidationError):
        ai.run('kb.index', text='x', store=store)  # source missing
    with pytest.raises(ValidationError):
        ai.run('kb.index', text='x', document='y.txt', source='s', store=store)
    for method in ('bm25', 'tfidf'):
        assert ai.run('kb.search', query='المكتبه', store=store, method=method).data['rows'][0]['source'] == 'scan-1'
