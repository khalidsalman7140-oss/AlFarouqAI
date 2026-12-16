"""Measured wall-time and peak Python memory for core services on synthetic data.

Run: python scripts/benchmark.py [--out reports/benchmark.json]
Numbers describe THIS machine and synthetic inputs only; they are not guarantees.
"""
import argparse, json, platform, random, sys, tempfile, time, tracemalloc
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from alfarouqai import Client, Config, __version__


def measure(name, fn):
    tracemalloc.start()
    started = time.perf_counter()
    fn()
    elapsed = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {'case': name, 'seconds': round(elapsed, 3), 'peak_python_memory_mib': round(peak / 1048576, 1)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out')
    args = parser.parse_args()
    random.seed(7)
    work = Path(tempfile.mkdtemp())
    client = Client(Config(max_rows=1_000_000))
    rows = 100_000
    (work / 'wide.csv').write_text('a,b,c,d,label,pred\n' + '\n'.join(
        f'{random.random():.5f},{random.random():.5f},{random.random():.5f},{random.random():.5f},{random.choice("xyz")},{random.choice("xyz")}' for _ in range(rows)))
    words = 'العلم نور والجهل ظلام المكتبة الكتاب القراءة المعرفة الفهم Python data model'.split()
    text = ' '.join(random.choice(words) for _ in range(150_000)) + '.'
    (work / 'doc.txt').write_text(text, encoding='utf-8')
    results = [
        measure('data.profile 100k rows', lambda: client.run('data.profile', data=str(work / 'wide.csv'))),
        measure('data.correlate 100k rows x 4 cols', lambda: client.run('data.correlate', data=str(work / 'wide.csv'), columns=['a', 'b', 'c', 'd'])),
        measure('eval.classification 100k rows', lambda: client.run('eval.classification', data=str(work / 'wide.csv'), true_column='label', pred_column='pred')),
        measure(f'text.analyze {len(text) // 1024} KiB Arabic/English', lambda: client.run('text.analyze', text=text)),
        measure('kb.index ~1 MiB document', lambda: client.run('kb.index', document=str(work / 'doc.txt'), store=str(work / 'kb.json'))),
        measure('kb.search over indexed document', lambda: client.run('kb.search', query='المكتبة القراءة', store=str(work / 'kb.json'))),
    ]
    report = {'version': __version__, 'python': sys.version.split()[0], 'platform': platform.platform(), 'results': results,
              'note': 'Synthetic data, single run, tracemalloc counts Python allocations only.'}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
