"""Personal-identifier rule (reviewer protection rule, 27 Nov): standalone (only `re`) so planner sandboxes can import it; planner,
intent and intent_check all use this one function."""
from __future__ import annotations
import re
from typing import Any, Dict, List

# reviewer protection rule (27 Nov, mid-block): no document may carry a personal identifier, named OR unnamed, even as a trap. A personal-data
# negative is written WITHOUT a value ("date of birth and ID details are held in the HR system, not here").
_PD_DATE = r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}(st|nd|rd|th)? (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{4}|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2},? \d{4})"
_PD_RULES = [
    ("a date of birth", re.compile(r"(?i)\b(born|date of birth|d\.?o\.?b\.?|birth ?date|birthday)\b[^.;\n]{0,30}" + _PD_DATE)),
    ("a national ID / tax / social-security number", re.compile(
        r"(?i)\b(hkid|bvn|nric|fin no|ssn|social security|passport|emirates id|national id|identity (card|number|no)|id (card|number|no)|aadhaar|"
        r"\bpan\b|\bsin\b|pps|\bnin\b|\btfn\b|iqama|national insurance|tax file|\bkra pin|\bnhif|\bnssf no)\b[^.;\n]{0,30}[A-Z]{0,2}\d[\d\- ()]{4,}")),
    ("an ID-number shape", re.compile(r"\b[A-Z]{1,2}\d{6}\([0-9A]\)|\b\d{3}-\d{2}-\d{4}\b|\b784-\d{4}-\d{7}-\d\b")),
    ("a personal phone number", re.compile(r"(?i)\b(mobile|cell(phone)?|whatsapp|personal (phone|number)|home phone)\b[^.;\n]{0,25}\+?\d[\d\- ()]{6,}")),
    ("a personal bank account", re.compile(r"(?i)\b(personal|employee'?s?|staff|signatory'?s?|his|her|their) (bank )?(account|iban)\b[^.;\n]{0,30}\d[\d\- ]{5,}")),
]


# organisation identifiers are not personal (reviewer 27 Nov): company tax PINs (Kenya KRA PIN P0..., a non-individual), company / employer
# registration numbers, employer references (PAYE / EPF / SOCSO / NSSF employer numbers), company VAT / GST / TIN, switchboard / role numbers.
_PD_ORG = re.compile(r"(?i)(\bP0\d{8}[A-Z]?\b|\b(company|employer|corporate|business|entity|organi[sz]ation|registered office|head office|"
                     r"switchboard|main line|reception|vat|gst|registration|reg\.? no|crn|uen|abn|acn|ein|ntn|employer (ref|reference|number|no))\b)")


def _pd_is_org(text, m):
    win = text[max(0, m.start() - 40): m.end() + 10]
    return bool(_PD_ORG.search(win)) and not re.search(r"(?i)\b(born|birth|dob|mobile|cell|whatsapp|personal|employee'?s?|his|her)\b", win)


def personal_data_errors(plan: Dict[str, Any]) -> List[str]:
    """Every plan string that would put a personal identifier in the document (facts, negatives, verbatim sentences, layouts, people).
    Organisation identifiers (company PINs, registration / employer numbers, company tax ids, switchboards) are exempt."""
    out = []
    def walk(x, where):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, f"{where}.{k}" if where else str(k))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{where}[{i}]")
        elif isinstance(x, str):
            for what, rx in _PD_RULES:
                m = next((m for m in rx.finditer(x) if not _pd_is_org(x, m)), None)
                if m:
                    out.append(f"personal identifier ({what}) in {where}: {m.group(0)[:60]!r} - no document may carry one, even as a trap; "
                               "write the personal-data negative WITHOUT a value (e.g. 'date of birth and ID details are held in the HR system, not here')")
    walk(plan, "")
    return out
