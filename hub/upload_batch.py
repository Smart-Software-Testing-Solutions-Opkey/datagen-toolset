"""hub upload_batch --out <corpus>/upload --batch NN [--date YYYYMMDD] [--files 101,102 ...]: one RAG upload batch folder (user + reviewer,
27 Nov). The user uploads every file under the batch folder in one go, by hand, to RAG profile a5aa18de.

  <out>/batch_NN_YYYYMMDD_corehr/
     names/ full/ mix/            the documents, by catalog-view arm; file names stay neutral and realistic: <file_no4>_<Title>.<ext>
     meta/manifest.csv            NOT a document: batch, file_no, upload_name, arm, mix_tasks, source_type, genre, format, tester_style,
                                  writer, size_chars, density, client_industry, countries, session, skill_version, accepted_date, audit, sha256
     meta/README.txt              batch id, files per arm, the target profile, what (not) to upload
Rules: only files with a hub ACCEPT (WORK/accepted_ledger.json); a file is placed in one batch only (refused if it is in an earlier batch);
every placed file is re-hashed against its accepted hand-in copy, and the manifest is re-checked against the folder before it is marked
ready (meta/READY). Never copies anything from secrets/."""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time

HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator")); sys.path.insert(0, HUB)
import kitpaths as KP  # noqa: E402

ARM = {"names_only": "names", "full": "full", "mix": "mix"}
PROFILE = "a5aa18de-c49f-47ff-b3a2-4253f40862af"
COLS = ["batch", "file_no", "upload_name", "arm", "mix_tasks", "source_type", "genre", "format", "tester_style", "writer", "size_chars",
        "density", "client_industry", "countries", "session", "skill_version", "accepted_date", "audit", "sha256", "key_sha256", "sidecar_sha256"]
DOC_EXT = ("docx", "xlsx", "pdf", "eml", "pptx", "txt")


class Refused(Exception):
    pass


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def upload_name(doc_basename, file_no):
    """<file_no4>_<Title>.<ext>: the hand-in's own neutral name with the number padded to 4 digits (no corpus labels, ever)."""
    m = re.match(r"^(\d+)_(.+)$", doc_basename)
    if not m or m.group(1).lstrip("0") != str(file_no).lstrip("0"):
        raise Refused(f"unexpected document name {doc_basename!r} for file {file_no}")
    return f"{int(m.group(1)):04d}_{m.group(2)}"


def placed_before(out):
    seen = {}
    for mp in glob.glob(os.path.join(out, "batch_*", "meta", "manifest.csv")):
        for r in csv.DictReader(open(mp)):
            seen[(r["session"], r["file_no"])] = os.path.basename(os.path.dirname(os.path.dirname(mp)))
    return seen


PAGE_NOTE = ("Page fields in the answer keys (not uploaded; for whoever reads the keys): `page` is exact for PDFs (per-page text extraction) "
             "and is authoritative there. `rag_page` (added after upload) is the page the product shows; it can be +1 near page breaks, "
             "because a chunk that spans two pages carries its END page (24 of 27 cases on batch 1). For DOCX, rag_page is the only page and "
             "carries the same +/-1 caveat. Never overwrite one with the other. xlsx: sheet + exact A1 cell; eml: email_no; pptx: slide.\n")


def _enrich(e, handins):
    """Fill the ledger entry's descriptive fields from the hand-in's assignment.json (older ledgers do not carry them)."""
    if not e.get("handin") and handins:
        e["handin"] = os.path.join(handins, e["file"])
    ap = os.path.join(e.get("handin") or "", "assignment.json")
    if os.path.exists(ap):
        a = json.load(open(ap))
        for k in ("source_type", "genre", "format", "writer", "density", "countries", "tester_style"):
            e.setdefault(k, a.get(k))
        e.setdefault("industry", a.get("industry"))
        cv = a.get("catalog_view")
        e.setdefault("catalog_view", (cv if isinstance(cv, str) else "mix") if cv else "full")
        if isinstance(cv, dict):
            e.setdefault("mix_tasks", cv.get("mix_tasks") or cv.get("tasks"))
    return e


