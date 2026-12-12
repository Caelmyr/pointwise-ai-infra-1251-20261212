from itertools import islice
import random
from statistics import median
from time import perf_counter_ns
import tracemalloc

from paperreach.actions import execute
from paperreach.editions.contracts import Edition
from paperreach.panel.service import from_shards, summarize
from paperreach.readings.contracts import Reading


def make_marks(points, condition='flat'):
    return [dict(coupon=f'c{index:04}', condition=condition, edge=edge, mark=stamp)
            for index, pair in enumerate(points)
            for edge, stamp in zip(('left', 'right'), pair, strict=True)]


def demo(db):
    edition = {'edition': 'spring', 'station': 'east', 'condition': 'flat', 'serial': 1,
               'nominal': 20, 'tolerance': 6, 'min_pairs': 3}
    execute(db, 'stock-register', {'roll': 'main', 'grade': 'rag', 'lot': 'blue', 'length': 80,
                                  'leader': 6, 'kind': 'working'})
    execute(db, 'edition-open', edition)
    execute(db, 'submit', {'edition': 'spring', 'readings': make_marks([(0, 20), (4, 24), (8, 28)])})
    execute(db, 'edition-seal', {'edition': 'spring'})
    execute(db, 'edition-activate', {'edition': 'spring'})
    report = execute(db, 'panel', {'edition': 'spring'})
    execute(db, 'order-open', {'order': 'mount', 'station': 'east', 'condition': 'flat', 'grade': 'rag',
                               'length': 40, 'trim_limit': 6, 'purpose': 'mount backing'})
    ticket = execute(db, 'prepare', {'order': 'mount', 'roll': 'main'})
    scan = {field: ticket[field] for field in ('order', 'plan', 'roll', 'start', 'end')}
    scan.update(request='ledger-one', operator='desk')
    receipt = execute(db, 'confirm', scan)
    return {'panel': report, 'receipt': receipt,
            'reconciled': execute(db, 'reconcile', {'roll': 'main'})}


def make_panel(size, seed):
    rng = random.Random(seed)
    common = 10**14
    settings = Edition('measure', 'east', 'flat', 1, 20, 6, 3)
    marks = []
    for index in range(size):
        zero = common + rng.randint(-32, 32)
        error = rng.randint(-5, 5)
        marks.append(Reading(f'row-{index}', 'flat', 'left', zero, True))
        marks.append(Reading(f'row-{index}', 'flat', 'right', zero + settings.nominal + error, index % 7 != 0))
    return settings, marks


def chunks(items, width):
    stream = iter(items)
    while block := tuple(islice(stream, width)):
        yield block


def fuzz(size, trials, seed):
    settings, marks = make_panel(size, seed)
    expected = summarize(marks, settings)
    rng = random.Random(seed)
    for trial in range(trials):
        rng.shuffle(marks)
        width = rng.randint(1, len(marks))
        observed = from_shards(chunks(marks, width), settings)
        if observed != expected:
            raise RuntimeError(f'panel mismatch at trial {trial + 1}, chunk width {width}')
    return {'coupons': size, 'marks': len(marks), 'trials': trials, 'seed': seed,
            'status': 'matched', 'panel': expected.payload()}


def bench(size, repeat, width):
    settings, marks = make_panel(size, 92)
    timings = []
    tracemalloc.start()
    try:
        for _ in range(repeat):
            start = perf_counter_ns()
            report = from_shards(chunks(marks, width), settings)
            timings.append(perf_counter_ns() - start)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    rank = (95 * repeat + 99) // 100 - 1
    return {'coupons': size, 'marks': len(marks), 'repeat': repeat, 'chunk': width,
            'marks_per_second': len(marks) * 10**9 / median(timings),
            'p95_ms': sorted(timings)[rank] / 10**6, 'peak_bytes': peak,
            'seen_valid': report.left.count + report.right.count}
