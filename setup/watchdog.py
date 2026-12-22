"""R7 watchdog: if the Lead has been out of a turn for over 10 minutes, start the room's
check-in routine off schedule. It never posts in the room itself, so it adds no human message.
Stops when stage-4-locked exists or after the time cap.
Usage: python watchdog.py <routine-id>"""
import os, re, subprocess, sys, time
from datetime import datetime, timezone

BAND = r"C:\Users\B13\AppData\Local\Programs\jam\bin\band.exe"
LEAD_LOG = r"C:\Users\B13\AppData\Local\jam\logs\default\perfect-dark-factory-d27a8fcc.log"
REPO = r"C:\df\r7\perfect-dark-factory"
OUT = r"C:\df\r7\work\watchdog.log"
IDLE_S, COOLDOWN_S, POLL_S, CAP_S = 600, 900, 120, 30 * 3600
EV = re.compile(r"^(\S+Z) activity (turn_started|turn_ended)")


def log(msg):
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {msg}\n")


def lead_state():
    """(in_turn, seconds since last turn event) from the Lead's Band log; (None, None) if unknown."""
    try:
        with open(LEAD_LOG, encoding="utf-8", errors="ignore") as f:
            tail = f.readlines()[-4000:]
    except OSError:
        return None, None
    for line in reversed(tail):
        m = EV.match(line)
        if m:
            ts = datetime.fromisoformat(m.group(1)[:26].rstrip("Z") + "+00:00")
            return m.group(2) == "turn_started", (datetime.now(timezone.utc) - ts).total_seconds()
    return None, None


def done():
    r = subprocess.run(["git", "-C", REPO, "tag", "-l", "stage-4-locked"], capture_output=True, text=True)
    return "stage-4-locked" in r.stdout


def main(routine_id):
    start, last_fire = time.time(), 0.0
    log(f"start routine={routine_id}")
    while time.time() - start < CAP_S:
        if done():
            log("stage-4-locked found, exit")
            return
        in_turn, idle = lead_state()
        if in_turn is False and idle is not None and idle > IDLE_S and time.time() - last_fire > COOLDOWN_S:
            r = subprocess.run([BAND, "routine", "run", routine_id], capture_output=True, text=True)
            last_fire = time.time()
            log(f"lead idle {int(idle)}s -> routine run rc={r.returncode} {(r.stdout + r.stderr).strip()[:200]}")
        time.sleep(POLL_S)
    log("time cap reached, exit")


if __name__ == "__main__":
    main(sys.argv[1])
