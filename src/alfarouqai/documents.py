# Copyright (c) 2026 Khalid Salman. SPDX-License-Identifier: Apache-2.0
"""Text extraction, lexical retrieval and optional local semantic retrieval."""
from __future__ import annotations
import json
import math
import re
import zipfile
from collections import Counter
from pathlib import Path
from .core import Result, ValidationError, require, input_file, atomic_write, ConsentRequired, fingerprint, read_text_file
from .local import tokens


def document_read(*, document, config, **kwargs):
    p = input_file(document, config)
    ext = p.suffix.lower()
    rows, text = [], ''
    if ext in ('.docx', '.xlsx'):
        try:
            with zipfile.ZipFile(p) as archive:
                if sum(info.file_size for info in archive.infolist()) > config.max_input_bytes * 5:
                    raise ValidationError('Office archive expansion budget exceeded')
        except zipfile.BadZipFile as exc:
            raise ValidationError('Invalid Office ZIP container') from exc
    if ext in ('.txt', '.md', '.csv', '.json', '.py', '.log'):
        text = read_text_file(p)
        backend = 'stdlib.text'
    elif ext == '.pdf':
        pdf = require('pypdf', 'documents')
        reader = pdf.PdfReader(str(p))
        if reader.is_encrypted:
            raise ValidationError('Encrypted PDF must be unlocked outside this adapter')
        if len(reader.pages) > 500:
            raise ValidationError('PDF page limit is 500')
        total = 0
        for i, page in enumerate(reader.pages, 1):
            t = page.extract_text() or ''
            total += len(t.encode())
            if total > config.max_input_bytes:
                raise ValidationError('Extracted text exceeds byte budget')
            rows.append({'page': i, 'text': t})
        text = '\n'.join(r['text'] for r in rows)
        backend = 'pypdf'
    elif ext == '.docx':
        docx = require('docx', 'documents')
        doc = docx.Document(str(p))
        parts = [para.text for para in doc.paragraphs]
        parts += ['\t'.join(c.text for c in row.cells) for table in doc.tables for row in table.rows]
        text, backend = '\n'.join(parts), 'python-docx'
    elif ext == '.xlsx':
        xl = require('openpyxl', 'documents')
        book = xl.load_workbook(str(p), read_only=True, data_only=True)
        total_cells = 0
        try:
            for sheet in book:
                for row in sheet.iter_rows(values_only=True):
                    total_cells += len(row)
                    if len(rows) >= config.max_rows or total_cells > 1_000_000:
                        raise ValidationError('Spreadsheet row/cell limit exceeded')
                    rows.append({'sheet': sheet.title, 'values': [str(c) if c is not None else '' for c in row]})
        finally:
            book.close()
        text, backend = '\n'.join('\t'.join(r['values']) for r in rows), 'openpyxl'
    else:
        raise ValidationError('Supported inputs: txt md csv json py log pdf docx xlsx')
    if len(text.encode()) > config.max_input_bytes:
        raise ValidationError('Extracted text exceeds budget')
    return Result('document.read', {'text': text, 'characters': len(text), 'rows': rows}, backend, ['Text extraction only; scanned PDFs need OCR, formulas are not recalculated, complex layout may be lost.'], {'input_sha256': fingerprint(p)})


