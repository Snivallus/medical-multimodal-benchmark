"""Observe the active Windows batch without accessing clinical content."""
import ctypes
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

RUN = Path(__file__).resolve().parents[2] / ".tmp/v6_build/batch"


def main():
    import msvcrt
    events = (RUN / "events.jsonl").read_text("utf8").splitlines()
    start = next(json.loads(x) for x in reversed(events) if '"event": "started"' in x)
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.OpenProcess.restype = ctypes.c_void_p
    handle = api.OpenProcess(0x100000, False, start["pid"])
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    handle = ctypes.c_void_p(handle)
    power = ctypes.create_string_buffer(12)
    with (RUN / "watch.lock").open("a+b") as lock:
        # The retiring watcher can take up to one minute to release its lock.
        for attempt in range(20):
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if attempt == 19:
                    raise
                time.sleep(5)
        try:
            while api.WaitForSingleObject(handle, 0) == 258:
                ac = bool(api.GetSystemPowerStatus(power) and power.raw[0] == 1)
                ok = api.SetThreadExecutionState(0x80000000 | int(ac))
                records = list((RUN.parent / "reviews").glob("*.json"))
                latest = max((p.stat().st_mtime for p in records), default=0)
                state = dict(time=datetime.now(timezone.utc).isoformat(), pid=start["pid"],
                             watcher=os.getpid(), on_ac=ac, idle_blocked=bool(ok and ac),
                             reviews=len(records), latest_review=latest,
                             stale=time.time()-max(latest,datetime.fromisoformat(start["time"]).timestamp())>1800)
                with (RUN/"heartbeat.jsonl").open("a", encoding="utf8") as f:
                    print(json.dumps(state), file=f)
                if api.WaitForSingleObject(handle, 60000) != 258:
                    break
        finally:
            api.SetThreadExecutionState(0x80000000)
            api.CloseHandle(handle)


if __name__ == "__main__":
    main()
