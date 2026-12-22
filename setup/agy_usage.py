"""Token usage of the Antigravity seat, summed from its conversation databases (read only).
Each model call is one row of gen_metadata; its usage message is field 1.4 of the protobuf blob.
The fields carry no names in the file. We read them as 2 = input not from cache, 3 = output, 5 = cache read,
9 = reasoning, 10 = answer: in every row 9 + 10 = 3, and 2 + 5 grows call by call to about the 256,000 limit stored in the
same row, then drops when Antigravity compacts.
usage: python agy_usage.py <conversations folder> <from, unix time> <to, unix time>"""
import sqlite3, sys, glob, os, datetime
def rd(b, i):
    r = s = 0
    while 1:
        x = b[i]; i += 1; r |= (x & 127) << s; s += 7
        if x < 128: return r, i
def fields(b):
    i = 0; o = []
    while i < len(b):
        t, i = rd(b, i); w = t & 7
        if w == 0: v, i = rd(b, i)
        elif w == 2: l, i = rd(b, i); v = b[i:i+l]; i += l
        else: n = 4 if w == 5 else 8; v = b[i:i+n]; i += n
        o.append((t >> 3, v))
    return o
def sub(b, n): return next((v for f, v in fields(b) if f == n and isinstance(v, bytes)), None)
folder, lo, hi = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
tot = dict.fromkeys(('calls', 'input', 'output', 'reasoning', 'cache_read'), 0); bad = 0; skipped = 0
for p in sorted(glob.glob(folder + '/*.db'), key=os.path.getmtime):
    c = sqlite3.connect('file:' + p.replace('\\', '/') + '?mode=ro', uri=True); n = dict.fromkeys(tot, 0); peak = 0; ts = []; models = set()
    for (d,) in c.execute('select data from gen_metadata order by idx'):
        g = sub(d, 1); u = g and sub(g, 4)
        if not u: skipped += 1; continue
        e = dict(x for x in fields(u) if isinstance(x[1], int)); t = dict(fields(sub(sub(g, 9), 4)))[1]
        if not lo <= t <= hi: continue
        models.add((sub(g, 19) or b'?').decode()); ts.append(t); a = [e.get(k, 0) for k in (2, 3, 9, 5)]
        if a[2] + e.get(10, 0) != a[1]: bad += 1
        for k, v in zip(n, [1] + a): n[k] += v
        peak = max(peak, a[0] + a[3])
    if n['calls']:
        f = lambda t: datetime.datetime.fromtimestamp(t).strftime('%d %H:%M')
        print(os.path.basename(p)[:8], f(min(ts)), f(max(ts)), n, 'peak context', peak, models)
    for k in tot: tot[k] += n[k]
print('TOTAL', tot, 'rows where 9+10 != 3:', bad, 'rows without usage:', skipped)
