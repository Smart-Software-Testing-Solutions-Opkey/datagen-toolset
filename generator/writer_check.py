"""Writer-output check BEFORE pass 2 (reviewer, 25 Nov): a planned section that is empty or under 50% of its target length gets ONE
re-write of that section only, with the same writer and brief. argus-base: re-written here; Claude writer: listed for a section-only
agent re-write. Result: checks/NNN/writer_check.json. argv: NNN [ENVFILE]"""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import plancheck as PC, pipeline as PL, brief as BR


def section_lengths(plan, doc, rendered_text=None):
    """Characters per section that reach the RENDERED file (a renderer can drop a block type: 012 Annex B), by unit."""
    import forms as F
    us = PC.units(doc, plan)
    import re as _re
    norm = lambda x: _re.sub(r"[^a-z0-9]+", " ", F.fold(x)).strip()
    rt = norm(rendered_text) if rendered_text is not None else None
    ln = {}
    for (_src, sid, _i, text) in us:
        probe = norm(_re.sub(r"(^|\| )[^|=]{1,60}=", r"\1", text))[:40]     # table-row units carry 'header=' prefixes
        if rt is None or probe in rt:
            ln[sid] = ln.get(sid, 0) + len(text)
    return ln


def rendered(nnn, doc):
    import tempfile, writers_v2 as W
    p = os.path.join(tempfile.mkdtemp(), f"wc.{doc['format']}")
    W.render(doc, p, _KP.seed(nnn))
    return W.extract(p)


def flagged(plan, doc, floor=0.5, nnn="000", text=None):
    ln = section_lengths(plan, doc, text if text is not None else rendered(nnn, doc))
    out = []
    for s in plan["sections"]:
        tgt = int(s.get("chars") or 0)
        got = ln.get(s["id"], 0)
        if got == 0 or (tgt and got < floor * tgt):
            out.append({"sid": s["id"], "title": s.get("title"), "target": tgt, "got": got})
    return out


# Reviewer ruling 27 Nov (block 1, argus files 128/130/137): content checks per section, against the brief/plan, mechanical.
import re as _re
_LEADIN = _re.compile(r"(as follows|below|listed here)?:\s*$", _re.I)
_SHOWN = _re.compile(r"\b(shown|listed|as per|in the table|table below|table above|see the table)\b", _re.I)
_NUM = _re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])")
_CODE = _re.compile(r"^[A-Z][A-Z0-9]{1,5}$")


def _supported_types():
    import writers_v2 as W
    return set(_re.findall(r'k == "(\w+)"', open(W.__file__).read())) | {"page_break"}


def _iter(doc):
    """(sid, block) in reading order, through e-mails, sheets, slides and messages."""
    def walk(bl, sid=None):
        for b in bl or []:
            s = b.get("sid") or sid
            yield s, b
            if isinstance(b.get("blocks"), list):
                yield from walk(b["blocks"], s)
    yield from walk(doc.get("blocks"))
    for k in ("sheets", "slides", "messages"):
        for u in doc.get(k) or []:
            yield from walk(u.get("blocks"), u.get("sid"))


def _btext(b):
    t = b.get("t")
    if t in ("para", "quote", "heading"):
        return str(b.get("text") or "")
    if t in ("list", "multi_cell"):
        return "\n".join(str(x) for x in b.get("items") or [])
    if t == "table":
        return "\n".join(" | ".join(str(c) for c in r) for r in [b.get("headers") or []] + list(b.get("rows") or []))
    if t == "kv":
        return "\n".join(" | ".join(str(c) for c in p) for p in b.get("pairs") or [])
    return str(b.get("text") or "")


