# Client for patsrv.py: show a pattern on the monitor and wait until the page has drawn it.
import json, time, urllib.request

SRV = "http://127.0.0.1:8765"

def _get(path):
    with urllib.request.urlopen(SRV + path, timeout=2) as r:
        return json.loads(r.read() or b"{}")

def show(o, a, b=255, settle=0.35, timeout=5.0):
    """o = 'v' | 'h' | 'flat'. Returns True once the page acked the new pattern (+settle s)."""
    pid = _get(f"/set?o={o}&a={a}&b={b}")["id"]
    t0 = time.time()
    while time.time() - t0 < timeout:
        if _get("/acked")["id"] >= pid:
            time.sleep(settle); return True
        time.sleep(0.03)
    return False

def reload_page(wait=6.0):
    """Make the open pattern page reload itself (picks up new screen.html); waits until it answers again."""
    _get("/reload"); time.sleep(1.5)
    return page_alive(timeout=wait)

def page_alive(timeout=3.0):
    """True if the pattern page is open and responding."""
    return show("v", 120, 136, settle=0, timeout=timeout)
