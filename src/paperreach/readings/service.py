from paperreach.values import Rejected

from . import archive
from .contracts import Upload

SCHEMA = archive.SCHEMA


def validate_upload(data):
    return Upload.from_payload(data)


def upload(db, upload):
    staged = {}
    accepted = []
    for reading in upload.readings:
        identity = reading.identity
        if identity not in staged:
            staged[identity] = archive.find(db, upload.edition, identity)
        prior = staged[identity]
        if prior is None:
            staged[identity] = reading
            accepted.append(reading)
        elif prior != reading:
            raise Rejected(f'conflicting mark for {identity}')
    archive.add(db, upload.edition, accepted)
    return {'edition': upload.edition, 'inserted': len(accepted),
            'duplicates': len(upload.readings) - len(accepted)}


def read(db, edition, condition=None):
    return archive.snapshot(db, edition, condition)


def inspection(db, edition, condition):
    rows = read(db, edition, condition)
    return {'edition': edition, 'readings': [row.payload() for row in rows],
            'counts': archive.summarize(rows)}


def coverage(db, edition):
    terms = {}
    for row in read(db, edition):
        terms.setdefault((row.condition, row.coupon), {})[row.edge] = row.usable
    conditions = {}
    for (condition, coupon), edges in terms.items():
        current = conditions.setdefault(condition, {'seen': 0, 'left_only': [], 'right_only': [],
                                                   'complete': 0, 'unusable': []})
        current['seen'] += 1
        left = edges.get('left', False)
        right = edges.get('right', False)
        if left and right:
            current['complete'] += 1
        elif left:
            current['left_only'].append(coupon)
        elif right:
            current['right_only'].append(coupon)
        else:
            current['unusable'].append(coupon)
    return {'edition': edition, 'coverage': conditions}


def seal_for(rows, context):
    return archive.fingerprint(rows, context)


def changes(db, earlier, later, condition):
    before = {row.identity: row for row in read(db, earlier, condition)}
    after = {row.identity: row for row in read(db, later, condition)}
    added = []
    removed = []
    changed = []
    identical = 0
    for identity in sorted(before.keys() | after.keys()):
        first = before.get(identity)
        last = after.get(identity)
        if first is None:
            added.append(last.payload())
        elif last is None:
            removed.append(first.payload())
        elif first != last:
            changed.append({'before': first.payload(), 'after': last.payload()})
        else:
            identical += 1
    return {
        'earlier': earlier,
        'later': later,
        'condition': condition,
        'added': added,
        'removed': removed,
        'changed': changed,
        'identical': identical,
    }
