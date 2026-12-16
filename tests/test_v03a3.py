"""0.3.0a3 regression tests: every defect fixed in this release plus the new offline services.

Each test failed on 0.3.0a1 (defect tests) or covers a new capability. No network, no model weights.
"""
import json
import math
import subprocess
import sys
import time
from pathlib import Path
import pytest
from alfarouqai import (Client, Config, KnowledgeBase, Scheduler, ValidationError, ConsentRequired, __version__)
from alfarouqai.local import tokens, fold_arabic

ROOT = Path(__file__).resolve().parents[1]


def write(path, text):
    Path(path).write_text(text, encoding='utf-8')
    return path


# ------------------------------------------------------------------ defect regressions

def test_arabic_diacritics_do_not_split_words():
    assert tokens('الْعِلْمُ نُورٌ') == ['العلم', 'نور']
    r = Client().run('text.analyze', text='الْعِلْمُ نُورٌ. العلم يرفع البيت.')
    assert r.data['words'] == 5
    assert dict(r.data['keywords'])['العلم'] == 2
    assert 'ال' not in dict(r.data['keywords'])


def test_lexical_search_folds_alef_diacritics_and_ta_marbuta():
    kb = KnowledgeBase()
    kb.add('إبراهيم يحب القراءة في المكتبة العامة. محمد يلعب كرة القدم.', source='a')
    assert kb.search('ابراهيم').data['rows'][0]['text'].startswith('إبراهيم')
    assert kb.search('المَكْتَبَة').data['rows']
    assert fold_arabic('أحمد إلى مدرسة') == 'احمد الي مدرسه'


def test_code_analyze_not_blocked_by_excluded_name_in_ancestor(tmp_path):
    project = tmp_path / 'build' / 'dist' / 'proj'
    project.mkdir(parents=True)
    write(project / 'a.py', 'import os\nos.system("ls")\n')
    r = Client().run('code.analyze', path=str(project))
    assert r.data['parsed_files'] == 1 and r.data['findings'][0]['rule'] == 'dangerous-call'


def test_code_analyze_still_skips_excluded_subdirectories(tmp_path):
    (tmp_path / 'venv').mkdir()
    write(tmp_path / 'venv' / 'x.py', 'eval("1")\n')
    write(tmp_path / 'ok.py', 'x = 1\n')
    r = Client().run('code.analyze', path=str(tmp_path))
    assert [row['file'] for row in r.data['rows']] == ['ok.py']


def test_scheduler_survives_duplicate_job_id(tmp_path):
    with Scheduler(str(tmp_path / 'j.db')) as s:
        s.add('a', 'text.analyze', {'text': 'hi there'}, run_at=0)
        with pytest.raises(ValidationError, match='already exists'):
            s.add('a', 'text.analyze', {'text': 'x'}, run_at=0)
        # Before the fix this raised OperationalError: cannot start a transaction within a transaction.
        s.add('b', 'text.analyze', {'text': 'other text'}, run_at=0)
        done = s.tick().data['rows']
        assert {row['id'] for row in done} == {'a', 'b'} and all(row['status'] == 'completed' for row in done)
        assert s.result('a')['status'] == 'completed'
        with pytest.raises(ValidationError):
            s.result('missing')


def test_scheduler_rejects_non_json_inputs_and_recovers_running(tmp_path):
    with Scheduler(str(tmp_path / 'j.db')) as s:
        with pytest.raises(ValidationError):
            s.add('n', 'text.analyze', {'text': float('nan')}, run_at=0)
        s.add('r', 'text.analyze', {'text': 'hello'}, run_at=0)
        s.db.execute("UPDATE jobs SET status='running' WHERE id='r'")
        s.db.commit()
        assert s.recover_running() == 1
        assert s.tick().data['rows'][0]['status'] == 'completed'


def test_config_rejects_boolean_timeout():
    with pytest.raises(ValidationError):
        Config(timeout=True)
    with pytest.raises(ValidationError):
        Config(max_rows=True)


