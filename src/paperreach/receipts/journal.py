from dataclasses import asdict

from .contracts import CutReceipt

SCHEMA = '''
CREATE TABLE IF NOT EXISTS cut_receipts (
    request TEXT PRIMARY KEY,
    "order" TEXT NOT NULL UNIQUE REFERENCES work_orders("order"),
    plan INTEGER NOT NULL,
    roll TEXT NOT NULL REFERENCES rolls(roll),
    lot TEXT NOT NULL,
    prior_edge INTEGER NOT NULL CHECK(prior_edge >= 0),
    start INTEGER NOT NULL CHECK(start >= prior_edge),
    end INTEGER NOT NULL CHECK(end > start),
    edition TEXT NOT NULL REFERENCES editions(edition),
    seal TEXT NOT NULL,
    operator TEXT NOT NULL,
    leader_reserve INTEGER NOT NULL DEFAULT 0 CHECK(leader_reserve >= 0),
    FOREIGN KEY ("order", plan) REFERENCES cutting_tickets("order", plan),
    UNIQUE (roll, prior_edge),
    UNIQUE (roll, end)
);
'''


def find(db, request):
    row = db.execute('SELECT * FROM cut_receipts WHERE request = ?', (request,)).fetchone()
    return CutReceipt(**dict(row)) if row else None


def by_order(db, order):
    row = db.execute('SELECT * FROM cut_receipts WHERE "order" = ?', (order,)).fetchone()
    return CutReceipt(**dict(row)) if row else None


def store(db, receipt):
    db.execute('''
        INSERT INTO cut_receipts(request,"order",plan,roll,lot,prior_edge,start,end,edition,seal,
                                 operator,leader_reserve)
        VALUES(:request,:order,:plan,:roll,:lot,:prior_edge,:start,:end,:edition,:seal,
               :operator,:leader_reserve)
    ''', asdict(receipt))


def list_on(db, roll=None):
    if roll is None:
        rows = db.execute('SELECT * FROM cut_receipts ORDER BY roll, prior_edge')
    else:
        rows = db.execute('SELECT * FROM cut_receipts WHERE roll = ? ORDER BY prior_edge', (roll,))
    return (CutReceipt(**dict(row)) for row in rows)


MIGRATIONS = (
    ('cut_receipts', 'leader_reserve',
     'ALTER TABLE cut_receipts ADD COLUMN leader_reserve INTEGER NOT NULL DEFAULT 0'),
)
