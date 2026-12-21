import copy
from bisect import bisect_left, bisect_right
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
DB.execute('PRAGMA journal_mode=WAL').fetchall()
DB.execute('PRAGMA synchronous=FULL')
DB.execute('CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, value TEXT, PRIMARY KEY(kind,id))')
DB.commit()
OLD_KINDS = ('teams', 'deployments', 'tokens', 'used', 'releases', 'advisories', 'exposures', 'plans', 'keys', 'meta')
STAGE2_KINDS = OLD_KINDS + ('yanks', 'freezes')
STAGE3_KINDS = STAGE2_KINDS + ('history',)
KINDS = STAGE2_KINDS + ('deptimes', 'advtimes', 'acceptances', 'reqlog')
S = {k: {} for k in KINDS}
for kind, key, value in DB.execute('SELECT kind,id,value FROM records'):
    if kind in S:
        S[kind][key] = json.loads(value)
S['meta'].setdefault('day', 0)
S['meta'].setdefault('floor', 0)
S['meta'].setdefault('seq', 0)
ADV_BY_PKG = {}
ACC_BY_PAIR = {}
PKG_DEPS = {}
REQLOG = []
ADV_GEN = {}
IMPORTED_OPENED = {}
CUR_SEQ = None
INF_SEQ = 10 ** 18
RELEASE_INDEX = {}
RELEASE_GENERATION = {}
GLOBAL_CLOSING = {}
GLOBAL_TARGET = {}
GLOBAL_REQMAP = {}
GLOBAL_ATTEMPTS = {}
GLOBAL_FAILURES = {}
GLOBAL_RELEASE = {}
RELEASE_MUTATIONS = 0
RELEASES_SNAPSHOT = None
for key, release in S['releases'].items():
    RELEASE_INDEX.setdefault((release['ecosystem'], release['package']), set()).add(key)


def put(kind, key, value):
    global RELEASE_MUTATIONS, RELEASES_SNAPSHOT
    if kind == 'releases' and key not in S[kind]:
        RELEASE_INDEX.setdefault((value['ecosystem'], value['package']), set()).add(key)
    if kind in ('releases', 'yanks'):
        RELEASE_MUTATIONS += 1
        package_key = (value['ecosystem'], value['package'])
        RELEASE_GENERATION[package_key] = RELEASE_GENERATION.get(package_key, 0) + 1
        # Keep an existing releases snapshot current incrementally instead
        # of rebuilding (and re-parsing) every package's version list at the
        # next plan. A snapshot is only present between plans; replace()
        # clears it before bulk-loading.
        if RELEASES_SNAPSHOT is not None:
            _releases, _release_keys = RELEASES_SNAPSHOT[1], RELEASES_SNAPSHOT[2]
            if kind == 'releases':
                if key not in S[kind]:
                    _parsed = parse_version(value['version'], package_key[0])
                    _versions = _releases.setdefault(package_key, []); _parsed_list = _release_keys.setdefault(package_key, [])
                    _pos = bisect_right(_parsed_list, _parsed)
                    _versions.insert(_pos, value['version']); _parsed_list.insert(_pos, _parsed)
            else:
                _versions = _releases.get(package_key)
                if _versions:
                    _parsed = parse_version(value['version'], package_key[0]); _parsed_list = _release_keys[package_key]
                    _pos = bisect_left(_parsed_list, _parsed)
                    while _pos < len(_versions) and _parsed_list[_pos] == _parsed and _versions[_pos] != value['version']: _pos += 1
                    if _pos < len(_versions) and _versions[_pos] == value['version']:
                        del _versions[_pos]; del _parsed_list[_pos]
            RELEASES_SNAPSHOT = (RELEASE_MUTATIONS, _releases, _release_keys)
    # Stored values are never mutated in place afterwards (callers replace
    # them with fresh dicts), so they can be kept by reference. This avoids
    # deep-copying every record (and its history copy) on each write.
    S[kind][key] = value
    DB.execute('INSERT OR REPLACE INTO records VALUES (?,?,?)', (kind, key, json.dumps(value, separators=(',', ':'))))


def delete(kind, key):
    S[kind].pop(key, None)
    DB.execute('DELETE FROM records WHERE kind=? AND id=?', (kind, key))


def rebuild_indexes():
    global ADV_BY_PKG, ACC_BY_PAIR, PKG_DEPS, REQLOG, IMPORTED_OPENED
    ADV_BY_PKG = {}
    for aid, a in S['advisories'].items():
        ADV_BY_PKG.setdefault((a['ecosystem'], a['package']), []).append(aid)
    for v in ADV_BY_PKG.values(): v.sort()
    ACC_BY_PAIR = {}
    for rec in S['acceptances'].values():
        ACC_BY_PAIR.setdefault((rec['deployment_id'], rec['advisory_id']), []).append((rec['from'], rec['until'], rec.get('seq', 0)))
    for v in ACC_BY_PAIR.values(): v.sort(key=lambda t: t[2])
    PKG_DEPS = {}
    for did, dep in S['deployments'].items():
        for p in dep.get('packages', []):
            PKG_DEPS.setdefault((p['ecosystem'], p['package']), set()).add(did)
    REQLOG = sorted((int(k), v) for k, v in S['reqlog'].items())
    IMPORTED_OPENED = {}
    for k, v in S['meta'].get('imported_opened', {}).items():
        try:
            did, aid = json.loads(k); IMPORTED_OPENED[(did, aid)] = v
        except Exception: pass


def replace(state):
    global RELEASES_SNAPSHOT
    DB.execute('DELETE FROM records')
    RELEASE_INDEX.clear()
    RELEASES_SNAPSHOT = None
    RELEASE_GENERATION.clear(); GLOBAL_CLOSING.clear(); GLOBAL_TARGET.clear(); GLOBAL_REQMAP.clear(); GLOBAL_ATTEMPTS.clear(); GLOBAL_FAILURES.clear(); GLOBAL_RELEASE.clear(); ADV_GEN.clear()
    for k in KINDS:
        S[k] = {}
        for key, value in state[k].items():
            put(k, key, value)
    rebuild_indexes()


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


ECOSYSTEMS = ('plain', 'wren', 'heron', 'crane')
NUM = r'(?:0|[1-9][0-9]{0,8})'


def ecosystem(value):
    require(isinstance(value, str) and value in ECOSYSTEMS)
    return value


class CranePart:
    def __init__(self, part):
        self.part = part

    def compare(self, other):
        a, b = self.part, other.part
        i = j = 0
        def order(ch):
            if ch == '~': return -1
            if not ch: return 0
            if ch.isalpha(): return ord(ch)
            return 256 if ch == '.' else 257
        while i < len(a) or j < len(b):
            while (i < len(a) and not a[i].isdigit()) or (j < len(b) and not b[j].isdigit()):
                ac = a[i] if i < len(a) and not a[i].isdigit() else ''
                bc = b[j] if j < len(b) and not b[j].isdigit() else ''
                if order(ac) != order(bc): return -1 if order(ac) < order(bc) else 1
                if ac: i += 1
                if bc: j += 1
            ai, bj = i, j
            while i < len(a) and a[i].isdigit(): i += 1
            while j < len(b) and b[j].isdigit(): j += 1
            an, bn = int(a[ai:i] or '0'), int(b[bj:j] or '0')
            if an != bn: return -1 if an < bn else 1
        return 0

    def __eq__(self, other): return self.compare(other) == 0
    def __lt__(self, other): return self.compare(other) < 0