def test_binary_inputs_raise_validation_error_not_unicode_error(tmp_path):
    (tmp_path / 'bad.csv').write_bytes(b'\xff\xfe\x00bad')
    (tmp_path / 'bad.txt').write_bytes(b'\xff\xfe\x00bad')
    (tmp_path / 'bad.py').write_bytes(b'\xff\xfe\x00bad')
    c = Client()
    for task, key, name in [('data.profile', 'data', 'bad.csv'), ('document.read', 'document', 'bad.txt'), ('code.analyze', 'path', 'bad.py')]:
        with pytest.raises(ValidationError):
            c.run(task, **{key: str(tmp_path / name)})


def test_knowledge_base_load_rejects_corrupt_files(tmp_path):
    write(tmp_path / 'k.json', '{not json')
    with pytest.raises(ValidationError):
        KnowledgeBase.load(tmp_path / 'k.json')
    write(tmp_path / 'l.json', '[1,2]')
    with pytest.raises(ValidationError):
        KnowledgeBase.load(tmp_path / 'l.json')


def test_version_is_single_sourced():
    import re
    assert re.search(r'^version = "%s"$' % re.escape(__version__), (ROOT / 'pyproject.toml').read_text(), re.M)
    from alfarouqai.api import create_app
    pytest.importorskip('fastapi')
    assert create_app(token='x' * 20).version == __version__


# ------------------------------------------------------------------ evaluation

def test_eval_classification_matches_hand_computation(tmp_path):
    write(tmp_path / 'p.csv', 'y,p\na,a\na,a\na,b\nb,b\nb,a\nc,c\n')
    d = Client().run('eval.classification', data=str(tmp_path / 'p.csv'), true_column='y', pred_column='p').data
    assert d['accuracy'] == pytest.approx(4 / 6)
    assert d['per_class']['a'] == {'precision': pytest.approx(2 / 3), 'recall': pytest.approx(2 / 3), 'f1': pytest.approx(2 / 3), 'support': 3}
    assert d['confusion_matrix'] == [[2, 1, 0], [1, 1, 0], [0, 0, 1]]
    assert d['summary']['f1'] == pytest.approx((2 / 3 + 0.5 + 1) / 3)
    weighted = Client().run('eval.classification', data=str(tmp_path / 'p.csv'), true_column='y', pred_column='p', average='weighted').data
    assert weighted['summary']['recall'] == pytest.approx(4 / 6)


def test_eval_classification_agrees_with_sklearn(tmp_path):
    sk = pytest.importorskip('sklearn.metrics')
    y = list('aabbbcccab' * 3)
    q = list('abbbacccaa' * 3)
    write(tmp_path / 'p.csv', 'y,p\n' + '\n'.join(f'{a},{b}' for a, b in zip(y, q)))
    d = Client().run('eval.classification', data=str(tmp_path / 'p.csv'), true_column='y', pred_column='p').data
    assert d['accuracy'] == pytest.approx(sk.accuracy_score(y, q))
    assert d['summary']['f1'] == pytest.approx(sk.f1_score(y, q, average='macro'))
    assert d['confusion_matrix'] == sk.confusion_matrix(y, q, labels=d['labels']).tolist()


def test_eval_classification_errors(tmp_path):
    write(tmp_path / 'p.csv', 'y,p\na,\n')
    with pytest.raises(ValidationError):
        Client().run('eval.classification', data=str(tmp_path / 'p.csv'), true_column='y', pred_column='p')
    with pytest.raises(ValidationError):
        Client().run('eval.classification', data=str(tmp_path / 'p.csv'), true_column='y', pred_column='nope')


