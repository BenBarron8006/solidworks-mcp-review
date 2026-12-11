"""Live checks from the 2026-12-10 code review (reviews/code-review-2026-12-10.md).

Server-level checks go through solidworks_mcp.server.call_tool, as Claude's calls do. A stand-in
for one of the user's own documents is a part this test makes with a raw NewDocument call, which
the guard never registered (ownership is registered only at the server's own create/open sites);
it is still a scratch part of this test and the harness closes it.
"""
import asyncio
import json
import os
import time

import pytest

from test_basic_features import make_block

pytestmark = pytest.mark.live


def _server():
    import solidworks_mcp.server as srv
    from solidworks_mcp.docguard import DocGuard
    srv.sw_automation._sw_app = None
    srv.sw_automation._connected = False
    srv.doc_guard = DocGuard()                       # a fresh server run
    srv.sw_automation._doc_guard = srv.doc_guard
    return srv


def _call(srv, name, **args):
    out = asyncio.run(srv.call_tool(name, args))
    text = out[0].text
    try:
        return json.loads(text)
    except Exception:
        return {"text": text, "success": "success" in text.lower() and "fail" not in text.lower()[:40]}


def _ok(r):
    if "success" in r:
        return bool(r["success"])
    return "refus" not in json.dumps(r).lower()


def _active_title(s):
    d = s.app.ActiveDoc
    return d.GetTitle if d is not None else None


def test_guard_close_rules(scratch):
    s = scratch
    srv = _server()
    # 1. enumeration sees every open document
    keys = srv.sw_automation._open_doc_keys(s.app)
    assert keys is not None and len(keys) >= s.app.GetDocumentCount - 1

    # a part made by the server can be closed
    r = _call(srv, "create_new_part")
    title = _active_title(s)
    s.created.add(title)
    r = _call(srv, "close_document")
    assert _ok(r), r
    assert title not in [d.GetTitle for d in s.a._open_docs(s.app)]

    # a document the server did not create or open (made here with a raw NewDocument, as the
    # user would) is the user's: refused
    tmpl = s.app.GetUserPreferenceStringValue(8)
    raw = s.app.NewDocument(tmpl, 0, 0, 0)
    assert raw is not None
    user_like = raw.GetTitle
    s.created.add(user_like)
    r = _call(srv, "close_document")
    assert not _ok(r) and "Refusing" in json.dumps(r), r
    assert user_like in [d.GetTitle for d in s.a._open_docs(s.app)]

    # 2. after a server restart, the previous run's scratch counts as the user's; there is no force
    # override any more (the harness's own cleanup closes it)
    r = _call(srv, "create_new_part")
    prev = _active_title(s)
    s.created.add(prev)
    srv = _server()
    _call(srv, "list_open_documents")
    assert _active_title(s) == prev
    r = _call(srv, "close_document")
    assert not _ok(r), r
    r = _call(srv, "close_document", force=True)
    assert not _ok(r) and "force" in json.dumps(r), r
    assert prev in [d.GetTitle for d in s.a._open_docs(s.app)]


def test_guard_import_and_drawing_scratch(scratch):
    s = scratch
    srv = _server()
    _call(srv, "list_open_documents")
    make_block(s, 40, 30, 10)
    part = s.save_as("blk.SLDPRT")
    step = s.path("blk.step")
    s.do("export_file", step)
    # a drawing the server made can be closed
    r = _call(srv, "create_detailed_drawing", model_path=part, check=False)
    assert _ok(r), r
    drw = _active_title(s)
    s.created.add(drw)
    assert drw.lower().startswith("draw") or drw.lower().endswith("slddrw"), drw
    assert _ok(_call(srv, "close_document")), drw
    # an imported STEP the server opened can be closed, but not saved in place
    r = _call(srv, "import_step", filepath=step)
    assert _ok(r), r
    imp = _active_title(s)
    s.created.add(imp)
    assert _ok(_call(srv, "close_document")), imp


def test_sketch_reopen_and_save_as(scratch):
    s = scratch
    s.new_part()
    # 3. create_sketch while a sketch is open closes it and opens a new one
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -10, -10, 10, 10)
    s.do("create_sketch", "Top")
    sk = s.doc.SketchManager.ActiveSketch
    assert sk is not None
    feats = s.data("list_features")
    names = json.dumps(feats)
    assert names.count("Sketch") >= 2, names
    s.doc.SketchManager.InsertSketch(True)
    # 4. Save As writes the file
    p = s.path("saveas_check.SLDPRT")
    r = s.do("save_document", p)
    assert os.path.isfile(p), r
    r = s.do("save_document", p, expect=False)            # same file again: saving in place is fine
    assert r.get("success"), r


def test_tube_frame_inch(scratch):
    s = scratch
    s.new_part()
    seg = [[[0, 0, 0], [20, 0, 0]], [[20, 0, 0], [20, 10, 0]]]
    # 8. inch members are inch-sized: 1.5 in round tube, 20 in long
    s.do("create_tube_frame", seg, profile="round", size="1.5 x 0.065", unit="in", new_part=False)
    bb = s.data("get_mass_properties", unit="mm")
    box = bb.get("bounding_box") or bb.get("bbox")
    txt = json.dumps(bb)
    assert box is not None, txt
    lo, hi = (box["min"], box["max"]) if isinstance(box, dict) else (box[:3], box[3:])
    span = max(hi[i] - lo[i] for i in range(3))
    assert 20 * 25.4 - 1 < span < 21.6 * 25.4, (span, txt)    # 20 in member plus the tube radius
    thick = min(hi[i] - lo[i] for i in range(3))
    assert abs(thick - 1.5 * 25.4) < 1.0, (thick, txt)