@lru_cache(maxsize=16384)
def parse_version(value, eco):
    if eco in ('plain', 'wren'):
        pattern = rf'({NUM})\.({NUM})\.({NUM})'
        if eco == 'wren': pattern += r'(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?'
        m = re.fullmatch(pattern, value); require(m is not None)
        base = tuple(map(int, m.group(1, 2, 3)))
        if eco == 'plain': return base
        pre = m.group(4)
        if pre is None: return base + (1, ())
        parts = []
        for part in pre.split('.'):
            if part.isdigit():
                require(re.fullmatch(NUM, part) is not None)
                parts.append((1, int(part)))
            else: parts.append((0, part))
        return base + (0, tuple(parts))
    if eco == 'heron':
        m = re.fullmatch(rf'(?:(?P<epoch>{NUM})!)?(?P<release>{NUM}(?:\.{NUM}){{0,4}})(?:(?P<suffix>a|b|rc|\.post|\.dev)(?P<n>{NUM}))?', value)
        require(m is not None)
        nums = tuple(map(int, m.group('release').split('.')))
        nums += (0,) * (5 - len(nums))
        rank = {'.dev': 0, 'a': 1, 'b': 2, 'rc': 3, None: 4, '.post': 5}
        return (int(m.group('epoch') or 0), nums, rank[m.group('suffix')], int(m.group('n') or 0))
    m = re.fullmatch(rf'(?:(?P<epoch>{NUM}):)?(?P<up>[0-9][0-9A-Za-z.+~]*)(?:-(?P<rev>[0-9A-Za-z.+~]+))?', value)
    require(m is not None)
    require(all(len(run) <= 9 for run in re.findall(r'[0-9]+', m.group('up') + 'x' + (m.group('rev') or '0'))))
    return (int(m.group('epoch') or 0), CranePart(m.group('up')), CranePart(m.group('rev') or '0'))


def version(value, eco='plain'):
    require(isinstance(value, str) and len(value) <= 64)
    ecosystem(eco)
    return parse_version(value, eco)


def windows(value):
    require(isinstance(value, list) and bool(value))
    for n in value:
        integer(n, 0, 6)
    require(len(set(value)) == len(value))


def matches(v, advisory):
    eco = advisory['ecosystem']
    v = version(v, eco)
    return any((r['introduced'] is None or not v < version(r['introduced'], eco)) and (r['fixed'] is None or v < version(r['fixed'], eco)) for r in advisory['ranges'])


def exposure_key(deployment, advisory):
    return json.dumps([deployment, advisory], separators=(',', ':'))


def sev_days(sev):
    return 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180


def ranges_parsed(ranges, eco):
    return [(parse_version(r['introduced'], eco) if r['introduced'] is not None else None,
             parse_version(r['fixed'], eco) if r['fixed'] is not None else None) for r in ranges]


def in_parsed(version_str, eco, bounds):
    v = parse_version(version_str, eco)
    return any((lo is None or not v < lo) and (hi is None or v < hi) for lo, hi in bounds)


def accepted_until_for(did, aid, day, cutoff=INF_SEQ):
    best = None
    for frm, until, seq in ACC_BY_PAIR.get((did, aid), ()):
        if seq < cutoff and frm <= day <= until and (best is None or until > best): best = until
    return best


def adv_events_all(aid):
    """(day, seq, kind, ranges) range-affecting events in moment order."""
    at = S['advtimes'].get(aid)
    if at is None:
        a = S['advisories'][aid]
        return [(a['published_day'], 0, 'ranges', a['ranges'])]
    ev = [(at['published_day'], at.get('published_seq', 0), 'ranges', at['base_ranges'])]
    for am in at['amendments']:
        if 'ranges' in am: ev.append((am['day'], am['seq'], 'ranges', am['ranges']))
    if at.get('withdrawn'): ev.append((at['withdrawn']['day'], at['withdrawn']['seq'], 'withdrawn', None))
    ev.sort(key=lambda t: (t[0], t[1]))
    return ev


def pkg_events_all(did, eco, pkg):
    dt = S['deptimes'].get(did)
    if dt is None: return []
    scans = sorted(dt['scans'], key=lambda s: (s['day'], s['seq']))
    ev = []; cur = None
    for s in scans:
        ver = next((p['version'] for p in s['packages'] if p['package'] == pkg and p['ecosystem'] == eco), None)
        if ver != cur:
            if ev or ver is not None: ev.append((s['day'], s['seq'], ver))
            cur = ver
    return ev


def recompute_pair(did, aid):
    """Recompute the currently-open exposure (if any) for one pair from timelines."""
    a = S['advisories'].get(aid)
    if a is None: return
    eco, pkg = a['ecosystem'], a['package']
    key = exposure_key(did, aid)
    pevents = pkg_events_all(did, eco, pkg); aevents = adv_events_all(aid)
    i = j = 0; version = None; bounds = None; active = False; holds = False; start = None; start_seq = None
    while i < len(pevents) or j < len(aevents):
        if j >= len(aevents) or (i < len(pevents) and (pevents[i][0], pevents[i][1]) < (aevents[j][0], aevents[j][1])):
            day, seq, version = pevents[i]; i += 1
        else:
            day, seq, kind, ranges = aevents[j]; j += 1
            if kind == 'withdrawn': active = False
            else: active = True; bounds = ranges_parsed(ranges, eco)
        nh = active and version is not None and bounds is not None and in_parsed(version, eco, bounds)
        if nh and not holds: start = day; start_seq = seq
        if not nh: start = None; start_seq = None
        holds = nh
    if not holds:
        if key in S['exposures']: delete('exposures', key)
        return
    opened = start
    imp = IMPORTED_OPENED.get((did, aid))
    if imp is not None and start_seq == 0: opened = imp
    rec = {'deployment_id': did, 'advisory_id': aid, 'ecosystem': eco, 'package': pkg,
           'opened_day': opened, 'fix_by': opened + sev_days(a['severity']), 'version': version}
    if S['exposures'].get(key) != rec: put('exposures', key, rec)


def via_from_packages(packages, eco, target):
    pkgs = {p['package']: p for p in packages if p['ecosystem'] == eco}
    edges = {name: [] for name in pkgs}
    incoming = set()
    for name, p in pkgs.items():
        _, release = find_release(eco, name, p['version'])
        for req in (release or {}).get('requires', []):
            child = req['package']
            if child in pkgs:
                edges[name].append(child); incoming.add(child)
    result = []
    for root in sorted(set(pkgs) - incoming):
        stack = [root]; seen = set()
        while stack:
            node = stack.pop()
            if node in seen: continue
            seen.add(node); stack.extend(edges[node])
        if target in seen: result.append(root)
    return result


def via(dep, eco, target):
    return via_from_packages(dep['packages'], eco, target)


def reset(b):
    shape(b, ('teams', 'deployments', 'feed_token', 'scanner_token', 'ops_token'))
    require(isinstance(b['teams'], list) and isinstance(b['deployments'], list))
    state = {k: {} for k in KINDS}
    state['meta']['day'] = 0; state['meta']['floor'] = 0; state['meta']['seq'] = 0; state['meta']['imported_opened'] = {}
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
        state['deptimes'][dep['deployment_id']] = {'base_criticality': dep['criticality'], 'base_windows': list(dep['windows']), 'scans': [], 'changes': []}
    replace(state)


def validate(route, body, adv_eco='plain'):
    if route in ('release', 'yank'):
        shape(body, ('package', 'version', 'day'), ('ecosystem', 'requires') if route == 'release' else ('ecosystem',)); package(body['package']); eco = ecosystem(body.get('ecosystem', 'plain')); version(body['version'], eco)
        if route == 'release':
            requirements = body.get('requires', [])
            require(isinstance(requirements, list) and len(requirements) <= 10)
            names = set()
            for requirement in requirements:
                shape(requirement, ('package', 'range')); package(requirement['package'])
                require(requirement['package'] != body['package'] and requirement['package'] not in names)
                names.add(requirement['package'])
                bounds = requirement['range']; shape(bounds, ('introduced', 'fixed'))
                lo = version(bounds['introduced'], eco) if bounds['introduced'] is not None else None
                hi = version(bounds['fixed'], eco) if bounds['fixed'] is not None else None
                require(lo is None or hi is None or lo < hi)
    elif route == 'advisory':
        shape(body, ('advisory_id', 'package', 'ranges', 'severity', 'likelihood', 'day'), ('ecosystem',))
        ident(body['advisory_id']); package(body['package']); integer(body['severity'], 0, 100); integer(body['likelihood'], 0, 1000)
        eco = ecosystem(body.get('ecosystem', 'plain'))
        require(isinstance(body['ranges'], list) and 1 <= len(body['ranges']) <= 10)
        for r in body['ranges']:
            shape(r, ('introduced', 'fixed'))
            lo = version(r['introduced'], eco) if r['introduced'] is not None else None
            hi = version(r['fixed'], eco) if r['fixed'] is not None else None
            require(lo is None or hi is None or lo < hi)
    elif route == 'exploit':
        shape(body, ('day',), ('since',)); integer(body['day'], 0)
        if 'since' in body:
            integer(body['since'], 0); require(body['since'] <= body['day'])
    elif route == 'amendment':
        shape(body, ('day',), ('ranges', 'severity'))
        require('ranges' in body or 'severity' in body)
        if 'severity' in body: integer(body['severity'], 0, 100)
        if 'ranges' in body:
            require(isinstance(body['ranges'], list) and 1 <= len(body['ranges']) <= 10)
            for r in body['ranges']:
                shape(r, ('introduced', 'fixed'))
                lo = version(r['introduced'], adv_eco) if r['introduced'] is not None else None
                hi = version(r['fixed'], adv_eco) if r['fixed'] is not None else None
                require(lo is None or hi is None or lo < hi)
    elif route == 'withdrawal':
        shape(body, ('day',))
    elif route == 'acceptance':
        shape(body, ('deployment_id', 'advisory_id', 'until', 'day'))
        ident(body['deployment_id']); ident(body['advisory_id']); integer(body['until'], 0); integer(body['day'], 0)
        require(body['until'] >= body['day'])
    elif route == 'scan':
        shape(body, ('day', 'packages')); require(isinstance(body['packages'], list))
        names = set()
        for p in body['packages']:
            shape(p, ('package', 'version'), ('ecosystem',)); package(p['package']); eco = ecosystem(p.get('ecosystem', 'plain')); version(p['version'], eco)
            pair = (eco, p['package']); require(pair not in names); names.add(pair)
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
    elif route == 'freeze':
        shape(body, ('deployment_id', 'from', 'until', 'day')); ident(body['deployment_id']); integer(body['from'], 0); integer(body['until'], 0)
        integer(body['day'], 0); require(body['day'] <= body['from'] <= body['until'])
    integer(body['day'], 0)


