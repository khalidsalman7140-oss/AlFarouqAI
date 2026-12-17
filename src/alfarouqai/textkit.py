# Copyright (c) 2026 Khalid Salman. SPDX-License-Identifier: Apache-2.0
"""Offline Arabic/English text services implemented in pure Python (0.3.0a3).

normalize / sentences / chunk / spell have no third-party dependency and no model.
Spell correction needs a vocabulary YOU supply (word list, corpus text or a knowledge base);
no built-in Arabic lexicon is shipped, so none is claimed.
"""
from __future__ import annotations
import re
import unicodedata
from collections import Counter
from pathlib import Path
from .core import Result, ValidationError, Capability
from .local import _ARABIC_MARKS, _ARABIC_FOLD, fold_arabic, tokens

_TATWEEL = 'ـ'
_AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
_FA_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹', '0123456789')
_TO_ARABIC_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
_PUNCT = re.compile(r'[^\w\s]', re.UNICODE)


def _check_text(text, config):
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > config.max_input_bytes:
        raise ValidationError('A nonempty text string within the input limit is required')


def text_normalize(*, text, config, remove_diacritics=True, remove_tatweel=True, unify_alef=False, unify_ya=False, unify_ta_marbuta=False,
                   digits=None, nfkc=True, collapse_whitespace=True, strip_punctuation=False):
    """Configurable Arabic/Latin normalisation. Every option is explicit; nothing lossy is on by default."""
    _check_text(text, config)
    if digits not in (None, 'latin', 'arabic'):
        raise ValidationError("digits must be None, 'latin' or 'arabic'")
    out, changes = text, {}

    def note(name, before, after):
        if before != after:
            changes[name] = sum(1 for a, b in zip(before, after) if a != b) + abs(len(before) - len(after))
    if nfkc:
        new = unicodedata.normalize('NFKC', out)
        note('nfkc', out, new)
        out = new
    if remove_diacritics:
        new = _ARABIC_MARKS.sub(lambda m: '' if m.group() != _TATWEEL else m.group(), out)
        changes['diacritics_removed'] = len(out) - len(new)
        out = new
    if remove_tatweel:
        changes['tatweel_removed'] = out.count(_TATWEEL)
        out = out.replace(_TATWEEL, '')
    for flag, name, chars, target in ((unify_alef, 'alef_unified', 'إأآٱ', 'ا'), (unify_ya, 'ya_unified', 'ى', 'ي'),
                                      (unify_ta_marbuta, 'ta_marbuta_unified', 'ة', 'ه')):
        if flag:
            changes[name] = sum(out.count(c) for c in chars)
            for c in chars:
                out = out.replace(c, target)
    if digits == 'latin':
        new = out.translate(_AR_DIGITS).translate(_FA_DIGITS)
        note('digits', out, new)
        out = new
    elif digits == 'arabic':
        new = out.translate(_TO_ARABIC_DIGITS)
        note('digits', out, new)
        out = new
    if strip_punctuation:
        new = _PUNCT.sub(' ', out)
        changes['punctuation_removed'] = sum(1 for c in out if not c.isalnum() and not c.isspace() and c != '_')
        out = new
    if collapse_whitespace:
        out = re.sub(r'\s+', ' ', out).strip()
    changes = {k: v for k, v in changes.items() if v}
    return Result('text.normalize', {'text': out, 'changes': changes, 'changed': out != text}, 'stdlib.unicode-normalisation',
                  ['Normalisation is lossy when alef/ya/ta-marbuta unification or diacritic removal is enabled; keep the original text. It does not restore missing diacritics.'])


# ------------------------------------------------------------------------------- sentences

_TERMINATORS = set('.!?؟…۔')  # . ! ? ؟ … ۔
_CLOSERS = set('"\'”’)]}»')
_ABBREVIATIONS = {'mr', 'mrs', 'ms', 'dr', 'prof', 'sr', 'jr', 'st', 'vs', 'etc', 'e.g', 'i.e', 'fig', 'no', 'inc', 'ltd', 'co', 'u.s', 'a.m', 'p.m',
                  'د', 'أ.د', 'م', 'أ'}  # د  أ.د  م  أ