def content_flags(plan, doc):
    """sid -> [notes]: (a) a lead-in with nothing after it before the next heading; (b) a planned table's rows short or extra;
    (c) a code used as a table value with no stated meaning and not in the brief; (d) a number cited as 'shown' in a table that no table
    of the section holds; (e) a block type the renderer does not support (it would be dropped); (f) a leaked writer instruction."""
    import forms as F
    flags = {}
    add = lambda s, m: flags.setdefault(s, []).append(m)
    seq = list(_iter(doc)); sup = _supported_types()
    plan_text = json.dumps(plan, ensure_ascii=False)
    full = "\n".join(_btext(b) for _s, b in seq)
    by_sid = {}
    for s, b in seq:
        by_sid.setdefault(s, []).append(b)
    for i, (s, b) in enumerate(seq):
        if b.get("t") and b.get("t") not in sup:
            add(s, f"(e) block type {b.get('t')!r} is not rendered - its content is lost; use para/list/table")
        if b.get("t") in ("para", "quote") and _LEADIN.search(str(b.get("text") or "")):
            nxt = next((bb for ss, bb in seq[i + 1:] if ss == s), None)
            if nxt is None or nxt.get("t") == "heading" or (nxt.get("t") not in sup):
                add(s, f"(a) lead-in with nothing after it: {str(b.get('text'))[-80:]!r}")
    for sec in plan.get("sections") or []:
        sid = sec["id"]; blocks = by_sid.get(sid, [])
        planned = [v for v in (sec.get("verbatim_sentences") or []) if " | " in str(v)]
        lay = (plan.get("layout") or {}).get(sid) or []
        n_plan = len(planned) or max(0, len(lay) - 1)
        rows = [r for b in blocks if b.get("t") == "table" for r in (b.get("rows") or [])]
        if n_plan and rows:
            if len(rows) < n_plan:
                add(sid, f"(b) planned table has {n_plan} rows, the file has {len(rows)}")
            elif len(rows) > n_plan:
                cells = [" | ".join(str(c) for c in r) for r in rows]
                # a row is planned when the brief has it, or its first cell is in the plan (traps, examples and catalog-absent rows included)
                extra = [c for c, r in zip(cells, rows) if not any(F.present(c[:40], F.fold(pv)) or F.present(str(pv)[:40], F.fold(c)) for pv in planned)
                         and not (str(r[0]).strip() and str(r[0]).strip() in plan_text)] if planned else []
                if extra:
                    add(sid, f"(b) table rows the brief does not list: {[e[:60] for e in extra[:3]]}")
        tab_cells = [str(c) for b in blocks if b.get("t") == "table" for r in (b.get("rows") or []) for c in r]
        for c in sorted({c.strip() for c in tab_cells if _CODE.match(c.strip())}):
            if c not in plan_text and not _re.search(r"\b" + _re.escape(c) + r"\b\s*(=|-|–|:|\()\s*\w", full):
                add(sid, f"(c) code {c!r} is used as a value but never defined, and the brief does not have it")
        tab_text = " ".join(tab_cells)
        for b in blocks:
            if b.get("t") in ("para", "quote", "list"):
                for sent in _re.split(r"(?<=[.!?])\s+", _btext(b)):
                    if _SHOWN.search(sent):
                        sent_nd = _re.sub(r"\d{1,4}[/-]\d{1,2}[/-]\d{2,4}|\d+-(hour|day|week|month|year)s?", " ", sent)   # dates, '24-hour'
                        for num in _NUM.findall(sent_nd):
                            if len(_re.sub(r"\D", "", num)) >= 3 and num.rstrip(",") not in tab_text and num.replace(",", "") not in tab_text:
                                add(sid, f"(d) {num} is cited as shown in a table that does not contain it: {sent[:80]!r}")
    # (f) reviewer 27 Nov (312): a writer instruction leaked into the document text -> section FAIL (one section rewrite, as for a-e)
    for s, b in seq:
        t = _btext(b)
        for m in _LEAK.finditer(t):
            sent = t[max(0, t.rfind(".", 0, m.start()) + 1): (t.find(".", m.end()) + 1) or len(t)].strip()
            if sent and F.fold(sent)[:60] not in F.fold(plan_text):
                add(s, f"(f) writer instruction leaked into the text ({m.group(0)!r}): {sent[:90]!r}")
                break
    return flags


_LEAK = re.compile(r"(?i)\bexactly as\b|one-line bullet|\bthe brief\b|\bas instructed\b|\bsection id\b|\[S\d|\bverbatim\b|\bfact line\b")