def release_key(eco, name, value):
    return json.dumps([eco, name, value], separators=(',', ':'))


def find_release(eco, name, value):
    wanted = version(value, eco)
    for k in RELEASE_INDEX.get((eco, name), ()):
        r = S['releases'][k]
        if version(r['version'], eco) == wanted:
            return k, r
    return None, None


def mutate(route, b, path_id, identity):
    day = b['day']
    if route == 'release':
        eco = b.get('ecosystem', 'plain')
        if find_release(eco, b['package'], b['version'])[0] is not None: fail(409, 'already_released')
        result = dict(b, ecosystem=eco, requires=b.get('requires', []))
        put('releases', release_key(eco, b['package'], b['version']), result); return 201, {'release': result}
    if route == 'yank':
        eco = b.get('ecosystem', 'plain'); key, release = find_release(eco, b['package'], b['version'])
        if release is None: fail(409, 'unknown_release')
        if key in S['yanks']: fail(409, 'already_yanked')
        result = {'ecosystem': eco, 'package': b['package'], 'version': release['version'], 'day': day}
        put('yanks', key, result); return 200, {'yank': result}
    if route == 'freeze':
        dep = S['deployments'].get(b['deployment_id'])
        if dep is None or (identity.startswith('team:') and identity != 'team:' + dep['team_id']): fail(404, 'not_found')
        key = str(len(S['freezes']))
        put('freezes', key, b); return 201, {'freeze': b}
    if route == 'advisory':
        if b['advisory_id'] in S['advisories']: fail(409, 'already_exists')
        a = {k: v for k, v in b.items() if k != 'day'}
        a.update(ecosystem=b.get('ecosystem', 'plain'), published_day=day, exploited_day=None, amended_day=None, withdrawn_day=None)
        put('advisories', b['advisory_id'], a)
        at = {'published_day': day, 'published_seq': CUR_SEQ, 'base_ranges': a['ranges'], 'base_severity': a['severity'], 'amendments': [], 'withdrawn': None, 'exploited': None}
        put('advtimes', b['advisory_id'], at)
        ADV_BY_PKG.setdefault((a['ecosystem'], a['package']), []).append(b['advisory_id'])
        for did in list(PKG_DEPS.get((a['ecosystem'], a['package']), ())): recompute_pair(did, b['advisory_id'])
        return 201, {'advisory': a}
    if route == 'amendment':
        a = S['advisories'][path_id]
        if a.get('withdrawn_day') is not None: fail(409, 'withdrawn')
        at = S['advtimes'][path_id]
        am = {'day': day, 'seq': CUR_SEQ}
        if 'ranges' in b: am['ranges'] = b['ranges']
        if 'severity' in b: am['severity'] = b['severity']
        at['amendments'].append(am); put('advtimes', path_id, at)
        upd = dict(a, amended_day=day)
        if 'ranges' in b: upd['ranges'] = b['ranges']
        if 'severity' in b: upd['severity'] = b['severity']
        put('advisories', path_id, upd)
        if 'ranges' in b:
            ADV_GEN[path_id] = ADV_GEN.get(path_id, 0) + 1
            for did in list(PKG_DEPS.get((a['ecosystem'], a['package']), ())): recompute_pair(did, path_id)
        else:
            # severity-only: stored fix_by follows current severity
            for did in list(PKG_DEPS.get((a['ecosystem'], a['package']), ())):
                ekey = exposure_key(did, path_id); e = S['exposures'].get(ekey)
                if e is not None and e['fix_by'] != e['opened_day'] + sev_days(upd['severity']):
                    put('exposures', ekey, dict(e, fix_by=e['opened_day'] + sev_days(upd['severity'])))
        return 200, {'advisory': upd}
    if route == 'withdrawal':
        a = S['advisories'][path_id]
        if a.get('withdrawn_day') is not None: fail(409, 'withdrawn')
        at = S['advtimes'][path_id]
        at['withdrawn'] = {'day': day, 'seq': CUR_SEQ}; put('advtimes', path_id, at)
        upd = dict(a, withdrawn_day=day); put('advisories', path_id, upd)
        ADV_GEN[path_id] = ADV_GEN.get(path_id, 0) + 1
        for did in list(PKG_DEPS.get((a['ecosystem'], a['package']), ())): recompute_pair(did, path_id)
        return 200, {'advisory': upd}
    if route == 'exploit':
        a = S['advisories'][path_id]
        if a.get('withdrawn_day') is not None: fail(409, 'withdrawn')
        since = b['since'] if 'since' in b else day
        if 'since' in b and since < a['published_day']: fail(409, 'before_publication')
        if a['exploited_day'] is not None: fail(409, 'already_exploited')
        at = S['advtimes'][path_id]
        at['exploited'] = {'flag_day': day, 'seq': CUR_SEQ, 'since': since}; put('advtimes', path_id, at)
        upd = dict(a, exploited_day=since); put('advisories', path_id, upd)
        return 200, {'advisory': upd}
    if route == 'acceptance':
        dep = S['deployments'].get(b['deployment_id'])
        if dep is None or (identity.startswith('team:') and identity != 'team:' + dep['team_id']): fail(404, 'not_found')
        if exposure_key(b['deployment_id'], b['advisory_id']) not in S['exposures']: fail(409, 'not_exposed')
        rec = {'deployment_id': b['deployment_id'], 'advisory_id': b['advisory_id'], 'from': day, 'until': b['until'], 'seq': CUR_SEQ}
        put('acceptances', str(CUR_SEQ), rec)
        ACC_BY_PAIR.setdefault((b['deployment_id'], b['advisory_id']), []).append((day, b['until'], CUR_SEQ))
        return 201, {'acceptance': {'deployment_id': b['deployment_id'], 'advisory_id': b['advisory_id'], 'from': day, 'until': b['until']}}
    if route == 'scan':
        for p in b['packages']:
            if find_release(p.get('ecosystem', 'plain'), p['package'], p['version'])[0] is None: fail(409, 'unknown_release')
        packages = sorted([dict(p, ecosystem=p.get('ecosystem', 'plain')) for p in b['packages']], key=lambda p: (p['ecosystem'], p['package']))
        old_dep = S['deployments'][path_id]
        old_packages = old_dep['packages']
        dt = S['deptimes'][path_id]
        scan = {'day': day, 'seq': CUR_SEQ, 'packages': packages}
        dt['scans'].append(scan); put('deptimes', path_id, dt)
        ordered = sorted(dt['scans'], key=lambda s: (s['day'], s['seq']))
        latest = ordered[-1]
        last_scan_day = max(s['day'] for s in dt['scans'])
        dep = dict(old_dep, packages=latest['packages'], last_scan_day=last_scan_day)
        put('deployments', path_id, dep)
        for p in old_packages:
            s = PKG_DEPS.get((p['ecosystem'], p['package']))
            if s is not None: s.discard(path_id)
        for p in dep['packages']:
            PKG_DEPS.setdefault((p['ecosystem'], p['package']), set()).add(path_id)
        affected = {(p['ecosystem'], p['package']) for p in packages} | {(p['ecosystem'], p['package']) for p in old_packages}
        idx = next(i for i, s in enumerate(ordered) if s['seq'] == CUR_SEQ)
        for j in (idx - 1, idx + 1):
            if 0 <= j < len(ordered):
                affected |= {(p['ecosystem'], p['package']) for p in ordered[j]['packages']}
        for pkgkey in affected:
            for aid in list(ADV_BY_PKG.get(pkgkey, ())): recompute_pair(path_id, aid)
        return 200, {'deployment': dep}
    if route == 'change':
        dep = dict(S['deployments'][path_id])
        for k in ('windows', 'criticality'):
            if k in b: dep[k] = b[k]
        dt = S['deptimes'][path_id]
        ch = {'day': day, 'seq': CUR_SEQ}
        for k in ('windows', 'criticality'):
            if k in b: ch[k] = b[k]
        dt['changes'].append(ch); put('deptimes', path_id, dt)
        put('deployments', path_id, dep); return 200, {'deployment': dep}
    if route == 'token':
        identity = 'team:' + b['team_id'] if 'team_id' in b else b['role']
        if 'team_id' in b and b['team_id'] not in S['teams']: fail(404, 'not_found')
        if b['token'] in S['used']: fail(409, 'token_taken')
        for token, owner in list(S['tokens'].items()):
            if owner == identity: delete('tokens', token)
        put('tokens', b['token'], identity); put('used', b['token'], True)
        return 200, {'token': {('team_id' if 'team_id' in b else 'role'): b.get('team_id', b.get('role')), 'day': day}}
    return make_plan(b)