def test_eval_regression_values_and_constant_target(tmp_path):
    write(tmp_path / 'r.csv', 'y,p\n1,2\n2,2\n3,5\n')
    d = Client().run('eval.regression', data=str(tmp_path / 'r.csv'), true_column='y', pred_column='p').data
    assert d['mae'] == pytest.approx(1.0) and d['mse'] == pytest.approx(5 / 3) and d['rmse'] == pytest.approx(math.sqrt(5 / 3))
    assert d['r2'] == pytest.approx(1 - 5 / 2) and d['max_error'] == 2
    write(tmp_path / 'c.csv', 'y,p\n1,1\n1,2\n1,3\n')
    r = Client().run('eval.regression', data=str(tmp_path / 'c.csv'), true_column='y', pred_column='p')
    assert r.data['r2'] is None and any('undefined' in w for w in r.warnings)
    write(tmp_path / 'n.csv', 'y,p\n1,x\n')
    with pytest.raises(ValidationError):
        Client().run('eval.regression', data=str(tmp_path / 'n.csv'), true_column='y', pred_column='p')


# ------------------------------------------------------------------ language / correlation

def test_text_language_profiles():
    c = Client()
    ar = c.run('text.language', text='السَّلَامُ عَلَيْكُمْ ٣٢١').data
    assert ar['dominant_script'] == 'arabic' and ar['direction'] == 'rtl' and ar['arabic_diacritics'] > 0 and ar['arabic_indic_digits'] == 3
    en = c.run('text.language', text='Hello world').data
    assert en['dominant_script'] == 'latin' and en['direction'] == 'ltr' and not en['mixed']
    mixed = c.run('text.language', text='مرحبا hello world مرحبا').data
    assert mixed['mixed'] is True
    assert c.run('text.language', text='123 !!!').data['dominant_script'] is None


def test_data_correlate_pearson_and_spearman(tmp_path):
    write(tmp_path / 'c.csv', 'a,b,c,k\n1,2,9,5\n2,4,7,5\n3,6,8,5\n4,8,1,5\n5,10,3,5\n')
    p = Client().run('data.correlate', data=str(tmp_path / 'c.csv'), columns=['a', 'b', 'c']).data
    assert p['matrix'][0][1] == pytest.approx(1.0) and p['rows'][0]['correlation'] == pytest.approx(1.0)
    np = pytest.importorskip('numpy')
    assert p['matrix'][0][2] == pytest.approx(np.corrcoef([1, 2, 3, 4, 5], [9, 7, 8, 1, 3])[0, 1])
    s = Client().run('data.correlate', data=str(tmp_path / 'c.csv'), columns=['a', 'b'], method='spearman').data
    assert s['matrix'][0][1] == pytest.approx(1.0)
    constant = Client().run('data.correlate', data=str(tmp_path / 'c.csv'), columns=['a', 'k']).data
    assert constant['matrix'][0][1] is None
    auto = Client().run('data.correlate', data=str(tmp_path / 'c.csv')).data
    assert auto['columns'] == ['a', 'b', 'c', 'k']
    with pytest.raises(ValidationError):
        Client().run('data.correlate', data=str(tmp_path / 'c.csv'), columns=['a'])


# ------------------------------------------------------------------ offline knowledge base

def test_kb_index_search_roundtrip_with_replace(tmp_path):
    write(tmp_path / 'one.txt', 'المكتبة العامة تفتح صباحاً. إبراهيم يقرأ كتاب الفيزياء.')
    write(tmp_path / 'two.txt', 'Maintenance pumps require weekly inspection.')
    store = tmp_path / 'kb.json'
    c = Client()
    r = c.run('kb.index', document=str(tmp_path / 'one.txt'), store=str(store))
    assert r.data['chunks_added'] == 1
    c.run('kb.index', document=str(tmp_path / 'two.txt'), store=str(store))
    hits = c.run('kb.search', query='ابراهيم الفيزياء', store=str(store)).data['rows']
    assert hits and hits[0]['source'].endswith('one.txt')
    assert c.run('kb.search', query='pumps inspection', store=str(store)).data['rows'][0]['source'].endswith('two.txt')
    with pytest.raises(ValidationError, match='already indexed'):
        c.run('kb.index', document=str(tmp_path / 'one.txt'), store=str(store))
    write(tmp_path / 'one.txt', 'نص جديد تماما عن الجبر.')
    again = c.run('kb.index', document=str(tmp_path / 'one.txt'), store=str(store), replace=True)
    assert again.data['total_chunks'] == 2
    assert not c.run('kb.search', query='الفيزياء', store=str(store)).data['rows']
    assert [x['id'] for x in KnowledgeBase.load(store).chunks] == [0, 1]
    with pytest.raises(ValidationError):
        c.run('kb.search', query='x', store=str(tmp_path / 'missing.json'))


