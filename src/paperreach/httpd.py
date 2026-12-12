from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qsl, urlsplit

from paperreach.actions import BY_ROUTE, execute, route_index
from paperreach.store import connection, initialize
from paperreach.values import Rejected

MAX_BODY = 4 * 1024 * 1024


def query_payload(query):
    fields = parse_qsl(query, keep_blank_values=True, strict_parsing=True, max_num_fields=10)
    values = dict(fields)
    if len(values) != len(fields):
        raise Rejected('each query parameter can appear only once')
    return values


def resolve(method, target):
    location = urlsplit(target)
    if method == 'GET' and location.path == '/healthz':
        return 200, {'status': 'ready', 'service': 'paperreach'}
    if method == 'GET' and location.path == '/routes':
        return 200, {'routes': route_index()}
    action = BY_ROUTE.get((method, location.path))
    if action is None:
        return 404, {'error': 'unknown route'}
    return None, action


class WorkshopHandler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        content = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def body(self):
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= MAX_BODY:
            raise Rejected('body length must be between 1 byte and 4 MiB')
        if self.headers.get_content_type() != 'application/json':
            raise Rejected('a JSON body requires application/json')
        return json.loads(self.rfile.read(size))

    def handle_request(self):
        try:
            status, result = resolve(self.command, self.path)
            if status is not None:
                self.reply(status, result)
                return
            query = urlsplit(self.path).query
            if self.command == 'POST' and query:
                raise Rejected('send action fields in the JSON body')
            data = self.body() if self.command == 'POST' else query_payload(query)
            with connection(self.server.database) as db:
                result = execute(db, result.verb, data)
        except (ValueError, UnicodeError) as error:
            self.reply(400, {'error': str(error)})
        else:
            self.reply(200, result)

    do_GET = handle_request
    do_POST = handle_request


class WorkshopServer(ThreadingHTTPServer):
    def __init__(self, address, database):
        if database == ':memory:':
            raise Rejected('HTTP requires a file-backed database')
        initialize(database)
        self.database = database
        super().__init__(address, WorkshopHandler)
