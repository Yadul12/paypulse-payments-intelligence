"""Verify all 9 PayPulse Streamlit pages render cleanly via the Streamlit Agent API."""

from __future__ import annotations

import json
import sys
import time
import urllib.request


BASE_URL = "http://127.0.0.1:8501"


def wait_for_health() -> None:
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"{BASE_URL}/_stcore/health", timeout=2) as r:
                if r.read().decode().strip() == "ok":
                    return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("Streamlit health endpoint did not respond with ok.")


def interact(payload: dict) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}/_stcore/agent/interact",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode("utf-8"))


def find_exceptions(node, found=None):
    if found is None:
        found = []
    if isinstance(node, dict):
        if node.get("type") == "exception":
            found.append(node)
        for v in node.values():
            find_exceptions(v, found)
    elif isinstance(node, list):
        for item in node:
            find_exceptions(item, found)
    return found


def main() -> int:
    wait_for_health()
    print("[Streamlit Verify] Health OK!")
    res = interact({})
    sid = res["session_id"]
    pages = res.get("pages", [])
    print(f"[Streamlit Verify] Found {len(pages)} pages.")

    failures = 0
    for idx, p in enumerate(pages, start=1):
        upath = p.get("url_path", "")
        title = p.get("title", "")
        r = res if idx == 1 else interact({"session_id": sid, "page": upath})
        excs = find_exceptions(r.get("tree", []))
        status = r.get("status")
        print(f"  [{idx}/9] {title:<28} (/{upath:<24}) -> status={status} | exceptions={len(excs)}")
        if status != "ready" or excs:
            failures += 1
            print("    EXCEPTION:", json.dumps(excs or r, indent=2)[:1500])

    # Also test interactive filter on Page 1 via widget_state
    r_flt = interact({
        "session_id": sid,
        "page": pages[0].get("url_path", ""),
        "widget_state": {"flt_payment_methods": ["Net Banking", "Credit Card"]},
    })
    excs_flt = find_exceptions(r_flt.get("tree", []))
    print(f"[Streamlit Verify] Interactive filter test -> status={r_flt.get('status')} | exceptions={len(excs_flt)}")
    if r_flt.get("status") != "ready" or excs_flt:
        failures += 1

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
