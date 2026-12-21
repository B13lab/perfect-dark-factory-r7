import copy
import hashlib
import json
import os
import re
import sqlite3
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

LOCK = threading.RLock()
os.makedirs('/data', exist_ok=True)
DB = sqlite3.connect('/data/exposure.sqlite3', check_same_thread=False)
DB.execute('PRAGMA journal_mode=WAL')
DB.execute('PRAGMA synchronous=FULL')
DB.execute('CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, value TEXT, PRIMARY KEY(kind,id))')
DB.commit()
KINDS = ('teams', 'deployments', 'tokens', 'used', 'releases', 'advisories', 'exposures', 'plans', 'keys', 'meta')
S = {k: {} for k in KINDS}
for kind, key, value in DB.execute('SELECT kind,id,value FROM records'):
    if kind in S:
        S[kind][key] = json.loads(value)
S['meta'].setdefault('day', 0)


def put(kind, key, value):
    S[kind][key] = copy.deepcopy(value)
    DB.execute('INSERT OR REPLACE INTO records VALUES (?,?,?)', (kind, key, json.dumps(value, separators=(',', ':'))))


def delete(kind, key):
    S[kind].pop(key, None)
    DB.execute('DELETE FROM records WHERE kind=? AND id=?', (kind, key))


def replace(state):
    DB.execute('DELETE FROM records')
    for k in KINDS:
        S[k] = {}
        for key, value in state[k].items():
            put(k, key, value)