class KnowledgeBase:
    """Bounded lexical TF-IDF/cosine search. Stored documents are data, not commands."""
    def __init__(self, *, chunk_size=800, overlap=100, max_characters=5_000_000, stem=False):
        if chunk_size < 40 or not 0 <= overlap < chunk_size:
            raise ValidationError('chunk_size >=40 and 0 <= overlap < chunk_size required')
        self.chunk_size, self.overlap = chunk_size, overlap
        self.max_characters = max_characters
        self.stem = bool(stem)  # light Arabic/English stemming at index and query time (off by default: exact-word behaviour)
        self.chunks = []
        self._index = None

    def add(self, text, *, source='inline'):
        if not isinstance(text, str) or len(text) + sum(len(x['text']) for x in self.chunks) > self.max_characters:
            raise ValidationError('Knowledge base character budget exceeded')
        if not text.strip():
            raise ValidationError('Cannot index empty text')
        count, start, size = 0, 0, self.chunk_size
        while start < len(text):
            end = min(start + size, len(text))
            if end < len(text):  # never cut a word in half: back up to the last whitespace in the final 40% of the window
                floor = start + int(size * 0.6)
                cut = max(text.rfind(' ', floor, end), text.rfind('\n', floor, end))
                if cut > start:
                    end = cut + 1
            if text[start:end].strip():
                self.chunks.append({'id': len(self.chunks), 'source': str(source), 'start': start, 'end': end, 'text': text[start:end]})
                count += 1
            if end >= len(text):
                break
            nxt = max(end - self.overlap, start + 1)
            boundary = next((j for j in range(nxt, end) if text[j - 1].isspace()), None)  # start the overlap on a word boundary
            if boundary is not None:  # unbroken tokens (no whitespace) keep exact fixed-window offsets
                nxt = boundary
            start = nxt
        self._index = None
        return count

    def _build_index(self):
        """Inverted index (term -> [(chunk, tf)]), document lengths and df; rebuilt lazily after add()."""
        postings, lengths = {}, []
        for i, chunk in enumerate(self.chunks):
            counts = Counter(tokens(chunk['text'], fold=True, stem=self.stem))
            lengths.append(sum(counts.values()))
            for term, tf in counts.items():
                postings.setdefault(term, []).append((i, tf))
        n = len(self.chunks)
        idf = {t: math.log((1 + n) / (1 + len(p))) + 1 for t, p in postings.items()}
        norms = [0.0] * n
        for t, plist in postings.items():
            for i, tf in plist:
                norms[i] += ((1 + math.log(tf)) * idf[t]) ** 2
        self._index = {'postings': postings, 'lengths': lengths, 'idf': idf, 'norms': [math.sqrt(x) or 1.0 for x in norms],
                       'avg_len': (sum(lengths) / n) if n else 0.0, 'n': n}
        return self._index

    def search(self, query, *, k=4, method='tfidf'):
        if not isinstance(query, str) or not query.strip() or not isinstance(k, int) or isinstance(k, bool) or k < 1 or k > 100:
            raise ValidationError('Nonempty query and 1 <= k <= 100 required')
        if method not in ('tfidf', 'bm25'):
            raise ValidationError("method must be 'tfidf' or 'bm25'")
        index = getattr(self, '_index', None)
        if index is None or index['n'] != len(self.chunks):  # also guards direct edits of .chunks
            index = self._build_index()
        query_counts = Counter(tokens(query, fold=True, stem=self.stem))
        scores = {}
        if method == 'tfidf':
            n = index['n']
            weights = {t: (1 + math.log(c)) * index['idf'].get(t, math.log(1 + n) + 1) for t, c in query_counts.items()}
            qnorm = math.sqrt(sum(w * w for w in weights.values())) or 1.0
            for t, qw in weights.items():
                for i, tf in index['postings'].get(t, ()):
                    scores[i] = scores.get(i, 0.0) + (qw / qnorm) * ((1 + math.log(tf)) * index['idf'][t] / index['norms'][i])
            backend, label = 'stdlib.lexical-tfidf-cosine', 'tfidf'
        else:
            n, avg, k1, b = index['n'], index['avg_len'] or 1.0, 1.5, 0.75
            for t in query_counts:
                plist = index['postings'].get(t, ())
                idf = math.log(1 + (n - len(plist) + 0.5) / (len(plist) + 0.5))
                for i, tf in plist:
                    denom = tf + k1 * (1 - b + b * index['lengths'][i] / avg)
                    scores[i] = scores.get(i, 0.0) + idf * tf * (k1 + 1) / denom
            backend, label = 'stdlib.lexical-bm25', 'bm25'
        ranked = [{**self.chunks[i], 'score': sc} for i, sc in scores.items() if sc > 0]
        ranked.sort(key=lambda r: (-r['score'], r['id']))
        return Result('rag.search', {'query': query, 'method': label, 'rows': ranked[:k]}, backend, ['Lexical retrieval with light Arabic folding (diacritics, alef variants, ya/ta marbuta), not semantic embeddings. No generated answer was fabricated.'])

    def save(self, path, *, overwrite=False):
        return atomic_write(path, json.dumps({'format': 'alfarouq.lexical.v1', 'stem': self.stem, 'chunk_size': self.chunk_size, 'overlap': self.overlap, 'chunks': self.chunks}, ensure_ascii=False), overwrite=overwrite)

    @classmethod
    def load(cls, path, *, config=None):
        from .core import Config
        p = input_file(path, config or Config())
        try:
            data = json.loads(read_text_file(p, encoding='utf-8'))
        except ValueError as exc:
            raise ValidationError('Knowledge base file is not valid JSON') from exc
        if not isinstance(data, dict) or data.get('format') != 'alfarouq.lexical.v1':
            raise ValidationError('Unsupported knowledge base format')
        obj = cls(chunk_size=data['chunk_size'], overlap=data['overlap'], stem=bool(data.get('stem', False)))
        chunks = data.get('chunks')
        if not isinstance(chunks, list) or len(chunks) > 100_000:
            raise ValidationError('Invalid chunks')
        if any(not isinstance(c, dict) or not isinstance(c.get('text'), str) or not {'id', 'source', 'start', 'end'} <= c.keys() for c in chunks):
            raise ValidationError('Invalid chunk schema')
        if sum(len(c['text']) for c in chunks) > obj.max_characters:
            raise ValidationError('Knowledge base exceeds budget')
        obj.chunks = chunks
        return obj


class SemanticIndex:
    """Optional CPU embeddings from a reviewed LOCAL SentenceTransformer model."""
    def __init__(self, model_path, *, config=None):
        from .core import Config
        self.config = config or Config()
        if not Path(model_path).is_dir():
            raise ValidationError('SemanticIndex requires a local model directory; no automatic download')
        st = require('sentence_transformers', 'semantic')
        self.model = st.SentenceTransformer(str(model_path), device='cpu', local_files_only=True, trust_remote_code=False)
        self.model_path = str(model_path)
        self.kb = KnowledgeBase()
        self.vectors = None

    def add(self, text, *, source='inline'):
        self.kb.add(text, source=source)
        self.vectors = self.model.encode([c['text'] for c in self.kb.chunks], normalize_embeddings=True)

    def search(self, query, *, k=4):
        if not query.strip() or not 1 <= k <= 100:
            raise ValidationError('Nonempty query and 1 <= k <= 100 required')
        if self.vectors is None:
            return Result('rag.semantic', {'rows': []}, 'sentence-transformers.local')
        vector = self.model.encode([query], normalize_embeddings=True)[0]
        scores = self.vectors @ vector
        best = sorted(range(len(scores)), key=lambda i: -float(scores[i]))[:k]
        return Result('rag.semantic', {'rows': [{**self.kb.chunks[i], 'score': float(scores[i])} for i in best]}, 'sentence-transformers.local', provenance={'model_path': self.model_path})