# ------------------------------------------------------------------ cross-validation and persistence

def _classification_csv(path):
    rows = ['x,y,color,label']
    for i in range(60):
        rows.append(f'{i % 10},{i // 10},{"red" if i % 2 else "blue"},{"A" if i % 10 >= 5 else "B"}')
    write(path, '\n'.join(rows))
    return str(path)


def test_ml_crossval_classification_and_regression(tmp_path):
    pytest.importorskip('sklearn')
    pytest.importorskip('pandas')
    data = _classification_csv(tmp_path / 'c.csv')
    r = Client().run('ml.crossval', data=data, target='label', problem='classification', folds=4)
    assert len(r.data['metrics']['accuracy']['folds']) == 4 and r.data['metrics']['accuracy']['mean'] > 0.9
    write(tmp_path / 'r.csv', 'x,t\n' + '\n'.join(f'{i},{2 * i + 1}' for i in range(40)))
    reg = Client().run('ml.crossval', data=str(tmp_path / 'r.csv'), target='t', problem='regression', folds=4)
    assert reg.data['metrics']['r2']['mean'] > 0.9 and reg.data['metrics']['mae']['mean'] >= 0
    with pytest.raises(ValidationError):
        Client().run('ml.crossval', data=data, target='label', problem='classification', folds=1)
    with pytest.raises(ValidationError):
        Client().run('ml.crossval', data=data, target='label', problem='other')


def test_trained_model_save_load_roundtrip(tmp_path):
    pytest.importorskip('skops')
    pytest.importorskip('sklearn')
    from alfarouqai import load_model
    from alfarouqai.ml import train
    model = train(data=_classification_csv(tmp_path / 'c.csv'), target='label', problem='classification', config=Config())
    rows = [{'x': '9', 'y': '1', 'color': 'red'}, {'x': '1', 'y': '1', 'color': 'blue'}]
    expected = [r['prediction'] for r in model.predict(rows).data['rows']]
    with pytest.raises(ConsentRequired):
        model.save(tmp_path / 'm.skops')
    model.save(tmp_path / 'm.skops', consent=True)
    with pytest.raises(FileExistsError):
        model.save(tmp_path / 'm.skops', consent=True)
    with pytest.raises(ConsentRequired):
        load_model(tmp_path / 'm.skops')
    loaded = load_model(tmp_path / 'm.skops', consent=True)
    assert [r['prediction'] for r in loaded.predict(rows).data['rows']] == expected == ['A', 'B']
    write(tmp_path / 'junk.skops', 'not a model')
    with pytest.raises(ValidationError):
        load_model(tmp_path / 'junk.skops', consent=True)


def test_text_model_save_load_roundtrip(tmp_path):
    pytest.importorskip('skops')
    pytest.importorskip('sklearn')
    from alfarouqai import load_model
    rows = ['text,label'] + [f'منتج رائع وممتاز رقم {i},pos' for i in range(12)] + [f'خدمة سيئة ومزعجة رقم {i},neg' for i in range(12)]
    write(tmp_path / 't.csv', '\n'.join(rows))
    model = Client().text_train(data=str(tmp_path / 't.csv'), text_column='text', target='label')
    expected = model.predict(['منتج رائع جدا']).data['rows'][0]['prediction']
    model.save(tmp_path / 't.skops', consent=True)
    loaded = load_model(tmp_path / 't.skops', consent=True)
    assert loaded.predict(['منتج رائع جدا']).data['rows'][0]['prediction'] == expected == 'pos'


# ------------------------------------------------------------------ model cache verification

