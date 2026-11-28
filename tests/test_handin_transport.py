"""28 Nov (public repo): `kit submit` hands in a deterministic zip (to the owner by any channel) and pushes ONLY a metadata JSON of
hashes to datagen/<person>; `hub accept` step 0 checks the zip against that metadata (REFUSED on any mismatch) before the existing
steps. Git runs only in temp repos here (a local bare repo is the remote)."""
import hashlib, json, os, shutil, subprocess, sys, zipfile
import pytest

import kitpaths as KP
sys.path.insert(0, os.path.join(KP.REPO, "kit"))
import handin as H  # noqa: E402
import steps as ST  # noqa: E402
import submit as SU  # noqa: E402
import kitcli  # noqa: E402

PERSON, N = "tm-zed", "777"
TITLE, CLIENT, VALUE = "Zorblax_Quarry_Handbook", "Quillfeather Mining Ltd", "Xylophant-99"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def put(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(text)


def make_handin(work):
    """A finished kit hand-in in WORK/datagen/777 whose state says the kit's last submit wrote it (submit resumes by packaging it)."""
    d = os.path.join(work, "datagen", N)
    put(os.path.join(d, "assignment.json"), json.dumps({"file_no": N, "industry": "quarry operator", "catalog_view": "names_only"}))
    put(os.path.join(d, "plan.json"), json.dumps({"client": {"name": CLIENT, "industry": "quarrying"}, "file": {"title": "Zorblax quarry handbook"}}))
    put(os.path.join(d, f"{N}_{TITLE}.docx"), f"fake docx for {CLIENT}: {VALUE}")
    put(os.path.join(d, "document.txt"), f"{CLIENT} handbook. Grade code {VALUE}.")
    put(os.path.join(d, "key", f"{N}__core_hr.json"), json.dumps({"document": f"{N}_{TITLE}.docx", "value": VALUE}))
    put(os.path.join(d, "key", f"{N}__core_hr_sidecar.csv"), f"task,field,value,quote\nManage Grades,Grade Code,{VALUE},code {VALUE}\n")
    put(os.path.join(d, "key", f"{N}_datacard.json"), json.dumps({"file_no": N, "skill_version": "kit-x"}))
    put(os.path.join(d, "blind", "pass2", "pass2.md"), "the pass-2 prompt\n")
    put(os.path.join(d, "blind", "pass2", "docs", f"{N}_{TITLE}.docx"), f"fake docx for {CLIENT}: {VALUE}")
    put(os.path.join(d, "blind", "pass2", "pass2", N, f"{N}_{TITLE}__core_hr.json"), json.dumps({"v": VALUE}))
    put(os.path.join(d, "blind", "review", "review_verdicts.json"), json.dumps({"R1": "keep"}))
    put(os.path.join(d, "blind", "review", "Quillfeather_notes.md"), "notes\n")
    os.symlink("/nonexistent/target", os.path.join(d, "blind", "pass2", "dangling_link"))   # never packed
    st = {"file": N, "status": "active", "halt": "", "wait": "", "snapshot": {},
          "steps": {"plan": {"status": "done", "tokens": 1500}, "write": {"status": "done", "tokens": 2500}, "pair_review": {"status": "skipped"}},
          "log": [{"t": "2026-11-28 10:00:00", "event": "submitted"}]}
    M = ST.Machine(ST.default_steps(), verify_lock=False); M.save(N, st)
    W = ST.Machine(SU.warmup_steps(), verify_lock=False)
    W.save(SU.WARM, {"file": "W00", "status": "active", "halt": "", "wait": "", "snapshot": {}, "log": [],
                     "steps": {"warmup_prep": {"status": "done"}, "warmup": {"status": "done", "tokens": 700}, "warmup_export": {"status": "done"}}})
    put(os.path.join(work, "warmup", "pass2_values.csv"), f"task,record_key,file_id,row,field,value\nManage Grades,G1,Header,0,Grade Code,{VALUE}\n")
    return d, M, W


@pytest.fixture()
def env(tmp_path, monkeypatch):
    work = tmp_path / "work"; monkeypatch.setattr(KP, "WORK", str(work)); KP.ensure_work()
    put(str(work / "assignment.json"), json.dumps({"corpus_id": f"teamgen-b3-{PERSON}", "person": PERSON, "batch": "b3",
                                                   "files": [{"file_no": N, "catalog_view": "names_only"}]}))
    repo = tmp_path / "kitrepo"; repo.mkdir()
    d, M, W = make_handin(str(work))
    return {"tmp": tmp_path, "work": str(work), "repo": str(repo), "d": d, "M": M, "W": W}


def submit(env, n=N):
    return SU.handin(n, machine=env["M"], warm_machine=env["W"], repo=env["repo"])


# ------------------------------------------------------------------------------------------------ zip + metadata
def test_submit_writes_zip_and_metadata_without_title_client_or_values(env):
    zp, mp, meta = submit(env)
    assert zp == os.path.join(env["work"], "handin", f"{PERSON}_{N}.zip") and os.path.exists(zp)
    assert mp == os.path.join(env["repo"], "submissions", PERSON, f"{N}.json") and json.load(open(mp)) == meta
    text = open(mp).read().lower()
    for bad in ("zorblax", "quarry", "quillfeather", "mining", "xylophant", "handbook"):
        assert bad not in text, bad
    f = meta["files"]
    assert {"doc/document.docx", f"key/{N}__core_hr.json", "blind/review/review_verdicts.json", f"blind/pass2/docs/{N}_document.docx",
            f"blind/pass2/pass2/{N}/{N}_document__core_hr.json", "blind/review/redacted001.md", "plan.json"} <= set(f)
    assert not any("dangling_link" in k for k in f)                                   # symlinks are never packed
    assert f["doc/document.docx"] == sha(os.path.join(env["d"], f"{N}_{TITLE}.docx"))
    assert meta["zip_sha256"] == sha(zp) and meta["root"] == f"{N}/"
    assert (meta["person"], meta["nnn"], meta["batch"], meta["assignment_id"], meta["module"], meta["catalog_view"]) == \
           (PERSON, N, "b3", f"teamgen-b3-{PERSON}", KP.MODULE, "names_only")
    assert meta["assignment_sha256"] == sha(os.path.join(env["work"], "assignment.json"))
    assert meta["kit_version"].startswith("kit-") and meta["submitted_utc"].endswith("Z")
    assert (meta["spend_tokens"], meta["steps_passed"], meta["steps_skipped"]) == (4000, 2, 1) and "hub gate off" in meta["warmup"]
    # deterministic zip: sorted entries, fixed timestamps; the same files give the same bytes
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        assert names == sorted(names) and all(n.startswith(f"{N}/") for n in names)
        assert {i.date_time for i in z.infolist()} == {H.FIXED_TIME}
    again = os.path.join(str(env["tmp"]), "again.zip")
    H.write_zip([(f"{N}/" + r, os.path.join(env["d"], r)) for r in H.listing(env["d"])], again)
    assert sha(again) == sha(zp)
    assert H.verify(meta, zip_path=zp) == []
    with pytest.raises(SU.SubmitRefused, match="never overwritten"):
        submit(env)


def test_submit_w00_zips_only_the_warmup_labels(env):
    zp, mp, meta = submit(env, "W00")
    assert os.path.basename(zp) == f"{PERSON}_W00.zip" and mp.endswith(f"submissions/{PERSON}/W00.json")
    with zipfile.ZipFile(zp) as z:
        assert z.namelist() == ["warmup/blind/pass2/pass2_values.csv"]
    assert list(meta["files"]) == ["blind/pass2/pass2_values.csv"] and meta["root"] == "warmup/" and meta["spend_tokens"] == 700
    assert "xylophant" not in open(mp).read().lower()
    assert H.verify(meta, zip_path=zp) == []


# ------------------------------------------------------------------------------------------------ hub step 0
@pytest.fixture()
def hub(env, monkeypatch):
    import importlib, accept as A
    importlib.reload(A)
    zp, mp, meta = submit(env)
    hubwork = env["tmp"] / "hubwork"; monkeypatch.setattr(KP, "WORK", str(hubwork))
    monkeypatch.setattr(KP, "HUB", {"inbox": str(env["tmp"] / "inbox")})
    calls = []
    monkeypatch.setattr(A, "accept", lambda folder, person, *a, **k: calls.append(folder) or {"verdict": "READY_FOR_AUDIT", "facts": {}, "findings": []})
    return A, zp, mp, meta, calls


def test_hub_accepts_a_matching_zip_and_unpacks_it_into_the_inbox(env, hub):
    A, zp, mp, meta, calls = hub
    r = A.accept_handin(zp, PERSON, mp)
    folder = os.path.join(str(env["tmp"]), "inbox", PERSON, N)
    assert r["verdict"] == "READY_FOR_AUDIT" and calls == [folder] and r["facts"]["step0_metadata"] == "matched"
    assert H.listing(folder) == H.listing(env["d"]) and H.verify(meta, folder=folder) == []
    assert A.accept_handin(folder, PERSON, mp)["verdict"] == "READY_FOR_AUDIT"   # an unpacked folder + --meta works too


def _rewrite(zp, out, edit):
    with zipfile.ZipFile(zp) as z:
        items = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    with zipfile.ZipFile(out, "w") as z:
        for n, b in edit(items):
            z.writestr(n, b)


def test_hub_refuses_an_edited_zip_and_unpacks_nothing(env, hub):
    A, zp, mp, meta, calls = hub
    bad = os.path.join(str(env["tmp"]), f"{PERSON}_{N}.zip")
    key = f"{N}/key/{N}__core_hr.json"
    _rewrite(zp, bad, lambda it: [(n, b.replace(VALUE.encode(), b"Xylophant-98") if n == key else b) for n, b in it])
    r = A.accept_handin(bad, PERSON, mp)
    assert r["verdict"] == "REFUSED" and calls == []
    f = r["findings"][0]
    assert f["tag"] == "REFUSED" and f["msg"] == H.REFUSED == "REFUSED: hand-in does not match its pushed metadata"
    assert "zip sha256 differs from the metadata's zip_sha256" in f["problems"] and f"sha256 differs: key/{N}__core_hr.json" in f["problems"]
    assert not os.path.exists(os.path.join(str(env["tmp"]), "inbox", PERSON, N))
    assert json.load(open(os.path.join(KP.WORK, "reports", f"{PERSON}_{N}.json")))["verdict"] == "REFUSED"
    # an added file, a path escaping the root, another person's metadata, no metadata at all: all REFUSED
    _rewrite(zp, bad, lambda it: it + [(f"{N}/extra.txt", b"x")])
    assert "not in the metadata: extra.txt" in A.accept_handin(bad, PERSON, mp)["findings"][0]["problems"]
    _rewrite(zp, bad, lambda it: it + [(f"{N}/../evil.txt", b"x")])
    assert A.accept_handin(bad, PERSON, mp)["verdict"] == "REFUSED"
    assert A.accept_handin(zp, "tm-other", mp)["verdict"] == "REFUSED"
    assert A.accept_handin(zp, PERSON, os.path.join(str(env["tmp"]), "none.json"))["verdict"] == "REFUSED"
    # an edited unpacked folder is refused the same way
    folder = os.path.join(str(env["tmp"]), "copy", N); shutil.copytree(env["d"], folder, symlinks=True)
    open(os.path.join(folder, "document.txt"), "a").write("edited\n")
    assert "sha256 differs: document.txt" in A.accept_handin(folder, PERSON, mp)["findings"][0]["problems"]
    # step 14 never proceeds on a REFUSED report
    import accept_audit as AA
    assert AA.apply(folder, PERSON)["verdict"] == "REFUSED"


# ------------------------------------------------------------------------------------------------ git: only the metadata JSON
def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture()
def gitrepo(env, monkeypatch):
    t = env["tmp"]; (t / "gitconfig").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(t / "gitconfig")); monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test"); monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.invalid")
    bare = str(t / "remote.git"); repo = env["repo"]
    git(str(t), "init", "-q", "--bare", "-b", "main", bare)
    git(repo, "init", "-q", "-b", "main"); put(os.path.join(repo, "README.md"), "kit\n")
    git(repo, "add", "README.md"); git(repo, "commit", "-q", "-m", "kit"); git(repo, "remote", "add", "origin", bare)
    git(repo, "push", "-q", "origin", "main")
    # no .gitignore on purpose: .env and work/ are NOT ignored here, and still never staged
    put(os.path.join(repo, ".env"), "PREFILL_27B_KEY=dummy-not-a-key\n")
    put(os.path.join(repo, "work", "datagen", N, "x.txt"), "a hand-in file\n")
    return bare, repo


