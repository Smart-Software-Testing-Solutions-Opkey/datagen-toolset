"""Hand-in transport (user-approved flow, 28 Nov). The repo is PUBLIC, so a hand-in (document + answer key) is never pushed:

  kit submit NNN  ->  work/datagen/NNN/ (as before)
                  ->  work/handin/<person>_<NNN>.zip         deterministic (sorted entries, fixed timestamps); goes to the owner by any channel
                  ->  submissions/<person>/<NNN>.json        metadata: hashes and counts only, no document text, values, titles,
                                                              client names or titled file names
                  ->  git: ONLY that JSON, committed in a temporary worktree and pushed to refs/heads/datagen/<person>
  hub accept <zip|folder> --person P [--meta M]: step 0 checks the zip and every file against the pushed metadata (REFUSED on any
  mismatch), unzips into the hub inbox, then runs the existing steps unchanged.

One implementation of the role mapping, the zip and the check serves both sides, so the hub maps role paths back to the real names
exactly as the kit wrote them."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(REPO, "generator") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "generator"))

SCHEMA = "prefill-datagen-handin-meta/1"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)                     # every zip entry: fixed timestamp, fixed mode -> the same bytes for the same files
DOC_EXT = ("docx", "xlsx", "pdf", "eml", "pptx")
PERSON_RX = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")  # hub/assign.py person ids: lowercase, no spaces (also a safe git ref part)
NNN_RX = re.compile(r"^(\d{3}|W00)$")
REFUSED = "REFUSED: hand-in does not match its pushed metadata"
WARM = "W00"


class HandinError(Exception):
    pass


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_ids(person, nnn):
    if not PERSON_RX.match(str(person or "")):
        raise HandinError(f"person id {person!r} is not a valid id (lowercase letters, digits, '.', '_', '-')")
    if not NNN_RX.match(str(nnn or "")):
        raise HandinError(f"file number {nnn!r} is not NNN or W00")


def meta_rel(person, nnn):
    return f"submissions/{person}/{nnn}.json"


def zip_name(person, nnn):
    return f"{person}_{nnn}.zip"


# ------------------------------------------------------------------------------------------------ roles (no title, no client name)
def _fold(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def listing(folder):
    """Every regular file under folder as a sorted relative posix path. Symlinks are never followed nor packed."""
    out = []
    for dp, dns, fns in os.walk(folder, followlinks=False):
        dns[:] = [x for x in dns if not os.path.islink(os.path.join(dp, x))]
        for f in fns:
            p = os.path.join(dp, f)
            if os.path.isfile(p) and not os.path.islink(p):
                out.append(os.path.relpath(p, folder).replace(os.sep, "/"))
    return sorted(out)


def title_stem(rels, nnn):
    """The titled document at the hand-in's top level, <NNN>_<Title>.<ext> -> (<Title>, <ext>); (None, None) when there is none."""
    for r in rels:
        if "/" not in r and r.startswith(f"{nnn}_") and r.rsplit(".", 1)[-1].lower() in DOC_EXT and "." in r:
            stem, ext = r[len(nnn) + 1:].rsplit(".", 1)
            return stem, ext
    return None, None


def _client_stem(name):
    try:
        import banned_hash as BH                         # the reviewer's stem rule (27 Nov), when the generator is importable
        return BH.client_stem(name)
    except Exception:                                    # pragma: no cover
        m = re.search(r"\b[A-Z][a-z]{3,}", name or "")
        return m.group(0).lower() if m else None


def secrets(title, plan=None):
    """Folded strings no role path may contain: the file title (file name and plan title) and the client's name and name stem."""
    plan = plan if isinstance(plan, dict) else {}
    cl = plan.get("client") if isinstance(plan.get("client"), dict) else {}
    fi = plan.get("file") if isinstance(plan.get("file"), dict) else {}
    cands = [title, fi.get("title"), cl.get("name"), _client_stem(cl.get("name") or "")]
    return sorted({_fold(c) for c in cands if c and len(_fold(c)) >= 4})


