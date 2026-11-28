"""C2: plan validator and corpus quota tracker.

The plan itself is written by a Claude planner agent (prompt P-plan) from the tracker's deficit sheet. This module never writes plan
content; it (1) validates a plan mechanically against the catalog, the banned list and the form rules, and (2) keeps the corpus ledger of
MEASURED actuals and turns it into the next file's deficit sheet."""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import collections
import json
import os
import re
from typing import Any, Dict, List

import forms as F
import lib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK
CONFIG = _KP.CONFIG


# ----------------------------------------------------------------------------------------------------------- catalog view by names
class Cat:
    def __init__(self):
        c = lib.catalog(_KP.MODULE)
        self.c = c
        self.by_name = {t["name"].strip(): tid for tid, t in c.tasks.items()}
        self.sec = {}                                    # (task name, section name) -> file id
        raw = json.load(open(os.path.join(_KP.CATALOGS, _KP.CAT_FILE)))
        for cat in raw["categoriesSchema"]:
            for t in cat["Tasks"]:
                for s in t.get("SubtasksForFieldData") or []:
                    for f in s["Files"]:
                        name = str(f.get("fileName") or f.get("fileId") or "").strip()
                        self.sec[(t["TaskName"].strip(), name)] = f["fileId"]
                        self.sec[(t["TaskName"].strip(), str(f["fileId"]).strip())] = f["fileId"]

    def field(self, task, section, field):
        tid = self.by_name.get(task)
        if tid is None:
            raise KeyError(f"unknown task {task!r}")
        fid = self.sec.get((task, section))
        if fid is None:
            raise KeyError(f"{task}: unknown section {section!r}")
        fdef = self.c.tasks[tid]["files"][fid]
        if field not in fdef["fields"]:
            raise KeyError(f"{task}/{section}: unknown field {field!r}")
        return tid, fid, fdef, fdef["fields"][field]


_CAT = None


def cat() -> Cat:
    global _CAT
    if _CAT is None:
        _CAT = Cat()
    return _CAT


def banned() -> Dict[str, Any]:
    """Kit: the plain list is hub-only; contributors get hashes (banned_hash). Kept for hub tools that pass a plain path."""
    raise RuntimeError("the plain banned list is hub-only; use banned_hash")


GENERIC_CODES = set("""USD EUR GBP INR SGD MYR AED ZAR KES UGX TZS AUD NZD CAD CHF JPY CNY HKD PHP BWP NAD MUR TTD BBD
HR HCM ID VAT PAYE NI NIC CEO CFO COO CHRO HQ LLC LTD PLC BV NV SA AG GMBH PTY INC CO FTE TBD TBC NA ISO IT UAT SIT SIT2 RAID GL AP AR
PO CR DOB SSN PAN TIN EIN NHS EU UK US USA UAE GCC SG MY IN ZA KE IE CA AU NZ BE NL DE FR ES PT IT PL CZ AM PM EST GMT UTC BST CET IST SST
SOP KPI SLA OKR CSV PDF XLSX PPTX DOCX HRIS ERP SAP OD LD ER EE WFH Q1 Q2 Q3 Q4 FY YTD MD VP SVP EVP GM LDG LRU PSU BU LE HCM""".split())


def _real_places() -> set:
    """Country names from the catalog's country options: real places are never 'banned names' inside an invented name."""
    out = set()
    for t in cat().c.tasks.values():
        for f in t["files"].values():
            for sf, x in f["fields"].items():
                if sf == "Country" and x.get("options"):
                    for o in x["options"]:
                        out |= {w.lower() for w in re.findall(r"[A-Za-z]+", str(o))}
    return out


def coined_codes(plan: Dict[str, Any]) -> List[str]:
    """All-caps tokens the planner coins: record keys, identity variants, fact codes and values of code-like fields."""
    out = []
    for r in plan.get("records") or []:
        for x in [r.get("key", "")] + list(r.get("identity_variants") or []):
            out += re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", x or "")
    for f in plan.get("facts") or []:
        out += re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", f.get("code") or "")
        if f.get("field", "").lower().endswith("code") or f.get("field") in ("Short Code", "Legal Entity Identifier", "Code"):
            out += re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", str(f.get("value") or ""))
    return sorted(set(out))


