import json
import os
import sys
import threading
import time

pass  # kit: sys.path is set in conftest.py
import argus_client as A  # noqa: E402


def test_gate_uses_only_its_range_and_caps_concurrency(tmp_path):
    used, live, peak = [], [0], [0]
    lock = threading.Lock()

    def job():
        with A.slot(str(tmp_path), slots=range(56, 64), poll=0.01) as s:
            with lock:
                used.append(s); live[0] += 1; peak[0] = max(peak[0], live[0])
            time.sleep(0.05)
            with lock:
                live[0] -= 1
    ts = [threading.Thread(target=job) for _ in range(30)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert set(used) <= set(range(56, 64)) and peak[0] <= 8 and len(used) == 30


def test_chat_logs_usage_not_key_and_turns_thinking_off(tmp_path, monkeypatch):
    seen = {}

    def fake_post(url, key, body, timeout):
        seen.update(body=body, key=key)
        return {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}
    log = str(tmp_path / "t.jsonl")
    out = A.chat([{"role": "user", "content": "hi"}], {"OWN_LLM_URL": "u", "OWN_LLM_API_KEY": "SECRET"}, "write", "001",
                 gate_dir=str(tmp_path / "g"), post=fake_post, log_path=log)
    assert out == "ok" and seen["body"]["chat_template_kwargs"] == {"enable_thinking": False} and seen["body"]["model"] == "argus-base"
    line = open(log).read()
    assert "SECRET" not in line and json.loads(line)["usage"]["prompt_tokens"] == 5
