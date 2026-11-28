"""C3: writer briefs from a validated plan, and writer routing.

The brief gives the writer the client, persona and genre per section, every fact with the EXACT surface text it must contain and where it
goes relative to its record (distance), the traps and catalog-absent material to include, noise, and the block JSON contract (every block
carries its plan section id "sid"). The writer never sees the catalog or the answer key format."""
from __future__ import annotations

import collections
import json
import random
from typing import Any, Dict, List

PLACE = {"row": "on the record's own row / bullet / sentence",
         "section": "in the same section as the record, but on a different line from where the record is named",
         "other_section": "in a different section of the file from the one that names the record; name the item there by its name, code "
                          "or short name",
         "other_source": "in a different source of the file (another e-mail of the thread, another document of the bundle, another sheet); "
                         "name the item there by its name, code or short name so a reader can tell which item it is",
         "lookup": "via a code: use the code at the record, and give the code's meaning once elsewhere (a code list, legend or glossary)"}

BLOCK_CONTRACT = """Return ONLY JSON, no commentary:
{"blocks": [ ... ]}            for docx / pdf / txt
{"sheets": [{"name", "sid", "blocks": [...], "freeze": bool, "hidden_columns": [int], "comments": [[row, col, text]]}]}   for xlsx
{"slides": [{"title", "sid", "blocks": [...], "notes": str, "notes_sid": "<the notes section id, if the notes are a section of their own>"}]}  pptx
{"messages": [{"from", "to", "cc", "date", "subject", "sid", "blocks": [...]}]}  (oldest first)                       for eml
Block types: {"t":"heading","level":1-3,"text"}  {"t":"para","text"}  {"t":"quote","text"}  {"t":"list","ordered":bool,"items":[...]}
{"t":"table","caption","headers":[...],"rows":[[...]],"group":[[label,span],...],"split_at":int,"repeat_header":bool,"merge_first":bool}
{"t":"kv","pairs":[[k,v],...]}  {"t":"email","from","to","cc","date","subject","blocks":[...]}  {"t":"page_break"}
EVERY block (or sheet / slide / message) carries "sid": the section id it belongs to."""


def section_brief(plan: Dict[str, Any], sid: str) -> str:
    sec = next(s for s in plan["sections"] if s["id"] == sid)
    recs = {r["rid"]: r for r in plan["records"]}
    facts = [f for f in plan["facts"] if f.get("section") == sid]
    by_rec = collections.OrderedDict()
    for f in facts:
        by_rec.setdefault(f["rid"], []).append(f)
    out = [f"## Section {sid}: {sec.get('title', '')}",
           f"Genre: {sec.get('genre')}. Source: {sec.get('source')}. Author / voice: {sec.get('persona')}. Length: about {sec.get('chars', 'n/a')} characters.",
           sec.get("notes", "")]
    if sec.get("verbatim_sentences"):
        out.append("Sentences to include VERBATIM in this section (they carry facts and their basis; place them naturally):")
        out += [f'    > "{x}"' for x in sec["verbatim_sentences"]]
    if by_rec:
        out.append("Facts this section MUST state, each with the exact text given (you may write the sentence around it freely):")
    for rid, fs in by_rec.items():
        r = recs[rid]
        names = " / ".join([r["key"]] + list(r.get("identity_variants") or []))
        out.append(f"- {r.get('kind_hint', 'item')} \"{r['key']}\" (may be called: {names}); shown as: {r.get('appearance')}")
        for f in fs:
            extra = ""
            if f.get("basis"):
                if f.get("form") != "code_defined":
                    extra += " Also state, VERBATIM (the basis): " + "; ".join(f'"{b}"' for b in f["basis"]) + "."
            if f.get("code"):
                extra += f' Use the code "{f["code"]}" at the item, and give "{f["code"]}" with "{f["surface"]}" together on one line elsewhere.'
            if f.get("applies_to"):
                extra += " Say it once for the whole group: " + ", ".join(recs[x]["key"] for x in f["applies_to"] if x in recs) + "."
            out.append(f"    * \"{f['surface']}\" - {PLACE[f['distance']]}.{extra}")
    negs = [n for n in plan.get("negatives") or [] if n.get("section") == sid]
    if negs:
        out.append("Also include these (they are part of the story, not decisions to configure):")
        out += [f"- {n['kind']}: \"{n['surface']}\" ({n.get('note', '')})" for n in negs]
    absent = [a for a in plan.get("catalog_absent") or [] if a.get("section") == sid]
    if absent:
        out.append("Background material to include (realistic, not configuration):")
        out += [f"- {a['text']}" for a in absent]
    return "\n".join(x for x in out if x)


def file_brief(plan: Dict[str, Any]) -> str:
    c, f = plan["client"], plan["file"]
    noise = plan.get("noise") or {}
    head = [f"# Writer brief: file {plan['file_no']}",
            f"Client: {c['name']} ({c.get('industry')}; {', '.join(c.get('countries') or [])}). People: {', '.join(c.get('people') or [])}.",
            f"File: {f['source_type']} - {', '.join(f.get('genres') or [])}; format {f['format']}; about {f.get('chars_target')} characters in total.",
            f"Title: {f.get('title', '')}. Date style: {'day first' if f.get('dayfirst') else 'month first / words'}.",
            "Write it the way a real person in that role writes this kind of file: realistic, specific, English only. Background text must not state "
            "configuration facts (codes, dates, statuses, hours, names of the client's objects) beyond those listed. Never mention Oracle task",
            "names or configuration-screen field names unless a real author of this genre would. Do not add facts about the listed items beyond",
            "those given (other people, history, opinions and background are fine).",
            f"Noise: {json.dumps(noise)}" if noise else ""]
    secs = [section_brief(plan, s["id"]) for s in plan["sections"]]
    return "\n".join(x for x in head if x) + "\n\n" + "\n\n".join(secs) + "\n\n" + BLOCK_CONTRACT


def route(files: List[Dict[str, Any]], share: float = 0.4, seed: str = "route") -> Dict[str, str]:
    """file_no -> 'argus-base' | 'claude'. Stratified by (source type, format) so writer and genre are not confounded."""
    r = random.Random(seed)
    strata = collections.defaultdict(list)
    for f in files:
        strata[(f["source_type"], f["format"])].append(f["file_no"])
    out, carry = {}, 0.0
    for k in sorted(strata):
        ids = strata[k][:]
        r.shuffle(ids)
        want = len(ids) * share + carry
        n = int(want)
        carry = want - n
        for i, fid in enumerate(ids):
            out[fid] = "argus-base" if i < n else "claude"
    return out
