import argparse
import json
from pathlib import Path
import sys

from paperreach.actions import WORKSHOP, execute, route_index
from paperreach.httpd import WorkshopServer
from paperreach.operations import bench, demo, fuzz
from paperreach.store import connection, initialize, install
from paperreach.values import Rejected


def bounded(value):
    result = int(value)
    if not 1 <= result <= 20000:
        raise argparse.ArgumentTypeError('expected 1–20000')
    return result


def parser():
    cli = argparse.ArgumentParser(prog='paperreach', description='Paper cutting evidence and workshop ledger')
    cli.add_argument('--db', help='SQLite file path')
    subcommands = cli.add_subparsers(dest='verb', required=True)
    for action in WORKSHOP:
        sub = subcommands.add_parser(action.verb, help=action.path)
        value = sub.add_mutually_exclusive_group()
        value.add_argument('--data', default='{}', help='JSON object')
        value.add_argument('--file', type=Path, help='UTF-8 JSON input file')
    subcommands.add_parser('demo', help='run an ordinary first cut against an empty database')
    subcommands.add_parser('routes', help='list the HTTP interface')
    time_it = subcommands.add_parser('bench', help='measure the panel reduction')
    time_it.add_argument('--size', type=bounded, default=1024)
    time_it.add_argument('--repeat', type=bounded, default=5)
    time_it.add_argument('--chunk', type=bounded, default=37)
    shuffle = subcommands.add_parser('fuzz', help='compare panel reductions across random partitions')
    shuffle.add_argument('--size', type=bounded, default=37)
    shuffle.add_argument('--trials', type=bounded, default=16)
    shuffle.add_argument('--seed', type=int, default=184)
    server = subcommands.add_parser('serve', help='start the HTTP workbench')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', type=int, default=24932)
    return cli


def run(args):
    if args.verb == 'routes':
        return {'routes': route_index()}
    if args.verb == 'bench':
        return bench(args.size, args.repeat, args.chunk)
    if args.verb == 'fuzz':
        return fuzz(args.size, args.trials, args.seed)
    if args.verb == 'demo':
        database = args.db or ':memory:'
        if database != ':memory:':
            initialize(database)
        with connection(database) as db:
            if database == ':memory:':
                install(db)
            return demo(db)
    database = args.db or 'paperreach.sqlite'
    if args.verb == 'serve':
        with WorkshopServer((args.host, args.port), database) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return None
    data = json.loads(args.file.read_text(encoding='utf-8') if args.file else args.data)
    if database != ':memory:':
        initialize(database)
    with connection(database) as db:
        if database == ':memory:':
            install(db)
        return execute(db, args.verb, data)


def main():
    args = parser().parse_args()
    try:
        output = run(args)
    except (Rejected, json.JSONDecodeError, OSError, UnicodeError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if output is not None:
        print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
