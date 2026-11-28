"""Reviewer ruling 27 Nov (165): the running header must not double the client name when the title already starts with it."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "generator"))
import writers_v2 as W  # noqa: E402

ST = {"ref": "ABC-123"}


def test_title_starting_with_client_is_not_prefixed_again():
    meta = {"client": "Brennock Vale Group", "title": "Brennock Vale Group - Oracle Fusion Core HR Configuration Workbook v1.4"}
    assert W.fill("{client} - {title}", meta, ST) == "Brennock Vale Group - Oracle Fusion Core HR Configuration Workbook v1.4"


def test_other_titles_keep_the_client_prefix():
    meta = {"client": "Brennock Vale Group", "title": "Oracle Fusion Core HR Configuration Workbook v1.4"}
    assert W.fill("{client} - {title}", meta, ST) == "Brennock Vale Group - Oracle Fusion Core HR Configuration Workbook v1.4"


def test_case_insensitive_and_other_templates_untouched():
    meta = {"client": "Kerio Bluestone", "title": "KERIO BLUESTONE set-up inputs", "classification": "Internal"}
    assert W.fill("{client} - {title}", meta, ST) == "KERIO BLUESTONE set-up inputs"
    assert W.fill("{classification} :: {client}", meta, ST) == "Internal :: Kerio Bluestone"
    assert W.fill("{client} / {version}", meta, ST) == "Kerio Bluestone / 1.0"