def _sentence_spans(text):
    spans, start, i, n = [], 0, 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '\n' and i + 1 < n and text[i + 1] == '\n':  # paragraph break is always a boundary
            if text[start:i].strip():
                spans.append((start, i))
            while i < n and text[i] == '\n':
                i += 1
            start = i
            continue
        if ch in _TERMINATORS:
            j = i
            while j + 1 < n and text[j + 1] in _TERMINATORS | _CLOSERS:
                j += 1
            nxt = text[j + 1] if j + 1 < n else ''
            boundary = True
            if ch == '.' and j == i:
                prev = text[i - 1] if i else ''
                word = re.search(r'([^\W\d_][\w.]*)$', text[start:i], re.UNICODE)
                token = word.group(1).lower().rstrip('.') if word else ''
                if prev.isdigit() and nxt.isdigit():
                    boundary = False  # 3.14
                elif nxt and not nxt.isspace():
                    boundary = False  # file.txt, www.site.com
                elif token in _ABBREVIATIONS:
                    boundary = False
                elif re.fullmatch(r'[A-Z]', word.group(1)) if word else False:
                    boundary = False  # single initial: "J. Smith"
                else:
                    k = j + 1
                    while k < n and text[k].isspace():
                        k += 1
                    if k < n and text[k].islower() and text[k].isascii():
                        boundary = False
            if boundary:
                end = j + 1
                if text[start:end].strip():
                    spans.append((start, end))
                k = end
                while k < n and text[k].isspace():
                    k += 1
                start, i = k, k
                continue
            i = j + 1
            continue
        i += 1
    if start < n and text[start:].strip():
        spans.append((start, n))
    return [(a, b) for a, b in spans]


def text_sentences(*, text, config):
    """Sentence segmentation for Arabic and English with offsets (handles ؟ ؛ decimals, abbreviations, quotes)."""
    _check_text(text, config)
    rows = [{'index': i, 'start': a, 'end': b, 'text': text[a:b].strip()} for i, (a, b) in enumerate(_sentence_spans(text))]
    return Result('text.sentences', {'count': len(rows), 'rows': rows}, 'stdlib.rule-based-segmenter',
                  ['Rule-based: abbreviation lists are short and English-centred; unusual abbreviations, poetry and unpunctuated text can be mis-split. Not a trained model.'])


