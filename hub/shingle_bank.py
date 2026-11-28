"""hub shingle_bank (reviewer rulings 27 Nov, teammate kit G10): build config/accepted_shingles.json - per-document HASHED 8-gram shingles
(6-byte blake2b, hex) for a kit snapshot. No plain text and no document names leave the hub: entries get opaque ids (A0001.. for
accepted texts, H0001.. for held-out / eval / selection texts) and the file records only the COUNT of each kind. Rebuild at every snapshot.

  python hub/shingle_bank.py --accepted <dir> [<dir> ...] --heldout <dir|glob> [...] --out config/accepted_shingles.json"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

HUB = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HUB), "generator"))
import overlap as O  # noqa: E402


def _texts(specs):
    out = []
    for d in specs or []:
        d = os.path.expanduser(d)
        paths = sorted(glob.glob(os.path.join(d, "*.txt"))) if os.path.isdir(d) else sorted(glob.glob(d))
        out += [open(p, errors="replace").read() for p in paths]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub shingle_bank")
    ap.add_argument("--accepted", nargs="+", default=[]); ap.add_argument("--heldout", nargs="+", default=[]); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    acc, held = _texts(a.accepted), _texts(a.heldout)
    texts = {f"A{i + 1:04d}": t for i, t in enumerate(acc)}
    texts.update({f"H{i + 1:04d}": t for i, t in enumerate(held)})
    bank = O.build_bank(texts)
    json.dump({"built": time.strftime("%Y-%m-%d %H:%M:%S"), "n": 8, "digest": "blake2b-6/prefill-kit", "encoding": "hex",
               "counts": {"accepted": len(acc), "heldout_eval": len(held)}, "docs": bank}, open(a.out, "w"))
    print(f"{a.out}: {len(acc)} accepted + {len(held)} held-out/eval documents, {os.path.getsize(a.out) // 1024} KB")