def test_models_verify_detects_tampering(tmp_path, monkeypatch):
    import hashlib
    from alfarouqai import models
    monkeypatch.setenv('ALFAROUQ_MODEL_HOME', str(tmp_path))
    assert models.verify('smollm2-135m') == {'model': 'smollm2-135m', 'cached': False, 'ok': False, 'problems': ['not cached']}
    root = tmp_path / 'smollm2-135m'
    root.mkdir()
    (root / 'w.safetensors').write_bytes(b'abc')
    record = {'model': 'smollm2-135m', 'revision': 'r1', 'files': [{'name': 'w.safetensors', 'bytes': 3, 'sha256': hashlib.sha256(b'abc').hexdigest()}]}
    (root / 'alfarouq-model.json').write_text(json.dumps(record))
    assert models.verify('smollm2-135m')['ok'] is True
    (root / 'w.safetensors').write_bytes(b'abd')
    assert 'sha256 changed' in models.verify('smollm2-135m')['problems'][0]
    (root / 'w.safetensors').unlink()
    assert 'missing' in models.verify('smollm2-135m')['problems'][0]
    with pytest.raises(ValidationError):
        models.verify('unknown-model')


# ------------------------------------------------------------------ API

def test_api_rate_limit_capabilities_and_new_task():
    pytest.importorskip('fastapi')
    from fastapi.testclient import TestClient
    from alfarouqai.api import create_app, RateLimiter
    token = 'k' * 20
    auth = {'Authorization': 'Bearer ' + token}
    api = TestClient(create_app(token=token))
    caps = api.get('/v1/capabilities', headers=auth)
    assert caps.status_code == 200 and {t['name'] for t in caps.json()['tasks']} >= {'text.analyze', 'text.language'}
    assert api.get('/v1/capabilities').status_code == 401
    ok = api.post('/v1/run', json={'task': 'text.language', 'inputs': {'text': 'مرحبا'}}, headers=auth)
    assert ok.status_code == 200 and ok.json()['data']['dominant_script'] == 'arabic'
    limited = TestClient(create_app(token=token, rate_limit_per_minute=3))
    codes = [limited.post('/v1/run', json={'task': 'text.analyze', 'inputs': {'text': 'x'}}, headers=auth).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert limited.post('/v1/run', json={}, headers=auth).headers['Retry-After'] == '60'
    # Failed authentication also consumes the budget, so brute forcing is throttled.
    brute = TestClient(create_app(token=token, rate_limit_per_minute=2))
    assert [brute.get('/v1/capabilities', headers={'Authorization': 'Bearer wrong'}).status_code for _ in range(3)] == [401, 401, 429]
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert limiter.allow('a') and limiter.allow('a') and not limiter.allow('a') and limiter.allow('b')
    now[0] = 61
    assert limiter.allow('a')
    with pytest.raises(ValidationError):
        create_app(token=token, rate_limit_per_minute=-1)
    assert api.post('/v1/run', content=b'\xff\xfe', headers=auth).status_code == 422


def test_api_non_ascii_authorization_header_is_rejected_cleanly():
    pytest.importorskip('fastapi')
    from fastapi.testclient import TestClient
    from alfarouqai.api import create_app
    api = TestClient(create_app(token='k' * 20))
    assert api.get('/v1/capabilities', headers={'Authorization': 'Bearer é'.encode('latin-1')}).status_code == 401


def test_cli_serve_real_server_roundtrip(tmp_path):
    pytest.importorskip('fastapi')
    pytest.importorskip('uvicorn')
    import os, socket, urllib.request
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, ALFAROUQ_API_KEY='s' * 24)
    proc = subprocess.Popen([sys.executable, '-m', 'alfarouqai', 'serve', '--port', str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 20
        body = None
        while time.time() < deadline and body is None:
            try:
                body = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2))
            except OSError:
                time.sleep(0.3)
        assert body and body['status'] == 'ok' and body['version'] == __version__
        request = urllib.request.Request(f'http://127.0.0.1:{port}/v1/run', data=json.dumps({'task': 'text.analyze', 'inputs': {'text': 'hello hello world'}}).encode(),
                                         headers={'Authorization': 'Bearer ' + 's' * 24, 'Content-Type': 'application/json'})
        assert json.load(urllib.request.urlopen(request, timeout=5))['data']['words'] == 3
    finally:
        proc.terminate()
        proc.wait(10)


