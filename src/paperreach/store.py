"""Transaction boundary for both operator interfaces."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from paperreach.editions import service as editions
from paperreach.orders import service as orders
from paperreach.readings import service as readings
from paperreach.receipts import service as receipts
from paperreach.stock import service as stock

SCHEMA = '\n'.join((stock.SCHEMA, editions.SCHEMA, readings.SCHEMA, orders.SCHEMA, receipts.SCHEMA))


@contextmanager
def connection(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys = ON')
        yield db
    finally:
        db.close()


def initialize(path):
    if path != ':memory:':
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connection(path) as db:
        install(db)


def install(db):
    db.execute('PRAGMA journal_mode = WAL')
    db.executescript('BEGIN IMMEDIATE;\n' + SCHEMA + '\nCOMMIT;')


@contextmanager
def transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