def test_publish_stages_only_the_metadata_and_lands_on_the_person_branch(env, gitrepo):
    bare, repo = gitrepo
    main_before = git(bare, "rev-parse", "refs/heads/main")
    zp, mp, meta = submit(env)
    ok, msg = H.publish(repo, PERSON, N, os.path.join(repo, "work"))
    assert ok, msg
    rel = f"submissions/{PERSON}/{N}.json"; b = f"refs/heads/datagen/{PERSON}"
    assert git(bare, "rev-parse", "refs/heads/main") == main_before                       # main untouched on the remote
    assert git(bare, "diff-tree", "--no-commit-id", "--name-only", "-r", b).splitlines() == [rel]
    tree = git(bare, "ls-tree", "-r", "--name-only", b).splitlines()
    assert ".env" not in tree and not any(p.startswith("work/") for p in tree) and sorted(tree) == ["README.md", rel]
    assert git(bare, "show", f"{b}:{rel}") == open(mp).read().strip()
    # the person's checkout: still on main, index empty, local main unchanged, no local datagen branch, worktree gone
    assert git(repo, "symbolic-ref", "HEAD") == "refs/heads/main" and git(repo, "rev-parse", "main") == main_before
    assert git(repo, "diff", "--cached", "--name-only") == "" and git(repo, "branch", "--list", "datagen/*") == ""
    assert len(git(repo, "worktree", "list").splitlines()) == 1 and not os.path.exists(H.push_dir(os.path.join(repo, "work"), PERSON, N))
    st = git(repo, "status", "--porcelain", "--untracked-files=all")
    assert "?? .env" in st and f"?? {rel}" in st
    # a second hand-in builds on the branch tip (fast-forward); a repeat push of the same metadata is a no-op
    tip = git(bare, "rev-parse", b)
    put(os.path.join(repo, "submissions", PERSON, "778.json"), json.dumps({"nnn": "778"}))
    ok, msg = H.publish(repo, PERSON, "778", os.path.join(repo, "work")); assert ok, msg
    assert git(bare, "rev-parse", b + "^") == tip and git(bare, "rev-parse", "refs/heads/main") == main_before
    assert H.publish(repo, PERSON, N, os.path.join(repo, "work")) == (True, f"already on datagen/{PERSON}")


