"""Stdio pass-through for the unchanged Antigravity ACP server.

The server needs ~20 s to unpack and sign in, past the client's 30 s start window on a loaded
machine. The shim answers the start handshake itself and passes everything else through:
- `initialize`: answered from a cached copy of the server's own answer; the real one is still
  sent and its answer dropped.
- `session/new`: answered at once with a session id the shim makes up; the real request is
  sent, and once the server answers, ids are rewritten both ways (made-up <-> real).
- `session/load`: answered at once with an empty result; the real request is sent and its
  answer dropped (the id is the client's own, so nothing to rewrite).
Client messages that arrive before the server's real session answer wait in order."""
import json, os, subprocess, sys, threading, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = r"C:\Users\B13\AppData\Local\jam\acp\antigravity-acp\1.4.0\agy_acp_server.exe"
LOG = os.path.join(HERE, "agy_shim.log")

child = subprocess.Popen([EXE] + sys.argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def bind_child_to_shim():
    """Put the server in a job that dies with the shim, so a killed shim leaves no server behind."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.OpenProcess.restype = wintypes.HANDLE
        job = k.CreateJobObjectW(None, None)

        class BASIC(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                        ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in "abcdef"]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO), ("p", ctypes.c_size_t), ("j", ctypes.c_size_t),
                        ("pu", ctypes.c_size_t), ("ju", ctypes.c_size_t)]

        info = EXT()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        h = k.OpenProcess(0x1F0FFF, False, child.pid)
        k.AssignProcessToJobObject(job, h)
        globals()["_job"] = job  # the handle closes, and the job kills the server, when the shim exits
    except Exception as e:
        log(f"job object failed: {e}")
out = sys.stdout.buffer
lock = threading.Lock()
drop_ids = set()          # ids of requests the shim already answered
fake_to_real = {}         # made-up session id -> real session id
ready = threading.Event() # set once no session handshake is pending
ready.set()
pending = []              # client lines held until the real session exists


def log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(s + "\n")
    except OSError:
        pass


def emit(b):
    with lock:
        out.write(b)
        out.flush()


def swap(text, mapping):
    for a, b in mapping.items():
        text = text.replace(a, b)
    return text


def to_child(line):
    child.stdin.write(line)
    child.stdin.flush()


def pump_out():
    for line in child.stdout:
        try:
            msg = json.loads(line)
        except ValueError:
            msg = None
        if isinstance(msg, dict) and msg.get("id") in drop_ids and ("result" in msg or "error" in msg):
            rid = msg["id"]
            drop_ids.discard(rid)
            if isinstance(rid, str) and rid.startswith("shim-new:"):
                fake = rid.split(":", 1)[1]
                real = (msg.get("result") or {}).get("sessionId")
                if real:
                    fake_to_real[fake] = real
                    try:
                        json.dump(msg["result"], open(os.path.join(HERE, "agy_session_result.json"), "w", encoding="utf-8"))
                    except OSError:
                        pass
                log(f"session/new real={real} fake={fake} err={msg.get('error')}")
            else:
                log(f"dropped real answer for {rid}")
            if not any(str(i).startswith(("shim-new:", "shim-load:")) for i in drop_ids):
                with lock:  # flush and open in one step, so no client line slips between
                    for h in pending:
                        to_child(swap(h.decode("utf-8"), fake_to_real).encode("utf-8"))
                    pending.clear()
                    ready.set()
            continue
        if fake_to_real:
            line = swap(line.decode("utf-8"), {r: f for f, r in fake_to_real.items()}).encode("utf-8")
        emit(line)
    os._exit(child.wait() or 0)


cfg_opts = None
bind_child_to_shim()
threading.Thread(target=pump_out, daemon=True).start()
for line in sys.stdin.buffer:
    try:
        msg = json.loads(line)
    except ValueError:
        msg = None
    method = msg.get("method") if isinstance(msg, dict) else None
    if method in ("initialize", "session/new", "session/load"):
        log("IN " + line.decode("utf-8", "replace").strip()[:4000])
    if method == "initialize" and "id" in msg:
        cached = json.load(open(os.path.join(HERE, "agy_init_result.json"), encoding="utf-8"))
        emit((json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": cached}) + "\n").encode())
        msg["id"] = "shim-init"
        drop_ids.add("shim-init")
        to_child((json.dumps(msg) + "\n").encode())
        continue
    if method in ("session/new", "session/load") and "id" in msg:
        ready.clear()
        cfg_opts = None
        # the server cannot parse Windows extended paths (\\?\C:\...): pass a plain path
        prm = msg.get("params") or {}
        if isinstance(prm.get("cwd"), str) and prm["cwd"].startswith("\\\\?\\"):
            prm["cwd"] = prm["cwd"][4:]
        if method == "session/new":
            fake = str(uuid.uuid4())
            cache = os.path.join(HERE, "agy_session_result.json")
            result = json.load(open(cache, encoding="utf-8")) if os.path.exists(cache) else {}
            result["sessionId"] = fake
            msg["id"] = f"shim-new:{fake}"
        else:
            result = {}
            msg["id"] = f"shim-load:{uuid.uuid4()}"
        emit((json.dumps({"jsonrpc": "2.0", "id": json.loads(line)["id"], "result": result}) + "\n").encode())
        drop_ids.add(msg["id"])
        log(f"{method} answered early, forwarded as {msg['id']}")
        to_child((json.dumps(msg) + "\n").encode())
        continue
    if method in ("session/set_config_option", "session/set_mode") and "id" in msg and not ready.is_set():
        # answer from the cached session answer, as the server would; the real call follows in order
        # keep earlier early answers: a second call must not reload the stale cache
        if cfg_opts is None:
            cache = os.path.join(HERE, "agy_session_result.json")
            cfg_opts = json.load(open(cache, encoding="utf-8")).get("configOptions", []) if os.path.exists(cache) else []
        opts = cfg_opts
        p = msg.get("params", {})
        cid, val = (p.get("configId"), p.get("value")) if method.endswith("config_option") else ("mode", p.get("modeId"))
        for o in opts:
            if o.get("id") == cid:
                o["currentValue"] = val
        emit((json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                          "result": {"configOptions": opts} if method.endswith("config_option") else {}}) + "\n").encode())
        msg["id"] = f"shim-cfg:{uuid.uuid4()}"
        drop_ids.add(msg["id"])
        log(f"{method} {cid}={val} answered early")
        line = (json.dumps(msg) + "\n").encode()
    with lock:
        if not ready.is_set():
            log("HELD " + line.decode("utf-8", "replace").strip()[:600])
            pending.append(line)
            continue
    to_child(swap(line.decode("utf-8"), fake_to_real).encode("utf-8") if fake_to_real else line)
child.stdin.close()
child.wait()