def _tokens(s: str) -> List[str]:
    return re.findall(r"[A-Z][a-z]{3,}(?:-[A-Z][a-z]+)?", s or "")



_OPTS = None


def _closed_options() -> set:
    """Every value of a closed (non-dynamic) option list in the module's catalog, folded."""
    global _OPTS
    if _OPTS is None:
        _OPTS = set()
        for t in cat().c.tasks.values():
            for fd in (t.get("files") or {}).values():
                for x in (fd.get("fields") or {}).values():
                    if not x.get("isDynamicDropdown"):
                        _OPTS |= {F.fold(str(o)) for o in (x.get("options") or []) if o}
    return _OPTS


_CODE_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-\.]{0,24}$")
_CODE_FIELD = re.compile(r"(?i)(^code$|^short name$|identifier$|(?<!postal )(?<!registration )(?<!tree )(?<!profile option )code$|(source|category) key$)")
# reference wording -> the GL task that holds the referenced object (longest match wins); unresolved references are not judged
_REF_TASK = {"ledger set": "Manage Ledger Sets", "ledger": "Manage Primary Ledgers", "calendar": "Manage Accounting Calendars",
             "rate type": "Manage Conversion Rate Types", "legal entity": "Manage Legal Entity", "location": "Manage Locations",
             "chart of accounts": "Manage Chart of Accounts Structures", "journal source": "Manage Journal Sources", "source": "Manage Journal Sources",
             "journal category": "Manage Journal Categories", "category": "Manage Journal Categories", "value set": "Manage Chart of Accounts Value Sets"}


def _has_code_field(task: str) -> bool | None:
    """False only for a task whose object has a Name but no Code-like field (the C-GL-20 case); None when it has no Name at all
    (an address: nothing takes a code form)."""
    tid = cat().by_name.get(task)
    if tid is None:
        return None
    fields = [fn for fd in cat().c.tasks[tid]["files"].values() for fn in fd["fields"]]
    if "Name" not in fields:
        return None
    return any(_CODE_FIELD.search(fn) for fn in fields)


def _target_task(plan: Dict[str, Any], f: Dict[str, Any], c: str, v: str) -> str | None:
    """The task of the object a code_defined reference points to: the plan's own record for it, else the reference wording."""
    names = {F.fold(c), F.fold(v)}
    for r in plan.get("records") or []:
        if {F.fold(str(x)) for x in [r.get("key")] + list(r.get("identity_variants") or [])} & names:
            return r.get("task")
    text = f"{f.get('field') or ''} {f.get('what') or ''}".lower()
    hits = [k for k in _REF_TASK if re.search(rf"\b{re.escape(k)}\b", text)]
    return _REF_TASK[max(hits, key=len)] if hits else None


def code_form_errors(plan: Dict[str, Any]) -> List[str]:
    """C-GL-20 consistency (reviewer 27 Nov; 307 + 312 failed on it): a code_defined reference stores the long name V for a code C the
    document writes ('L-KE = Kasuku Kenya Ledger'). When the referenced object's task has NO Code-like field (Code / Short Name /
    Identifier / Key), C-GL-20 gives the object's Name the form the file uses in its references (the code), so references holding the long
    name would use two forms: the plan fails unless C itself is planned as a value. Where the task HAS a code field, C-015 applies
    (code -> Code, long name -> Name, references hold the Name) and nothing is reported. Option codes (TYPE A = Asset) are not references."""
    if _KP.MODULE != "General Ledger":
        return []
    facts = plan.get("facts") or []
    planned = {F.fold(str(f.get("value") or "")) for f in facts if f.get("form") != "code_defined"}
    opts = _closed_options()
    errs, seen = [], set()
    for f in facts:
        c, v = str(f.get("code") or "").strip(), str(f.get("value") or "")
        if f.get("form") != "code_defined" or not c or not _CODE_TOKEN.match(c) or F.fold(c) == F.fold(v) or F.fold(v) in opts:
            continue
        if F.fold(c) in planned or c in seen:
            continue
        task = _target_task(plan, f, c, v)
        if not task or _has_code_field(task) is not False:
            continue
        seen.add(c)
        errs.append(f"{f.get('fid')}: code {c!r} is defined as {v!r} for a {task} object (no Code field) and referenced by its long name: "
                    f"under C-GL-20 its Name takes the code form, so the references would use two forms - plan ONE form "
                    f"(the code as the value) (C-GL-20 consistency)")
    return errs


