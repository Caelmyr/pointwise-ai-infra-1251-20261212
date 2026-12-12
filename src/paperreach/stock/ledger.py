from .contracts import Balance, Roll


SCHEMA = '''
CREATE TABLE IF NOT EXISTS rolls (
    roll TEXT PRIMARY KEY,
    grade TEXT NOT NULL,
    lot TEXT NOT NULL,
    length INTEGER NOT NULL CHECK(length > 0),
    leader INTEGER NOT NULL CHECK(leader >= 0),
    kind TEXT NOT NULL CHECK(kind IN ('working', 'reserve')),
    used INTEGER NOT NULL DEFAULT 0 CHECK(used >= 0 AND used <= length),
    retired INTEGER NOT NULL DEFAULT 0 CHECK(retired IN (0,1))
);
CREATE INDEX IF NOT EXISTS rolls_grade_kind ON rolls(grade, kind, roll);
'''


def balance(row):
    if row is None:
        return None
    roll = Roll(row['roll'], row['grade'], row['lot'], row['length'], row['leader'], row['kind'])
    return Balance(roll, row['used'], bool(row['retired']))


def insert(db, roll):
    db.execute('''
        INSERT INTO rolls(roll, grade, lot, length, leader, kind)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (roll.roll, roll.grade, roll.lot, roll.length, roll.leader, roll.kind))


def advance(db, roll, previous, new_edge):
    return db.execute('''
        UPDATE rolls SET used = ?
         WHERE roll = ? AND used = ? AND retired = 0 AND length >= ?
    ''', (new_edge, roll, previous, new_edge)).rowcount == 1


def for_grade(db, grade=None):
    if grade is None:
        return db.execute('SELECT * FROM rolls ORDER BY roll')
    return db.execute('SELECT * FROM rolls WHERE grade = ? ORDER BY roll', (grade,))