def role_map(rels, nnn, title, secret):
    """real relative path -> role path. The top-level document becomes doc/document.<ext>; '<NNN>_<Title>' and '<Title>' inside any
    other name become '<NNN>_document' / 'document'; a name part that still holds the title or the client name is replaced by
    'redactedNNN<ext>' (numbered in sorted order, so the hub derives the same names)."""
    first = {}
    for r in rels:
        if title and "/" not in r and r.startswith(f"{nnn}_{title}.") and r.rsplit(".", 1)[1].lower() in DOC_EXT:
            first[r] = "doc/document." + r.rsplit(".", 1)[1].lower()
            continue
        parts = []
        for p in r.split("/"):
            if title:
                p = p.replace(f"{nnn}_{title}", f"{nnn}_document").replace(title, "document")
            parts.append(p)
        first[r] = "/".join(parts)
    leaky = sorted({p for v in first.values() for p in v.split("/") if any(s in _fold(p) for s in secret)})
    red = {p: f"redacted{i:03d}{os.path.splitext(p)[1].lower() if re.fullmatch(r'\.[A-Za-z0-9]{1,5}', os.path.splitext(p)[1]) else ''}"
           for i, p in enumerate(leaky, 1)}
    out = {r: "/".join(red.get(p, p) for p in v.split("/")) for r, v in first.items()}
    if len(set(out.values())) != len(out):
        raise HandinError("two hand-in files map to the same role path")
    left = [v for v in out.values() if any(s in _fold(p) for p in v.split("/") for s in secret)]
    if left:                                             # pragma: no cover (the redaction above removes every hit)
        raise HandinError(f"{len(left)} role paths still carry the title or the client name")
    return out


def _plan_of(read):
    try:
        return json.loads(read("plan.json"))
    except Exception:
        return {}


def roles_for(rels, nnn, read):
    """role map for a hand-in whose files are rels; read(rel) -> bytes (plan.json gives the client name)."""
    title, _ext = title_stem(rels, nnn)
    plan = _plan_of(read) if "plan.json" in rels else {}
    return role_map(rels, nnn, title, secrets(title, plan))