def build(out, batch_no, date=None, files=None, ledger=None, handins=None):
    date = date or time.strftime("%Y%m%d")
    name = f"batch_{int(batch_no):02d}_{date}_{KP.SHORT}"
    root = os.path.join(out, name)
    if os.path.exists(root):
        raise Refused(f"{root} exists; a batch folder is never rewritten")
    led = json.load(open(ledger or os.path.join(KP.WORK, "accepted_ledger.json")))
    acc = [_enrich(e, handins) for e in led if e["verdict"] == "ACCEPT" and (not files or e["file"] in files)]
    if files and len(acc) != len(set(files)):
        missing = sorted(set(files) - {e["file"] for e in acc})
        raise Refused(f"not hub-ACCEPTED: {missing}")
    seen = placed_before(out)
    dup = [(e["person"], e["file"], seen[(e["person"], e["file"])]) for e in acc if (e["person"], e["file"]) in seen]
    if dup:
        raise Refused(f"already placed in an earlier batch: {dup[:5]}")
    if not acc:
        raise Refused("no accepted files to place")
    rows = []
    stage = root + ".partial"
    if os.path.exists(stage):
        shutil.rmtree(stage)
    for a in ARM.values():
        os.makedirs(os.path.join(stage, a))
    os.makedirs(os.path.join(stage, "meta"))
    for e in sorted(acc, key=lambda e: (e["person"], int(e["file"]))):
        hd = e.get("handin") or ""
        if "/secrets" in hd:
            raise Refused("a hand-in path inside secrets/")
        docs = [p for p in glob.glob(os.path.join(hd, "*")) if p.rsplit(".", 1)[-1].lower() in DOC_EXT and os.path.isfile(p)]
        docs = [p for p in docs if os.path.basename(p) != "document.txt"]
        if len(docs) != 1:
            raise Refused(f"{e['person']}/{e['file']}: expected one document in the hand-in {hd}, found {len(docs)}")
        arm = ARM[e.get("catalog_view") or "full"]
        un = upload_name(os.path.basename(docs[0]), e["file"])
        dst = os.path.join(stage, arm, un)
        if os.path.exists(dst):
            raise Refused(f"name clash in {arm}/: {un}")
        shutil.copy2(docs[0], dst)
        h = sha(dst)
        if h != sha(docs[0]):
            raise Refused(f"copy hash mismatch for {un}")
        dcs = glob.glob(os.path.join(hd, "key", "*_datacard.json"))
        dc = json.load(open(dcs[0])) if dcs else {}
        txt = os.path.join(hd, "document.txt")
        acc_dir = os.path.join(KP.WORK, "accepted", f"{e['person']}_{e['file']}")      # hub/accepted = the single source of truth for keys
        kj = glob.glob(os.path.join(acc_dir, f"*__{KP.SUFFIX}.json")); ks = glob.glob(os.path.join(acc_dir, f"*__{KP.SUFFIX}_sidecar.csv"))
        if not kj or not ks:
            raise Refused(f"{e['person']}/{e['file']}: no accepted key in {acc_dir}")
        rows.append({"batch": name, "file_no": e["file"], "upload_name": un, "arm": arm, "mix_tasks": "; ".join(e.get("mix_tasks") or []),
                     "source_type": e.get("source_type") or "", "genre": e.get("genre") or "", "format": e.get("format") or "",
                     "tester_style": "Y" if e.get("tester_style") else "N", "writer": e.get("writer") or "",
                     "size_chars": len(open(txt).read()) if os.path.exists(txt) else "", "density": e.get("density") or "",
                     "client_industry": e.get("industry") or "", "countries": "; ".join(e.get("countries") or []), "session": e["person"],
                     "skill_version": dc.get("skill_version", ""), "accepted_date": e.get("date", ""),
                     "audit": e.get("audit_block") or f"per-file {e.get('audit_n')}", "sha256": h,
                     "key_sha256": sha(kj[0]), "sidecar_sha256": sha(ks[0])})
    with open(os.path.join(stage, "meta", "manifest.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(rows)
    per = {a: sum(r["arm"] == a for r in rows) for a in ARM.values()}
    open(os.path.join(stage, "meta", "README.txt"), "w").write(
        f"Upload batch {name}: {len(rows)} {KP.MODULE} documents (names {per['names']}, full {per['full']}, mix {per['mix']}).\n"
        f"Target RAG profile: {PROFILE}.\n"
        "Upload ALL files under names/, full/ and mix/. Do NOT upload anything in meta/ (manifest.csv and this README are not documents).\n"
        "File names are neutral on purpose; the arm, writer and other categories are only in meta/manifest.csv.\n" + PAGE_NOTE)
    verify(stage)
    os.rename(stage, root)
    open(os.path.join(root, "meta", "READY"), "w").write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
    return {"batch": name, "files": len(rows), "per_arm": per, "root": root}


def verify(root):
    """The folder holds exactly the manifest's files, byte for byte; meta/ holds no document; no file name carries a corpus label."""
    man = {(r["arm"], r["upload_name"]): r["sha256"] for r in csv.DictReader(open(os.path.join(root, "meta", "manifest.csv")))}
    have = {}
    for a in ARM.values():
        for p in glob.glob(os.path.join(root, a, "*")):
            have[(a, os.path.basename(p))] = sha(p)
    if have != man:
        raise Refused(f"folder and manifest differ: {sorted(set(have) ^ set(man))[:5]} or hash mismatch")
    # labels a realistic title never carries (a title may well say "Full" or "Mix", so those words are not screened)
    bad = [n for _, n in have if re.search(r"(?i)names_only|catalog_view|claude|argus|teamgen|tester_style|corehr_b\d", n)]
    if bad:
        raise Refused(f"file names carry corpus labels: {bad[:5]}")
    for r in csv.DictReader(open(os.path.join(root, "meta", "manifest.csv"))):     # the accepted key is still the version listed
        acc_dir = os.path.join(KP.WORK, "accepted", f"{r['session']}_{r['file_no']}")
        kj = glob.glob(os.path.join(acc_dir, f"*__{KP.SUFFIX}.json")); ks = glob.glob(os.path.join(acc_dir, f"*__{KP.SUFFIX}_sidecar.csv"))
        if r.get("key_sha256") and (not kj or sha(kj[0]) != r["key_sha256"] or not ks or sha(ks[0]) != r["sidecar_sha256"]):
            raise Refused(f"accepted key of {r['session']}/{r['file_no']} changed since the manifest was written")
    extra = [f for f in os.listdir(os.path.join(root, "meta")) if f.rsplit(".", 1)[-1].lower() in DOC_EXT and f != "README.txt"]
    if extra:
        raise Refused(f"documents inside meta/: {extra}")
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub upload_batch")
    ap.add_argument("--out", required=True); ap.add_argument("--batch", type=int, required=True); ap.add_argument("--date")
    ap.add_argument("--files", help="comma-separated file numbers (default: every accepted file not yet placed)")
    ap.add_argument("--ledger", help="accepted_ledger.json (default WORK/accepted_ledger.json)")
    ap.add_argument("--handins", help="the contributor's datagen folder (for ledgers without a handin path)")
    a = ap.parse_args()
    try:
        r = build(os.path.expanduser(a.out), a.batch, a.date, a.files.split(",") if a.files else None, a.ledger,
                  os.path.expanduser(a.handins) if a.handins else None)
    except Refused as e:
        print(f"REFUSED  {e}"); sys.exit(2)
    print(json.dumps(r, indent=1))
