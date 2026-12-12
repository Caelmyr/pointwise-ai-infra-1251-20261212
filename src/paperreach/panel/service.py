from paperreach.editions import service as editions
from paperreach.readings import service as readings
from paperreach.values import Rejected, record

from .contracts import Selection
from .moments import Margins


def summarize(marks, settings):
    result = Margins()
    for mark in marks:
        if mark.condition == settings.condition:
            result.push(mark)
    return result.report(settings)


def from_shards(shards, settings):
    combined = Margins()
    for marks in shards:
        chunk = Margins()
        for mark in marks:
            if mark.condition == settings.condition:
                chunk.push(mark)
        combined.merge(chunk)
    return combined.report(settings)


def inspect(db, issue):
    if issue.seal is None:
        raise Rejected('seal the edition before requesting a panel')
    settings = issue.settings
    marks = readings.read(db, settings.edition, settings.condition)
    return summarize(marks, settings)


def show(db, data):
    selection = Selection.from_payload(data)
    issue = editions.get(db, selection.edition)
    return {'edition': selection.edition, 'seal': issue.seal,
            'condition': issue.settings.condition, **inspect(db, issue).payload()}


def compare(db, data):
    record(data, ('earlier', 'later'))
    earlier = editions.get(db, data['earlier'])
    later = editions.get(db, data['later'])
    if earlier.settings.scope != later.settings.scope:
        raise Rejected('select two panels for the same station and condition')
    first = inspect(db, earlier)
    second = inspect(db, later)
    sides = {}
    for side in ('left', 'right'):
        before = getattr(first, side)
        after = getattr(second, side)
        comparable = before.count > 0 and after.count > 0
        sides[side] = {'before': before.payload(), 'after': after.payload(),
                       'shift': str(after.location - before.location) if comparable else None}
    return {'earlier': earlier.settings.edition, 'later': later.settings.edition,
            'earlier_seal': earlier.seal, 'later_seal': later.seal, 'sides': sides,
            'status_before': first.status, 'status_after': second.status}