# ------------------------------------------------------------------------------------------------ zip
def write_zip(entries, out):
    """entries: [(arcname, source path)]. Sorted by arcname, fixed timestamps and modes, deflate: the same files give the same bytes."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, src in sorted(entries):
            zi = zipfile.ZipInfo(arc, date_time=FIXED_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED; zi.create_system = 3; zi.external_attr = 0o100644 << 16
            with open(src, "rb") as fh:
                z.writestr(zi, fh.read())
    os.replace(tmp, out)
    return out


def safe_names(names, root):
    """Problems with zip entry names: outside the root folder, absolute, '..', backslashes, directories, duplicates."""
    bad = []
    if len(set(names)) != len(names):
        bad.append("duplicate zip entries")
    for n in names:
        if (not n.startswith(root) or n.startswith("/") or "\\" in n or ".." in n.split("/") or n.endswith("/") or n == root
                or re.match(r"^[A-Za-z]:", n)):
            bad.append(f"unsafe zip entry {n[:80]!r}")
    return bad


# ------------------------------------------------------------------------------------------------ metadata
def utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def build_meta(*, person, nnn, root, files, zip_sha256, batch, assignment_id, assignment_sha256, module, catalog_view,
               kit_version, spend_tokens, steps_passed, steps_skipped, warmup, submitted_utc=None):
    return {"schema": SCHEMA, "person": person, "nnn": nnn, "batch": batch, "assignment_id": assignment_id,
            "assignment_sha256": assignment_sha256, "module": module, "catalog_view": catalog_view, "kit_version": kit_version,
            "submitted_utc": submitted_utc or utc_now(), "spend_tokens": int(spend_tokens or 0), "steps_passed": int(steps_passed),
            "steps_skipped": int(steps_skipped), "warmup": warmup, "zip": zip_name(person, nnn), "zip_sha256": zip_sha256, "root": root,
            "files": dict(sorted(files.items()))}


def package(*, person, nnn, root, entries, read, zip_dir, meta_path, **fields):
    """Write the zip of entries [(rel inside root, source path)] and the metadata. Refuses (nothing written) if either exists or a role
    path would carry the title or the client name. Returns (zip path, metadata path, metadata)."""
    check_ids(person, nnn)
    zp = os.path.join(zip_dir, zip_name(person, nnn))
    for p in (zp, meta_path):
        if os.path.exists(p):
            raise HandinError(f"{p} exists; a hand-in is never overwritten (for a failed push only: kit/kit submit {nnn} --push-only)")
    rels = sorted(r for r, _ in entries)
    roles = roles_for(rels, nnn, read)
    src = dict(entries)
    files = {roles[r]: sha_file(src[r]) for r in rels}
    write_zip([(root + r, src[r]) for r in rels], zp)
    meta = build_meta(person=person, nnn=nnn, root=root, files=files, zip_sha256=sha_file(zp), **fields)
    blob = json.dumps(meta, indent=1, ensure_ascii=True) + "\n"
    os.makedirs(os.path.dirname(meta_path), exist_ok=True)
    with open(meta_path, "w") as fh:
        fh.write(blob)
    return zp, meta_path, meta


# ------------------------------------------------------------------------------------------------ the hub's check (step 0)
def verify(meta, zip_path=None, folder=None):
    """[] when the hand-in (a zip, or an unpacked folder) matches its metadata; else the problems. For a zip, its sha256 too."""
    probs = []
    if not isinstance(meta, dict) or meta.get("schema") != SCHEMA or not isinstance(meta.get("files"), dict):
        return ["metadata is not a hand-in metadata file (schema)"]
    nnn, root = str(meta.get("nnn") or ""), str(meta.get("root") or "")
    if root != (("warmup" if nnn == WARM else nnn) + "/"):
        return [f"metadata root {root!r} does not fit file {nnn!r}"]
    if zip_path:
        if sha_file(zip_path) != meta.get("zip_sha256"):
            probs.append("zip sha256 differs from the metadata's zip_sha256")
        try:
            z = zipfile.ZipFile(zip_path)
        except zipfile.BadZipFile:
            return probs + ["not a readable zip"]
        with z:
            names = [i.filename for i in z.infolist()]
            bad = safe_names(names, root)
            if bad:
                return probs + bad[:10]
            data = {n[len(root):]: z.read(n) for n in names}
        rels = sorted(data); read = lambda r: data[r]
        shas = {r: sha_bytes(b) for r, b in data.items()}
    else:
        rels = listing(folder); read = lambda r: open(os.path.join(folder, r), "rb").read()
        shas = {r: sha_file(os.path.join(folder, r)) for r in rels}
    try:
        roles = roles_for(rels, nnn, read)
    except HandinError as e:
        return probs + [str(e)]
    got = {roles[r]: shas[r] for r in rels}
    want = meta["files"]
    for k in sorted(set(want) - set(got)):
        probs.append(f"missing from the hand-in: {k}")
    for k in sorted(set(got) - set(want)):
        probs.append(f"not in the metadata: {k}")
    for k in sorted(set(got) & set(want)):
        if got[k] != want[k]:
            probs.append(f"sha256 differs: {k}")
    return probs


def extract(zip_path, root, dest):
    """Unpack a verified zip into dest (dest/<root>...). Entry names were checked by verify()."""
    with zipfile.ZipFile(zip_path) as z:
        names = [i.filename for i in z.infolist()]
        if safe_names(names, root):
            raise HandinError("unsafe zip entries")
        for n in names:
            p = os.path.join(dest, *n.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as fh:
                fh.write(z.read(n))
    return os.path.join(dest, root.rstrip("/"))


# ------------------------------------------------------------------------------------------------ git: ONLY the metadata JSON
def _git_env():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")   # never wait for a password prompt
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


def _git(args, cwd, timeout=120):
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=_git_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", f"git {args[0]}: {e}"
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def branch(person):
    return f"datagen/{person}"


def push_dir(work, person, nnn):
    return os.path.join(work, "handin", f".push_{person}_{nnn}")


def retry_commands(repo, work, person, nnn, remote="origin"):
    rel, b = meta_rel(person, nnn), branch(person)
    wt = os.path.relpath(push_dir(work, person, nnn), repo)
    return [f"cd {repo}",
            f"kit/kit submit {nnn} --push-only",
            "# or by hand (the same steps; nothing but the metadata JSON is ever staged):",
            f"git fetch --no-tags {remote} refs/heads/{b} && BASE=FETCH_HEAD || BASE=HEAD   # BASE=HEAD only when the branch does not exist yet",
            f"git worktree add --detach {wt} $BASE",
            f"mkdir -p {wt}/submissions/{person} && cp {rel} {wt}/{rel}",
            f"git -C {wt} add -- {rel}",
            f"git -C {wt} commit -m 'datagen: {person} hand-in {nnn} (metadata only)'",
            f"git -C {wt} push {remote} HEAD:refs/heads/{b}",
            f"git worktree remove --force {wt}"]


def publish(repo, person, nnn, work, remote="origin"):
    """Commit ONLY submissions/<person>/<nnn>.json and push it to refs/heads/datagen/<person>. The commit is made in a temporary
    detached worktree (its own index), based on the remote branch's tip (or this clone's HEAD for a person's first hand-in), so the
    person's checkout, index and main are never touched and nothing else can be staged. Returns (ok, message); never raises."""
    try:
        check_ids(person, nnn)
    except HandinError as e:
        return False, str(e)
    rel, b = meta_rel(person, nnn), branch(person)
    src = os.path.join(repo, rel)
    if not os.path.exists(src):
        return False, f"no metadata at {src}"
    rc, top, err = _git(["rev-parse", "--show-toplevel"], repo)
    if rc != 0:
        return False, f"the kit folder is not a git clone ({err or 'git rev-parse failed'})"
    if os.path.realpath(top) != os.path.realpath(repo):
        return False, f"the kit folder is not the root of its git clone (root: {top})"
    rc, _url, err = _git(["remote", "get-url", remote], repo)
    if rc != 0:
        return False, f"no git remote '{remote}' ({err})"
    rc, out, err = _git(["ls-remote", "--heads", remote, f"refs/heads/{b}"], repo)
    if rc != 0:
        return False, f"cannot reach the remote (no network or no access): {err[:300]}"
    if out:
        rc, _o, err = _git(["fetch", "--no-tags", remote, f"refs/heads/{b}"], repo)
        if rc != 0:
            return False, f"fetch of {b} failed: {err[:300]}"
        rc, base, err = _git(["rev-parse", "FETCH_HEAD"], repo)
    else:
        rc, base, err = _git(["rev-parse", "--verify", "HEAD^{commit}"], repo)
    if rc != 0:
        return False, f"no base commit: {err[:300]}"
    wt = push_dir(work, person, nnn)
    if os.path.lexists(wt):
        _git(["worktree", "remove", "--force", wt], repo); shutil.rmtree(wt, ignore_errors=True)
    _git(["worktree", "prune"], repo)
    rc, _o, err = _git(["worktree", "add", "--detach", wt, base], repo)
    if rc != 0:
        return False, f"git worktree add failed: {err[:300]}"
    try:
        dst = os.path.join(wt, rel)
        if os.path.exists(dst):
            if sha_file(dst) == sha_file(src):
                return True, f"already on {b}"
            return False, f"{rel} is already on {b} with different content: a hand-in is never overwritten (ask the owner)"
        os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(src, dst)
        rc, _o, err = _git(["add", "--", rel], wt)
        if rc != 0:
            return False, f"git add failed: {err[:300]}"
        rc, staged, _e = _git(["diff", "--cached", "--name-only"], wt)
        if rc != 0 or staged.splitlines() != [rel]:
            return False, f"refusing to commit: staged {staged.splitlines()[:5]} is not exactly [{rel}]"
        rc, _o, err = _git(["commit", "-q", "-m", f"datagen: {person} hand-in {nnn} (metadata only)", "--", rel], wt)
        if rc != 0:
            return False, f"git commit failed: {err[:300]}"
        rc, changed, _e = _git(["diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"], wt)
        if rc != 0 or changed.splitlines() != [rel]:
            return False, f"refusing to push: the commit changes {changed.splitlines()[:5]}, not exactly [{rel}]"
        rc, _o, err = _git(["push", remote, f"HEAD:refs/heads/{b}"], wt)
        if rc != 0:
            return False, f"git push failed: {err[:300]}"
        return True, f"pushed to {b}"
    finally:
        _git(["worktree", "remove", "--force", wt], repo)
        shutil.rmtree(wt, ignore_errors=True)
        _git(["worktree", "prune"], repo)
