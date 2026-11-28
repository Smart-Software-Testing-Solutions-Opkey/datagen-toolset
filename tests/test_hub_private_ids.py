"""Reviewer 28 Nov (public repo): the Studio URL and the RAG profile id are hub config, never code: empty default, clear error when unset."""
import os, re, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))
import kitpaths as KP


@pytest.mark.parametrize("fn,env,key", [(KP.rag_profile, "RAG_PROFILE", "rag_profile"), (KP.studio_url, "STUDIO_URL", "studio_url")])
def test_unset_raises_and_set_is_read(monkeypatch, fn, env, key):
    monkeypatch.delenv(env, raising=False); monkeypatch.setattr(KP, "HUB", {})
    with pytest.raises(RuntimeError):
        fn()
    monkeypatch.setattr(KP, "HUB", {key: " from-toml "}); assert fn() == "from-toml"
    monkeypatch.setenv(env, "from-env"); assert fn() == "from-env"


def test_no_uuid_or_internal_host_in_shipped_code():
    hosts = ["perf" + "-" + "eks", "opkey" + "one"]          # internal host fragments, assembled so this file never matches itself
    pat = re.compile(r"(?i)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|" + "|".join(hosts))
    hits = []
    for d in ("generator", "hub", "kit", "config", "teammate", "conventions"):
        for dp, dn, fns in os.walk(os.path.join(ROOT, d)):
            dn[:] = [x for x in dn if x not in ("__pycache__", "skill_versions")]
            for f in fns:
                if f.endswith((".py", ".md", ".toml", ".txt")):
                    for i, line in enumerate(open(os.path.join(dp, f), errors="ignore"), 1):
                        if pat.search(line):
                            hits.append(f"{dp}/{f}:{i}")
    assert hits == [], hits