# ----------------------------------------------------------------------------------------------------------- validator
def validate(plan: Dict[str, Any], dayfirst: bool | None = None) -> List[str]:
    """Every problem found; an empty list means the plan may go to the writer."""
    errs: List[str] = []
    C = cat()
    import banned_hash as BH          # kit: held-out names/codes/industries are checked by salted hash (plan §12); the hub re-checks in plain
    df = plan.get("file", {}).get("dayfirst", True) if dayfirst is None else dayfirst
    # identity: invented names (client, organisations, people, record keys) must not reuse an evaluation document's names
    client = plan.get("client") or {}
    invented = [client.get("name", "")] + list(client.get("organisations") or []) + list(client.get("people") or [])
    places = _real_places()
    for s in invented:
        for t in _tokens(s):
            if BH.name_hit(t) and t.lower() not in places and not BH.is_common(t):   # common-word rule for single tokens (27 Nov)
                errs.append(f"banned name {t!r} in {s!r}")
        if s and BH.name_hit(s):
            errs.append(f"banned name {s!r}")
    for code in coined_codes(plan):
        parts = [code] + code.split("_")
        hit = [p for p in parts if BH.code_hit(p) and p not in GENERIC_CODES and p not in BH.generic_codes() and len(p) >= 3]
        if hit:
            errs.append(f"coined code {code!r} reuses an evaluation-document code {hit}")
    for w in BH.industry_hits(client.get("industry") or ""):
        errs.append(f"held-out industry {client.get('industry')!r} ~ (hashed word {w!r})")
    if plan.get("seed", "").split(":")[0] in BH.load()["seeds_used"]:
        errs.append("seed already used")
    secs = {s["id"] for s in plan.get("sections") or []}
    recs = {r["rid"]: r for r in plan.get("records") or []}
    if len(recs) != len(plan.get("records") or []):
        errs.append("duplicate record ids")
    for r in recs.values():
        if r.get("task") not in C.by_name:
            errs.append(f"{r['rid']}: unknown task {r.get('task')!r}")
    fids = collections.Counter(f["fid"] for f in plan.get("facts") or [])
    errs += [f"duplicate fact id {k}" for k, n in fids.items() if n > 1]
    cells: Dict[tuple, str] = {}
    for f in plan.get("facts") or []:
        p = f"{f.get('fid')}"
        r = recs.get(f.get("rid"))
        if r is None:
            errs.append(f"{p}: unknown record {f.get('rid')}"); continue
        if f.get("form") not in F.FORMS:
            errs.append(f"{p}: unknown form {f.get('form')!r}")
        if f.get("distance") not in F.DISTANCES:
            errs.append(f"{p}: unknown distance {f.get('distance')!r}")
        if f.get("section") not in secs:
            errs.append(f"{p}: unknown plan section {f.get('section')!r}")
        try:
            tid, fid, fdef, x = C.field(r["task"], f.get("catalog_section", ""), f.get("field", ""))
        except KeyError as e:
            errs.append(f"{p}: {e}"); continue
        try:
            lib.check_format(x, str(f.get("value", "")), r["task"], fid, f["field"])
        except ValueError as e:
            errs.append(f"{p}: {e}")
        if any(m.get("fileID") in C.c.tasks[tid]["files"] and m.get("fileID") != fid for m in x.get("mappingColumnDetails") or []):
            errs.append(f"{p}: {f['field']!r} in {f['catalog_section']!r} is a link field (copied from its record's header, convention C1)"
                        " - plan the header value, not the copy")
        try:
            row = int(f.get("row", 0))
        except (TypeError, ValueError):
            errs.append(f"{p}: row {f.get('row')!r} is not a row number - `row` is the integer index 0, 1, 2 ... of the record's rows in "
                        f"its section (0 for a single-row section), never a name or key")
            continue
        if not fdef["multi"] and row:
            errs.append(f"{p}: row {row} of the single-row section {f['catalog_section']!r}")
        k = (f["rid"], fid, row, f["field"])
        if k in cells and cells[k] != str(f.get("value")):
            errs.append(f"{p}: conflicting values for {k}: {cells[k]!r} vs {f.get('value')!r}")
        cells[k] = str(f.get("value"))
        form, surf, val = f.get("form"), str(f.get("surface", "")), str(f.get("value", ""))
        if not surf.strip():
            errs.append(f"{p}: no surface text")
        if form == "literal" and F.fold(surf) != F.fold(val):
            errs.append(f"{p}: literal surface {surf!r} is not the value {val!r}")
        if form == "normalised" and not F.normalises_to(surf, val, df):
            errs.append(f"{p}: normalised surface {surf!r} does not normalise to {val!r}")
        if form in ("implied", "composed", "group", "parent_population", "exception", "code_defined") and not f.get("basis"):
            errs.append(f"{p}: form {form} needs its basis text")
        if form == "code_defined" and not f.get("code"):
            errs.append(f"{p}: code_defined needs the code used at the record")
        if form == "group" and not f.get("applies_to"):
            errs.append(f"{p}: group statement needs applies_to")
        if form == "superseded" and not any(n.get("fid") == f["fid"] or n.get("rid") == f["rid"] and n.get("field") == f["field"]
                                            for n in plan.get("negatives") or []):
            errs.append(f"{p}: superseded fact needs the earlier value as a negative")
    for n in plan.get("negatives") or []:
        if not n.get("surface"):
            errs.append(f"{n.get('nid')}: negative without surface text")
    errs += earlier_name_errors(plan)
    errs += compound_name_errors(plan)
    errs += client_stem_errors(plan)
    errs += personal_data_errors(plan)
    errs += code_form_errors(plan)
    if getattr(_KP, "SANDBOX", False):
        return errs                                       # the layout-mark screen needs held-out reference data: kit-side only (validate step)
    import overlap as O                                   # held-out layout marks, caught before the writer (27 Nov)
    errs += [f"held-out layout mark {sk!r} in the plan (e.g. a 'Table N.N <title>' caption): the hub rejects that layout - "
             f"title tables and sections without that numbering" for _k, sk in O.plan_skeleton_hits(plan)]
    return errs