def test_cli_serve_refuses_remote_bind_and_missing_key():
    pytest.importorskip('fastapi')
    env_no_key = {k: v for k, v in __import__('os').environ.items() if k != 'ALFAROUQ_API_KEY'}
    p = subprocess.run([sys.executable, '-m', 'alfarouqai', 'serve', '--host', '0.0.0.0'], capture_output=True, text=True, env=dict(env_no_key, ALFAROUQ_API_KEY='s' * 24))
    assert p.returncode == 2 and 'allow-remote-bind' in p.stderr
    p = subprocess.run([sys.executable, '-m', 'alfarouqai', 'serve'], capture_output=True, text=True, env=env_no_key)
    assert p.returncode == 2 and 'ALFAROUQ_API_KEY' in p.stderr


def test_cli_models_verify_offline(tmp_path):
    env = dict(__import__('os').environ, ALFAROUQ_MODEL_HOME=str(tmp_path))
    p = subprocess.run([sys.executable, '-m', 'alfarouqai', 'models', '--verify', 'whisper-tiny'], capture_output=True, text=True, env=env)
    assert p.returncode == 0 and json.loads(p.stdout)['cached'] is False


def test_logging_uses_stdlib_logger(caplog):
    import logging
    with caplog.at_level(logging.DEBUG, logger='alfarouqai'):
        Client().run('text.analyze', text='hello')
    assert any('task=text.analyze' in r.getMessage() for r in caplog.records)


# ------------------------------------------------------------------ OCR, recommend, audio edge cases

TSV_HEADER = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'


def test_ocr_quote_characters_do_not_merge_rows(tmp_path, monkeypatch):
    """0.3.0a1 parsed Tesseract TSV with CSV quoting, so a word starting with a quote swallowed later lines."""
    import shutil, types
    from alfarouqai import vision
    image = tmp_path / 'i.png'
    image.write_bytes(b'x')
    tsv = TSV_HEADER + '5\t1\t1\t1\t1\t1\t10\t10\t50\t20\t96.0\t"Hello"\n5\t1\t1\t1\t1\t2\t70\t10\t50\t20\t95.0\tworld\n5\t1\t1\t1\t2\t1\t10\t40\t60\t20\t93.0\tsecond\n'
    monkeypatch.setattr(shutil, 'which', lambda name: '/usr/bin/tesseract')
    monkeypatch.setattr(vision.subprocess, 'run', lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=tsv, stderr=''))
    r = Client().run('vision.ocr', image=str(image))
    assert r.data['text'] == '"Hello" world\nsecond'
    assert [row['text'] for row in r.data['rows']] == ['"Hello"', 'world', 'second']


@pytest.mark.system
def test_ocr_real_tesseract_with_quotes(tmp_path):
    import shutil
    if not shutil.which('tesseract'):
        pytest.skip('tesseract not installed')
    PIL = pytest.importorskip('PIL.Image')
    from PIL import ImageDraw, ImageFont
    font = None
    for candidate in ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/dejavu/DejaVuSans.ttf'):
        if Path(candidate).exists():
            font = ImageFont.truetype(candidate, 40)
    if font is None:
        pytest.skip('no TrueType font available')
    im = PIL.new('RGB', (700, 200), 'white')
    draw = ImageDraw.Draw(im)
    draw.text((10, 10), '"Hello" world', fill='black', font=font)
    draw.text((10, 100), 'second line here', fill='black', font=font)
    im.save(tmp_path / 'q.png')
    text = Client().run('vision.ocr', image=str(tmp_path / 'q.png')).data['text']
    assert 'world' in text and 'second line here' in text and '\t' not in text