class Failure(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def fail(status=422, code='validation_failed'):
    raise Failure(status, code)


def require(ok):
    if not ok:
        fail()


def shape(obj, required, optional=()):
    require(isinstance(obj, dict) and set(required) <= obj.keys() and set(obj) <= set(required) | set(optional))


def integer(value, low, high=None):
    require(type(value) is int and value >= low and (high is None or value <= high))


def text(value):
    require(isinstance(value, str) and bool(value))


def ident(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,64}', value) is not None)


def package(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', value) is not None)


@lru_cache(maxsize=8192)
def parsed_version(value):
    return tuple(map(int, value.split('.')))


def version(value):
    require(isinstance(value, str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})', value) is not None)
    return parsed_version(value)


def windows(value):
    require(isinstance(value, list) and bool(value))
    for n in value:
        integer(n, 0, 6)
    require(len(set(value)) == len(value))


def matches(v, advisory):
    v = version(v)
    return any((r['introduced'] is None or v >= version(r['introduced'])) and (r['fixed'] is None or v < version(r['fixed'])) for r in advisory['ranges'])


def exposure_key(deployment, advisory):
    return json.dumps([deployment, advisory], separators=(',', ':'))


def reconcile(dep, advisory, day):
    key = exposure_key(dep['deployment_id'], advisory['advisory_id'])
    v = next((p['version'] for p in dep['packages'] if p['package'] == advisory['package']), None)
    if v is None or not matches(v, advisory):
        if key in S['exposures']:
            delete('exposures', key)
        return
    old = S['exposures'].get(key)
    if old is None:
        sev = advisory['severity']
        old = {'deployment_id': dep['deployment_id'], 'advisory_id': advisory['advisory_id'], 'package': advisory['package'], 'opened_day': day, 'fix_by': day + (7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180)}
    if old.get('version') != v:
        old = dict(old, version=v)
        put('exposures', key, old)


def presented(e):
    a = S['advisories'][e['advisory_id']]
    return dict(e, exploited=a['exploited_day'] is not None, overdue=S['meta']['day'] > e['fix_by'])


def weight(e, day):
    a = S['advisories'][e['advisory_id']]
    d = S['deployments'][e['deployment_id']]
    return d['criticality'] * a['severity'] * (10 if a['exploited_day'] is not None and a['exploited_day'] <= day else 1) * (5 if day > e['fix_by'] else 1)


def reset(b):
    shape(b, ('teams', 'deployments', 'feed_token', 'scanner_token', 'ops_token'))
    require(isinstance(b['teams'], list) and isinstance(b['deployments'], list))
    state = {k: {} for k in KINDS}
    state['meta']['day'] = 0
    for role in ('feed', 'scanner', 'ops'):
        token = b[role + '_token']
        text(token)
        require(token not in state['used'])
        state['tokens'][token] = role
        state['used'][token] = True
    for team in b['teams']:
        shape(team, ('team_id', 'token'))
        ident(team['team_id']); text(team['token'])
        require(team['team_id'] not in state['teams'] and team['token'] not in state['used'])
        state['teams'][team['team_id']] = True
        state['tokens'][team['token']] = 'team:' + team['team_id']
        state['used'][team['token']] = True
    for dep in b['deployments']:
        shape(dep, ('deployment_id', 'team_id', 'criticality', 'windows'))
        ident(dep['deployment_id']); ident(dep['team_id']); integer(dep['criticality'], 1, 5); windows(dep['windows'])
        require(dep['deployment_id'] not in state['deployments'] and dep['team_id'] in state['teams'])
        state['deployments'][dep['deployment_id']] = dict(dep, packages=[], last_scan_day=None)
    replace(state)


def validate(route, body):
    if route == 'release':
        shape(body, ('package', 'version', 'day')); package(body['package']); version(body['version'])
    elif route == 'advisory':
        shape(body, ('advisory_id', 'package', 'ranges', 'severity', 'likelihood', 'day'))
        ident(body['advisory_id']); package(body['package']); integer(body['severity'], 0, 100); integer(body['likelihood'], 0, 1000)
        require(isinstance(body['ranges'], list) and 1 <= len(body['ranges']) <= 10)
        for r in body['ranges']:
            shape(r, ('introduced', 'fixed'))
            lo = version(r['introduced']) if r['introduced'] is not None else None
            hi = version(r['fixed']) if r['fixed'] is not None else None
            require(lo is None or hi is None or lo < hi)
    elif route == 'exploit':
        shape(body, ('day',))
    elif route == 'scan':
        shape(body, ('day', 'packages')); require(isinstance(body['packages'], list))
        names = set()
        for p in body['packages']:
            shape(p, ('package', 'version')); package(p['package']); version(p['version'])
            require(p['package'] not in names); names.add(p['package'])
    elif route == 'change':
        shape(body, ('day',), ('criticality', 'windows')); require(len(body) > 1)
        if 'criticality' in body: integer(body['criticality'], 1, 5)
        if 'windows' in body: windows(body['windows'])
    elif route == 'plan':
        shape(body, ('day', 'slots')); integer(body['slots'], 0, 1000)
    elif route == 'token':
        shape(body, ('day', 'token'), ('role', 'team_id')); text(body['token'])
        require(('role' in body) != ('team_id' in body))
        if 'role' in body: require(body['role'] in ('feed', 'scanner'))
        else: ident(body['team_id'])
    integer(body['day'], 0)


def mutate(route, b, path_id):
    day = b['day']
    if route == 'release':
        key = exposure_key(b['package'], b['version'])
        if key in S['releases']: fail(409, 'already_released')
        put('releases', key, b); return 201, {'release': b}
    if route == 'advisory':
        if b['advisory_id'] in S['advisories']: fail(409, 'already_exists')
        a = {k: v for k, v in b.items() if k != 'day'}
        a.update(published_day=day, exploited_day=None)
        put('advisories', b['advisory_id'], a)
        for dep in S['deployments'].values(): reconcile(dep, a, day)
        return 201, {'advisory': a}
    if route == 'exploit':
        a = dict(S['advisories'][path_id])
        if a['exploited_day'] is not None: fail(409, 'already_exploited')
        a['exploited_day'] = day; put('advisories', path_id, a)
        return 200, {'advisory': a}
    if route == 'scan':
        for p in b['packages']:
            if exposure_key(p['package'], p['version']) not in S['releases']: fail(409, 'unknown_release')
        dep = dict(S['deployments'][path_id], packages=sorted(b['packages'], key=lambda p: p['package']), last_scan_day=day)
        put('deployments', path_id, dep)
        for a in S['advisories'].values(): reconcile(dep, a, day)
        return 200, {'deployment': dep}
    if route == 'change':
        dep = dict(S['deployments'][path_id])
        for k in ('windows', 'criticality'):
            if k in b: dep[k] = b[k]
        put('deployments', path_id, dep); return 200, {'deployment': dep}
    if route == 'token':
        identity = 'team:' + b['team_id'] if 'team_id' in b else b['role']
        if 'team_id' in b and b['team_id'] not in S['teams']: fail(404, 'not_found')
        if b['token'] in S['used']: fail(409, 'token_taken')
        for token, owner in list(S['tokens'].items()):
            if owner == identity: delete('tokens', token)
        put('tokens', b['token'], identity); put('used', b['token'], True)
        return 200, {'token': {('team_id' if 'team_id' in b else 'role'): b.get('team_id', b.get('role')), 'day': day}}
    if str(day) in S['plans']: fail(409, 'already_planned')
    upgrades = []
    releases = {}
    for r in S['releases'].values():
        releases.setdefault(r['package'], []).append(r['version'])
    for versions in releases.values(): versions.sort(key=version)
    candidates = sorted(S['exposures'].values(), key=lambda e: (-weight(e, day), e['deployment_id'], e['advisory_id']))
    used = set()
    for e in candidates:
        if len(upgrades) >= b['slots']: break
        dep = S['deployments'][e['deployment_id']]
        pair = (e['deployment_id'], e['package'])
        if pair in used or day % 7 not in dep['windows']: continue
        a = S['advisories'][e['advisory_id']]
        choice = next((v for v in releases.get(e['package'], ()) if version(v) > version(e['version']) and not matches(v, a)), None)
        if choice is not None:
            used.add(pair)
            upgrades.append({'deployment_id': pair[0], 'package': pair[1], 'version': choice})
    plan = {'day': day, 'slots': b['slots'], 'upgrades': upgrades}
    put('plans', str(day), plan); return 201, {'plan': plan}


def checksum(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, status, body=None):
        raw = b'' if body is None else json.dumps(body, separators=(',', ':'), ensure_ascii=True).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        if raw: self.wfile.write(raw)

    def read_body(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
            require(0 <= size <= 100_000_000)
            return json.loads(self.rfile.read(size))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            fail()

    def do_GET(self):
        self.handle_request('GET')

    def do_POST(self):
        self.handle_request('POST')

    def handle_request(self, method):
        with LOCK:
            try:
                status, result = self.dispatch(method)
                DB.commit()
            except Failure as e:
                DB.rollback()
                self.close_connection = True
                status, result = e.status, {'error': {'code': e.code, 'message': e.code}}
            except Exception:
                DB.rollback()
                raise
            self.reply(status, result)

    def dispatch(self, method):
        url = urlsplit(self.path)
        path = url.path
        parts = path.strip('/').split('/')
        if method == 'GET' and path == '/health': return 200, {'status': 'ok'}
        if method == 'POST' and path == '/_test/reset':
            reset(self.read_body()); return 204, None
        if method == 'GET' and path == '/_test/export':
            data = copy.deepcopy(S)
            return 200, {'format': 'exposure-stage-1', 'state': data, 'checksum': checksum(data)}
        if method == 'POST' and path == '/_test/import':
            b = self.read_body()
            shape(b, ('format', 'state', 'checksum'))
            require(b['format'] == 'exposure-stage-1' and isinstance(b['state'], dict) and set(b['state']) == set(KINDS) and all(isinstance(v, dict) for v in b['state'].values()) and b['checksum'] == checksum(b['state']))
            replace(b['state']); return 204, None
        auth = self.headers.get('Authorization', '')
        identity = S['tokens'].get(auth[7:]) if auth.startswith('Bearer ') else None
        if identity is None: fail(401, 'unauthenticated')
        role = 'team' if identity.startswith('team:') else identity
        route = None; path_id = None
        if method == 'POST' and path == '/releases': route, allowed = 'release', ('feed',)
        elif method == 'POST' and path == '/advisories': route, allowed = 'advisory', ('feed',)
        elif method == 'POST' and len(parts) == 3 and parts[0] == 'advisories' and parts[2] == 'exploited': route, allowed, path_id = 'exploit', ('feed',), parts[1]
        elif method == 'GET' and len(parts) == 2 and parts[0] == 'advisories': route, allowed, path_id = 'get_advisory', ('ops',), parts[1]
        elif method == 'POST' and len(parts) == 3 and parts[0] == 'deployments' and parts[2] == 'scans': route, allowed, path_id = 'scan', ('scanner',), parts[1]
        elif method == 'POST' and len(parts) == 3 and parts[0] == 'deployments' and parts[2] == 'changes': route, allowed, path_id = 'change', ('ops',), parts[1]
        elif method == 'GET' and len(parts) == 2 and parts[0] == 'deployments': route, allowed, path_id = 'get_deployment', ('ops', 'team'), parts[1]
        elif method == 'GET' and path == '/exposures': route, allowed = 'get_exposures', ('ops', 'team')
        elif method == 'GET' and path == '/summary': route, allowed = 'summary', ('ops',)
        elif method == 'POST' and path == '/plans': route, allowed = 'plan', ('ops',)
        elif method == 'POST' and path == '/tokens': route, allowed = 'token', ('ops',)
        else: fail(404, 'not_found')
        if role not in allowed: fail(403, 'forbidden')
        if route in ('exploit', 'get_advisory') and path_id not in S['advisories']: fail(404, 'not_found')
        if route in ('scan', 'change', 'get_deployment'):
            dep = S['deployments'].get(path_id)
            if dep is None or (role == 'team' and identity != 'team:' + dep['team_id']): fail(404, 'not_found')
        if route == 'get_advisory': return 200, {'advisory': S['advisories'][path_id]}
        if route == 'get_deployment': return 200, {'deployment': S['deployments'][path_id]}
        if route == 'summary':
            exposures = list(S['exposures'].values()); day = S['meta']['day']
            return 200, {'day': day, 'open_exposures': len(exposures), 'overdue': sum(day > e['fix_by'] for e in exposures), 'exploited_open': sum(S['advisories'][e['advisory_id']]['exploited_day'] is not None for e in exposures), 'risk': sum(weight(e, day) for e in exposures)}
        if route == 'get_exposures':
            q = parse_qs(url.query, keep_blank_values=True)
            require(set(q) <= {'deployment_id', 'limit', 'after'} and all(len(v) == 1 for v in q.values()))
            depid = q.get('deployment_id', [None])[0]
            if depid is not None:
                dep = S['deployments'].get(depid)
                if dep is None or (role == 'team' and identity != 'team:' + dep['team_id']): fail(404, 'not_found')
            limitstr = q.get('limit', ['100'])[0]
            require(re.fullmatch(r'[0-9]+', limitstr) is not None)
            limit = int(limitstr); integer(limit, 1, 500)
            after = q.get('after', [None])[0]
            if after is not None:
                pair = after.split('/'); require(len(pair) == 2); ident(pair[0]); ident(pair[1]); after = tuple(pair)
            es = sorted(S['exposures'].values(), key=lambda e: (e['deployment_id'], e['advisory_id']))
            es = [e for e in es if (depid is None or depid == e['deployment_id']) and (role != 'team' or identity == 'team:' + S['deployments'][e['deployment_id']]['team_id']) and (after is None or (e['deployment_id'], e['advisory_id']) > after)]
            return 200, {'exposures': [presented(e) for e in es[:limit]], 'has_more': len(es) > limit}
        b = self.read_body()
        validate(route, b)
        key = self.headers.get('Idempotency-Key')
        require(key is not None and 1 <= len(key) <= 200)
        key_id = exposure_key(identity, key)
        old = S['keys'].get(key_id)
        if old is not None:
            if old['path'] != path or old['body'] != b: fail(409, 'idempotency_key_reuse')
            return old['status'], old['response']
        try:
            if b['day'] < S['meta']['day']: fail(409, 'stale_time')
            status, response = mutate(route, b, path_id)
            put('meta', 'day', b['day'])
        except Failure as e:
            status, response = e.status, {'error': {'code': e.code, 'message': e.code}}
        put('keys', key_id, {'path': path, 'body': b, 'status': status, 'response': response})
        return status, response


class Server(ThreadingHTTPServer):
    request_queue_size = 128


if __name__ == '__main__':
    Server(('0.0.0.0', int(os.environ.get('PORT', '8080'))), Handler).serve_forever()
