"""
Live SolidWorks test harness.

These tests drive a real, already-running SolidWorks through the same automation class the MCP
server uses, build scratch parts, and check measured results (volume, mass, bounding box, feature
and hole counts, sketch status, drawing views) against hand calculations.

Safety rules built in:
  * SolidWorks must already be running; the tests never launch it.
  * Every document open when the session starts is recorded with its "modified" flag. The tests
    never activate, save or close those documents, and the session fails loudly if any of them
    was closed or became modified while the tests ran.
  * Before each call that works on "the active document", the harness checks the active document
    is one this test created. If it isn't, the call is refused.
  * Cleanup closes (without saving) only documents that were not open at the start AND are either
    unsaved or saved under this run's output folder.

  * SolidWorks does not give back the memory of closed documents, so a long run keeps growing it.
    Before each test the harness reads SolidWorks' private memory and stops the run (pytest.exit)
    once it passes SW_TEST_MAX_MEM_GB (default 10). Restart SolidWorks and rerun the rest.
  * At the end, scratch documents a test left open (still untitled, or saved under test_output)
    are closed too, and any other leftover document is reported, not touched.

Run:  python -m pytest tests/live -v           (needs SolidWorks open)
      python -m pytest tests/live -v -k block   (a subset)
"""

import inspect
import math
import os
import shutil
import sys
import time
import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import pythoncom
    import win32com.client
except ImportError:  # not Windows / no pywin32
    pythoncom = None

SW_PART, SW_ASM, SW_DRW = 1, 2, 3


def _val(obj, name):
    """SolidWorks 2026 exposes many members as properties; others are methods."""
    v = getattr(obj, name)
    return v() if inspect.ismethod(v) else v


def _open_docs(app):
    docs, d = [], _val(app, "GetFirstDocument")
    while d is not None:
        try:
            docs.append(d)
        except Exception:
            pass
        d = _val(d, "GetNext")
    return docs


def _key(doc):
    """Stable identity for an open document: its path, or its title when never saved."""
    p = _val(doc, "GetPathName") or ""
    return p.lower() if p else "title:" + _val(doc, "GetTitle")


def _is_dirty(doc):
    try:
        return bool(_val(doc, "GetSaveFlag"))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# session fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def out_dir():
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    d = ROOT / "test_output" / "live" / stamp
    d.mkdir(parents=True, exist_ok=True)
    return d


@pytest.fixture(scope="session")
def automation():
    if pythoncom is None:
        pytest.skip("pywin32 not available")
    try:
        win32com.client.GetActiveObject("SldWorks.Application")
    except Exception:
        pytest.skip("SolidWorks is not running (live tests never start it)")
    from solidworks_mcp.automation import SolidWorksAutomation
    a = SolidWorksAutomation()
    r = a.connect()
    assert r["success"], r
    assert not r.get("data", {}).get("launched"), "connect() launched SolidWorks; refusing to run"
    return a


@pytest.fixture(scope="session")
def baseline(automation):
    """Documents the user had open before the tests started, with their modified flags."""
    app = automation.app
    base = {}
    for d in _open_docs(app):
        base[_key(d)] = {"title": _val(d, "GetTitle"), "dirty": _is_dirty(d)}
    active = app.ActiveDoc
    active_title = _val(active, "GetTitle") if active is not None else None
    yield base
    # ---- end of session: close scratch leftovers (a test that failed or was stopped half way) ----
    out_prefix = str(Path(__file__).resolve().parents[2] / "test_output").lower()
    leftovers = []
    for d in _open_docs(app):
        if _key(d) in base:
            continue
        path = (_val(d, "GetPathName") or "").lower()
        title = _val(d, "GetTitle")
        if path.startswith(out_prefix):
            try:
                app.CloseDoc(title)
            except Exception:
                leftovers.append(title)
        else:
            leftovers.append(title)        # untitled or saved elsewhere: may be the user's, leave it
    if leftovers:
        print(f"\nDocuments opened during the run and left open (not closed by the harness): {leftovers}")
    # ---- prove the user's documents were left alone ----
    now = {_key(d): d for d in _open_docs(app)}
    problems = []
    for k, info in base.items():
        if k not in now:
            problems.append(f"user document closed: {info['title']}")
        elif info["dirty"] is False and _is_dirty(now[k]):
            problems.append(f"user document became modified: {info['title']}")
    if active_title:  # put the user's window back in front
        try:
            app.ActivateDoc3(active_title, False, 0, win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0))
        except Exception:
            pass
    assert not problems, "; ".join(problems)


# ---------------------------------------------------------------------------
# per-test scratch context
# ---------------------------------------------------------------------------