def make_plan(b):
    day = b['day']
    if str(day) in S['plans']: fail(409, 'already_planned')
    upgrades = []
    global RELEASES_SNAPSHOT
    snapshot = RELEASES_SNAPSHOT
    if snapshot is not None and snapshot[0] == RELEASE_MUTATIONS:
        releases, release_keys = snapshot[1], snapshot[2]
    else:
        releases = {}
        for key, r in S['releases'].items():
            if key not in S['yanks']: releases.setdefault((r['ecosystem'], r['package']), []).append(r['version'])
        for (eco, name), versions in releases.items():
            versions.sort(key=lambda v: parse_version(v, eco))
        release_keys = {key: [parse_version(v, key[0]) for v in values] for key, values in releases.items()}
        RELEASES_SNAPSHOT = (RELEASE_MUTATIONS, releases, release_keys)
    used = {}; slot_groups = set(); slot_count = 0; group_generation = 0; slot_group_log = []; relevant_ids = {}
    frozen = {f['deployment_id'] for f in S['freezes'].values() if f['from'] <= day <= f['until']}
    originals = {}; parsed_originals = {}

    def get_original(did):
        if did not in originals:
            originals[did] = {(p['ecosystem'], p['package']): p['version'] for p in S['deployments'][did]['packages']}
        return originals[did]

    def get_parsed_original(did):
        if did not in parsed_originals:
            parsed_originals[did] = {key: parse_version(v, key[0]) for key, v in get_original(did).items()}
        return parsed_originals[did]
    release_cache = {}; compatible_cache = {}; target_cache = {}; closing_cache = {}; conflict_cache = {}; search_cache = {}; graph_cache = {}; selected_graph_cache = {}
    parsed_cache = {}; reqmap_cache = {}
    selected_by_dep = {}; selected_keys = {}

    def cached_release(ec, name, value):
        key = (ec, name, value)
        if key not in release_cache:
            found = GLOBAL_RELEASE.get(key)
            if found is None:
                found = find_release(ec, name, value)[1]
                # Only cache found records globally: a missing version may
                # still be released later. Found records are immutable.
                if found is not None: GLOBAL_RELEASE[key] = found
            release_cache[key] = found
        return release_cache[key]

    def parsed(ec, value):
        key = (ec, value)
        if key not in parsed_cache: parsed_cache[key] = parse_version(value, ec)
        return parsed_cache[key]

    def reqmap(ec, name, value):
        key = (ec, name, value)
        if key not in reqmap_cache:
            cached = GLOBAL_REQMAP.get(key)
            if cached is None:
                release = cached_release(ec, name, value)
                cached = {r['package']: (parsed(ec, r['range']['introduced']) if r['range']['introduced'] is not None else None,
                                                   parsed(ec, r['range']['fixed']) if r['range']['fixed'] is not None else None)
                                 for r in (release or {}).get('requires', [])}
                # Only cache globally when the release exists: a scan may
                # reference a not-yet-released version whose record (and
                # requires) can still arrive later.
                if release is not None: GLOBAL_REQMAP[key] = cached
            reqmap_cache[key] = cached
        return reqmap_cache[key]

    def holds(ec, value, bounds):
        if value is None: return False
        current = parsed(ec, value); lo, hi = bounds
        return (lo is None or not current < lo) and (hi is None or current < hi)

    def target_versions(e):
        key = (e['advisory_id'], e['version'])
        if key not in target_cache:
            eco = e['ecosystem']; current = parsed(eco, e['version'])
            aid = e['advisory_id']
            package_key = (eco, e['package']); generation = (RELEASE_GENERATION.get(package_key, 0), ADV_GEN.get(aid, 0))
            global_target = GLOBAL_TARGET.get(key)
            if global_target is not None and global_target[0] == generation:
                target_cache[key] = global_target[1]
                return target_cache[key]
            if aid not in closing_cache:
                cached = GLOBAL_CLOSING.get(aid)
                if cached is None or cached[0] != generation:
                    advisory = S['advisories'][aid]
                    bounds = [(parse_version(r['introduced'], eco) if r['introduced'] is not None else None,
                               parse_version(r['fixed'], eco) if r['fixed'] is not None else None)
                              for r in advisory['ranges']]
                    closing = []
                    for v in releases.get(package_key, ()):
                        candidate_version = parse_version(v, eco)
                        if not any((lo is None or not candidate_version < lo) and (hi is None or candidate_version < hi) for lo, hi in bounds):
                            closing.append((v, candidate_version))
                    cached = (generation, closing); GLOBAL_CLOSING[aid] = cached
                closing_cache[aid] = cached[1]
            target_cache[key] = tuple(v for v, candidate_version in closing_cache[aid] if current < candidate_version)
            GLOBAL_TARGET[key] = (generation, target_cache[key])
        return target_cache[key]

    candidates = []; equiv_ids = {}; dep_crit = {}; adv_factor = {}; next_open = {}; freeze_spans = {}
    for f in S['freezes'].values():
        if f['until'] > day: freeze_spans.setdefault(f['deployment_id'], []).append((f['from'], f['until']))
    _deps = S['deployments']; _advs = S['advisories']; _dow = day % 7
    for e in S['exposures'].values():
        did = e['deployment_id']
        if did in frozen or _dow not in _deps[did]['windows']: continue
        if accepted_until_for(did, e['advisory_id'], day) is not None: continue
        targets = target_versions(e)
        if not targets: continue
        # Advisories that admit the same ordered target versions lead to
        # exactly the same constraint search for this deployment/package;
        # give such exposures one compact id for the per-plan caches.
        equiv_key = (did, e['ecosystem'], e['package'], targets)
        eqid = equiv_ids.get(equiv_key)
        if eqid is None: eqid = len(equiv_ids); equiv_ids[equiv_key] = eqid
        crit = dep_crit.get(did)
        if crit is None: crit = _deps[did]['criticality']; dep_crit[did] = crit
        aid = e['advisory_id']; factor = adv_factor.get(aid)
        if factor is None:
            _a = _advs[aid]
            factor = _a['severity'] * (10 if _a['exploited_day'] is not None and _a['exploited_day'] <= day else 1)
            adv_factor[aid] = factor
        # Rank by what leaving the exposure open costs until this deployment
        # can next be planned (its next window day that is not frozen), with
        # the overdue multiplier applied on each day it takes effect. For a
        # deployment that is plannable tomorrow this equals today's weight.
        nxt = next_open.get(did)
        if nxt is None:
            nxt = day + 14
            for d in range(day + 1, day + 15):
                if d % 7 in _deps[did]['windows'] and not any(lo <= d <= hi for lo, hi in freeze_spans.get(did, ())):
                    nxt = d; break
            next_open[did] = nxt
        pre = max(0, min(nxt - 1, e['opened_day'] + sev_days(_advs[e['advisory_id']]['severity'])) - day + 1)
        span = pre + 5 * (nxt - day - pre)
        candidates.append((-(crit * factor * span), did, aid, e, targets, eqid, (did, e['ecosystem'], e['package'])))
    # Rank by value per slot rather than by the single exposure's cost. A
    # deployment/package unit is anchored on its heaviest exposure's oldest
    # closing version and is worth the cost of every exposure of the unit
    # that version closes. Units of a shared-slot package (non-plain) that
    # anchor on the same version share one slot, so they are worth their sum.
    unit_top = {}
    for item in candidates:
        top = unit_top.get(item[6])
        if top is None or (item[0], item[2]) < (top[0], top[2]): unit_top[item[6]] = item
    unit_value = {}
    for item in candidates:
        ukey = item[6]
        if unit_top[ukey][4][0] in item[4]: unit_value[ukey] = unit_value.get(ukey, 0) - item[0]
    group_value = {}
    for ukey, top in unit_top.items():
        if ukey[1] != 'plain':
            gkey = (ukey[1], ukey[2], top[4][0])
            group_value[gkey] = group_value.get(gkey, 0) + unit_value[ukey]
    ranked = []
    for it in candidates:
        ukey = it[6]
        value = unit_value[ukey] if ukey[1] == 'plain' else group_value[(ukey[1], ukey[2], unit_top[ukey][4][0])]
        ranked.append(((-value, it[0]),) + it[1:])
    candidates = ranked
    candidates.sort()

    def try_exposure(e, targets, max_added, relevant):
        dep = S['deployments'][e['deployment_id']]; did = e['deployment_id']; eco = e['ecosystem']
        if day % 7 not in dep['windows'] or did in frozen: return None
        if (did, eco, e['package']) in used: return None
        # When every slot is occupied, the target itself must reuse an existing
        # shared slot. Plain packages always require a new slot.
        if slot_count >= b['slots'] and (eco == 'plain' or not any(g[0] == eco and g[1] == e['package'] for g in slot_groups)):
            return None
        original = get_original(did); parsed_original = get_parsed_original(did)
        existing = selected_by_dep.get(did, {})
        target = (eco, e['package']); advisory = S['advisories'][e['advisory_id']]
        if target in existing: return None

        def broken(proposed, marker):
            signature = (did, selected_keys.get(did, ()), marker)
            if signature in conflict_cache: return conflict_cache[signature]
            if did not in graph_cache:
                order = {key: index for index, key in enumerate(original)}
                incoming = {}; original_reqmaps = {}
                for key, v in original.items():
                    ec, name = key
                    rm = reqmap(ec, name, v); original_reqmaps[key] = rm
                    for dest_name in rm:
                        incoming.setdefault((ec, dest_name), set()).add(key)
                graph_cache[did] = (order, incoming, original_reqmaps)
            order, incoming, original_reqmaps = graph_cache[did]
            # Previously selected upgrades were validated when added. Only a
            # newly proposed upgrade or a requirement pointing at one can
            # introduce a new violation in this search state.
            owners = set(proposed)
            for key in proposed: owners.update(incoming.get(key, ()))
            graph_key = (did, selected_keys.get(did, ()))
            if graph_key not in selected_graph_cache:
                selected_incoming = {}
                for key, v in existing.items():
                    ec, name = key
                    for dest_name in reqmap(ec, name, v):
                        selected_incoming.setdefault((ec, dest_name), set()).add(key)
                selected_graph_cache[graph_key] = selected_incoming
            selected_incoming = selected_graph_cache[graph_key]
            for key in proposed: owners.update(selected_incoming.get(key, ()))
            for key in sorted(owners, key=order.__getitem__):
                ec, name = key
                if key in proposed or key in existing:
                    v = proposed.get(key, existing.get(key)); owner_reqmap = reqmap(ec, name, v)
                else:
                    v = original[key]; owner_reqmap = original_reqmaps[key]
                for dest_name, bounds in owner_reqmap.items():
                    dest = (ec, dest_name)
                    if key not in proposed and key not in existing and dest not in proposed and dest not in existing: continue
                    target_version = proposed.get(dest, existing.get(dest, original.get(dest)))
                    match_key = (ec, name, v, dest_name, target_version)
                    if match_key not in compatible_cache:
                        compatible_cache[match_key] = holds(ec, target_version, bounds)
                    if not compatible_cache[match_key]:
                        conflict_cache[signature] = (key, dest)
                        return key, dest
            conflict_cache[signature] = None
            return None

        def search(proposed, seen, proposed_cost):
            if len(proposed) > max_added or proposed_cost > b['slots']: return None
            marker = tuple(sorted(proposed.items()))
            memo_key = (did, selected_keys.get(did, ()), marker, b['slots'] - slot_count, relevant)
            if memo_key in search_cache: return search_cache[memo_key]
            if marker in seen: return None
            seen.add(marker)
            conflict = broken(proposed, marker)
            if conflict is None:
                search_cache[memo_key] = proposed
                return proposed
            owner, destination = conflict
            _graph = graph_cache.get(did)
            if owner not in proposed and owner not in existing and _graph is not None:
                requirement = _graph[2][owner][destination[1]]
            else:
                owner_version = proposed.get(owner, existing.get(owner, original[owner]))
                requirement = reqmap(owner[0], owner[1], owner_version)[destination[1]]
            dest_version = proposed.get(destination, existing.get(destination, original.get(destination)))
            for key in conflict:
                if key not in original or key in proposed or key in existing: continue
                ec, name = key
                newer = bisect_right(release_keys.get(key, ()), parsed_original[key])
                for v in releases.get(key, ())[newer:]:
                    if proposed_cost >= b['slots'] and (ec == 'plain' or (ec, name, v) not in slot_groups): continue
                    if key == destination:
                        if (owner in proposed or owner in existing) and not holds(ec, v, requirement): continue
                    else:
                        revised = reqmap(ec, name, v).get(destination[1])
                        if revised is not None and (dest_version is None or ((destination in proposed or destination in existing) and not holds(ec, dest_version, revised))): continue
                    extra = int(ec == 'plain' or (ec, name, v) not in slot_groups)
                    result = search(proposed | {key: v}, seen, proposed_cost + extra)
                    if result is not None:
                        search_cache[memo_key] = result
                        return result
            search_cache[memo_key] = None
            return None

        for v in targets:
            if slot_count >= b['slots'] and (eco, e['package'], v) not in slot_groups: continue
            result = search({target: v}, set(), slot_count + int(eco == 'plain' or (eco, e['package'], v) not in slot_groups))
            if result is not None: return result
        return None

    # Repeat the ranked walk after each change until no feasible closure remains.
    attempts = {}; failed_attempts = set(); relevant_cache = {}; dep_fingerprints = {}; failed_stamp = {}
    full_candidates = None
    # Candidates before `ptr` are used or have a failure stamp that stays valid
    # until their deployment's selected upgrades or relevant slot groups change,
    # so a restarted walk resumes at the first candidate that may have changed.
    ptr = 0; dep_first = None; dep_first_list = None; pkg_index = None
    while True:
        solution = None; found_idx = 0
        if slot_count >= b['slots'] and full_candidates is None:
            shared_packages = {(ec, name) for ec, name, _ in slot_groups if ec != 'plain'}
            full_candidates = [c for c in candidates if (c[3]['ecosystem'], c[3]['package']) in shared_packages]
            ptr = 0
        walk_list = candidates if full_candidates is None else full_candidates
        for idx in range(ptr, len(walk_list)):
            _negw, did, _aid, e, targets, eqid, used_key = walk_list[idx]
            if used_key in used: continue
            dep_selected = selected_keys.get(did, ())
            rel_entry = relevant_cache.get(did)
            if rel_entry is None:
                relevant = frozenset(g for g in slot_groups if (g[0], g[1]) in get_original(did))
                relevant_id = relevant_ids.get((did, relevant))
                if relevant_id is None: relevant_id = len(relevant_ids); relevant_ids[(did, relevant)] = relevant_id
                relevant_cache[did] = (group_generation, relevant, relevant_id)
            elif rel_entry[0] != group_generation:
                # Slot groups only grow during a plan, so the relevant set
                # only gains the groups added since it was last computed for
                # this deployment. Reuse the same object (and id) when no
                # intersecting group was added, which keeps the failure
                # stamps below exact.
                original = get_original(did)
                added = [g for g in slot_group_log[rel_entry[0]:group_generation] if (g[0], g[1]) in original]
                if added:
                    relevant = rel_entry[1].union(added)
                    relevant_id = relevant_ids.get((did, relevant))
                    if relevant_id is None: relevant_id = len(relevant_ids); relevant_ids[(did, relevant)] = relevant_id
                else:
                    relevant = rel_entry[1]; relevant_id = rel_entry[2]
                relevant_cache[did] = (group_generation, relevant, relevant_id)
            else:
                relevant = rel_entry[1]; relevant_id = rel_entry[2]
            # A failure recorded for this candidate stays a failure while its
            # deployment's selected upgrades and relevant slot groups are the
            # very same objects: remaining slots only shrink within a plan,
            # which can only prune the search further.
            stamp = failed_stamp.get(eqid)
            if stamp is not None and stamp[0] is dep_selected and stamp[1] == relevant_id: continue
            failure_key = (eqid, dep_selected, relevant_id)
            if failure_key in failed_attempts: continue
            cache_key = (eqid, dep_selected, b['slots'] - slot_count, relevant_id)
            if cache_key not in attempts:
                base_key = (did, e['ecosystem'], e['package'], targets, dep_selected)
                # Cross-plan memo: a search depends only on this deployment's
                # running versions, its already-selected upgrades, the shared
                # slot groups touching its packages, the remaining slots, the
                # target versions, and the generations (release/yank counts)
                # of its packages. Window/freeze eligibility is already
                # filtered out of `candidates` for this plan.
                if did not in dep_fingerprints:
                    dep_fingerprints[did] = (tuple(sorted(get_original(did).items())),
                                             tuple((pkg, RELEASE_GENERATION.get(pkg, 0)) for pkg in get_original(did)))
                remaining = b['slots'] - slot_count
                target_generation = (e['ecosystem'], e['package'], RELEASE_GENERATION.get((e['ecosystem'], e['package']), 0), ADV_GEN.get(e['advisory_id'], 0))
                # A failure proven with a given remaining-slot budget stays a
                # failure with any smaller budget (the search tree only
                # shrinks), so failures are memoized across plans by the
                # largest budget they were proven at, without the budget in
                # the key. Successes depend on the exact budget (a larger
                # budget can find an earlier, costlier solution first), so
                # they keep the exact-budget key in GLOBAL_ATTEMPTS.
                failure_global_key = (base_key, relevant, dep_fingerprints[did], target_generation)
                proven = GLOBAL_FAILURES.get(failure_global_key)
                if proven is not None and proven >= remaining:
                    attempts[cache_key] = None
                else:
                    global_key = (base_key, remaining, relevant, dep_fingerprints[did], target_generation)
                    cached_found = GLOBAL_ATTEMPTS.get(global_key)
                    if cached_found is not None:
                        attempts[cache_key] = dict(cached_found)
                    else:
                        attempts[cache_key] = try_exposure(e, targets, 30, relevant_id)
                        if attempts[cache_key] is not None:
                            GLOBAL_ATTEMPTS[global_key] = tuple(sorted(attempts[cache_key].items()))
                            # FIFO trim one entry at a time: clearing the whole
                            # cache mid-plan would free tens of thousands of
                            # keys at once and stall that request in garbage
                            # collection.
                            while len(GLOBAL_ATTEMPTS) > 20000: GLOBAL_ATTEMPTS.pop(next(iter(GLOBAL_ATTEMPTS)))
                        else:
                            if proven is None or remaining > proven: GLOBAL_FAILURES[failure_global_key] = remaining
                            while len(GLOBAL_FAILURES) > 40000: GLOBAL_FAILURES.pop(next(iter(GLOBAL_FAILURES)))
                if attempts[cache_key] is None: failed_attempts.add(failure_key); failed_stamp[eqid] = (dep_selected, relevant_id)
            found = attempts[cache_key]
            if found:
                solution = (e['deployment_id'], found); found_idx = idx; break
        if solution is None: break
        did, found = solution
        new_groups = []
        for (ec, name), v in found.items():
            used[(did, ec, name)] = v
            selected_by_dep.setdefault(did, {})[(ec, name)] = v
            group = (ec, name, v)
            if ec == 'plain' or group not in slot_groups:
                slot_count += 1
                if group not in slot_groups: slot_groups.add(group); group_generation += 1; slot_group_log.append(group); new_groups.append((ec, name))
            upgrades.append({'deployment_id': did, 'ecosystem': ec, 'package': name, 'version': v})
        selected_keys[did] = tuple(sorted((ec, name, v) for (ec, name), v in selected_by_dep[did].items()))
        # Resume the walk at the earliest candidate whose deployment changed:
        # the deployment that took the upgrades, and every deployment running a
        # package of a newly opened slot group (its relevant set grew).
        if dep_first_list is not walk_list:
            dep_first = {}
            for i, c in enumerate(walk_list): dep_first.setdefault(c[1], i)
            dep_first_list = walk_list; pkg_index = None
        ptr = min(found_idx, dep_first.get(did, found_idx))
        if new_groups:
            if pkg_index is None:
                pkg_index = {}
                for dd in dep_first:
                    for key in get_original(dd): pkg_index.setdefault(key, []).append(dd)
            for key in new_groups:
                for dd in pkg_index.get(key, ()):
                    first = dep_first[dd]
                    if first < ptr: ptr = first
    plan = {'day': day, 'slots': b['slots'], 'upgrades': upgrades}
    put('plans', str(day), plan); return 201, {'plan': plan}


