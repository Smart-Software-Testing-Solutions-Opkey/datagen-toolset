"""C3 argus-base writer client: the dedicated endpoint's argus-base, thinking off, through the shared 64-slot gate.

Gate (agreed with prefill-redesign, 24 Nov): po2's gate directory; slot_040..slot_063 (24) since po2 left the endpoint at 21:44. A slot is
an fcntl lock on slot_NNN, held for the call and released on return or when the process dies (as po2's admitted()).
Credentials come from an env file (OWN_LLM_URL with /chat/completions, OWN_LLM_API_KEY, OWN_LLM_MODEL) and are never printed or logged.
Every call is logged to ledger/tokens.jsonl (stage, file, model, usage, seconds) - never the key."""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import fcntl
import json
import os
import random
import time
import urllib.request
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

GATE_DIR = _KP.SLOTS_DIR
SLOTS = range(56, 64)        # 8 slots while po2 shares the endpoint
SLOTS_NO_PO2 = range(40, 64)  # 24 slots: prefill-redesign confirmed 'po2 OFF dedicated' at 21:44 on 24 Nov (in use from then)
ROOT = _KP.WORK


@contextmanager
def slot(gate_dir: str = GATE_DIR, slots=SLOTS_NO_PO2, poll: float = 0.2) -> Iterator[int]:
    os.makedirs(gate_dir, exist_ok=True)
    order = list(slots)
    while True:
        random.shuffle(order)
        for i in order:
            fd = os.open(os.path.join(gate_dir, f"slot_{i:03d}"), os.O_CREAT | os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                continue
            try:
                yield i
                return
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
        time.sleep(poll)


def load_env(path: str) -> Dict[str, str]:
    """Kit: path "-" (or empty) = the repo's endpoints.toml (URL, model) + $PREFILL_27B_KEY from the environment. The key is never
    written to a file in the repo, printed or logged."""
    if path in (None, "", "-"):
        import tomllib
        cfg = tomllib.load(open(os.path.join(_KP.REPO, "endpoints.toml"), "rb")).get("endpoint", {})
        # $PREFILL_27B_URL / $PREFILL_27B_MODEL (a secrets env file sourced at run time) override endpoints.toml; the key is env-only
        import endpoint as _EP                                 # 27 Nov: environment > kit-root .env > endpoints.toml (the key: env or .env only)
        env = {"OWN_LLM_URL": _EP.setting("PREFILL_27B_URL") or cfg.get("url", ""),
               "OWN_LLM_MODEL": _EP.setting("PREFILL_27B_MODEL") or cfg.get("model", ""), "OWN_LLM_API_KEY": _EP.setting("PREFILL_27B_KEY")}
        for k, what in (("OWN_LLM_URL", "$PREFILL_27B_URL / endpoints.toml [endpoint] url"), ("OWN_LLM_API_KEY", "$PREFILL_27B_KEY (environment or the kit root's .env)")):
            if not env.get(k):                                 # kit M2: no endpoint configured = WAIT (the step is re-run), never a failure
                import endpoint as EP
                raise EP.EndpointWait(f"{what} is not set: the 27B endpoint is not available to this kit")
        return env
    env = {}
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.replace("export ", "").strip()] = v.strip().strip('"').strip("'")
    for k in ("OWN_LLM_URL", "OWN_LLM_API_KEY"):
        if not env.get(k):
            raise RuntimeError(f"{k} missing from the env file")
    return env


def _post(url: str, key: str, body: Dict[str, Any], timeout: int) -> Dict[str, Any]:
    """Non-streaming POST with a HARD wall-clock cap (reviewer heads-up 25 Nov: a silent open stream stalled 4 h elsewhere). The socket
    timeout covers silence per read; the thread join caps the whole call at timeout + 60 s."""
    import threading
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    box: Dict[str, Any] = {}

    def run():
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                box["v"] = json.loads(r.read())
        except Exception as e:                                     # noqa: BLE001 - re-raised below
            box["e"] = e
    t = threading.Thread(target=run, daemon=True); t.start(); t.join(timeout + 60)
    if t.is_alive():
        raise TimeoutError(f"argus call exceeded the {timeout + 60}s wall-clock cap")
    if "e" in box:
        raise box["e"]
    return box["v"]


def chat(messages: List[Dict[str, str]], env: Dict[str, str], stage: str, file_no: str, max_tokens: int = 6000, temperature: float = 0.7,
         timeout: int = 900, gate_dir: str = GATE_DIR, post=_post, log_path: Optional[str] = None) -> str:
    # the plain 27B (design §7c), never the oracle model: the served name comes from the endpoint config ($PREFILL_27B_MODEL / endpoints.toml),
    # "argus-base" on the dedicated endpoint; perf serves the same plain model under its own name (27 Nov: a fixed name gave HTTP 503 on perf)
    model = env.get("OWN_LLM_MODEL") or "argus-base"
    if "oracle" in model.lower():
        raise RuntimeError("the kit never writes or judges with the oracle model")
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature, "stream": False,
            "chat_template_kwargs": {"enable_thinking": False}}
    t0 = time.time()
    import endpoint as EP                                      # kit M2: release switch + per-person cap + backoff (EP.EndpointWait -> WAIT)
    resp, s = EP.call(post, env["OWN_LLM_URL"], env["OWN_LLM_API_KEY"], body, timeout)
    text = resp["choices"][0]["message"].get("content") or ""
    import hashlib as _h
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "stage": stage, "file": file_no, "model": model, "slot": s,
           "endpoint_host": __import__("urllib.parse").parse.urlparse(env["OWN_LLM_URL"]).hostname, "served_model": resp.get("model"),
           # provenance (reviewer, 25 Nov): the exact prompt sent, recoverable - sha of the messages and the messages themselves
           "messages_sha": _h.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()[:12],
           "usage": resp.get("usage"), "finish": resp["choices"][0].get("finish_reason"), "seconds": round(time.time() - t0, 2),
           "chars_out": len(text)}
    os.makedirs(os.path.join(ROOT, "ledger"), exist_ok=True)
    with open(log_path or os.path.join(ROOT, "ledger", "tokens.jsonl"), "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    if log_path is None:
        with open(os.path.join(ROOT, "ledger", "argus_messages.jsonl"), "a") as fh:
            fh.write(json.dumps({"messages_sha": rec["messages_sha"], "stage": stage, "file": file_no, "messages": messages,
                                 "answer": text}, ensure_ascii=False) + "\n")
    return text
