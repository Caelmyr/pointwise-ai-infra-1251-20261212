from paperreach.evidence import service as evidence
from paperreach.readings import service as readings
from paperreach.values import Rejected, key, record

from . import catalog
from .contracts import Edition

SCHEMA = catalog.SCHEMA


def get(db, edition):
    result = catalog.find(db, key(edition, 'edition'))
    if result is None:
        raise Rejected(f'unknown edition {edition}')
    return result


def reopen(db, data):
    record(data, ('edition',))
    return get(db, data['edition']).payload()


def create(db, data):
    settings = Edition.from_payload(data)
    prior = catalog.find(db, settings.edition)
    if prior is not None:
        if settings != prior.settings:
            raise Rejected('edition label already has different settings')
        return prior.payload()
    if any(item.settings.serial == settings.serial for item in catalog.history(db, *settings.scope)):
        raise Rejected('serial is already registered in this scope')
    catalog.insert(db, settings)
    return get(db, settings.edition).payload()


def seal(db, data):
    record(data, ('edition',))
    issue = get(db, data['edition'])
    if issue.seal is not None:
        return issue.payload()
    settings = issue.settings
    rows = readings.read(db, settings.edition)
    if not any(row.condition == settings.condition for row in rows):
        raise Rejected('edition contains no marks for its condition')
    digest = readings.seal_for(rows, settings.payload())
    db.execute('UPDATE editions SET seal = ?, rows = ? WHERE edition = ?',
               (digest, len(rows), settings.edition))
    return get(db, settings.edition).payload()


def activate(db, data):
    record(data, ('edition',))
    issue = get(db, data['edition'])
    if issue.seal is None:
        raise Rejected('only a sealed edition can be activated')
    report = evidence.report_for(db, issue)
    if report.status != 'qualified':
        raise Rejected(
            'edition evidence is not allowed for new cutting: ' + ', '.join(report.reasons))
    current = catalog.active(db, *issue.settings.scope)
    if current and current.settings.serial > issue.settings.serial:
        raise Rejected('a later edition is already active')
    catalog.set_active(db, issue.settings)
    return issue.payload()


def current(db, station, condition):
    issue = catalog.active(db, key(station, 'station'), key(condition, 'condition'))
    if issue is None:
        raise Rejected('there is no active edition in this scope')
    return issue


def timeline(db, data):
    record(data, ('station', 'condition'))
    scope = key(data['station'], 'station'), key(data['condition'], 'condition')
    active = catalog.active(db, *scope)
    return {'active': active.settings.edition if active else None,
            'editions': [edition.payload() for edition in catalog.history(db, *scope)]}


def upload(db, data):
    upload = readings.validate_upload(data)
    issue = get(db, upload.edition)
    if issue.seal is not None:
        raise Rejected('edition is already sealed')
    return readings.upload(db, upload)


def marks(db, data):
    record(data, ('edition',), ('condition',))
    issue = get(db, data['edition'])
    condition = key(data['condition'], 'condition') if 'condition' in data else None
    return readings.inspection(db, issue.settings.edition, condition)


def coverage(db, data):
    record(data, ('edition',))
    issue = get(db, data['edition'])
    return readings.coverage(db, issue.settings.edition)


def mark_changes(db, data):
    record(data, ('earlier', 'later'))
    earlier = get(db, data['earlier'])
    later = get(db, data['later'])
    if not earlier.seal or not later.seal:
        raise Rejected('only sealed editions can be compared')
    if earlier.settings.scope != later.settings.scope:
        raise Rejected('editions are from different calibration scopes')
    changes = readings.changes(db, earlier.settings.edition, later.settings.edition, earlier.settings.condition)
    return {**changes, 'earlier_seal': earlier.seal, 'later_seal': later.seal}
