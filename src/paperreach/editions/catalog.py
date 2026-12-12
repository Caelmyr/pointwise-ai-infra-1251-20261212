from .contracts import Edition, Issue


SCHEMA = '''
CREATE TABLE IF NOT EXISTS editions (
    edition TEXT PRIMARY KEY,
    station TEXT NOT NULL,
    condition TEXT NOT NULL,
    serial INTEGER NOT NULL CHECK(serial > 0),
    nominal INTEGER NOT NULL CHECK(nominal > 0),
    tolerance INTEGER NOT NULL CHECK(tolerance >= 0),
    min_pairs INTEGER NOT NULL CHECK(min_pairs > 0),
    seal TEXT,
    rows INTEGER NOT NULL DEFAULT 0,
    UNIQUE(station, condition, serial)
);
CREATE TABLE IF NOT EXISTS active_editions (
    station TEXT NOT NULL,
    condition TEXT NOT NULL,
    edition TEXT NOT NULL REFERENCES editions(edition),
    PRIMARY KEY (station, condition)
);
'''


def decode(row):
    if row is None:
        return None
    fields = Edition.__dataclass_fields__
    settings = Edition(**{field: row[field] for field in fields})
    return Issue(settings, row['seal'], row['rows'])


def find(db, edition):
    return decode(db.execute('SELECT * FROM editions WHERE edition = ?', (edition,)).fetchone())


def insert(db, edition):
    db.execute('''
        INSERT INTO editions(edition, station, condition, serial, nominal, tolerance, min_pairs)
        VALUES (:edition,:station,:condition,:serial,:nominal,:tolerance,:min_pairs)
    ''', edition.payload())


def history(db, station, condition):
    rows = db.execute('''
        SELECT * FROM editions WHERE station = ? AND condition = ? ORDER BY serial
    ''', (station, condition))
    return map(decode, rows)


def active(db, station, condition):
    return decode(db.execute('''
        SELECT editions.* FROM active_editions JOIN editions USING (edition)
        WHERE active_editions.station = ? AND active_editions.condition = ?
    ''', (station, condition)).fetchone())


def set_active(db, edition):
    db.execute('''
        INSERT INTO active_editions(station, condition, edition) VALUES (?, ?, ?)
        ON CONFLICT(station, condition) DO UPDATE SET edition = excluded.edition
    ''', (*edition.scope, edition.edition))