# reviewer protection rule (27 Nov, mid-block): no document may carry a personal identifier, named OR unnamed, even as a trap. A personal-data
# negative is written WITHOUT a value ("date of birth and ID details are held in the HR system, not here").
_PD_DATE = r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}(st|nd|rd|th)? (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{4}|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2},? \d{4})"
_PD_RULES = [
    ("a date of birth", re.compile(r"(?i)\b(born|date of birth|d\.?o\.?b\.?|birth ?date|birthday)\b[^.;\n]{0,30}" + _PD_DATE)),
    ("a national ID / tax / social-security number", re.compile(
        r"(?i)\b(hkid|bvn|nric|fin no|ssn|social security|passport|emirates id|national id|identity (card|number|no)|id (card|number|no)|aadhaar|"
        r"\bpan\b|\bsin\b|pps|\bnin\b|\btfn\b|iqama|national insurance|tax file|\bkra pin|\bnhif|\bnssf no)\b[^.;\n]{0,30}[A-Z]{0,2}\d[\d\- ()]{4,}")),
    ("an ID-number shape", re.compile(r"\b[A-Z]{1,2}\d{6}\([0-9A]\)|\b\d{3}-\d{2}-\d{4}\b|\b784-\d{4}-\d{7}-\d\b")),
    ("a personal phone number", re.compile(r"(?i)\b(mobile|cell(phone)?|whatsapp|personal (phone|number)|home phone)\b[^.;\n]{0,25}\+?\d[\d\- ()]{6,}")),
    ("a personal bank account", re.compile(r"(?i)\b(personal|employee'?s?|staff|signatory'?s?|his|her|their) (bank )?(account|iban)\b[^.;\n]{0,30}\d[\d\- ]{5,}")),
]