class Scratch:
    """Helper given to each test. All model work goes through .do() so the active-document
    guard runs before every call."""

    def __init__(self, automation, baseline, out_dir, name):
        self.a = automation
        self.app = automation.app
        self.baseline = baseline
        self.out = out_dir
        self.name = name
        self.created = set()   # titles of documents this test created or opened

    # -- documents -------------------------------------------------------
    def _note_new_docs(self):
        for d in _open_docs(self.app):
            if _key(d) not in self.baseline:
                self.created.add(_val(d, "GetTitle"))

    def new_part(self):
        before = {_key(d) for d in _open_docs(self.app)}
        r = self.a.create_new_part()
        assert r["success"], r
        doc = self.app.ActiveDoc
        assert doc is not None and _key(doc) not in before, "new part did not become active"
        title = _val(doc, "GetTitle")
        self.created.add(title)
        return title

    def new_assembly(self):
        before = {_key(d) for d in _open_docs(self.app)}
        r = self.a.create_new_assembly()
        assert r["success"], r
        doc = self.app.ActiveDoc
        assert doc is not None and _key(doc) not in before
        title = _val(doc, "GetTitle")
        self.created.add(title)
        return title

    def open_copy(self, src):
        """Copy a reference file into the test output folder and open the copy (never the original)."""
        import shutil
        dst = self.path(Path(src).name)
        shutil.copyfile(src, dst)
        r = self.a.open_document(dst)
        assert r.get("success"), r
        self._note_new_docs()
        doc = self.app.ActiveDoc
        assert doc is not None and _val(doc, "GetPathName").lower() == dst.lower(), "copy did not open"
        return dst

    def path(self, filename):
        return str(self.out / f"{self.name}_{filename}")

    def save_as(self, filename):
        p = self.path(filename)
        r = self.do("save_document", p)
        self._note_new_docs()
        return p

    def activate(self, title):
        assert title in self.created, f"refusing to activate a document the test didn't create: {title}"
        errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        self.app.ActivateDoc3(title, False, 0, errs)
        assert self.active_title() == title

    def active_title(self):
        d = self.app.ActiveDoc
        return _val(d, "GetTitle") if d is not None else None

    @property
    def doc(self):
        self._guard()
        return self.app.ActiveDoc

    def _guard(self):
        d = self.app.ActiveDoc
        assert d is not None, "no active document"
        assert _key(d) not in self.baseline and _val(d, "GetTitle") in self.created, (
            f"SAFETY: active document '{_val(d, 'GetTitle')}' was not created by this test; call refused")

    # -- calls -----------------------------------------------------------
    def do(self, method, *args, expect=True, **kwargs):
        """Call an automation method on the active scratch document and check success."""
        self._guard()
        r = getattr(self.a, method)(*args, **kwargs)
        self._note_new_docs()
        if expect:
            assert r.get("success"), f"{method} failed: {r.get('message')}"
        return r

    def data(self, method, *args, **kwargs):
        return self.do(method, *args, **kwargs).get("data", {})

    # -- measurements ----------------------------------------------------
    def mass(self):
        return self.data("get_mass_properties", unit="mm")

    def volume(self):
        return self.mass()["volume"]

    def features(self, type_name=None):
        doc = self.doc
        out, f = [], _val(doc, "FirstFeature")
        while f is not None:
            t = _val(f, "GetTypeName2")
            if type_name is None or t == type_name:
                out.append((f.Name, t))
            f = _val(f, "GetNextFeature")
        return out

    def last(self, prefix):
        """Name of the newest feature whose name starts with prefix (e.g. 'Cut-Extrude')."""
        names = [n for n, _ in self.features() if n.startswith(prefix)]
        assert names, f"no feature named {prefix}*"
        return names[-1]

    def rebuild_errors(self):
        """Features whose rebuild reports an error."""
        bad = []
        doc = self.doc
        f = _val(doc, "FirstFeature")
        while f is not None:
            try:
                code = f.GetErrorCode2(win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False))
                if code:
                    bad.append((f.Name, code))
            except Exception:
                pass
            f = _val(f, "GetNextFeature")
        return bad

    # -- cleanup ---------------------------------------------------------
    def close_all_created(self):
        out_prefix = str(self.out).lower()
        docs = [d for d in _open_docs(self.app) if _key(d) not in self.baseline]
        # drawings first, then assemblies, then parts (references close cleanly)
        docs.sort(key=lambda d: {SW_DRW: 0, SW_ASM: 1}.get(_val(d, "GetType"), 2))
        for d in docs:
            title = _val(d, "GetTitle")
            p = (_val(d, "GetPathName") or "").lower()
            if title not in self.created:
                continue
            if p and not p.startswith(out_prefix):
                continue  # saved somewhere else: not ours to close
            try:
                self.app.CloseDoc(title)
            except Exception:
                pass


def _sw_private_gb():
    try:
        import psutil
    except ImportError:
        return None
    gb = [p.memory_info().private / 2 ** 30 for p in psutil.process_iter(["name"])
          if (p.info["name"] or "").lower() == "sldworks.exe"]
    return max(gb) if gb else None


@pytest.fixture(autouse=True)
def _memory_guard(request):
    """Stop the run before SolidWorks eats the machine's memory (it keeps closed documents' memory)."""
    limit = float(os.environ.get("SW_TEST_MAX_MEM_GB", "10"))
    gb = _sw_private_gb()
    if gb is not None and gb > limit:
        pytest.exit(f"SolidWorks is using {gb:.1f} GB (limit {limit:g} GB, SW_TEST_MAX_MEM_GB). Restart "
                    f"SolidWorks, then rerun from {request.node.nodeid}", returncode=3)
    yield


def approx(value, expected, rel=1e-4, abs_=1e-3):
    return math.isclose(value, expected, rel_tol=rel, abs_tol=abs_)


@pytest.fixture
def scratch(request, automation, baseline, out_dir):
    s = Scratch(automation, baseline, out_dir, request.node.name.replace("[", "_").replace("]", ""))
    yield s
    s.close_all_created()
