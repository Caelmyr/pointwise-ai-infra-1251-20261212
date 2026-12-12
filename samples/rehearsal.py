"""End-to-end rehearsal for the PaperReach cutting-evidence workflow.

Run either through the same use-case entry the CLI uses, or over the real HTTP
server with a restart in the middle:

    python3 samples/rehearsal.py                 # in-process use-case transport
    python3 samples/rehearsal.py --http          # HTTP transport, server restarted
    python3 samples/rehearsal.py --db run.sqlite # keep the ledger for inspection

The script only uses the Python standard library and never touches the network
except the loopback HTTP server it starts itself.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from paperreach.actions import BY_VERB, execute  # noqa: E402
from paperreach.store import connection, initialize  # noqa: E402
from paperreach.values import Rejected  # noqa: E402


def coupon_reading(coupon, edge, mark):
    return {'coupon': coupon, 'condition': 'flat', 'edge': edge, 'mark': mark}


def pair_readings(pairs, names='abc'):
    return [dict(coupon_reading(names[index], edge, value))
            for index, pair in enumerate(pairs)
            for edge, value in zip(('left', 'right'), pair, strict=True)]


class CheckFailure(AssertionError):
    pass


def check(label, condition, detail=''):
    if not condition:
        raise CheckFailure(f'{label} failed {detail}')
    print(f'  ok  {label}')


class UseCaseTransport:
    def __init__(self, path):
        initialize(path)
        self._context = connection(path)
        self.db = self._context.__enter__()

    def call(self, verb, payload):
        return execute(self.db, verb, payload)

    def expect_reject(self, verb, payload, fragment):
        try:
            self.call(verb, payload)
        except Rejected as error:
            check(f'{verb} rejected ({fragment})', fragment in str(error), str(error))
            return
        raise CheckFailure(f'{verb} should have been rejected')

    def close(self):
        self.db.__exit__(None, None, None)


class HttpTransport:
    def __init__(self, path):
        self.path = path
        self.env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
        self.proc = None
        self.port = 24932
        self.start()

    def start(self):
        self.proc = subprocess.Popen(
            [sys.executable, '-m', 'paperreach', '--db', self.path, 'serve',
             '--host', '127.0.0.1', '--port', str(self.port)],
            cwd=ROOT, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                self.raw('GET', '/healthz', None)
                return
            except OSError:
                time.sleep(0.1)
        raise CheckFailure('HTTP server did not become ready')

    def raw(self, method, route, payload):
        url = f'http://127.0.0.1:{self.port}{route}'
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode('utf-8'))

    def call(self, verb, payload):
        action = BY_VERB[verb]
        if action.mutates:
            return self.raw('POST', action.path, payload)
        query = urllib.parse.urlencode(payload)
        return self.raw('GET', f'{action.path}?{query}', None)

    def expect_reject(self, verb, payload, fragment):
        action = BY_VERB[verb]
        try:
            self.call(verb, payload)
        except urllib.error.HTTPError as error:
            body = json.loads(error.read().decode('utf-8'))
            check(f'{verb} rejected over HTTP ({fragment})', fragment in body['error'], body['error'])
            return
        raise CheckFailure(f'{verb} should have been rejected over HTTP')

    def restart(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)
        self.start()
        print('  ok  service closed and reopened')

    def close(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)


EDITION_BASE = {'station': 'east', 'condition': 'flat',
                'nominal': 20, 'tolerance': 6, 'min_pairs': 3}


def open_seal_activate(transport, edition, serial, readings, *, activate=True, sharded=False):
    transport.call('edition-open', {'edition': edition, 'serial': serial, **EDITION_BASE})
    if sharded:
        # Split one logical upload into shards, out of order, with a replay.
        transport.call('submit', {'edition': edition, 'readings': readings[::2]})
        transport.call('submit', {'edition': edition, 'readings': readings[1::2]})
        replay = transport.call('submit', {'edition': edition, 'readings': readings[:2]})
        check('sharded replays are duplicates', replay['inserted'] == 0 and replay['duplicates'] == 2)
    else:
        transport.call('submit', {'edition': edition, 'readings': readings})
    transport.call('edition-seal', {'edition': edition})
    if activate:
        transport.call('edition-activate', {'edition': edition})
    return transport.call('evidence', {'edition': edition})


def rehearse_evidence(transport):
    print('[1] calibration evidence')
    common_points = [(0, 20), (4, 24), (8, 28)]
    common_marks = pair_readings(common_points)
    common = open_seal_activate(transport, 'common', 1, common_marks, sharded=True)
    check('common edition qualified', common['status'] == 'qualified')
    check('common feed reserve is zero', common['feed_reserve'] == 0)
    check('common coupon errors are signed zero',
          [item['signed_error'] for item in common['coupons']] == [0, 0, 0])
    check('common has three complete coupons', common['complete_coupons'] == 3
          and common['supporting_coupons'] == 3)

    corrected_points = [(0, 26), (4, 30), (8, 34)]
    corrected_marks = pair_readings(corrected_points)
    corrected = open_seal_activate(transport, 'corrected', 2, corrected_marks, activate=False)
    check('corrected edition qualified', corrected['status'] == 'qualified')
    check('corrected reserves 6 mm on the feed side', corrected['feed_reserve'] == 6)
    check('corrected signed errors are all +6',
          [item['signed_error'] for item in corrected['coupons']] == [6, 6, 6])
    check('common remains the active edition during the first cut',
          transport.call('editions', {'station': 'east', 'condition': 'flat'})['active'] == 'common')

    # Same physical coupons, each with its own placement zero shifted together.
    shifted_marks = pair_readings([(100, 126), (104, 130), (108, 134)])
    shifted = open_seal_activate(transport, 'corrected-shift', 5, shifted_marks, activate=False)
    check('placement translation keeps qualification', shifted['status'] == 'qualified')
    check('translation keeps the 6 mm reserve', shifted['feed_reserve'] == 6)
    check('translation keeps proven widths',
          [item['width'] for item in shifted['coupons']] == [26, 26, 26])

    # Swap only the right-end ownership of coupons a and c: identical margin columns.
    swapped_marks = [
        coupon_reading('a', 'left', 0), coupon_reading('a', 'right', 34),
        coupon_reading('b', 'left', 4), coupon_reading('b', 'right', 30),
        coupon_reading('c', 'left', 8), coupon_reading('c', 'right', 26),
    ]
    swapped = open_seal_activate(transport, 'swapped', 3, swapped_marks, activate=False)
    panel_swapped = transport.call('panel', {'edition': 'swapped'})
    panel_corrected = transport.call('panel', {'edition': 'corrected'})
    check('margin columns stay identical after the swap',
          panel_swapped['left'] == panel_corrected['left']
          and panel_swapped['right'] == panel_corrected['right'])
    check('margin panel alone still says qualified', panel_swapped['status'] == 'qualified')
    check('per-coupon evidence rejects the swap', swapped['status'] == 'review')
    check('swap failure explains coupon a and thin support',
          swapped['reasons'] == ['error-out-of-tolerance', 'insufficient-support'],
          str(swapped['reasons']))
    check('coupon a records the +14 signed error',
          swapped['coupons'][0]['signed_error'] == 14
          and swapped['coupons'][0]['reasons'] == ['error-out-of-tolerance'])
    transport.expect_reject('edition-activate', {'edition': 'swapped'},
                            'not allowed for new cutting')

    # Isolated endpoints and masked readings cannot make up support.
    transport.call('edition-open', {'edition': 'thin', 'serial': 4, **EDITION_BASE})
    thin_marks = pair_readings([(0, 26), (4, 30)])
    thin_marks.append(coupon_reading('lonely', 'left', 8))
    masked = coupon_reading('masked', 'left', 1)
    thin_marks += [masked, {**coupon_reading('masked', 'right', 27), 'usable': False, 'mark': None}]
    transport.call('submit', {'edition': 'thin', 'readings': thin_marks})
    transport.call('edition-seal', {'edition': 'thin'})
    thin = transport.call('evidence', {'edition': 'thin'})
    check('isolated and masked coupons cannot support cutting', thin['status'] == 'review'
          and 'insufficient-support' in thin['reasons']
          and 'isolated-endpoint' in thin['reasons']
          and 'masked-reading' in thin['reasons'])
    check('foreign-condition diagnostics stay queryable',
          transport.call('coverage', {'edition': 'thin'})['edition'] == 'thin')


def register_stock(transport):
    transport.call('stock-register', {'roll': 'main', 'grade': 'rag', 'lot': 'lot-main',
                                      'length': 80, 'leader': 6, 'kind': 'working'})
    transport.call('stock-register', {'roll': 'reserve', 'grade': 'rag', 'lot': 'lot-reserve',
                                      'length': 30, 'leader': 6, 'kind': 'reserve'})


def rehearse_delivery(transport, *, restart=None):
    print('[2] cutting delivery with a calibration update')
    register_stock(transport)
    transport.call('order-open', {'order': 'first', 'station': 'east', 'condition': 'flat',
                                  'grade': 'rag', 'length': 40, 'trim_limit': 6,
                                  'purpose': 'first backing'})
    first_ticket = transport.call('prepare', {'order': 'first', 'roll': 'main'})
    check('first ticket is [0,40) under the common edition',
          (first_ticket['start'], first_ticket['end'], first_ticket['edition'],
           first_ticket['feed_reserve']) == (0, 40, 'common', 0))
    first_scan = {key: first_ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')}
    first_receipt = transport.call('confirm', {**first_scan, 'request': 'R-first', 'operator': 'desk'})
    check('first receipt keeps its original seal and span',
          (first_receipt['start'], first_receipt['end'], first_receipt['edition'],
           first_receipt['lot'], first_receipt['seal']) ==
          (0, 40, 'common', 'lot-main', first_ticket['seal']))
    check('first receipt used no leader reserve and no trim',
          first_receipt['leader_reserve'] == 0 and first_receipt['trimmed'] == 0)

    transport.call('order-open', {'order': 'second', 'station': 'east', 'condition': 'flat',
                                  'grade': 'rag', 'length': 30, 'trim_limit': 6,
                                  'purpose': 'second backing'})
    old_ticket = transport.call('prepare', {'order': 'second', 'roll': 'main'})
    check('old pending ticket is [40,70) on main',
          (old_ticket['roll'], old_ticket['start'], old_ticket['end']) == ('main', 40, 70))

    print('[3] activate corrected evidence and reopen the service')
    transport.call('edition-activate', {'edition': 'corrected'})
    if restart is not None:
        restart()
    # The first receipt is an immutable original, even after evidence changed.
    replayed = transport.call('receipt', {'request': 'R-first'})
    check('first receipt is byte-identical after update and reopen', replayed == first_receipt)
    main_balance = transport.call('stock-detail', {'roll': 'main'})
    check('main frontier is still 40 mm with 40 mm remaining',
          (main_balance['used'], main_balance['remaining']) == (40, 40))

    stale = transport.call('scan-check', {
        **{key: old_ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')},
        'request': 'R-stale', 'operator': 'desk'})
    check('old ticket scan is refused on superseded evidence and reserve',
          not stale['ready']
          and 'evidence-superseded' in stale['material']['reasons']
          and 'feed-reserve-changed' in stale['material']['reasons'],
          str(stale['material']['reasons']))
    transport.expect_reject('confirm', {
        **{key: old_ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')},
        'request': 'R-stale', 'operator': 'desk'}, 'evidence-superseded')
    check('refused scan never debits stock',
          transport.call('stock-detail', {'roll': 'main'})['used'] == 40)

    fit = transport.call('order-fit', {'order': 'second'})
    check('order-fit shows the active corrected seal',
          fit['evidence']['edition'] == 'corrected' and fit['evidence']['feed_reserve'] == 6)
    main_option = next(item for item in fit['options'] if item['roll'] == 'main')
    reserve_option = next(item for item in fit['options'] if item['roll'] == 'reserve')
    check('main option trims 6 mm then cuts [46,76)',
          (main_option['trim'], main_option['start'], main_option['end'],
           main_option['leader_reserve']) == (6, 46, 76, 0))
    check('reserve leader absorbs the reserve for [0,30)',
          (reserve_option['trim'], reserve_option['start'], reserve_option['end'],
           reserve_option['leader_reserve']) == (0, 0, 30, 6))
    check('default selection prefers same-source working roll', fit['selection'][0] == 'main',
          str(fit['selection']))

    print('[4] default practice: keep same-source main delivery')
    new_ticket = transport.call('prepare', {'order': 'second', 'roll': 'main'})
    check('new ticket is [46,76) carrying the corrected 6 mm reserve',
          (new_ticket['plan'], new_ticket['start'], new_ticket['end'],
           new_ticket['edition'], new_ticket['feed_reserve']) ==
          (old_ticket['plan'] + 1, 46, 76, 'corrected', 6))
    second_scan = {key: new_ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')}
    transport.expect_reject('confirm', {**second_scan, 'request': 'R-first', 'operator': 'desk'},
                            'different inputs')
    transport.expect_reject('confirm', {
        **{key: old_ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')},
        'request': 'R-new-key-old-coords', 'operator': 'desk'}, 'scan rejected')
    second_receipt = transport.call('confirm',
                                    {**second_scan, 'request': 'R-second', 'operator': 'desk'})
    check('second receipt records 6 mm trim and a continuous 30 mm piece',
          (second_receipt['prior_edge'], second_receipt['trimmed'],
           second_receipt['delivered'], second_receipt['start'], second_receipt['end']) ==
          (40, 6, 30, 46, 76))
    check('second receipt binds the corrected seal',
          second_receipt['edition'] == 'corrected' and second_receipt['seal'] == new_ticket['seal'])

    main_audit = transport.call('reconcile', {'roll': 'main'})
    reserve_audit = transport.call('reconcile', {'roll': 'reserve'})
    check('main reconciles: 70 delivered + 6 trim = 76 used, 4 remaining',
          (main_audit['delivered'], main_audit['trimmed'], main_audit['used'],
           main_audit['remaining'], main_audit['balanced']) == (70, 6, 76, 4, True))
    check('reserve is untouched and fully available',
          (reserve_audit['used'], reserve_audit['remaining'], reserve_audit['balanced']) ==
          (0, 30, True))
    replay = transport.call('confirm', {**second_scan, 'request': 'R-second', 'operator': 'desk'})
    check('signed request replay returns the same original', replay == second_receipt)
    return first_receipt, second_receipt


def rehearse_alternative(transport):
    print('[5] alternative practice: keep the 40 mm main remnant, use reserve')
    transport.call('order-open', {'order': 'third', 'station': 'east', 'condition': 'flat',
                                  'grade': 'rag', 'length': 30, 'trim_limit': 6,
                                  'purpose': 'reserve backing'})
    ticket = transport.call('prepare', {'order': 'third', 'roll': 'reserve'})
    check('reserve ticket is [0,30) with the leader covering all 6 mm',
          (ticket['roll'], ticket['start'], ticket['end'], ticket['feed_reserve']) ==
          ('reserve', 0, 30, 6))
    scan = {key: ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')}
    receipt = transport.call('confirm', {**scan, 'request': 'R-third', 'operator': 'desk'})
    check('reserve receipt spends leader only, no face trim',
          (receipt['leader_reserve'], receipt['trimmed'], receipt['delivered']) == (6, 0, 30))
    reserve_audit = transport.call('reconcile', {'roll': 'reserve'})
    check('reserve face stock is fully used with no trim waste',
          (reserve_audit['used'], reserve_audit['remaining'], reserve_audit['trimmed'],
           reserve_audit['balanced']) == (30, 0, 0, True))


def rehearse_stale_frontier(transport):
    print('[6] legal intervening cut invalidates a previously correct span')
    transport.call('stock-register', {'roll': 'extra', 'grade': 'rag', 'lot': 'lot-extra',
                                      'length': 100, 'leader': 6, 'kind': 'working'})
    transport.call('order-open', {'order': 'target', 'station': 'east', 'condition': 'flat',
                                  'grade': 'rag', 'length': 30, 'trim_limit': 6,
                                  'purpose': 'target piece'})
    ticket = transport.call('prepare', {'order': 'target', 'roll': 'extra'})
    check('target ticket starts behind the leader-covered frontier',
          (ticket['start'], ticket['end']) == (0, 30))
    # Another order legally consumes the roll before the target scan.
    transport.call('order-open', {'order': 'interloper', 'station': 'east', 'condition': 'flat',
                                  'grade': 'rag', 'length': 20, 'trim_limit': 6,
                                  'purpose': 'intervening piece'})
    interloper_ticket = transport.call('prepare', {'order': 'interloper', 'roll': 'extra'})
    interloper_scan = {key: interloper_ticket[key]
                       for key in ('order', 'plan', 'roll', 'start', 'end')}
    interloper_receipt = transport.call('confirm',
                                        {**interloper_scan, 'request': 'R-interloper',
                                         'operator': 'desk'})
    check('intervening cut advanced the frontier to 20 mm',
          (interloper_receipt['start'], interloper_receipt['end']) == (0, 20))
    stale_target = transport.call('scan-check', {
        **{key: ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')},
        'request': 'R-target-stale', 'operator': 'desk'})
    check('stale target scan reports the moved frontier',
          not stale_target['ready']
          and 'frontier-moved' in stale_target['material']['reasons'],
          str(stale_target['material']['reasons']))
    transport.expect_reject('confirm', {
        **{key: ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')},
        'request': 'R-target-stale', 'operator': 'desk'}, 'frontier-moved')
    check('target order stays pending with no debit',
          transport.call('order', {'order': 'target'})['state'] == 'pending'
          and transport.call('stock-detail', {'roll': 'extra'})['used'] == 20)
    fresh = transport.call('prepare', {'order': 'target', 'roll': 'extra'})
    check('re-prepared target now starts at the real frontier plus trim',
          (fresh['plan'], fresh['start'], fresh['end']) == (ticket['plan'] + 1, 26, 56))
    # A new request number can never revive the old coordinates or double-debit.
    transport.expect_reject('confirm', {
        **{key: ticket[key] for key in ('order', 'plan', 'roll', 'start', 'end')},
        'request': 'R-target-again', 'operator': 'desk'}, 'plan-superseded')
    fresh_scan = {key: fresh[key] for key in ('order', 'plan', 'roll', 'start', 'end')}
    receipt = transport.call('confirm', {**fresh_scan, 'request': 'R-target', 'operator': 'desk'})
    check('fresh scan confirms exactly one new debit',
          (receipt['start'], receipt['end'], receipt['trimmed']) == (26, 56, 6))
    check('extra roll reconciles at 56 mm used',
          transport.call('reconcile', {'roll': 'extra'})['used'] == 56)
    transport.expect_reject('confirm', {**fresh_scan, 'request': 'R-target-copy',
                                        'operator': 'desk'}, 'order is complete')


def rehearse_no_material(transport):
    print('[7] orders stay pending when evidence or material is unavailable')
    transport.call('order-open', {'order': 'stranded', 'station': 'east', 'condition': 'flat',
                                  'grade': 'rag', 'length': 30, 'trim_limit': 6,
                                  'purpose': 'stranded piece'})
    transport.call('stock-retire', {'roll': 'main'})
    transport.call('stock-retire', {'roll': 'extra'})
    fit = transport.call('order-fit', {'order': 'stranded'})
    check('no fitting material leaves the order pending', not fit['ready']
          and fit['reasons'] == ['no-fitting-material'])
    transport.expect_reject('prepare', {'order': 'stranded', 'roll': 'main'}, 'retired')
    check('nothing was debited while stranded',
          transport.call('stock-detail', {'roll': 'main'})['used'] == 76)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--http', action='store_true', help='drive the real HTTP server')
    parser.add_argument('--db', help='reuse this SQLite file instead of a temporary one')
    args = parser.parse_args()
    folder = tempfile.mkdtemp(prefix='paperreach-rehearsal-')
    path = args.db or str(Path(folder) / 'workshop.sqlite')
    transport = HttpTransport(path) if args.http else UseCaseTransport(path)
    try:
        rehearse_evidence(transport)
        if args.http:
            rehearse_delivery(transport, restart=transport.restart)
            rehearse_alternative(transport)
            rehearse_stale_frontier(transport)
            rehearse_no_material(transport)
        else:
            rehearse_delivery(transport)
            rehearse_alternative(transport)
            rehearse_stale_frontier(transport)
            rehearse_no_material(transport)
    finally:
        transport.close()
    print(f'\nall rehearsal checks passed; ledger at {path}')


if __name__ == '__main__':
    main()