def test_assembly_drawing_no_overwrite_and_pack(scratch):
    s = scratch
    make_block(s, 40, 20, 10)
    a = s.save_as("A.SLDPRT")
    s.new_assembly()
    s.do("insert_component", a, 0, 0, 0, unit="mm")
    asm = s.save_as("asm.SLDASM")
    first = asm[:-7] + ".SLDDRW"
    with open(first, "wb") as f:
        f.write(b"placeholder: must not be overwritten")
    # 6. an existing <asm>.SLDDRW is kept; the new one is <asm> (2).SLDDRW, with its PDF
    # an explicit save_path onto an existing file is refused
    r = s.do("create_assembly_drawing", asm, balloons=False, pdf=False, save_path=first, expect=False)
    assert not r["success"] and "already exists" in r["message"], r
    r = s.do("create_assembly_drawing", asm, balloons=False, pdf=True)
    with open(first, "rb") as f:
        assert f.read() == b"placeholder: must not be overwritten"
    out = json.dumps(r)
    assert "(2)" in out, out
    second = asm[:-7] + " (2).SLDDRW"
    assert os.path.isfile(second), out
    assert os.path.isfile(asm[:-7] + " (2).PDF") or os.path.isfile(asm[:-7] + " (2).pdf"), out
    s.created.add(s.app.ActiveDoc.GetTitle)
    # 7. pack and go into an empty folder
    s.do("close_document")
    if not (s.app.ActiveDoc and s.app.ActiveDoc.GetPathName.lower().endswith(".sldasm")):
        s.do("open_document", asm)
    dest = s.path("packed")
    os.makedirs(dest, exist_ok=True)
    r = s.data("pack_and_go", dest, prefix="P_")
    files = os.listdir(dest)
    assert any(f.lower().endswith(".sldasm") for f in files) and any(f.lower().endswith(".sldprt") for f in files), files


def test_insert_fasteners(scratch):
    s = scratch
    make_block(s, 60, 40, 10)
    s.do("hole_wizard", "counterbore", "M5", [[-15, 0, 10], [15, 0, 10]], end="through")
    a = s.save_as("plate.SLDPRT")
    s.new_assembly()
    s.do("insert_component", a, 0, 0, 0, unit="mm")
    asm_title = s.app.ActiveDoc.GetTitle
    comp = s.data("list_components")["components"][0]["name"]
    before = {d.GetTitle for d in s.a._open_docs(s.app)}
    # 5. builds and places the screws as before, and leaves the assembly active and open
    r = s.data("insert_fasteners", comp)
    for d in s.a._open_docs(s.app):
        if d.GetTitle not in before:
            s.created.add(d.GetTitle)
    assert s.app.ActiveDoc.GetTitle == asm_title
    comps = s.data("list_components")["components"]
    assert len(comps) >= 3, (r, comps)                 # plate + 2 screws (+ nuts)


def test_guard_overhead(scratch):
    s = scratch
    srv = _server()
    _call(srv, "list_open_documents")
    make_block(s, 20, 20, 5)
    # 9. two enumerations per call stay cheap
    t0 = time.perf_counter()
    for _ in range(20):
        srv._guard_before()
        srv._guard_after("get_document_info")
    per_call = (time.perf_counter() - t0) / 20
    print("guard overhead per call: %.1f ms with %d docs" % (per_call * 1000, s.app.GetDocumentCount))
    assert per_call < 0.25


def _open_titles(s):
    out, d = [], s.app.GetFirstDocument
    while d is not None:
        out.append(d.GetTitle)
        d = d.GetNext
    return out


def test_drawing_without_model_path_keeps_users_part(scratch):
    """PR 10: with no model_path the drawing borrows the active part; the user's part stays open and
    its file is not rewritten."""
    s = scratch
    make_block(s, 50, 30, 8)
    part = s.save_as("users_part.SLDPRT")            # stands in for a part the user had open
    title = _active_title(s)
    mtime = os.path.getmtime(part)
    srv = _server()
    _call(srv, "list_open_documents")                # the guard's first look: the part is foreign
    r = _call(srv, "create_detailed_drawing", check=False)
    assert _ok(r), r
    drw = _active_title(s)
    s.created.add(drw)
    assert title in _open_titles(s), "the user's part was closed"
    assert os.path.getmtime(part) == mtime, "the user's part was saved"
    # the server may close its own drawing, but not the user's part
    assert _ok(_call(srv, "close_document")), drw
    import win32com.client, pythoncom
    s.app.ActivateDoc3(title, False, 0, win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0))
    r = _call(srv, "close_document")
    assert not _ok(r), r
    assert title in _open_titles(s)


def test_capture_view_with_users_document_open(scratch):
    """PR 10: capturing a view of an already-open document leaves it open, active and unsaved."""
    s = scratch
    make_block(s, 40, 40, 10)
    part = s.save_as("users_view.SLDPRT")
    title = _active_title(s)
    mtime = os.path.getmtime(part)
    srv = _server()
    _call(srv, "list_open_documents")
    for args in ({}, {"document": part}, {"document": title, "views": "front,top"}):
        r = _call(srv, "capture_view", **args)
        assert _ok(r), (args, r)
        assert title in _open_titles(s), args
        assert _active_title(s) == title, args
        assert os.path.getmtime(part) == mtime, args
