"""Shared machinery: catalog, ground-truth builder, value helpers, exports.

Every document script builds the document text and its ground truth from the same
Python data, so a value can only enter the ground truth through text that is also
written into the document.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import csv
import json
import os
import re
from collections import OrderedDict

GEN = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK
DOCS = os.path.join(ROOT, 'docs')
GTDIR = os.path.join(ROOT, 'ground_truth')
CATDIR = _KP.CATALOGS
# module name -> (catalog file, ground-truth file suffix). Catalog snapshots of 2026-11-20.
MODULES = OrderedDict([
    ('General Ledger', ('General_Ledger.json', 'general_ledger')),
    ('Core HR', ('Core_HR.json', 'core_hr')),
    ('Absence Management', ('Absence_Management.json', 'absence_management')),
])

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
          'September', 'October', 'November', 'December']
MON3 = [m[:3] for m in MONTHS]


# --------------------------------------------------------------------------- catalog
class Catalog:
    def __init__(self, path):
        d = json.load(open(path, encoding='utf-8'))
        self.tasks = OrderedDict()
        for c in d['categoriesSchema']:
            for t in c['Tasks']:
                files = OrderedDict()
                for st in t.get('SubtasksForFieldData') or []:
                    for f in st['Files']:
                        files[f['fileId']] = {
                            'multi': bool(f['isMultiLine']),
                            'fields': OrderedDict((x['systemField'], x) for x in f['Fields'])}
                self.tasks[t['TaskID']] = {'name': t['TaskName'], 'cat_id': c['CategoryID'],
                                           'cat_name': c['CategoryName'], 'files': files}

    def field(self, task, file_id, sf):
        return self.tasks[task]['files'][file_id]['fields'][sf]


_CATS = {}


def catalog(module):
    if module not in MODULES:
        raise KeyError('unknown module %r (one of %s)' % (module, list(MODULES)))
    if module not in _CATS:
        _CATS[module] = Catalog(os.path.join(CATDIR, MODULES[module][0]))
    return _CATS[module]


def ftype(x):
    return (x.get('dataType') or '').lower()


def is_static_dd(x):
    return bool(x.get('is_dropdown')) and not x.get('isDynamicDropdown') and bool(x.get('options'))


def is_numeric_field(x):
    return ftype(x) in ('integer', 'decimal')


# --------------------------------------------------------------------------- value helpers
def iso(y, m, d):
    return '%04d-%02d-%02d' % (y, m, d)


def d_us(y, m, d):           # 03/15/2027
    return '%02d/%02d/%04d' % (m, d, y)


def d_uk(y, m, d):           # 15/03/2027
    return '%02d/%02d/%04d' % (d, m, y)


def d_mon(y, m, d):          # 15-Mar-2027
    return '%02d-%s-%04d' % (d, MON3[m - 1], y)


def d_long(y, m, d):         # 15 March 2027
    return '%d %s %d' % (d, MONTHS[m - 1], y)


def d_long_us(y, m, d):      # March 15, 2027
    return '%s %d, %d' % (MONTHS[m - 1], d, y)


def t24(h, mi):
    return '%02d:%02d' % (h, mi)


def t12(h, mi, dots=False):
    ap = 'AM' if h < 12 else 'PM'
    if dots:
        ap = 'a.m.' if h < 12 else 'p.m.'
    hh = h % 12 or 12
    return '%d:%02d %s' % (hh, mi, ap)


KINDS = ('literal', 'normalised', 'implied', 'reference', 'composed')
SCOPES = ('record', 'group', 'all', 'creates-records')
SEP = ' || '          # several quotes for one value: 'quote A || quote B' (each must be in the document)


class V:
    """One ground-truth value.

    text   - the text the document writes for it (for a literal value: the value itself)
    value  - the catalog value
    kind   - literal / normalised (converted: words, times, dates, units, option labels) / implied (the quoted
             line(s) leave no other possibility) / reference (names or codes another task's record) / composed
             (a structure built from a rule the document states)
    scope  - record (stated for this record) / group (stated once for a named set) / all (stated once for all
             records of the kind) / creates-records (a stated rule creates the record)
    quote  - the document text the value rests on; several quotes joined by ' || '. Required for implied,
             reference (when the name is not on the record's own line), composed, and group/all/creates-records.
    """

    def __init__(self, text, value=None, cases='', loc=None, kind=None, quote=None, scope='record', applies_to=None):
        self.text = text
        self.value = text if value is None else value
        self.cases = set(c for c in re.split(r'[;,\s]+', cases or '') if c)
        self.loc = loc
        self.kind = kind
        self.quote = quote
        self.scope = scope
        self.applies_to = applies_to     # group/all: the records the statement covers, as the document names them
        self.key_copy = False
        self.convention = ''             # why this value rests on a convention, not the document alone (sidecar)

    def copy(self):
        v = V(self.text, self.value, '', self.loc, self.kind, self.quote, self.scope, self.applies_to)
        v.cases = set(self.cases)
        v.convention = self.convention
        return v


def conv(v, reason):
    """Mark a value as resting on a convention (a field choice, an owner choice, a split the document leaves open), so a
    scorer can drop it: conv(lit('Hyderabad Plant 1 (Kelvarpet)'), 'address split: all before city in Line 1')."""
    if not isinstance(v, V):
        v = V(str(v))
    v.convention = reason
    return v


def lit(text, cases='', loc=None, scope='record', quote=None, applies_to=None):
    """Written as is. quote: optional fuller line that holds it (must contain the text)."""
    return V(text, None, cases, loc, 'literal', quote, scope, applies_to)


def norm(text, value, cases='', loc=None, scope='record', quote=None, applies_to=None):
    """Converted: 'half past eight' -> '08:30', 'forty a week' -> '40', 'yes, from day one' -> 'Y'."""
    return V(text, value, cases, loc, 'normalised', quote or text, scope, applies_to)


def implied(value, quote, cases='', loc=None, scope='record', applies_to=None):
    """The quoted line(s) leave no other possibility (country from a full address, status from 'starts on')."""
    return V(quote, value, cases, loc, 'implied', quote, scope, applies_to)


def ref(text, value=None, cases='', loc=None, scope='record', quote=None, applies_to=None):
    """Names or codes another task's record (an LDG name, a set code, a legal employer)."""
    return V(text, value, cases, loc, 'reference', quote or text, scope, applies_to)


def group(value, quote, kind='literal', cases='', loc=None, scope='group', applies_to=None):
    """Stated once for a set ('each company...', 'all three divisions...'). kind: how the value is stated."""
    return V(quote, value, cases, loc, kind, quote, scope, applies_to)


def rule(value, quote, kind='composed', cases='', loc=None, scope='creates-records', applies_to=None):
    """A value of a record or structure created by a stated rule ('a department per site under each company')."""
    return V(quote, value, cases, loc, kind, quote, scope, applies_to)


# --------------------------------------------------------------------------- ground truth
class Record:
    def __init__(self, gt, task, key):
        self.gt, self.task, self.key = gt, task, key
        self.files = OrderedDict()   # file_id -> [row dict sf -> V]

    def row(self, file_id, fields, loc=None, cases='', ctx=None, convention=None):
        tdef = self.gt.cat.tasks[self.task]
        if file_id not in tdef['files']:
            raise KeyError('%s: no file %r' % (self.task, file_id))
        fdef = tdef['files'][file_id]
        row = OrderedDict()
        for sf, v in fields.items():
            if v is None or v == '':
                continue
            if not isinstance(v, V):
                v = V(str(v))
            if sf not in fdef['fields']:
                raise KeyError('%s/%s: no field %r' % (self.task, file_id, sf))
            if v.loc is None:
                v.loc = loc
            if ctx and not getattr(v, 'ctx', None):
                v.ctx = ctx
            v.cases |= set(c for c in re.split(r'[;,\s]+', cases or '') if c)
            if convention and not v.convention:
                v.convention = convention
            row[sf] = v
        rows = self.files.setdefault(file_id, [])
        if not fdef['multi'] and rows:
            old = rows[0]
            for sf, v in row.items():
                if sf in old and old[sf].value != v.value:
                    raise ValueError('%s %s/%s single-line conflict on %s: %r vs %r' % (
                        self.task, self.key, file_id, sf, old[sf].value, v.value))
                if sf not in old:
                    old[sf] = v
            return old
        rows.append(row)
        return row


class GT:
    """Ground truth of one document for one module. A cross-module document has one GT per module."""

    def __init__(self, doc_file, module, kind, fmt, purpose):
        self.doc_file = doc_file
        self.module = module
        self.cat = catalog(module)
        self.kind, self.fmt, self.purpose = kind, fmt, purpose
        self.records = OrderedDict()
        self.negs = []
        self.defects = []
        self.questions = []      # catalog-completeness questions (required single-option fields not stated)
        self.lookalikes = {}     # task -> (lookalike task, deciding quote or '', basis 'document'|'convention')

    def rec(self, task, key):
        if task not in self.cat.tasks:
            raise KeyError(task)
        k = (task, key)
        if k not in self.records:
            self.records[k] = Record(self, task, key)
        return self.records[k]

    def lookalike(self, task, other, quote=None, loc=None):
        """Declare that values filed under `task` were decided against the look-alike `other`. quote: the document's
        deciding statement ('classic checklist templates only'); without one the owner is a convention."""
        if task not in self.cat.tasks or other not in self.cat.tasks:
            raise KeyError((task, other))
        self.lookalikes[task] = (other, quote or '', loc or '', 'document' if quote else 'convention')

    TRAP_KINDS = ('superseded', 'open', 'lookalike', 'removed', 'other-record', 'example', 'not-allowed')

    def neg(self, task, key, file_id, sf, wrong, trap_kind, reason, loc, quote, case=''):
        """A must-not-fill value: (task, record, file, field, wrong value) a correct extraction must not produce.
        quote: the document text that states the wrong value (checked to be in the document)."""
        self.cat.field(task, file_id, sf)          # raises if invalid
        if trap_kind not in self.TRAP_KINDS:
            raise ValueError('trap_kind %r not in %s' % (trap_kind, self.TRAP_KINDS))
        if not quote:
            raise ValueError('trap %s/%s.%s needs its quote' % (task, file_id, sf))
        n = OrderedDict(task_id=task, record_key=key, file_id=file_id, system_field=sf,
                        wrong_value=wrong, case=case or trap_kind, trap_kind=trap_kind, reason=reason, location=loc,
                        quote=quote)
        n['_q'] = quote.split(SEP)[0]
        self.negs.append(n)

    def question(self, task, file_id, sf, reason, loc, quote=''):
        """A catalog question, not a GT value: the document states something the field can't hold without an answer from
        the catalog owners (a Date field for a year-less '1 July', a rate rule whose option is unclear)."""
        self.cat.field(task, file_id, sf)
        self.questions.append(OrderedDict(task_id=task, file_id=file_id, system_field=sf, stated_value='',
                                          reason=reason, location=loc, quote=quote))

    def defect(self, task, file_id, sf, stated, reason, loc, quote):
        """A stated value the catalog field cannot hold (37.5 in an Integer field). Kept outside the GT."""
        self.cat.field(task, file_id, sf)
        self.defects.append(OrderedDict(task_id=task, file_id=file_id, system_field=sf, stated_value=stated,
                                        reason=reason, location=loc, quote=quote))

    # ---------------------------------------------------------------- finalise
    def finalize(self, page_of=None):
        """Propagate parent key columns, set kinds and auto case tags, validate formats."""
        for (task, key), r in self.records.items():
            tdef = self.cat.tasks[task]
            # key propagation (repeat parent keys on child rows)
            changed = True
            while changed:
                changed = False
                for fid, rows in r.files.items():
                    fdef = tdef['files'][fid]
                    for row in rows:
                        for sf, x in fdef['fields'].items():
                            if sf in row or not x.get('mappingColumnDetails'):
                                continue
                            for m in x['mappingColumnDetails']:
                                vals = _chain_values(r, tdef, m['fileID'], m['columnName'])
                                distinct = {v.value for v in vals}
                                if len(distinct) == 1:
                                    cp = vals[0].copy()
                                    cp.key_copy = True
                                    row[sf] = cp
                                    changed = True
                                elif len(distinct) > 1:
                                    raise ValueError('%s %s/%s: ambiguous key %s from %s.%s %s' % (
                                        task, key, fid, sf, m['fileID'], m['columnName'], distinct))
            for fid, rows in r.files.items():
                fdef = tdef['files'][fid]
                for row in rows:
                    for sf, v in row.items():
                        x = fdef['fields'][sf]
                        if v.kind is None:
                            v.kind = 'literal' if v.value == v.text else 'normalised'
                        if v.kind not in KINDS:
                            raise ValueError('%s %s/%s.%s: kind %r not in %s' % (task, key, fid, sf, v.kind, KINDS))
                        if v.scope not in SCOPES:
                            raise ValueError('%s %s/%s.%s: scope %r not in %s' % (task, key, fid, sf, v.scope, SCOPES))
                        if v.quote is None:
                            v.quote = v.text
                        if (v.kind in ('implied', 'composed') or v.scope != 'record') and not v.quote:
                            raise ValueError('%s %s/%s.%s: %s/%s value needs the quote it rests on' % (
                                task, key, fid, sf, v.kind, v.scope))
                        if not v.loc:
                            raise ValueError('%s %s/%s.%s has no location' % (task, key, fid, sf))
                        if page_of and '{page}' in v.loc:
                            v.loc = v.loc.replace('{page}', str(page_of(getattr(v, 'ctx', None) or v.quote)))
                        check_format(x, v.value, task, fid, sf)
        if page_of:
            for n in self.negs:
                if '{page}' in n['location']:
                    n['location'] = n['location'].replace('{page}', str(page_of(n['_q']) if '_q' in n else '?'))
        for n in self.negs:
            n.pop('_q', None)

    # ---------------------------------------------------------------- export
    def stem(self):
        """Ground-truth file stem: <document stem>__<module suffix>, one per (document, module)."""
        return os.path.splitext(self.doc_file)[0] + '__' + MODULES[self.module][1]

    def to_json(self):
        cats = OrderedDict()
        for (task, key), r in self.records.items():
            tdef = self.cat.tasks[task]
            c = cats.setdefault(tdef['cat_id'], OrderedDict(CategoryID=tdef['cat_id'],
                                                           CategoryName=tdef['cat_name'], tasks=OrderedDict()))
            t = c['tasks'].setdefault(task, OrderedDict(TaskID=task, TaskName=tdef['name'], records=[]))
            files = OrderedDict()
            for fid in tdef['files']:
                if fid in r.files:
                    files[fid] = [OrderedDict((sf, v.value) for sf, v in row.items()) for row in r.files[fid]]
            t['records'].append(OrderedDict(record_key=key, files=files))
        out = OrderedDict(module=self.module, document=self.doc_file, categories=[])
        for c in cats.values():
            c = OrderedDict(c)
            c['tasks'] = list(c['tasks'].values())
            out['categories'].append(c)
        return out

    def flat(self):
        rows = []
        for (task, key), r in self.records.items():
            for fid, frs in r.files.items():
                for row in frs:
                    for sf, v in row.items():
                        rows.append(OrderedDict(task_id=task, task_name=self.cat.tasks[task]['name'], record_key=key,
                                                file_id=fid, system_field=sf, value=v.value, value_kind=v.kind,
                                                cases=';'.join(sorted(v.cases)), evidence_quote=v.quote,
                                                location=v.loc))
        return rows

    def write(self):
        os.makedirs(GTDIR, exist_ok=True)
        s = os.path.join(GTDIR, self.stem())
        with open(s + '.json', 'w', encoding='utf-8') as f:
            json.dump(self.to_json(), f, indent=1, ensure_ascii=False)
        fl = self.flat()
        with open(s + '_flat.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(fl[0].keys()))
            w.writeheader()
            w.writerows(fl)
        with open(s + '_negatives.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['task_id', 'record_key', 'file_id', 'system_field', 'wrong_value',
                                              'case', 'trap_kind', 'reason', 'location', 'quote'])
            w.writeheader()
            w.writerows(self.negs)
        self._single_option_defects()
        sc = self.sidecar()
        with open(s + '_sidecar.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(sc[0].keys()))
            w.writeheader()
            w.writerows(sc)
        with open(s + '_catalog_defects.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['task_id', 'file_id', 'system_field', 'stated_value', 'reason',
                                              'location', 'quote'])
            w.writeheader()
            w.writerows(self.defects)
        with open(s + '_catalog_questions.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['task_id', 'file_id', 'system_field', 'stated_value', 'reason',
                                              'location', 'quote'])
            w.writeheader()
            w.writerows(self.questions)
        return len(fl), len(self.negs)

    def _single_option_defects(self):
        """Reviewer ruling (24 Nov): a REQUIRED static dropdown with exactly one catalog option that the document does not
        state is not a GT value (the list may be partial). List each such slot once, for the catalog owners to answer
        'is this option list complete?'. Mechanical, from the catalog."""
        if getattr(self, '_single_done', False):
            return
        self._single_done = True
        seen = OrderedDict()
        for (task, key), r in self.records.items():
            tdef = self.cat.tasks[task]
            for fid, rows in r.files.items():
                for sf, x in tdef['files'][fid]['fields'].items():
                    if str(x.get('required')).lower() != 'true' or not is_static_dd(x) or len(x['options']) != 1:
                        continue
                    n = sum(1 for row in rows if sf not in row)
                    if n:
                        seen[(task, fid, sf)] = seen.get((task, fid, sf), 0) + n
        for (task, fid, sf), n in seen.items():
            self.questions.append(OrderedDict(
                task_id=task, file_id=fid, system_field=sf, stated_value='',
                reason='required field with a single catalog option (%r), not stated in the document: is the option '
                       'list complete? (catalog_determined; not a GT value)' % self.cat.field(task, fid, sf)['options'][0],
                location='%d rows' % n, quote=''))

    def sidecar(self):
        """One row per GT value and per trap: kind, scope, quote, location, key copy, look-alike owner."""
        out = []
        for (task, key), r in self.records.items():
            la = self.lookalikes.get(task)
            for fid, frs in r.files.items():
                fdef = self.cat.tasks[task]['files'][fid]
                for i, row in enumerate(frs, 1):
                    for sf, v in row.items():
                        # link field (convention C1): catalog mappingColumnDetails tie it to a section of this task
                        link = bool(fdef['fields'][sf].get('mappingColumnDetails'))
                        out.append(OrderedDict(
                            row_type='value', task_id=task, record_key=key, section=fid, row_no=i, field=sf,
                            value=v.value, value_kind=v.kind, scope=v.scope, applies_to=v.applies_to or '',
                            evidence_quote=v.quote, location=v.loc,
                            value_in_quote='Y' if _in(v.value, v.quote) else 'N',
                            key_copy='Y' if (v.key_copy or link) else 'N',
                            owner_task=task if la else '', lookalike_task=la[0] if la else '',
                            owner_basis=la[3] if la else '', deciding_quote=la[1] if la else '',
                            convention=v.convention or ('owner: look-alike decided by convention'
                                                        if la and la[3] == 'convention' else ''),
                            rag_has_support='-', trap='N', trap_kind='', trap_reason=''))
        for n in self.negs:
            la = self.lookalikes.get(n['task_id'])
            out.append(OrderedDict(
                row_type='trap', task_id=n['task_id'], record_key=n['record_key'], section=n['file_id'], row_no='',
                field=n['system_field'], value=n['wrong_value'], value_kind='', scope='', applies_to='',
                evidence_quote=n['quote'], location=n['location'],
                value_in_quote='Y' if _in(n['wrong_value'], n['quote']) else 'N', key_copy='N',
                owner_task='', lookalike_task=la[0] if la else '', owner_basis='', deciding_quote='', convention='',
                rag_has_support='-', trap='Y', trap_kind=n['trap_kind'], trap_reason=n['reason']))
        return out


def _in(value, quote):
    return re.sub(r'\s+', ' ', str(value)).strip().lower() in re.sub(r'\s+', ' ', quote or '').lower()


def _chain_values(r, tdef, fid, col, depth=0):
    """Values of column `col` in file `fid` of record r. If that file has no rows (an empty middle file of a catalog
    link chain, e.g. Work Terms -> Funding Positions -> Budget Details -> header), follow that column's own
    mappingColumnDetails upwards until a file with rows holds it."""
    rows = r.files.get(fid, [])
    vals = [sr[col] for sr in rows if col in sr]
    if vals or depth > 8 or fid not in tdef['files']:
        return vals
    x = tdef['files'][fid]['fields'].get(col)
    out = []
    for m in (x or {}).get('mappingColumnDetails') or []:
        out += _chain_values(r, tdef, m['fileID'], m['columnName'], depth + 1)
    return out


def check_format(x, value, task, fid, sf):
    t = ftype(x)
    pat = {'date': r'^\d{4}-\d{2}-\d{2}$', 'datetime': r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$',
           'time': r'^\d{2}:\d{2}$', 'integer': r'^-?\d+$', 'decimal': r'^-?\d+(\.\d*[1-9])?$'}.get(t)
    if pat and not re.match(pat, value):
        raise ValueError('%s/%s.%s (%s) bad value %r' % (task, fid, sf, t, value))
    if is_static_dd(x) and value not in x['options']:
        raise ValueError('%s/%s.%s value %r not in options %s' % (task, fid, sf, value, x['options'][:12]))
    if not isinstance(value, str):
        raise ValueError('non-string value %r' % value)
