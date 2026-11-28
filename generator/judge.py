"""Item 7 (non-Claude check): argus-base judges a sample of CONFIRMED values against the file's text (supported or not). Disagreements go to
a Claude review; the disagreement rate is reported per file. argus-base runs thinking off through the gate (argus_client)."""
from __future__ import annotations

import csv
import json
import random
import re
from typing import Any, Dict, List

SYSTEM = ("You check one value of an answer key against a document. Answer in JSON only: {\"verdict\": \"SUPPORTED\" | \"NOT_SUPPORTED\", "
          "\"quote\": \"<the document text that states it, or empty>\"}. SUPPORTED means the document states this value for this item and "
          "field, or its text leaves no other possibility. A guess, a default, another item's value, or a value the document only mentions as "
          "an example, an old/rejected option or something still to be decided is NOT_SUPPORTED.")


def sample(sidecar_csv: str, n: int, seed: str) -> List[Dict[str, str]]:
    rows = [r for r in csv.DictReader(open(sidecar_csv)) if r["label"] == "confirmed" and r.get("key_copy") != "Y"]
    by = {}
    for r in rows:
        by.setdefault(r.get("plan_form") or "literal", []).append(r)
    rnd = random.Random("judge:" + seed)
    out, forms = [], sorted(by)
    per = max(1, n // max(1, len(forms)))
    for f in forms:
        rnd.shuffle(by[f]); out += by[f][:per]
    rest = [r for f in forms for r in by[f][per:]]
    rnd.shuffle(rest)
    return (out + rest)[:n]


def judge(items: List[Dict[str, str]], doc_text: str, chat) -> List[Dict[str, Any]]:
    """chat(messages) -> text (argus_client.chat bound to env/stage/file)."""
    out = []
    for it in items:
        q = (f"DOCUMENT:\n{doc_text}\n\nITEM: task '{it['task']}', record '{it['record_key']}', section '{it['file_id']}', field '{it['field']}'\n"
             f"VALUE: {it['value']}\nIs this value supported for this item and field?")
        txt = chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}])
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            d = json.loads(m.group(0)) if m else {}
        except ValueError:
            d = {}
        v = str(d.get("verdict", "")).upper()
        out.append(dict(it, judge=v if v in ("SUPPORTED", "NOT_SUPPORTED") else "UNPARSED", judge_quote=d.get("quote", "")))
    return out


def summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(results)
    dis = [r for r in results if r["judge"] != "SUPPORTED"]
    return {"judged": n, "disagree": len(dis), "disagreement_rate": round(len(dis) / max(1, n), 4),
            "unparsed": sum(r["judge"] == "UNPARSED" for r in results),
            "to_claude_review": [{k: r[k] for k in ("task", "record_key", "file_id", "row", "field", "value", "judge", "judge_quote")} for r in dis]}