def checksum(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def as_of(q):
    if 'as_of' not in q: return None
    require(len(q['as_of']) == 1 and re.fullmatch(r'[0-9]+', q['as_of'][0]) is not None)
    day = int(q['as_of'][0])
    require(S['meta'].get('floor', 0) <= day <= S['meta']['day'])
    return day


def known_cutoff(q, day):
    """Seq cutoff for a `known` read: first accepted request with day > known."""
    if 'known' not in q: return INF_SEQ
    require(day is not None)
    require(len(q['known']) == 1 and re.fullmatch(r'[0-9]+', q['known'][0]) is not None)
    k = int(q['known'][0])
    require(day <= k <= S['meta']['day'] and k >= S['meta'].get('floor', 0))
    for seq, rday in REQLOG:
        if rday > k: return seq
    return INF_SEQ


def adv_view_at(aid, day, cutoff):
    at = S['advtimes'].get(aid)
    a = S['advisories'][aid]
    if at is None:
        pub = a['published_day']; return {'published': pub <= day, 'withdrawn': False, 'severity': a['severity'],
            'ranges_parsed': ranges_parsed(a['ranges'], a['ecosystem']), 'exploited_day': a.get('exploited_day'),
            'events': [(pub, 0, 'ranges', a['ranges'])]}
    eco = a['ecosystem']
    published = at['published_day'] <= day and at.get('published_seq', 0) < cutoff
    sev = at['base_severity']; events = []
    if published: events.append((at['published_day'], at.get('published_seq', 0), 'ranges', at['base_ranges']))
    for am in sorted(at['amendments'], key=lambda x: (x['day'], x['seq'])):
        if am['day'] <= day and am['seq'] < cutoff:
            if 'severity' in am: sev = am['severity']
            if 'ranges' in am: events.append((am['day'], am['seq'], 'ranges', am['ranges']))
    withdrawn = False
    if at.get('withdrawn') and at['withdrawn']['day'] <= day and at['withdrawn']['seq'] < cutoff:
        withdrawn = True; events.append((at['withdrawn']['day'], at['withdrawn']['seq'], 'withdrawn', None))
    events.sort(key=lambda t: (t[0], t[1]))
    bounds = None
    for _d, _s, kind, ranges in events:
        if kind == 'ranges': bounds = ranges_parsed(ranges, eco)
    exploited_day = at['exploited']['since'] if (at.get('exploited') and at['exploited']['seq'] < cutoff) else None
    return {'published': published, 'withdrawn': withdrawn, 'severity': sev, 'ranges_parsed': bounds,
            'exploited_day': exploited_day, 'events': events}


def dep_view_at(did, day, cutoff):
    dep = S['deployments'][did]
    dt = S['deptimes'].get(did)
    if dt is None:
        return {'packages': dep['packages'], 'crit': dep['criticality'], 'windows': dep['windows'],
                'last_scan_day': dep.get('last_scan_day'), 'map': {(p['ecosystem'], p['package']): p['version'] for p in dep['packages']}}
    crit = dt.get('base_criticality', dep['criticality']); win = dt.get('base_windows', dep['windows'])
    for ch in sorted(dt['changes'], key=lambda x: (x['day'], x['seq'])):
        if ch['day'] <= day and ch['seq'] < cutoff:
            if 'criticality' in ch: crit = ch['criticality']
            if 'windows' in ch: win = ch['windows']
    scans = [s for s in dt['scans'] if s['day'] <= day and s['seq'] < cutoff]
    if scans:
        latest = max(scans, key=lambda s: (s['day'], s['seq']))
        packages = latest['packages']; last = latest['day']
    else:
        packages = []; last = None
    return {'packages': packages, 'crit': crit, 'windows': win, 'last_scan_day': last,
            'map': {(p['ecosystem'], p['package']): p['version'] for p in packages}}


def pkg_events_at(did, eco, pkg, day, cutoff):
    dt = S['deptimes'].get(did)
    if dt is None: return []
    scans = sorted((s for s in dt['scans'] if s['day'] <= day and s['seq'] < cutoff), key=lambda s: (s['day'], s['seq']))
    ev = []; cur = None
    for s in scans:
        ver = next((p['version'] for p in s['packages'] if p['package'] == pkg and p['ecosystem'] == eco), None)
        if ver != cur:
            if ev or ver is not None: ev.append((s['day'], s['seq'], ver))
            cur = ver
    return ev


def interval_opened(did, aid, eco, pevents, av):
    """Walk events backward from the end while the exposure continuously holds."""
    aevents = av['events']
    i = len(pevents) - 1; j = len(aevents) - 1
    # state at end
    ranges_after = av['ranges_parsed']
    version = pevents[-1][2] if pevents else None
    active = av['published'] and not av['withdrawn']
    bounds = ranges_after
    floor = S['meta'].get('floor', 0)
    result = None; result_seq = None
    while i >= 0 or j >= 0:
        take_pkg = False
        if i >= 0 and j >= 0: take_pkg = (pevents[i][0], pevents[i][1]) > (aevents[j][0], aevents[j][1])
        elif i >= 0: take_pkg = True
        if take_pkg:
            eday = pevents[i][0]
            vbefore = pevents[i - 1][2] if i > 0 else None
            holds_before = active and vbefore is not None and bounds is not None and in_parsed(vbefore, eco, bounds)
            if not holds_before: result = eday; result_seq = pevents[i][1]; break
            version = vbefore; i -= 1
        else:
            eday = aevents[j][0]
            if j == 0: ab_active = False; ab_bounds = None
            elif aevents[j - 1][2] == 'withdrawn': ab_active = False; ab_bounds = bounds
            else: ab_active = True; ab_bounds = ranges_parsed(aevents[j - 1][3], eco)
            holds_before = ab_active and version is not None and ab_bounds is not None and in_parsed(version, eco, ab_bounds)
            if not holds_before: result = eday; result_seq = aevents[j][1]; break
            active = ab_active; bounds = ab_bounds; j -= 1
    if result is None:
        result = pevents[0][0] if pevents else aevents[0][0]
        result_seq = pevents[0][1] if pevents else aevents[0][1]
    imp = IMPORTED_OPENED.get((did, aid))
    if imp is not None and result_seq == 0: return imp
    return result


def compute_rows(day, cutoff, dep_ids=None):
    avs = {aid: adv_view_at(aid, day, cutoff) for aid in S['advisories']}
    rows = []
    for did in (dep_ids if dep_ids is not None else S['deployments'].keys()):
        dv = dep_view_at(did, day, cutoff)
        pkg_ev_cache = {}
        for (eco, pkg), ver in dv['map'].items():
            for aid in ADV_BY_PKG.get((eco, pkg), ()):
                av = avs[aid]
                if not av['published'] or av['withdrawn'] or av['ranges_parsed'] is None: continue
                if not in_parsed(ver, eco, av['ranges_parsed']): continue
                pk = (eco, pkg)
                if pk not in pkg_ev_cache: pkg_ev_cache[pk] = pkg_events_at(did, eco, pkg, day, cutoff)
                opened = interval_opened(did, aid, eco, pkg_ev_cache[pk], av)
                fix_by = opened + sev_days(av['severity'])
                acc = accepted_until_for(did, aid, day, cutoff)
                exploited = av['exploited_day'] is not None and av['exploited_day'] <= day
                rows.append({'deployment_id': did, 'advisory_id': aid, 'ecosystem': eco, 'package': pkg,
                             'version': ver, 'opened_day': opened, 'fix_by': fix_by, 'exploited': exploited,
                             'overdue': day > fix_by and acc is None, 'accepted_until': acc,
                             '_crit': dv['crit'], '_sev': av['severity'], '_packages': dv['packages']})
    return rows


def current_rows():
    day = S['meta']['day']; rows = []
    for e in S['exposures'].values():
        did = e['deployment_id']; aid = e['advisory_id']
        a = S['advisories'][aid]; dep = S['deployments'][did]
        fix_by = e['opened_day'] + sev_days(a['severity'])
        acc = accepted_until_for(did, aid, day)
        exploited = a.get('exploited_day') is not None and a['exploited_day'] <= day
        rows.append({'deployment_id': did, 'advisory_id': aid, 'ecosystem': e['ecosystem'], 'package': e['package'],
                     'version': next((p['version'] for p in dep['packages'] if p['ecosystem'] == e['ecosystem'] and p['package'] == e['package']), e.get('version')),
                     'opened_day': e['opened_day'], 'fix_by': fix_by, 'exploited': exploited,
                     'overdue': day > fix_by and acc is None, 'accepted_until': acc,
                     '_crit': dep['criticality'], '_sev': a['severity'], '_packages': dep['packages']})
    return rows


def rows_for(day, cutoff):
    if cutoff >= INF_SEQ and day == S['meta']['day']: return current_rows()
    return compute_rows(day, cutoff)


def presented_row(r):
    return {'deployment_id': r['deployment_id'], 'advisory_id': r['advisory_id'], 'ecosystem': r['ecosystem'],
            'package': r['package'], 'version': r['version'], 'via': via_from_packages(r['_packages'], r['ecosystem'], r['package']),
            'opened_day': r['opened_day'], 'fix_by': r['fix_by'], 'exploited': r['exploited'],
            'overdue': r['overdue'], 'accepted_until': r['accepted_until']}


def summary_of(rows, day):
    risk = 0
    for r in rows:
        if r['accepted_until'] is not None: continue
        risk += r['_crit'] * r['_sev'] * (10 if r['exploited'] else 1) * (5 if day > r['fix_by'] else 1)
    return {'day': day, 'open_exposures': len(rows), 'overdue': sum(r['overdue'] for r in rows),
            'exploited_open': sum(r['exploited'] for r in rows), 'risk': risk}


def synth_legacy(state):
    for k in KINDS: state.setdefault(k, {})
    state.pop('history', None)
    meta = state['meta']; meta.setdefault('day', 0)
    meta['floor'] = meta['day']; meta['seq'] = 0
    meta['imported_opened'] = {exposure_key(e['deployment_id'], e['advisory_id']): e['opened_day'] for e in state['exposures'].values()}
    deptimes = {}
    for did, dep in state['deployments'].items():
        scans = []
        if dep.get('last_scan_day') is not None:
            scans = [{'day': dep['last_scan_day'], 'seq': 0, 'packages': copy.deepcopy(dep.get('packages', []))}]
        deptimes[did] = {'base_criticality': dep['criticality'], 'base_windows': list(dep['windows']), 'scans': scans, 'changes': []}
    state['deptimes'] = deptimes
    advtimes = {}
    for aid, adv in state['advisories'].items():
        adv.setdefault('amended_day', None); adv.setdefault('withdrawn_day', None)
        exploited = adv.get('exploited_day')
        advtimes[aid] = {'published_day': adv['published_day'], 'published_seq': 0, 'base_ranges': copy.deepcopy(adv['ranges']),
                         'base_severity': adv['severity'], 'amendments': [], 'withdrawn': None,
                         'exploited': ({'flag_day': exploited, 'seq': 0, 'since': exploited} if exploited is not None else None)}
    state['advtimes'] = advtimes
    state['acceptances'] = {}; state['reqlog'] = {}
    return state


def migrate_stage1(state):
    state = copy.deepcopy(state)
    state['yanks'] = {}; state['freezes'] = {}
    releases = {}
    for r in state['releases'].values():
        r['ecosystem'] = 'plain'; r['requires'] = []
        releases[release_key('plain', r['package'], r['version'])] = r
    state['releases'] = releases
    for dep in state['deployments'].values():
        for p in dep['packages']: p['ecosystem'] = 'plain'
    for a in state['advisories'].values(): a['ecosystem'] = 'plain'
    for e in state['exposures'].values(): e['ecosystem'] = 'plain'
    for plan in state['plans'].values():
        for upgrade in plan['upgrades']: upgrade['ecosystem'] = 'plain'
    return state


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, status, body=None):
        html = isinstance(body, str)
        raw = b'' if body is None else body.encode('utf-8') if html else json.dumps(body, separators=(',', ':'), ensure_ascii=True).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if html else 'application/json')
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
        if method == 'GET' and path == '/dashboard':
            with open('/app/dashboard.html', encoding='utf-8') as f: return 200, f.read()
        if method == 'POST' and path == '/_test/reset':
            reset(self.read_body()); return 204, None
        if method == 'GET' and path == '/_test/export':
            data = copy.deepcopy(S)
            return 200, {'format': 'exposure-stage-4', 'state': data, 'checksum': checksum(data)}
        if method == 'POST' and path == '/_test/import':
            b = self.read_body()
            shape(b, ('format', 'state', 'checksum'))
            formats = {'exposure-stage-1': OLD_KINDS, 'exposure-stage-2': STAGE2_KINDS, 'exposure-stage-3': STAGE3_KINDS, 'exposure-stage-4': KINDS}
            require(b['format'] in formats and isinstance(b['state'], dict) and set(b['state']) == set(formats[b['format']]) and all(isinstance(v, dict) for v in b['state'].values()) and b['checksum'] == checksum(b['state']))
            if b['format'] == 'exposure-stage-4':
                state = copy.deepcopy(b['state'])
            else:
                state = migrate_stage1(b['state']) if b['format'] == 'exposure-stage-1' else copy.deepcopy(b['state'])
                if b['format'] == 'exposure-stage-2':
                    for r in state['releases'].values(): r['requires'] = []
                state = synth_legacy(state)
            replace(state)
            return 204, None
        auth = self.headers.get('Authorization', '')
        identity = S['tokens'].get(auth[7:]) if auth.startswith('Bearer ') else None
        if identity is None: fail(401, 'unauthenticated')
        role = 'team' if identity.startswith('team:') else identity
        route = None; path_id = None
        if method == 'POST' and path == '/releases': route, allowed = 'release', ('feed',)
        elif method == 'POST' and path == '/yanks': route, allowed = 'yank', ('feed',)
        elif method == 'POST' and path == '/freezes': route, allowed = 'freeze', ('team', 'ops')
        elif method == 'POST' and path == '/advisories': route, allowed = 'advisory', ('feed',)
        elif method == 'POST' and len(parts) == 3 and parts[0] == 'advisories' and parts[2] == 'exploited': route, allowed, path_id = 'exploit', ('feed',), parts[1]
        elif method == 'POST' and len(parts) == 3 and parts[0] == 'advisories' and parts[2] == 'amendments': route, allowed, path_id = 'amendment', ('feed',), parts[1]
        elif method == 'POST' and len(parts) == 3 and parts[0] == 'advisories' and parts[2] == 'withdrawal': route, allowed, path_id = 'withdrawal', ('feed',), parts[1]
        elif method == 'POST' and path == '/acceptances': route, allowed = 'acceptance', ('team', 'ops')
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
        if route in ('exploit', 'get_advisory', 'amendment', 'withdrawal') and path_id not in S['advisories']: fail(404, 'not_found')
        if route in ('scan', 'change', 'get_deployment'):
            dep = S['deployments'].get(path_id)
            if dep is None or (role == 'team' and identity != 'team:' + dep['team_id']): fail(404, 'not_found')
        if route == 'get_advisory': return 200, {'advisory': S['advisories'][path_id]}
        if route == 'get_deployment':
            q = parse_qs(url.query, keep_blank_values=True); require(set(q) <= {'as_of'})
            day = as_of(q)
            if day is None: return 200, {'deployment': copy.deepcopy(S['deployments'][path_id])}
            dv = dep_view_at(path_id, day, INF_SEQ)
            return 200, {'deployment': {'deployment_id': path_id, 'team_id': S['deployments'][path_id]['team_id'],
                                         'criticality': dv['crit'], 'windows': dv['windows'],
                                         'packages': copy.deepcopy(dv['packages']), 'last_scan_day': dv['last_scan_day']}}
        if route == 'summary':
            q = parse_qs(url.query, keep_blank_values=True); require(set(q) <= {'as_of', 'known'} and all(len(v) == 1 for v in q.values()))
            day = as_of(q); cutoff = known_cutoff(q, day)
            d = S['meta']['day'] if day is None else day
            return 200, summary_of(rows_for(d, cutoff), d)
        if route == 'get_exposures':
            q = parse_qs(url.query, keep_blank_values=True)
            require(set(q) <= {'deployment_id', 'limit', 'after', 'ecosystem', 'as_of', 'known'} and all(len(v) == 1 for v in q.values()))
            eco = q.get('ecosystem', [None])[0]
            if eco is not None: ecosystem(eco)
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
            day = as_of(q); cutoff = known_cutoff(q, day)
            d = S['meta']['day'] if day is None else day
            dep_ids = None
            if depid is not None: dep_ids = [depid]
            elif role == 'team': dep_ids = [did for did, dep in S['deployments'].items() if identity == 'team:' + dep['team_id']]
            if cutoff >= INF_SEQ and d == S['meta']['day']:
                rows = current_rows()
            else:
                rows = compute_rows(d, cutoff, dep_ids)
            rows = [r for r in rows if (eco is None or eco == r['ecosystem']) and (depid is None or depid == r['deployment_id']) and (role != 'team' or identity == 'team:' + S['deployments'][r['deployment_id']]['team_id']) and (after is None or (r['deployment_id'], r['advisory_id']) > after)]
            rows.sort(key=lambda r: (r['deployment_id'], r['advisory_id']))
            return 200, {'exposures': [presented_row(r) for r in rows[:limit]], 'has_more': len(rows) > limit}
        b = self.read_body()
        validate(route, b, S['advisories'][path_id]['ecosystem'] if route == 'amendment' else 'plain')
        key = self.headers.get('Idempotency-Key')
        require(key is not None and 1 <= len(key) <= 200)
        key_id = exposure_key(identity, key)
        old = S['keys'].get(key_id)
        if old is not None:
            if old['path'] != path or old['body'] != b: fail(409, 'idempotency_key_reuse')
            return old['status'], old['response']
        global CUR_SEQ
        try:
            if route == 'scan':
                threshold = max(S['meta'].get('floor', 0), S['meta']['day'] - 14)
                if b['day'] < threshold: fail(409, 'stale_time')
            elif b['day'] < S['meta']['day']: fail(409, 'stale_time')
            CUR_SEQ = S['meta'].get('seq', 0) + 1
            try:
                status, response = mutate(route, b, path_id, identity)
            except Failure:
                CUR_SEQ = None; raise
            put('reqlog', str(CUR_SEQ), b['day'])
            REQLOG.append((CUR_SEQ, b['day']))
            put('meta', 'seq', CUR_SEQ)
            if b['day'] > S['meta']['day']: put('meta', 'day', b['day'])
            CUR_SEQ = None
        except Failure as e:
            CUR_SEQ = None
            status, response = e.status, {'error': {'code': e.code, 'message': e.code}}
        put('keys', key_id, {'path': path, 'body': b, 'status': status, 'response': response})
        return status, response


class Server(ThreadingHTTPServer):
    request_queue_size = 128


rebuild_indexes()

if __name__ == '__main__':
    Server(('0.0.0.0', int(os.environ.get('PORT', '8080'))), Handler).serve_forever()