def text_chunk(*, text, config, max_chars=800, overlap_sentences=1):
    """Sentence-aware chunks for RAG/long-text processing; very long sentences are split on whitespace."""
    _check_text(text, config)
    if type(max_chars) is not int or not 100 <= max_chars <= 100_000 or type(overlap_sentences) is not int or not 0 <= overlap_sentences <= 5:
        raise ValidationError('max_chars must be an integer 100..100000 and overlap_sentences 0..5')
    pieces = []
    for a, b in _sentence_spans(text):
        while b - a > max_chars:
            cut = text.rfind(' ', a + max_chars // 2, a + max_chars)
            cut = cut + 1 if cut > a else a + max_chars
            pieces.append((a, cut))
            a = cut
        pieces.append((a, b))
    chunks, current = [], []
    for piece in pieces:
        if current and piece[1] - current[0][0] > max_chars:
            chunks.append(current)
            current = current[-overlap_sentences:] if overlap_sentences else []
            if current and piece[1] - current[0][0] > max_chars:
                current = []
        current.append(piece)
    if current and (not chunks or current != chunks[-1][-len(current):]):
        chunks.append(current)
    rows = [{'index': i, 'start': c[0][0], 'end': c[-1][1], 'sentences': len(c), 'text': text[c[0][0]:c[-1][1]].strip()} for i, c in enumerate(chunks)]
    return Result('text.chunk', {'count': len(rows), 'rows': rows}, 'stdlib.sentence-packer', ['Chunk size is in characters, not tokens; check your embedding model limit.'])


# ------------------------------------------------------------------------------- spelling

def _osa_distance(a, b, limit):
    """Optimal-string-alignment (Damerau-Levenshtein with adjacent transpositions); returns limit+1 when above limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def _deletes(word, distance):
    result, frontier = {word}, {word}
    for _ in range(distance):
        frontier = {w[:i] + w[i + 1:] for w in frontier for i in range(len(w)) if len(w) > 1}
        result |= frontier
    return result


def _vocabulary(vocabulary, corpus, vocabulary_store, config):
    counts = Counter()
    if vocabulary is not None:
        if isinstance(vocabulary, dict):
            for word, freq in vocabulary.items():
                if not isinstance(word, str) or type(freq) is not int or freq < 1:
                    raise ValidationError('vocabulary dict must map words to positive integer frequencies')
                counts[fold_arabic(word.casefold())] += freq
        elif isinstance(vocabulary, list) and all(isinstance(w, str) for w in vocabulary):
            counts.update(fold_arabic(w.casefold()) for w in vocabulary)
        else:
            raise ValidationError('vocabulary must be a list of words or a {word: frequency} dict')
    if corpus is not None:
        if not isinstance(corpus, str):
            raise ValidationError('corpus must be a string')
        counts.update(tokens(corpus, fold=True))
    if vocabulary_store is not None:
        from .documents import KnowledgeBase
        for chunk in KnowledgeBase.load(vocabulary_store, config=config).chunks:
            counts.update(tokens(chunk['text'], fold=True))
    counts = Counter({w: f for w, f in counts.items() if w and not w.isdigit()})
    if not counts:
        raise ValidationError('Provide vocabulary=, corpus= or vocabulary_store=; no built-in lexicon is shipped')
    if len(counts) > 300_000:
        raise ValidationError('Vocabulary larger than 300000 distinct words is not supported')
    return counts


def text_spell(*, text, config, vocabulary=None, corpus=None, vocabulary_store=None, max_distance=2, min_length=3, suggestions=3):
    """Vocabulary-based spelling correction (symmetric-delete candidates + Damerau-Levenshtein ranking).

    Unknown words are replaced by the closest, most frequent vocabulary word. Comparison is done on Arabic-folded
    forms, so variants such as إبراهيم/ابراهيم count as the same word and are NOT flagged.
    """
    _check_text(text, config)
    if type(max_distance) is not int or not 1 <= max_distance <= 3 or type(min_length) is not int or not 2 <= min_length <= 10 or type(suggestions) is not int or not 1 <= suggestions <= 10:
        raise ValidationError('max_distance 1..3, min_length 2..10 and suggestions 1..10 required')
    vocab = _vocabulary(vocabulary, corpus, vocabulary_store, config)
    index = {}
    for word in vocab:
        for d in _deletes(word, max_distance):
            index.setdefault(d, []).append(word)
    corrections, out, last = [], [], 0
    for match in re.finditer(r'[^\W_]+', text, re.UNICODE):
        raw = match.group()
        folded = fold_arabic(raw.casefold())
        if folded in vocab or len(folded) < min_length or folded.isdigit() or any(c.isdigit() for c in folded):
            continue
        candidates = set()
        for d in _deletes(folded, max_distance):
            candidates.update(index.get(d, ()))
        scored = []
        for cand in candidates:
            distance = _osa_distance(folded, cand, max_distance)
            if distance <= max_distance:
                scored.append((distance, -vocab[cand], cand))
        if not scored:
            corrections.append({'word': raw, 'start': match.start(), 'end': match.end(), 'suggestion': None, 'distance': None, 'candidates': []})
            continue
        scored.sort()
        best = scored[0]
        corrections.append({'word': raw, 'start': match.start(), 'end': match.end(), 'suggestion': best[2], 'distance': best[0],
                            'candidates': [{'word': c, 'distance': d, 'frequency': -f} for d, f, c in scored[:suggestions]]})
        out.append(text[last:match.start()])
        out.append(best[2])
        last = match.end()
    out.append(text[last:])
    return Result('text.spell', {'corrected_text': ''.join(out), 'corrections': corrections, 'vocabulary_size': len(vocab)}, 'stdlib.symmetric-delete+osa',
                  ['Corrections are only as good as the supplied vocabulary, are context-free (real-word errors are not detected) and return folded (diacritic-free) vocabulary forms.'])


def register_textkit(registry):
    definitions = [
        ('text.normalize', text_normalize, 'Configurable Arabic/Latin normalisation (diacritics, tatweel, alef/ya/ta, digits, NFKC)', ('text',), None),
        ('text.sentences', text_sentences, 'Arabic/English sentence segmentation with offsets', ('text',), None),
        ('text.chunk', text_chunk, 'Sentence-aware chunking for RAG and long texts', ('text',), None),
        ('text.spell', text_spell, 'Vocabulary-based spelling correction with Arabic folding', ('text',), None),
    ]
    for name, handler, description, required, extra in definitions:
        registry.register(Capability(name, handler, description, required, extra))
