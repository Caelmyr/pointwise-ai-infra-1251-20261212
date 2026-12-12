from collections import Counter
from hashlib import sha256
import json

from .contracts import Reading

SCHEMA = '''
CREATE TABLE IF NOT EXISTS marks (
    edition TEXT NOT NULL REFERENCES editions(edition),
    condition TEXT NOT NULL,
    coupon TEXT NOT NULL,
    edge TEXT NOT NULL,
    mark INTEGER,
    usable INTEGER NOT NULL CHECK(usable IN (0, 1)),
    PRIMARY KEY (edition, condition, coupon, edge)
) WITHOUT ROWID;
'''


def decode(row):
    return Reading(row['coupon'], row['condition'], row['edge'], row['mark'], bool(row['usable']))


def snapshot(db, edition, condition=None):
    query = 'SELECT * FROM marks WHERE edition = ?'
    if condition is None:
        rows = db.execute(query + ' ORDER BY condition, coupon, edge', (edition,))
    else:
        rows = db.execute(query + ' AND condition = ? ORDER BY coupon, edge', (edition, condition))
    return tuple(map(decode, rows))


def add(db, edition, rows):
    db.executemany('''
        INSERT INTO marks (edition, condition, coupon, edge, mark, usable)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', ((edition, *row.identity, row.mark, row.usable) for row in rows))


def find(db, edition, identity):
    row = db.execute('''
        SELECT * FROM marks WHERE edition = ? AND condition = ? AND coupon = ? AND edge = ?
    ''', (edition, *identity)).fetchone()
    return decode(row) if row else None


def summarize(rows):
    counts = Counter((row.condition, row.edge, row.usable) for row in rows)
    return [dict(condition=condition, edge=edge, usable=usable, count=count)
            for (condition, edge, usable), count in sorted(counts.items())]


def fingerprint(rows, context):
    encoder = json.JSONEncoder(ensure_ascii=True, separators=(',', ':'), sort_keys=True)
    digest = sha256(encoder.encode(context).encode('ascii'))
    for row in rows:
        digest.update(b'\n')
        digest.update(encoder.encode(row.payload()).encode('ascii'))
    return digest.hexdigest()