def test_audio_info_rejects_zero_sample_rate(tmp_path):
    import struct
    header = b'RIFF' + struct.pack('<I', 36) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, 0, 0, 2, 16) + b'data' + struct.pack('<I', 0)
    (tmp_path / 'z.wav').write_bytes(header)
    with pytest.raises(ValidationError):
        Client().run('audio.info', audio=str(tmp_path / 'z.wav'))


def test_recommend_equivalent_and_scales(tmp_path):
    pytest.importorskip('numpy')
    rows = ['user,item,rating']
    for u in range(300):
        for i in range(20):
            if (u * 7 + i * 3) % 5 < 3:
                rows.append(f'u{u},i{i},{1 + (u + i) % 5}')
    write(tmp_path / 'r.csv', '\n'.join(rows))
    started = time.perf_counter()
    r = Client().run('data.recommend', data=str(tmp_path / 'r.csv'), user='u1', user_column='user', item_column='item', rating_column='rating')
    assert time.perf_counter() - started < 5
    seen = {line.split(',')[1] for line in rows[1:] if line.startswith('u1,')}
    assert r.data['rows'] and not ({x['item'] for x in r.data['rows']} & seen)


def test_database_profile_works_without_loadable_extension_support(tmp_path, monkeypatch):
    """Python builds without loadable SQLite extensions have no Connection.enable_load_extension."""
    import sqlite3
    from alfarouqai import developer
    db = tmp_path / 'a.db'
    con = sqlite3.connect(db)
    con.execute('create table t(a)')
    con.execute('insert into t values (1)')
    con.commit()
    con.close()

    class Proxy:
        def __init__(self, real):
            self._real = real
        def __getattr__(self, name):
            if name == 'enable_load_extension':
                raise AttributeError(name)
            return getattr(self._real, name)

    fake = type('FakeSqlite', (), {'connect': staticmethod(lambda *a, **k: Proxy(sqlite3.connect(*a, **k))), 'DatabaseError': sqlite3.DatabaseError})
    monkeypatch.setattr(developer, 'sqlite3', fake)
    r = Client().run('database.profile', database=str(db))
    assert r.data['rows'][0]['table'] == 't' and r.data['rows'][0]['row_count'] == 1


def test_database_profile_rejects_non_database_file(tmp_path):
    write(tmp_path / 'x.db', 'this is not a sqlite database at all' * 10)
    with pytest.raises(ValidationError):
        Client().run('database.profile', database=str(tmp_path / 'x.db'))


def test_core_services_work_with_all_network_connections_blocked(tmp_path, monkeypatch):
    """Offline guarantee: core services never open sockets."""
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError('network access attempted')
    monkeypatch.setattr(socket.socket, 'connect', refuse)
    monkeypatch.setattr(socket, 'create_connection', refuse)
    write(tmp_path / 'd.txt', 'المكتبة العامة تفتح صباحاً')
    write(tmp_path / 'p.csv', 'y,p\na,a\nb,a\n')
    write(tmp_path / 'n.csv', 'a,b\n1,2\n2,4\n3,7\n')
    c = Client()
    assert c.run('text.analyze', text='مرحبا').data['words'] == 1
    assert c.run('text.language', text='hello').data['dominant_script'] == 'latin'
    assert c.run('eval.classification', data=str(tmp_path / 'p.csv'), true_column='y', pred_column='p').data['accuracy'] == 0.5
    assert c.run('data.correlate', data=str(tmp_path / 'n.csv')).data['observations'] == 3
    c.run('kb.index', document=str(tmp_path / 'd.txt'), store=str(tmp_path / 'kb.json'))
    assert c.run('kb.search', query='المكتبة', store=str(tmp_path / 'kb.json')).data['rows']
    # Network-capable services refuse by default instead of silently connecting.
    with pytest.raises(ConsentRequired):
        c.run('llm.chat', prompt='hello')


# ------------------------------------------------------------------ packaging consistency