def test_push_failure_keeps_zip_and_metadata_valid_and_prints_retry(env, gitrepo, monkeypatch, capsys):
    bare, repo = gitrepo
    git(repo, "remote", "set-url", "origin", str(env["tmp"] / "no-such-remote.git"))
    monkeypatch.setattr(kitcli, "REPO", repo)                       # the temp repo plays the kit clone (metadata + git)
    orig = SU.handin
    monkeypatch.setattr(SU, "handin", lambda n: orig(n, machine=env["M"], warm_machine=env["W"], repo=repo))
    with pytest.raises(SystemExit) as e:
        kitcli.main(["submit", N])
    out = capsys.readouterr().out
    assert e.value.code == 0 and "NOT PUSHED" in out and "zip is valid; send it to the owner" in out
    assert f"kit/kit submit {N} --push-only" in out
    assert f"/handin/.push_{PERSON}_{N} push origin HEAD:refs/heads/datagen/{PERSON}" in out       # WORK is outside the repo here
    zp = os.path.join(env["work"], "handin", f"{PERSON}_{N}.zip"); mp = os.path.join(repo, "submissions", PERSON, f"{N}.json")
    assert H.verify(json.load(open(mp)), zip_path=zp) == []
    assert git(repo, "diff", "--cached", "--name-only") == "" and len(git(repo, "worktree", "list").splitlines()) == 1
    # once the remote is fixed, the printed retry pushes the same metadata
    git(repo, "remote", "set-url", "origin", bare)
    with pytest.raises(SystemExit) as e:
        kitcli.main(["submit", N, "--push-only"])
    assert e.value.code == 0 and "PUSHED" in capsys.readouterr().out
    assert git(bare, "show", f"refs/heads/datagen/{PERSON}:submissions/{PERSON}/{N}.json") == open(mp).read().strip()