REWRITE_FAILED = []


def rewrite_argus(nnn, envfile, sids, notes=None):
    import argus_client as A
    plan = PL.load_plan(nnn); env = A.load_env(envfile)
    tpl = open(os.path.join(HERE, "prompts", "P_write_section_argus.md")).read()
    sys_t = tpl.split("SYSTEM:\n", 1)[1].split("\nUSER:\n", 1)[0].strip(); usr_t = tpl.split("\nUSER:\n", 1)[1].strip()
    c, f = plan["client"], plan["file"]
    header = (f"File: {f.get('title')} - a {', '.join(f.get('genres') or [])} ({f['source_type']}, {f['format']}) for {c['name']} "
              f"({c.get('industry')}; {', '.join(c.get('countries') or [])}). People: {', '.join(c.get('people') or [])}. "
              f"Dates {'day first' if f.get('dayfirst') else 'month first or in words'}. English only, realistic, no Oracle screen names.")
    path = os.path.join(ROOT, "written", nnn, "blocks.json"); doc = json.load(open(path))
    for sid in sids:
        msgs = [{"role": "system", "content": sys_t.replace("{sid}", sid)},
                {"role": "user", "content": usr_t.replace("{file_header}", header).replace("{section_brief}", BR.section_brief(plan, sid))
                 + (("\n\nThe check found these problems in your previous version of this section - fix them:\n- " + "\n- ".join((notes or {}).get(sid) or []))
                    if (notes or {}).get(sid) else "")}]
        bl = None
        for attempt in range(3):           # argus sometimes returns malformed JSON: retry, and keep the old section if all attempts fail
            text = A.chat(msgs, env, stage="write (section re-write)", file_no=nnn, max_tokens=6000)
            try:
                bl = PL._json_in(text).get("blocks") or []
                break
            except ValueError:
                continue
        if bl is None:
            REWRITE_FAILED.append(sid)
            continue
        for b in bl:
            b["sid"] = sid
        if "blocks" in doc:
            old = [b for b in doc["blocks"] if b.get("sid") == sid]
            i = doc["blocks"].index(old[0]) if old else len(doc["blocks"])
            doc["blocks"] = [b for b in doc["blocks"] if b.get("sid") != sid]
            doc["blocks"][i:i] = bl
        else:
            for k in ("sheets", "slides", "messages"):
                for u in doc.get(k) or []:
                    if u.get("sid") == sid:
                        u["blocks"] = [b for b in bl if not (k == "slides" and b.get("t") == "heading")]
    json.dump(doc, open(path, "w"), indent=1, ensure_ascii=False)
    return doc


def run(nnn, envfile=None):
    plan = PL.load_plan(nnn); doc = json.load(open(os.path.join(ROOT, "written", nnn, "blocks.json")))
    writer = _KP.spec(nnn).get("writer", "claude")
    ex = os.path.join(ROOT, "checks", nnn, "extract.txt")        # the file as rendered (after pipeline render), else render now
    fl = flagged(plan, doc, nnn=nnn, text=open(ex).read() if os.path.exists(ex) else None)
    cf = content_flags(plan, doc)
    res = {"file": nnn, "writer": writer, "flagged": fl, "content_flags": cf, "rewritten": [], "after": None}
    sids = sorted({x["sid"] for x in fl} | set(cf))
    if sids and writer == "argus-base" and envfile:
        doc = rewrite_argus(nnn, envfile, sids, cf)
        res["rewritten"] = sids
        res["after"] = flagged(plan, doc, nnn=nnn)
        res["content_after"] = content_flags(plan, doc)
        res["rewrite_failed"] = list(REWRITE_FAILED)
        res["hold"] = bool(res["content_after"])      # a second failure HOLDs the file (ruling 27 Nov)
    os.makedirs(os.path.join(ROOT, "checks", nnn), exist_ok=True)
    json.dump(res, open(os.path.join(ROOT, "checks", nnn, "writer_check.json"), "w"), indent=1)
    return res


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], *(sys.argv[2:3] or [])), indent=1))
