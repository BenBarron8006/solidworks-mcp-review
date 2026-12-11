"""
Tool groups and descriptions (solidworks_mcp/tool_catalog.py).

Every listed tool belongs to exactly one group, its description starts with the group tag, the
catalog names no tool that does not exist, and arguments that take a unit say so.
"""

import asyncio
import re

import solidworks_mcp.server as server
from solidworks_mcp import tool_catalog as cat

TOOLS = asyncio.run(server.list_tools())
NAMES = {t.name for t in TOOLS}
TAG = re.compile(r"^\[([A-Za-z ]+)\] \S")


def test_every_tool_has_a_group():
    missing = sorted(NAMES - set(cat.TOOL_GROUP))
    assert not missing, f"tools with no group in tool_catalog.GROUPS: {missing}"


def test_no_tool_in_two_groups():
    seen, dupes = set(), []
    for names in cat.GROUPS.values():
        for n in names:
            if n in seen:
                dupes.append(n)
            seen.add(n)
    assert not dupes, dupes


def test_catalog_names_are_real_tools():
    stale = sorted((set(cat.TOOL_GROUP) | set(cat.DESCRIPTIONS) | cat.KEEP_TEXT) - NAMES)
    assert not stale, f"catalog entries for tools that do not exist: {stale}"


def test_descriptions_start_with_their_group_tag():
    bad = []
    for t in TOOLS:
        m = TAG.match(t.description or "")
        if not m or m.group(1) != cat.TOOL_GROUP[t.name]:
            bad.append(f"{t.name}: {t.description[:60]!r}")
    assert not bad, "\n".join(bad)


def test_descriptions_are_useful_length():
    short = [t.name for t in TOOLS if len(t.description) < 45]
    assert not short, f"descriptions too short to use well: {short}"
    long_ = [t.name for t in TOOLS if len(t.description) > 1500]
    assert not long_, f"descriptions too long: {long_}"


def test_tag_applied_once():
    assert all(t.description.count("[") >= 1 for t in TOOLS)
    again = cat.apply_catalog(TOOLS)
    assert [t.description for t in again] == [t.description for t in TOOLS]


def test_every_argument_is_described():
    bad = [f"{t.name}.{k}" for t in TOOLS if t.name not in cat.KEEP_TEXT
           for k, p in t.inputSchema.get("properties", {}).items()
           if not (p.get("description") or "").strip() and "enum" not in p]
    assert not bad, f"arguments with no description: {bad}"


def test_tool_props_name_real_arguments():
    raw = {t.name: t for t in TOOLS}
    bad = [f"{n}.{k}" for n, props in cat.TOOL_PROPS.items() for k in props
           if n not in raw or k not in raw[n].inputSchema.get("properties", {})]
    assert not bad, bad


def test_unit_arguments_are_described():
    bad = [t.name for t in TOOLS
           if "unit" in t.inputSchema.get("properties", {})
           and not t.inputSchema["properties"]["unit"].get("description")]
    assert not bad, bad


def test_keep_text_tools_only_get_the_tag():
    """check_drawing / fix_drawing text is owned by the drawing-check work; only tag it."""
    raw = {t.name: t for t in asyncio.run(_raw_tools())}
    for t in TOOLS:
        if t.name in cat.KEEP_TEXT:
            assert t.description == f"[{cat.TOOL_GROUP[t.name]}] {raw[t.name].description.strip()}"
            assert t.inputSchema == raw[t.name].inputSchema


def test_existing_argument_descriptions_are_kept():
    raw = {t.name: t for t in asyncio.run(_raw_tools())}
    changed = []
    for t in TOOLS:
        for k, p in raw[t.name].inputSchema.get("properties", {}).items():
            if k == "unit" and p.get("description", "") in cat._GENERIC_UNIT_TEXT:
                continue
            if p.get("description") and t.inputSchema["properties"][k]["description"] != p["description"]:
                changed.append(f"{t.name}.{k}")
    assert not changed, changed


def test_schemas_unchanged_apart_from_descriptions():
    """The catalog must not change types, defaults or required lists the dispatcher relies on."""
    raw = {t.name: t for t in asyncio.run(_raw_tools())}

    def strip(schema):
        s = {k: v for k, v in schema.items() if k != "properties"}
        s["properties"] = {k: {kk: vv for kk, vv in p.items() if kk != "description"}
                           for k, p in schema.get("properties", {}).items()}
        return s
    for t in TOOLS:
        assert strip(t.inputSchema) == strip(raw[t.name].inputSchema), t.name


async def _raw_tools():
    """list_tools() without the catalog applied."""
    orig = server.apply_catalog
    server.apply_catalog = lambda tools: list(tools)
    try:
        return await server.list_tools()
    finally:
        server.apply_catalog = orig
