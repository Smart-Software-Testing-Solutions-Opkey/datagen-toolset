"""Kit test setup: generator/ and hub/ on sys.path; every run gets a private WORK and sandbox base (never the real ones)."""
import os, sys, tempfile
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TMP = tempfile.mkdtemp(prefix="kit-tests-")
os.environ.setdefault("KIT_WORK", os.path.join(_TMP, "work"))
os.environ.setdefault("KIT_SANDBOX_BASE", os.path.join(_TMP, "sandboxes"))
os.environ.setdefault("KIT_MODULE", "Core HR")       # 28 Nov: no silent default on the teammate side; the test kit names its module
for d in ("generator", "hub"):
    sys.path.insert(0, os.path.join(_REPO, d))
import kitpaths as _KP  # noqa: E402
_KP.ensure_work()

import os as _os
_os.environ.setdefault("KIT_WARMUP_GATE", "off")   # the step-machine tests run files without a hub warm-up PASS (the gate has its own test)