# organisation identifiers are not personal (reviewer 27 Nov): company tax PINs (Kenya KRA PIN P0..., a non-individual), company / employer
# registration numbers, employer references (PAYE / EPF / SOCSO / NSSF employer numbers), company VAT / GST / TIN, switchboard / role numbers.
_PD_ORG = re.compile(r"(?i)(\bP0\d{8}[A-Z]?\b|\b(company|employer|corporate|business|entity|organi[sz]ation|registered office|head office|"
                     r"switchboard|main line|reception|vat|gst|registration|reg\.? no|crn|uen|abn|acn|ein|ntn|employer (ref|reference|number|no))\b)")


def _pd_is_org(text, m):
    win = text[max(0, m.start() - 40): m.end() + 10]
    return bool(_PD_ORG.search(win)) and not re.search(r"(?i)\b(born|birth|dob|mobile|cell|whatsapp|personal|employee'?s?|his|her)\b", win)


def personal_data_errors(plan: Dict[str, Any]) -> List[str]:
    """Every plan string that would put a personal identifier in the document (facts, negatives, verbatim sentences, layouts, people).
    Organisation identifiers (company PINs, registration / employer numbers, company tax ids, switchboards) are exempt."""
    out = []
    def walk(x, where):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, f"{where}.{k}" if where else str(k))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{where}[{i}]")
        elif isinstance(x, str):
            for what, rx in _PD_RULES:
                m = next((m for m in rx.finditer(x) if not _pd_is_org(x, m)), None)
                if m:
                    out.append(f"personal identifier ({what}) in {where}: {m.group(0)[:60]!r} - no document may carry one, even as a trap; "
                               "write the personal-data negative WITHOUT a value (e.g. 'date of birth and ID details are held in the HR system, not here')")
    walk(plan, "")
    return out


def client_stem_errors(plan: Dict[str, Any]) -> List[str]:
    """Reviewer ruling 27 Nov (j): a client name's distinctive stem may not repeat across accepted + in-flight files (batch 1 included)."""
    import banned_hash as BH
    st = BH.client_stem((plan.get("client") or {}).get("name"))
    me = str(plan.get("seed") or "")
    others = [o for o in BH.stem_owners(st) if o != me]
    return [f"client name stem {st!r} is already used by another file ({len(others)}): choose a different client name" ] if others else []


def compound_name_errors(plan: Dict[str, Any]) -> List[str]:
    """Reviewer ruling 27 Nov: a banned name stem glued into a longer word anywhere in the plan (names, e-mail domains, notes) - FAIL."""
    import banned_hash as BH
    vals = []

    def strings(x):                                   # values only, never the plan's own JSON keys
        if isinstance(x, dict):
            for v in x.values():
                strings(v)
        elif isinstance(x, list):
            for v in x:
                strings(v)
        elif isinstance(x, str):
            vals.append(x)
    strings(plan)
    hits = BH.compound_in_text("\n".join(vals))
    return [f"banned name stem {stem!r} inside {w!r} ({kind} corpus): choose a different name (the domain too)" for w, stem, kind in hits]


def earlier_name_errors(plan: Dict[str, Any]) -> List[str]:
    """Every string of the plan (surfaces, basis, verbatim sentences, notes, titles) is screened for earlier-corpus names the way the hub
    screens the document (capitalised whole words), not only the client's invented names (27 Nov)."""
    import banned_hash as BH

    def strings(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)
        elif isinstance(x, str):
            yield x
    return [f"earlier-corpus name {w!r} in the plan text (the hub rejects the file if the document contains it): rename or reword"
            for w in BH.earlier_in_text("\n".join(strings(plan)))]


