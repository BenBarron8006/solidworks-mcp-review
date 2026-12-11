"""Live checks listed with PR 10 (document guard hardening) that the safety review file doesn't cover:
COM handle identity, Save As / save in place / close through the server, and check_drawing's
final / checks_skipped report."""
import os

import pytest

from test_basic_features import make_block
from test_safety_review import _call, _ok, _server, _active_title

pytestmark = pytest.mark.live


def test_two_handles_to_one_document_compare_equal(scratch):
    """The guard tracks document instances with ==: pywin32 must compare wrappers by identity."""
    from solidworks_mcp.docguard import same_instance
    s = scratch
    make_block(s, 30, 20, 5)
    a = s.app.ActiveDoc
    b = s.app.ActiveDoc
    d, first = s.app.GetFirstDocument, None
    while d is not None:
        if d.GetTitle == a.GetTitle:
            first = d
        d = d.GetNext
    assert same_instance(a, b) and same_instance(a, first)
    make_block(s, 20, 20, 5)
    assert not same_instance(a, s.app.ActiveDoc)


def test_save_as_then_save_in_place_then_close(scratch):
    s = scratch
    srv = _server()
    _call(srv, "list_open_documents")
    assert _ok(_call(srv, "create_new_part"))
    title0 = _active_title(s)
    s.created.add(title0)
    path = s.path("pr10_saved.SLDPRT")
    r = _call(srv, "save_document", filepath=path)
    assert _ok(r) and os.path.exists(path), r
    t1 = os.path.getmtime(path)
    s.created.add(_active_title(s))
    r = _call(srv, "save_document")
    assert _ok(r), r
    assert os.path.getmtime(path) >= t1
    title = _active_title(s)
    assert _ok(_call(srv, "close_document")), title
    d, open_ = s.app.GetFirstDocument, []
    while d is not None:
        open_.append(d.GetTitle)
        d = d.GetNext
    assert title not in open_


def test_check_drawing_reports_final_and_skipped(scratch):
    s = scratch
    make_block(s, 60, 40, 8)
    part = s.save_as("pr10_chk.SLDPRT")
    r = s.a.create_detailed_drawing(part, check=False)
    assert r.get("success"), r
    s._note_new_docs()
    d = s.data("check_drawing", final=True)
    assert d.get("final") is True and isinstance(d.get("checks_skipped"), list), d.keys()
    d = s.data("check_drawing")
    assert d.get("final") is False, d.get("final")
