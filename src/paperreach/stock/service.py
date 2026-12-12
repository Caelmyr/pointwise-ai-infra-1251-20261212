from paperreach.values import Rejected, key, record

from . import ledger
from .contracts import FitRequest, Roll

SCHEMA = ledger.SCHEMA


def get(db, roll):
    ident = key(roll, 'roll')
    row = db.execute('SELECT * FROM rolls WHERE roll = ?', (ident,)).fetchone()
    item = ledger.balance(row)
    if item is None:
        raise Rejected(f'unknown roll {ident}')
    return item


def detail(db, data):
    record(data, ('roll',))
    return get(db, data['roll']).payload()


def register(db, data):
    candidate = Roll.from_payload(data)
    existing = db.execute('SELECT * FROM rolls WHERE roll = ?', (candidate.roll,)).fetchone()
    if existing is not None:
        balance = ledger.balance(existing)
        if balance.material != candidate:
            raise Rejected('roll label already records different material')
        return balance.payload()
    ledger.insert(db, candidate)
    return get(db, candidate.roll).payload()


def overview(db, data):
    record(data, (), ('grade',))
    grade = key(data['grade'], 'grade') if 'grade' in data else None
    rolls = [ledger.balance(row).payload() for row in ledger.for_grade(db, grade)]
    available = [roll for roll in rolls if not roll['retired']]
    return {
        'rolls': rolls,
        'working_available': sum(roll['remaining'] for roll in available if roll['kind'] == 'working'),
        'reserve_available': sum(roll['remaining'] for roll in available if roll['kind'] == 'reserve'),
    }


def balances_for_grade(db, grade):
    return [ledger.balance(row) for row in ledger.for_grade(db, grade)]


def retire(db, data):
    record(data, ('roll',))
    item = get(db, data['roll'])
    db.execute('UPDATE rolls SET retired = 1 WHERE roll = ?', (item.material.roll,))
    return get(db, item.material.roll).payload()


def next_span(balance, length):
    if balance.retired:
        raise Rejected('roll has been retired')
    if length <= 0 or length > balance.remaining:
        raise Rejected('requested piece does not fit')
    return balance.used, balance.used + length


def planned_cut(balance, length, feed_reserve):
    """Geometry for one confirmation against the live roll frontier.

    The registered leader sits before the unused start and never occupies face
    stock. It can absorb the feed-side reserve only while the roll is untouched;
    any remaining reserve becomes trim waste inside the face range.
    """
    if balance.retired:
        raise Rejected('roll has been retired')
    if length <= 0:
        raise Rejected('requested piece must be positive')
    leader_available = balance.material.leader if balance.used == 0 else 0
    from_leader = min(feed_reserve, leader_available)
    trim = feed_reserve - from_leader
    start = balance.used + trim
    end = start + length
    if end > balance.material.length:
        raise Rejected('requested piece does not fit')
    return {'start': start, 'end': end, 'trim': trim, 'leader_reserve': from_leader,
            'feed_reserve': feed_reserve, 'remaining_after': balance.material.length - end}


def debit(db, balance, end):
    if not balance.used < end <= balance.material.length:
        raise Rejected('invalid stock debit')
    if not ledger.advance(db, balance.material.roll, balance.used, end):
        raise Rejected('roll balance changed before confirmation')


def fit(db, data):
    query = FitRequest.from_payload(data)
    options = []
    for row in ledger.for_grade(db, query.grade):
        balance = ledger.balance(row)
        if balance.retired or balance.remaining < query.piece:
            continue
        if query.kind is not None and balance.material.kind != query.kind:
            continue
        start, end = next_span(balance, query.piece)
        options.append({'roll': balance.material.roll, 'kind': balance.material.kind,
                        'lot': balance.material.lot, 'start': start, 'end': end,
                        'remaining_after': balance.remaining - query.piece})
    return {'grade': query.grade, 'piece': query.piece, 'options': options}