def test_dependency_table_matches_pyproject_and_all_covers_every_runtime_extra():
    import tomllib
    from alfarouqai.dependencies import EXTRAS
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']['optional-dependencies']
    runtime = {k: v for k, v in project.items() if k not in ('all', 'dev')}
    assert {k: v for k, v in EXTRAS.items() if k not in ('all', 'dev')} == runtime, 'EXTRAS drifted from pyproject.toml'
    assert set(EXTRAS['dev']) == set(project['dev'])
    inner = project['all'][0]
    listed = set(inner[inner.index('[') + 1:inner.index(']')].split(','))
    assert listed == set(runtime), f'[all] must include every runtime extra; differs by {listed ^ set(runtime)}'


def test_every_extra_named_in_code_exists():
    import re, tomllib
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']['optional-dependencies']
    used = set()
    for source in (ROOT / 'src' / 'alfarouqai').glob('*.py'):
        used |= set(re.findall(r"require\('[A-Za-z0-9_.]+',\s*'([a-z]+)'\)", source.read_text(encoding='utf-8')))
    assert used <= set(project), f'code asks users to install unknown extras: {used - set(project)}'


# ------------------------------------------------------------------ local LLM plumbing with a tiny random model (no downloads)

@pytest.fixture(scope='module')
def tiny_model_dir(tmp_path_factory):
    """A 1-layer random GPT-2 + locally trained BPE tokenizer. Verifies plumbing only; output is meaningless."""
    pytest.importorskip('torch')
    transformers = pytest.importorskip('transformers')
    tokenizers = pytest.importorskip('tokenizers')
    from tokenizers import Tokenizer, models, pre_tokenizers, trainers
    root = tmp_path_factory.mktemp('tiny')
    tok = Tokenizer(models.BPE(unk_token='<unk>'))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    corpus = ['hello world token filler words text category positive negative question answer system user assistant'] * 20
    tok.train_from_iterator(corpus, trainers.BpeTrainer(vocab_size=200, special_tokens=['<unk>', '<eos>']))
    fast = transformers.PreTrainedTokenizerFast(tokenizer_object=tok, unk_token='<unk>', eos_token='<eos>', pad_token='<eos>')
    config = transformers.GPT2Config(vocab_size=len(fast), n_layer=1, n_head=2, n_embd=16, n_positions=2048, bos_token_id=1, eos_token_id=1)
    model = transformers.GPT2LMHeadModel(config)
    model.save_pretrained(root, safe_serialization=True)
    fast.save_pretrained(root)
    return root


def test_local_language_model_generate_and_rank_run_real_torch_forward_passes(tiny_model_dir):
    from alfarouqai.language import LocalLanguageModel
    with LocalLanguageModel(config=Config(), model_path=tiny_model_dir) as lm:
        out = lm.generate('hello world', max_new_tokens=4)
        assert out.data['generated_tokens'] <= 4 and out.provenance['actual_weight_inference'] is True
        ranked = lm.rank('hello world', ['positive', 'negative'])
        assert {r['label'] for r in ranked.data['rows']} == {'positive', 'negative'}
        assert sum(r['relative_score'] for r in ranked.data['rows']) == pytest.approx(1.0)


def test_local_language_model_keeps_the_end_of_overlong_prompts(tiny_model_dir):
    """0.3.0a2 truncated on the right, dropping the question and the generation prompt."""
    from alfarouqai.language import LocalLanguageModel
    with LocalLanguageModel(config=Config(max_input_bytes=200_000), model_path=tiny_model_dir) as lm:
        seen = {}
        original = lm.model.generate
        def spy(**kwargs):
            seen['ids'] = kwargs['input_ids'][0].tolist()
            return original(**kwargs)
        lm.model.generate = spy
        lm.generate('filler ' * 3000 + 'question answer', max_new_tokens=2)
        assert len(seen['ids']) == 1024
        tail = lm.tokenizer.decode(seen['ids'][-12:])
        assert 'question' in tail and 'answer' in tail, tail  # right-truncation would leave only 'filler' tokens