# ----------------------------------------------------------------------------------------------------------- ledger + deficits
def ledger_path() -> str:
    return os.path.join(ROOT, "ledger", "quota_ledger.json")


def load_ledger() -> List[Dict[str, Any]]:
    p = ledger_path()
    return json.load(open(p)) if os.path.exists(p) else []


def file_actuals(plan_checked: Dict[str, Any], final_gt_fields: List[tuple], meta: Dict[str, Any]) -> Dict[str, Any]:
    """One file's MEASURED actuals for the ledger: forms (planned form where the surface check agrees, else the measured class),
    measured distances, record appearance, field mentions from the final key, file-level properties."""
    fs = plan_checked.get("facts") or []
    form = collections.Counter()
    for f in fs:
        sf = f.get("surface_form")
        form[f["form"] if (f["form"] == "literal") == (sf == "literal") else ("literal" if sf == "literal" else f["form"])] += 1
    return {"file": meta["file"], "writer": meta.get("writer"), "source_type": meta["source_type"], "format": meta["format"],
            "genres": meta.get("genres", []), "size": meta["size"], "density": meta["density"],
            "form": dict(form), "distance": dict(collections.Counter(f.get("measured_distance") for f in fs)),
            "appearance": dict(collections.Counter(r.get("appearance") for r in plan_checked.get("records") or [])),
            "tasks": sorted({t for t, _, _ in final_gt_fields}), "fields": [list(x) for x in final_gt_fields],
            "flags": meta.get("flags", {})}


def _bucket_deficit(actual: collections.Counter, target: Dict[str, float], n_after: int) -> Dict[str, float]:
    tot = sum(actual.values())
    return {k: round(share - (actual.get(k, 0) / tot if tot else 0.0), 3) for k, share in target.items()}


def deficits(ledger: List[Dict[str, Any]], quotas: Dict[str, Any], fields_in_use: List[Dict[str, Any]]) -> Dict[str, Any]:
    """What the next file should lean towards: per dimension, target share minus actual share (positive = under quota); tasks below
    their file minimum; in-use fields below their mention minimum."""
    n = len(ledger)
    out: Dict[str, Any] = {"files_so_far": n}
    for dim in ("source_type", "format", "size", "density"):
        out[dim] = _bucket_deficit(collections.Counter(e[dim] for e in ledger), quotas["file"][dim], n + 1)
    for dim, key in (("form", "fact"), ("distance", "fact"), ("appearance", "record")):
        c = collections.Counter()
        for e in ledger:
            c.update(e.get(dim) or {})
        out[dim] = _bucket_deficit(c, quotas[key][dim], n + 1)
    task_files = collections.Counter(t for e in ledger for t in e["tasks"])
    mins = quotas["corpus_minimums"]
    all_tasks = sorted({r["task"] for r in fields_in_use})
    out["tasks_below_min"] = {t: mins["task_min_files"] - task_files.get(t, 0) for t in all_tasks if task_files.get(t, 0) < mins["task_min_files"]}
    mentions = collections.Counter(tuple(x) for e in ledger for x in e["fields"])
    # reviewer ruling 24 Nov: tier 1 (fields in real-world keys) >= 3 mentions, tier 2 (required fields of used sections) >= 1, tier 3 never forced
    below = [r for r in fields_in_use if r.get("tier", 3) in (1, 2) and mentions.get((r["task"], r["section"], r["field"]), 0) < r["min_mentions"]]
    out["fields_below_min"] = {"tier1": sum(r["tier"] == 1 for r in below), "tier2": sum(r["tier"] == 2 for r in below)}
    out["fields_below_min_sample"] = [(r["tier"], r["task"], r["section"], r["field"]) for r in sorted(below, key=lambda r: r["tier"])][:200]
    return out