def test_publish_without_repo_or_remote_fails_softly(env):
    os.makedirs(os.path.join(env["repo"], "submissions", PERSON)); put(os.path.join(env["repo"], "submissions", PERSON, f"{N}.json"), "{}")
    ok, msg = H.publish(env["repo"], PERSON, N, env["work"])
    assert not ok and "not a git clone" in msg
    assert H.publish(env["repo"], "Bad Name", N, env["work"])[0] is False


# ------------------------------------------------------------------------------------------------ verify + .gitignore
def test_kit_verify_passes_with_submissions_present(tmp_path, monkeypatch):
    for p in kitcli.locked_paths():
        os.makedirs(tmp_path / os.path.dirname(p), exist_ok=True); shutil.copy(os.path.join(KP.REPO, p), tmp_path / p)
    monkeypatch.setattr(kitcli, "REPO", str(tmp_path)); monkeypatch.setattr(kitcli, "LOCK", str(tmp_path / "KIT.lock"))
    kitcli.cmd_lock(type("A", (), {"draft": False})())
    put(str(tmp_path / "submissions" / PERSON / f"{N}.json"), "{}")
    assert kitcli.verify(quiet=True) == []
    assert not any(p.startswith(("submissions/", "work/")) for p in kitcli.locked_paths())


def test_gitignore_ignores_all_of_work_but_not_submissions(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull); monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git(str(tmp_path), "init", "-q"); shutil.copy(os.path.join(KP.REPO, ".gitignore"), tmp_path / ".gitignore")
    def ignored(p):
        return subprocess.run(["git", "check-ignore", "-q", p], cwd=str(tmp_path)).returncode == 0
    for p in ("work/datagen/777/key/777__core_hr.json", "work/warmup/pass2_values.csv", "work/handin/tm_777.zip", ".env"):
        assert ignored(p), p
    assert not ignored(f"submissions/{PERSON}/{N}.json")
