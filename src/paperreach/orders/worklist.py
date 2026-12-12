from .contracts import Ticket, WorkOrder

SCHEMA = '''
CREATE TABLE IF NOT EXISTS work_orders (
    "order" TEXT PRIMARY KEY,
    station TEXT NOT NULL,
    condition TEXT NOT NULL,
    grade TEXT NOT NULL,
    length INTEGER NOT NULL CHECK(length > 0),
    trim_limit INTEGER NOT NULL CHECK(trim_limit >= 0),
    purpose TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','complete','void'))
);
CREATE TABLE IF NOT EXISTS cutting_tickets (
    "order" TEXT NOT NULL REFERENCES work_orders("order"),
    plan INTEGER NOT NULL,
    roll TEXT NOT NULL REFERENCES rolls(roll),
    start INTEGER NOT NULL CHECK(start >= 0),
    end INTEGER NOT NULL CHECK(end > start),
    edition TEXT NOT NULL REFERENCES editions(edition),
    seal TEXT NOT NULL,
    feed_reserve INTEGER NOT NULL DEFAULT 0 CHECK(feed_reserve >= 0),
    PRIMARY KEY ("order", plan)
);
CREATE INDEX IF NOT EXISTS work_orders_station ON work_orders(station, state, "order");
'''


def decode(row):
    return WorkOrder(**{field: row[field] for field in WorkOrder.__dataclass_fields__})


def find(db, ident):
    row = db.execute('SELECT * FROM work_orders WHERE "order" = ?', (ident,)).fetchone()
    return (decode(row), row['state']) if row else None


def insert(db, order):
    db.execute('''
        INSERT INTO work_orders("order", station, condition, grade, length, trim_limit, purpose)
        VALUES (:order,:station,:condition,:grade,:length,:trim_limit,:purpose)
    ''', order.payload())


def list_for(db, station, state):
    return db.execute('SELECT * FROM work_orders WHERE station = ? AND state = ? ORDER BY "order"',
                      (station, state))


def latest(db, ident):
    row = db.execute('SELECT * FROM cutting_tickets WHERE "order" = ? ORDER BY plan DESC LIMIT 1',
                     (ident,)).fetchone()
    return Ticket(**dict(row)) if row else None


def history(db, ident):
    rows = db.execute('SELECT * FROM cutting_tickets WHERE "order" = ? ORDER BY plan', (ident,))
    return [dict(row) for row in rows]


def write_plan(db, ticket):
    db.execute('''
        INSERT INTO cutting_tickets("order", plan, roll, start, end, edition, seal, feed_reserve)
        VALUES (:order,:plan,:roll,:start,:end,:edition,:seal,:feed_reserve)
    ''', ticket.payload())


MIGRATIONS = (
    ('cutting_tickets', 'feed_reserve',
     'ALTER TABLE cutting_tickets ADD COLUMN feed_reserve INTEGER NOT NULL DEFAULT 0'),
)


def resolve(db, ident, state):
    return db.execute('UPDATE work_orders SET state = ? WHERE "order" = ? AND state = ?',
                      (state, ident, 'pending')).rowcount == 1
