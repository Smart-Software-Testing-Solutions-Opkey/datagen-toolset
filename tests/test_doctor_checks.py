"""kit doctor prerequisites (28 Nov): LibreOffice (`soffice`) is required for the docx page render; openpyxl and pdfplumber must match
their pins. shutil.which / subprocess.run / the version lookup are mocked, so these tests do not depend on the machine."""
import os, subprocess, sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kit"))
import kitcli as KC  # noqa: E402


@pytest.fixture
def no_app(monkeypatch, tmp_path):
    monkeypatch.delenv("KIT_SOFFICE", raising=False)
    monkeypatch.setattr(KC, "SOFFICE_APP", str(tmp_path / "no-such-app" / "soffice"))


def _fake_run(stdout):
    def run(cmd, **kw):
        assert cmd[1] == "--version"
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")
    return run


def test_soffice_missing_fails_with_install_hint(no_app, monkeypatch):
    monkeypatch.setattr(KC.shutil, "which", lambda name: None)
    good, msg = KC.soffice_check()
    assert not good and "REQUIRED" in msg and "brew install --cask libreoffice" in msg and "libreoffice.org" in msg


def test_soffice_on_path_prints_version(no_app, monkeypatch, tmp_path):
    b = tmp_path / "soffice"; b.write_text("")
    monkeypatch.setattr(KC.shutil, "which", lambda name: str(b) if name == "soffice" else None)
    monkeypatch.setattr(KC.subprocess, "run", _fake_run("LibreOffice 25.8.3.2 abc123\n"))
    good, msg = KC.soffice_check()
    assert good and "LibreOffice 25.8.3.2" in msg and str(b) in msg and "LibreOffice LibreOffice" not in msg


def test_soffice_macos_app_found_without_path(monkeypatch, tmp_path):
    app = tmp_path / "LibreOffice.app" / "soffice"; app.parent.mkdir(); app.write_text("")
    monkeypatch.delenv("KIT_SOFFICE", raising=False)
    monkeypatch.setattr(KC, "SOFFICE_APP", str(app))
    monkeypatch.setattr(KC.shutil, "which", lambda name: None)
    monkeypatch.setattr(KC.subprocess, "run", _fake_run("LibreOffice 25.8.3.2\n"))
    good, msg = KC.soffice_check()
    assert good and str(app) in msg


def test_soffice_that_does_not_run_fails(no_app, monkeypatch, tmp_path):
    b = tmp_path / "soffice"; b.write_text("")
    monkeypatch.setattr(KC.shutil, "which", lambda name: str(b))
    def boom(cmd, **kw):
        raise OSError("exec format error")
    monkeypatch.setattr(KC.subprocess, "run", boom)
    good, msg = KC.soffice_check()
    assert not good and "does not run" in msg


def test_pins_match_pass_and_print_installed_vs_pin():
    res = KC.pin_checks({"openpyxl": "3.1.5", "pdfplumber": "0.11.10"}, {"openpyxl": "3.1.5", "pdfplumber": "0.11.10"}.__getitem__)
    assert all(g for g, _m in res) and any("openpyxl==3.1.5 (installed: 3.1.5)" in m for _g, m in res)


def test_pin_mismatch_and_missing_fail():
    def ver(pkg):
        if pkg == "pdfplumber":
            raise ModuleNotFoundError(pkg)
        return "3.0.0"
    res = dict((m, g) for g, m in KC.pin_checks({"openpyxl": "3.1.5", "pdfplumber": "0.11.10"}, ver))
    assert res["openpyxl==3.1.5 (installed: 3.0.0)"] is False
    assert res["pdfplumber==0.11.10 (installed: MISSING)"] is False


def test_required_package_not_pinned_fails():
    res = KC.pin_checks({"openpyxl": "3.1.5"}, lambda pkg: "3.1.5")
    assert (False, "pdfplumber is not pinned in requirements.txt (required)") in res


def test_requirements_pin_both_required_packages():
    want = {l.split("==")[0].lower(): l.split("==")[1].strip() for l in open(os.path.join(KC.REPO, "requirements.txt")) if "==" in l}
    assert all(p in want for p in KC.REQUIRED_PINS)


def test_soffice_version_without_product_name_is_labelled(no_app, monkeypatch, tmp_path):
    b = tmp_path / "soffice"; b.write_text("")
    monkeypatch.setattr(KC.shutil, "which", lambda name: str(b))
    monkeypatch.setattr(KC.subprocess, "run", _fake_run("7.6.4.1\n"))
    good, msg = KC.soffice_check()
    assert good and msg.startswith("LibreOffice 7.6.4.1")
