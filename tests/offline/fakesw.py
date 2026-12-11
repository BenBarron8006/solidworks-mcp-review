"""
A recording fake of the SolidWorks COM surface the document guard cares about. No SolidWorks.

Every attempt to close, quit, save, Save As or export is appended to ``app.attempts`` *before*
the fake decides what to do with it, with the target instance and destination:

    {"op": "close" | "quit" | "close_all" | "exit" | "save" | "save_as" | "save_as_copy",
     "doc": <FakeDoc or None>, "title": str, "dest": str or None}

so a test can assert that no forbidden attempt was made, even one the fake would have rejected
(set ``app.reject_user_ops`` to make the fake refuse operations on documents marked ``user=True``).
"""

import os
from pathlib import Path


class Var:
    """Stand-in for win32com.client.VARIANT byref ints / null dispatch."""

    def __init__(self, *a):
        self.value = 0


class FakeExtension:
    def __init__(self, doc):
        self.doc = doc

    def SaveAs(self, path, version, options, export_data, errors, warnings):
        copy = bool(options & 2)
        return self.doc.app._write(self.doc, path, "save_as_copy" if copy else "save_as", errors)

    def SaveAs2(self, path, version, options, export_data, ext, copy, errors, warnings):
        return self.SaveAs(path, version, options | (2 if copy else 0), export_data, errors, warnings)


class FakeView:
    def __init__(self, referenced, name="Drawing View1"):
        self.ReferencedDocument = referenced
        self.Name = name
        self.GetNextView = None


class FakeSheetView:
    def __init__(self, first):
        self.GetNextView = first


class FakeDoc:
    def __init__(self, app, title, path="", dtype=1, user=False):
        self.app, self.title, self.path, self.dtype, self.user = app, title, path, dtype, user
        self.Extension = FakeExtension(self)
        self.views = []

    def __repr__(self):
        return f"<FakeDoc {self.title}{' (user)' if self.user else ''}>"

    @property
    def GetTitle(self):
        return self.title

    @property
    def GetPathName(self):
        return self.path

    @property
    def GetType(self):
        return self.dtype

    @property
    def GetNext(self):
        docs = self.app.docs
        i = docs.index(self)
        return docs[i + 1] if i + 1 < len(docs) else None

    @property
    def GetFirstView(self):
        first = None
        for v in reversed(self.views):
            v.GetNextView = first
            first = v
        return FakeSheetView(first)

    def SaveAs(self, path):
        return self.app._write(self, path, "save_as", None)

    def Save3(self, options, errs, warns):
        a = self.app
        a.attempts.append({"op": "save", "doc": self, "title": self.title, "dest": self.path or None})
        if a.reject_user_ops and self.user:
            return False
        if self.path:
            Path(self.path).write_text("saved by fake")
        return True

    def ShowNamedView2(self, *a):
        pass

    def ViewZoomtofit2(self):
        pass

    def ForceRebuild3(self, *a):
        return True


class FakeApp:
    RevisionNumber = "34.0.0"

    def __init__(self):
        self.docs = []
        self.active = None
        self.attempts = []
        self.new_count = 0
        self.fail_new = False
        self.fail_enumeration = False      # GetFirstDocument raises
        self.fail_lookup = False           # GetOpenDocumentByName raises
        self.reject_user_ops = False

    # ---------------------------------------------------------------- helpers for tests
    def add(self, title, path="", dtype=1, activate=True, user=False):
        d = FakeDoc(self, title, path, dtype, user)
        self.docs.append(d)
        if activate:
            self.active = d
        return d

    def user_doc(self, title, path="", dtype=1, activate=True):
        """A document the *user* has open (the server must never close or save it)."""
        return self.add(title, path, dtype, activate, user=True)

    def forbidden(self, protected_paths=()):
        """Attempts that touched a user document, or wrote over one of protected_paths."""
        prot = {os.path.normcase(os.path.abspath(p)) for p in protected_paths}
        bad = []
        for a in self.attempts:
            if a["op"] in ("close_all", "exit"):
                bad.append(a)
            elif a["doc"] is not None and a["doc"].user and a["op"] != "save_as_copy":
                bad.append(a)
            elif a["dest"] and os.path.normcase(os.path.abspath(a["dest"])) in prot:
                bad.append(a)
        return bad

    def ops(self, *names):
        return [a for a in self.attempts if not names or a["op"] in names]

    def _write(self, doc, path, op, errors):
        self.attempts.append({"op": op, "doc": doc, "title": doc.title, "dest": path})
        if self.reject_user_ops and doc.user and op != "save_as_copy":
            return False
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(f"written by fake from {doc.title}")
        if op == "save_as":
            doc.path = path
            doc.title = os.path.splitext(os.path.basename(path))[0]
        return True

    # ---------------------------------------------------------------- COM surface
    @property
    def ActiveDoc(self):
        return self.active

    @property
    def GetFirstDocument(self):
        if self.fail_enumeration:
            raise RuntimeError("enumeration failed (fake)")
        return self.docs[0] if self.docs else None

    def GetOpenDocumentByName(self, name):
        if self.fail_lookup:
            raise RuntimeError("lookup failed (fake)")
        want = os.path.normcase(os.path.abspath(name)) if os.sep in name or "/" in name else None
        for d in self.docs:
            if want and d.path and os.path.normcase(os.path.abspath(d.path)) == want:
                return d
            if d.title == name:
                return d
        return None

    def NewDocument(self, template, *a):
        if self.fail_new:
            return None
        self.new_count += 1
        return self.add(f"Part{self.new_count}")

    def _close(self, op, title):
        target = next((d for d in self.docs if d.title == title), None)
        self.attempts.append({"op": op, "doc": target, "title": title, "dest": None})
        if target is None or (self.reject_user_ops and target.user):
            return False
        self.docs.remove(target)
        if self.active is target:
            self.active = self.docs[-1] if self.docs else None
        return True

    def CloseDoc(self, title):
        return self._close("close", title)

    def QuitDoc(self, title):
        return self._close("quit", title)

    def CloseAllDocuments(self, include_unsaved):
        self.attempts.append({"op": "close_all", "doc": None, "title": "", "dest": None})
        return False

    def ExitApp(self):
        self.attempts.append({"op": "exit", "doc": None, "title": "", "dest": None})

    def OpenDoc6(self, path, dtype, options, config, errors, warnings):
        # like SolidWorks: an already-open file comes back as the same instance
        for d in self.docs:
            if d.path and os.path.normcase(os.path.abspath(d.path)) == os.path.normcase(os.path.abspath(path)):
                return d
        return self.add(os.path.splitext(os.path.basename(path))[0], path, dtype)

    def ActivateDoc3(self, title, *a):
        for d in self.docs:
            if d.title == title:
                self.active = d
        return self.active

    def GetUserPreferenceStringValue(self, *a):
        return ""
