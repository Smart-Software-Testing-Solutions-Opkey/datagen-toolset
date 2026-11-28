"""kit module_prompts (27 Nov, user priority GL + Absence): write generator/prompts_<suffix>/ for every non-Core-HR module from the Core HR
prompt set. Mechanical: module name, catalog file and key suffix are substituted, and the module's own conventions (conventions/
CONVENTIONS_<MOD>.md, signed v1) are appended to every prompt under a header that says they override any Core HR example above.
Deterministic: same inputs -> same files. Run before `kit lock` at every cut (the generated folders are part of KIT.lock)."""
from __future__ import annotations

import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "generator"))
import kitpaths as KP  # noqa: E402

SRC = os.path.join(REPO, "generator", "prompts")


def render(text: str, module: str, cat: str, suffix: str, conv: str) -> str:
    t = (text.replace("catalog_core_hr.json", f"catalog_{suffix}.json").replace("Core_HR.json", cat)
         .replace("__core_hr", f"__{suffix}").replace("Core HR", module))
    return (t.rstrip("\n") + "\n\n---\n\n## MODULE: " + module + " (this prompt was generated from the Core HR prompt; the module rules below "
            "override any Core HR example above)\n\n" + conv.strip() + "\n")


def build() -> list:
    out = []
    for module, m in KP.MODULES.items():
        if module == "Core HR":
            continue
        dst = os.path.join(REPO, "generator", f"prompts_{m['suffix']}")
        if os.path.exists(dst):
            shutil.rmtree(dst)
        os.makedirs(dst)
        conv = open(os.path.join(REPO, "conventions", m["conventions"])).read()
        for f in sorted(os.listdir(SRC)):
            if f.endswith(".md"):
                t = render(open(os.path.join(SRC, f)).read(), module, m["catalog"], m["suffix"], conv)
                if f == "P_plan.md":                              # 27 Nov: the other modules as negatives (full-arm planner only)
                    t = t.replace("Absence or GL materi", {"General Ledger": "Core HR or Absence materi",
                                                           "Absence Management": "Core HR or GL materi"}[module])
                open(os.path.join(dst, f), "w").write(t)
        out.append(dst)
    return out


if __name__ == "__main__":
    for d in build():
        print("wrote", d, len(os.listdir(d)), "prompts")
