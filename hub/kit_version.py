"""Hub: build hub/skill_versions/kit-<sha12 of KIT.lock>/ from this kit commit, so `hub accept --skill-version kit-<sha12>` checks a kit
hand-in's blind/<stage>/<stage>.md against the kit's own prompts byte for byte (kit/submit.py BLIND map). Prints the version name."""
import hashlib, json, os, shutil, sys
HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator"))
import kitpaths as KP  # noqa: E402  (module prompts, 27 Nov: KIT_TOML names the corpus and its module)
STAGES = {"plan.md": "P_plan.md", "write.md": "P_write.md", "complete.md": "P_complete.md", "pass2.md": "P_pass2.md", "review.md": "P_review.md",
          "sweep.md": "P_sweep.md", "pair.md": "P_pair.md", "plan_intent.md": "P_plan_intent.md"}


def build(dest=None):
    v = "kit-" + hashlib.sha256(open(os.path.join(REPO, "KIT.lock"), "rb").read()).hexdigest()[:12]
    d = os.path.join(dest or os.path.join(HUB, "skill_versions"), v)
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(os.path.join(d, "stages"))
    for dst, src in STAGES.items():
        shutil.copy(os.path.join(KP.PROMPTS, src), os.path.join(d, "stages", dst))
    shutil.copy(os.path.join(REPO, "conventions", "CONVENTIONS.md"), os.path.join(d, "CONVENTIONS.md"))
    if KP.MODULE_CONVENTIONS:
        shutil.copy(KP.MODULE_CONVENTIONS, os.path.join(d, os.path.basename(KP.MODULE_CONVENTIONS)))
    files = {}
    for dp, _d, fns in os.walk(d):
        for f in sorted(fns):
            p = os.path.join(dp, f); files[os.path.relpath(p, d)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    json.dump({"skill_version": v, "built_from": "kit prompts (generator/prompts) of this KIT.lock", "files": files},
              open(os.path.join(d, "SKILL.lock"), "w"), indent=1, sort_keys=True)
    return v


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else None))   # dest: the corpus hub's skill_versions_dir (27 Nov)
