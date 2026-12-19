"""Tests for ``tests/_fly_blocks.py`` (add-fly-data-inventory, group 7).

Spec requirements: "Generated blocks equal their rendering", "Possible restatements of registry
values are listed for review", and the rendering and "fail no check" scenarios of "Heuristic
checks list items for review and fail nothing".

Every registry entry, manifest and document here is synthetic: the values are ones no source
prints and the units ``furlong`` and ``widget`` are made up. No test asserts that the committed
documents give no review item.
"""

from __future__ import annotations

import copy
import json
import shutil

import _fly_blocks as fb
import pytest

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import registry as reg
from mosquito_cfd.fly import sources
from mosquito_cfd.fly.registry import DocumentStatement, FieldUnit, FlyValue

NBSP = " "
THIN = " "
MINUS = "−"

# What the fixed prose of each page must state, as it is written there.
DATA_PAGE_STATEMENTS = (
    "This page describes what the downloaded files contain, not what papers say.",
    "A listed name, shape, dtype or stated unit may be relied on only for the file with the "
    "listed SHA-256.",
    "Anything not listed may not be relied on. That includes array contents, frames, sign "
    "conventions, sampling, the time axis and units not stated in the file.",
    'An empty units cell means "not stated in the file". It never means dimensionless or SI.',
    "Statistics are over finite values, with NaN and infinity counted apart. A sentinel value "
    "in integer data is not detected.",
    "An `unresolved` finding means the inventory cannot answer it, not that the answer is no.",
    "A quote from a PDF is checked only by its second read. Quotes from text files and code "
    "are also checked against the file.",
    "The data itself is not in the repository.",
    "The other members are listed only in the committed JSON",
)
VALUES_PAGE_STATEMENTS = (
    "Each number has one home, here.",
    "A value is shown as the source prints it and in the printed unit. It is not converted to "
    "SI. It is not carried across species or from robot to animal.",
    "`secondary` means the value was seen only in a source quoting another. It is not to be "
    "cited as primary.",
    "A second read is an independent re-read of the locator. It shows the number was "
    "transcribed correctly, not that it suits a given use.",
    "`None` means the source does not print the value.",
    "Robot and model entries are not animal measurements.",
    "The review block lists what three heuristic checks found, for a person to read",
    "An item there is neither an error nor cleared, and no test fails on it.",
    "A person reads the items and decides.",
    "The checks can miss cases, such as a value in another unit or a unit not directly after "
    "its number.",
    "How loaded arrays' units and signs are confirmed is on [loader checks](loader-checks.md).",
)
CHECKS_PAGE_STATEMENTS = (
    "A check is listed here only after it has run on the data.",
    "A convention check is not independent validation.",
    "A committed `fail` is a recorded fact about the data, not an error to fix.",
    "A `report` never settles a unit.",
    "Every number on this page comes from `examples/fly_data/checks.json`.",
    "python -I -m mosquito_cfd.fly.checks --write",
    "python tests/_fly_blocks.py",
    "## What this page may be relied on for",
)
DATA_PAGE_CHECKS_LINE = (
    "Conventions the loaders confirm are on [loader checks](loader-checks.md); until a check "
    "passes they may not be relied on."
)


@pytest.fixture(autouse=True)
def made_up_vocabulary(monkeypatch):
    """Add made-up units and quantities, so no test value can be mistaken for a real one."""
    for spelling in ("furlong", "widget"):
        dimension = "length" if spelling == "furlong" else "mass"
        monkeypatch.setitem(reg.UNIT_ALIASES, spelling, reg.Unit(spelling, dimension))
    quantities = {
        "made_up_length": reg.Quantity("length", ("span",)),
        "made_up_mass": reg.Quantity("mass", ("heft",)),
        "made_up_time": reg.Quantity("time", ("step_dt",)),
        "made_up_rate": reg.Quantity("1/time", ("rate",)),
        "made_up_count": reg.Quantity("dimensionless", ("runs",)),
    }
    for name, quantity in quantities.items():
        monkeypatch.setitem(reg.QUANTITIES, name, quantity)


def _value(name: str = "demo_value", **changes) -> FlyValue:
    base = {
        "name": name,
        "quantity": "made_up_length",
        "value": -0.7525,
        "unit": "furlong",
        "subject": "animal",
        "species": "D. hydei",
        "condition": "morphology",
        "source_id": "demo_paper",
        "locator": "Table 2, row 3, column 4",
        "quote": "length -0.7525 furlong",
        "file": "main.pdf",
    }
    base.update(changes)
    if base.get("unit_basis", "printed") != "printed":
        base.setdefault("unit_file", "main.pdf")
    if "quote" not in changes and base["value"] is not None:
        text = repr(base["value"])
        if base.get("value_high") is not None:
            text += f" to {base['value_high']!r}"
        if base.get("spread") is not None:
            text += f" ± {base['spread']!r}"
        printed = base.get("unit_basis", "printed") == "printed"
        base["quote"] = f"{text} {base['unit']}" if printed and base["unit"] else text
    return FlyValue(**base)


def _rate(name: str = "demo_rate", **changes) -> FlyValue:
    base = {
        "quantity": "made_up_rate",
        "value": -317.25,
        "unit": "Hz",
        "convention": "cycles per second",
        "condition": "hovering",
    }
    base.update(changes)
    return _value(name, **base)


def _count(name: str = "demo_count", **changes) -> FlyValue:
    base = {
        "quantity": "made_up_count",
        "value": 7919,
        "unit": "",
        "quote": "7919 runs",
        "subject": "dataset",
        "species": "not applicable",
        "condition": "dataset description",
    }
    base.update(changes)
    return _value(name, **base)


def _implied(name: str = "demo_step", **changes) -> FlyValue:
    base = {
        "quantity": "made_up_time",
        "value": -0.00037,
        "unit": "s",
        "unit_basis": "implied by unit system",
        "unit_source_id": "demo_paper",
        "unit_locator": "Methods, the sentence beginning 'All quantities'",
        "unit_quote": "All quantities in this file are given in seconds",
        "subject": "simulation",
        "species": "not applicable",
        "condition": "simulation setting",
        "quote": 'step="-0.00037"',
    }
    base.update(changes)
    return _value(name, **base)


def _registry(*entries) -> dict:
    return {entry.name: entry for entry in entries}


def _statement(name: str = "demo_statement", **changes) -> DocumentStatement:
    base = {
        "name": name,
        "source_id": "demo_paper",
        "file": "main.pdf",
        "question": "Which species does the data of this source come from?",
        "options": ("D. hydei", "D. melanogaster", "not stated"),
        "reading": "D. hydei",
        "locator": "Methods, the sentence beginning 'Flies were'",
        "quote": "Flies were of the species named in the title of this synthetic paper",
    }
    base.update(changes)
    return DocumentStatement(**base)


def _source_record(source_id: str = "demo_paper", **changes) -> dict:
    record = {
        "id": source_id,
        "kind": "paper",
        "citation": "A synthetic citation",
        "doi": "10.0000/synthetic",
        "licence": "none stated",
        "landing_url": "https://example.invalid/landing",
        "retrieved": "2026-12-08",
        "files": [
            {
                "name": name,
                "bytes": size,
                "sha256": "0" * 64,
                "publisher_checksum": "",
                "checksum_note": "synthetic",
                "url": "https://example.invalid/" + name,
            }
            for name, size in (("main.pdf", 1000), ("supplement.pdf", 234))
        ],
        "commit": "",
        "note": "",
    }
    record.update(changes)
    return record


def _manifest(records=(), not_obtained=()) -> sources.Manifest:
    document = {
        "schema": 1,
        "sources": list(records),
        "not_obtained": list(not_obtained),
    }
    return sources.parse_sources(json.dumps(document))


def _inputs(**given) -> fb.Inputs:
    given.setdefault("manifest", fb.empty_manifest())
    if "sourced" in given and not isinstance(given["sourced"], dict):
        given["sourced"] = _registry(*given["sourced"])
    if "statements" in given and not isinstance(given["statements"], dict):
        given["statements"] = _registry(*given["statements"])
    if "field_units" in given and not isinstance(given["field_units"], dict):
        given["field_units"] = _registry(*given["field_units"])
    return fb.Inputs(**given)


@pytest.fixture
def pages(tmp_path):
    """Temporary copies of the three pages."""
    copies = {
        "data": tmp_path / "data-inventory.md",
        "values": tmp_path / "sourced-values.md",
        "checks": tmp_path / "loader-checks.md",
    }
    shutil.copyfile(fb.DATA_PAGE, copies["data"])
    shutil.copyfile(fb.VALUES_PAGE, copies["values"])
    shutil.copyfile(fb.CHECKS_PAGE, copies["checks"])
    return copies


# ----------------------------------------------------------------------------------------------
# The committed pages
# ----------------------------------------------------------------------------------------------


def test_the_committed_pages_equal_their_rendering():
    fb.check()
    texts = {
        "data": fb.DATA_PAGE.read_text(encoding="utf-8"),
        "values": fb.VALUES_PAGE.read_text(encoding="utf-8"),
        "checks": fb.CHECKS_PAGE.read_text(encoding="utf-8"),
    }
    assert sorted(fb.BLOCKS) == [
        "checks",
        "findings",
        "inventory",
        "review",
        "sources",
        "statements",
        "values",
    ]
    for name, where in fb.BLOCKS.items():
        assert texts[where].count(fb.begin(name)) == 1
        assert texts[where].count(fb.end(name)) == 1
        for other in texts.keys() - {where}:
            assert fb.begin(name) not in texts[other]
    assert fb.begin("values") == (
        "<!-- fly:values begin (generated by tests/_fly_blocks.py) -->"
    )
    assert fb.end("values") == "<!-- fly:values end -->"


def test_the_committed_pages_have_no_carriage_return():
    for page in (fb.DATA_PAGE, fb.VALUES_PAGE, fb.CHECKS_PAGE):
        assert b"\r" not in page.read_bytes()


def _flip_inside(path, name: str) -> None:
    text = path.read_text(encoding="utf-8")
    start, stop = fb.bounds(text, name)
    body = text[start:stop]
    index = next(i for i, char in enumerate(body) if char.isalpha())
    flipped = body[:index] + body[index].swapcase() + body[index + 1 :]
    path.write_text(
        text[:start] + flipped + text[stop:], encoding="utf-8", newline="\n"
    )


def test_a_hand_edit_is_caught_and_the_rewrite_restores_it(pages):
    original = {key: path.read_bytes() for key, path in pages.items()}
    _flip_inside(pages["data"], "inventory")
    _flip_inside(pages["values"], "statements")
    _flip_inside(pages["checks"], "checks")
    with pytest.raises(AssertionError) as caught:
        fb.check(pages)
    for name in ("inventory", "statements", "checks"):
        assert name in str(caught.value)
    assert sorted(fb.mismatched(pages)) == ["checks", "inventory", "statements"]
    fb.rewrite(pages)
    for key, path in pages.items():
        assert path.read_bytes() == original[key]
        assert b"\r" not in path.read_bytes()
    fb.rewrite(pages)
    for key, path in pages.items():
        assert path.read_bytes() == original[key]
    fb.check(pages)


def test_the_rewrite_writes_lf_whatever_the_platform(pages, monkeypatch):
    calls = []
    real = type(pages["data"]).write_text

    def write_text(self, data, *args, **kwargs):
        calls.append(kwargs)
        return real(self, data, *args, **kwargs)

    monkeypatch.setattr(type(pages["data"]), "write_text", write_text)
    fb.rewrite(pages)
    assert len(calls) == 3
    assert all(call == {"encoding": "utf-8", "newline": "\n"} for call in calls), calls


def _break_missing(text: str) -> str:
    return text.replace(fb.end("values"), "")


def _break_duplicated(text: str) -> str:
    return text.replace(
        fb.begin("values"), fb.begin("values") + "\n" + fb.begin("values")
    )


def _break_reversed(text: str) -> str:
    head, tail = fb.begin("values"), fb.end("values")
    return text.replace(head, "@@").replace(tail, head).replace("@@", tail)


def _break_nested(text: str) -> str:
    """Move the statements markers inside the values block."""
    inner = fb.begin("statements") + "\n" + fb.end("statements")
    text = text.replace(fb.begin("statements"), "").replace(fb.end("statements"), "")
    return text.replace(fb.end("values"), inner + "\n" + fb.end("values"))


def _break_overlapping(text: str) -> str:
    """Start the statements block before the values block ends."""
    text = text.replace(fb.begin("statements"), "")
    return text.replace(
        fb.end("values"), fb.begin("statements") + "\n" + fb.end("values")
    )


@pytest.mark.parametrize(
    "damage",
    [
        _break_missing,
        _break_duplicated,
        _break_reversed,
        _break_nested,
        _break_overlapping,
    ],
    ids=lambda f: f.__name__,
)
def test_a_bad_marker_leaves_every_file_untouched(pages, damage):
    # The data page is stale, so a rewrite that went ahead would change it.
    _flip_inside(pages["data"], "sources")
    broken = damage(pages["values"].read_text(encoding="utf-8"))
    pages["values"].write_text(broken, encoding="utf-8", newline="\n")
    before = {key: path.read_bytes() for key, path in pages.items()}
    with pytest.raises(AssertionError, match="values"):
        fb.rewrite(pages)
    assert {key: path.read_bytes() for key, path in pages.items()} == before
    with pytest.raises(AssertionError, match="values") as caught:
        fb.check(pages)
    # The markers are the problem reported, not a stale block.
    assert "out of date" not in str(caught.value)


def _prose(path) -> str:
    return " ".join(fb.strip_blocks(path.read_text(encoding="utf-8")).split())


def test_the_pages_state_what_they_may_be_relied_on_for():
    data, values = _prose(fb.DATA_PAGE), _prose(fb.VALUES_PAGE)
    checks_page = _prose(fb.CHECKS_PAGE)
    for statement in (*DATA_PAGE_STATEMENTS, DATA_PAGE_CHECKS_LINE):
        assert statement in data, statement
    for statement in VALUES_PAGE_STATEMENTS:
        assert statement in values, statement
    for statement in CHECKS_PAGE_STATEMENTS:
        assert statement in checks_page, statement
    for role in ("`convention`", "`cross-source`", "`internal`", "`report`"):
        assert role in checks_page, role


@pytest.mark.parametrize(
    ("page", "links"),
    [
        ("DATA_PAGE", ("sourced-values.md", "loader-checks.md")),
        ("VALUES_PAGE", ("data-inventory.md", "loader-checks.md")),
        ("CHECKS_PAGE", ("data-inventory.md", "sourced-values.md")),
    ],
)
def test_each_page_links_to_the_other_two(page, links):
    prose = _prose(getattr(fb, page))
    for link in links:
        assert f"]({link})" in prose, link


def test_the_data_page_names_the_checks_page_under_what_may_be_relied_on():
    text = fb.strip_blocks(fb.DATA_PAGE.read_text(encoding="utf-8"))
    section = text.split("## What this page may be relied on for", 1)[1].split(
        "\n## ", 1
    )[0]
    assert DATA_PAGE_CHECKS_LINE in " ".join(section.split())


def test_a_required_statement_inside_a_block_does_not_count(pages):
    text = pages["values"].read_text(encoding="utf-8")
    moved = text.replace("Robot and model entries are not animal measurements.", "")
    moved = moved.replace(
        fb.begin("values"),
        fb.begin("values") + "\nRobot and model entries are not animal measurements.",
    )
    pages["values"].write_text(moved, encoding="utf-8", newline="\n")
    assert "Robot and model entries" not in _prose(pages["values"])


# ----------------------------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------------------------


def test_empty_inputs_render_as_none_yet():
    empty = _inputs()
    for name in fb.BLOCKS:
        assert fb.render(name, empty) == "_None yet._"


def test_the_sources_block_lists_each_source_and_what_was_not_obtained():
    manifest = _manifest(
        [_source_record()],
        [{"id": "missing_data", "reason": "the landing page gave no file"}],
    )
    block = fb.render("sources", _inputs(manifest=manifest))
    row = next(line for line in block.splitlines() if "demo_paper" in line)
    for shown in (
        "A synthetic citation",
        "10.0000/synthetic",
        "none stated",
        "2026-12-08",
    ):
        assert shown in row
    assert "`main.pdf`, `supplement.pdf`" in row and "| 1234 |" in row
    assert "`missing_data`" in block and "the landing page gave no file" in block
    only_missing = _manifest([], [{"id": "missing_data", "reason": "no file"}])
    block = fb.render("sources", _inputs(manifest=only_missing))
    assert "`missing_data`" in block and "Citation" not in block


def _node(path: str, shape=None, **more) -> dict:
    node = {"path": path, "node": "dataset", "dtype": "float64"}
    if shape is not None:
        node["shape"] = shape
    node.update(more)
    return node


def _member(path: str, nodes: list[dict], kind: str = "hdf5") -> dict:
    return {
        "path": path,
        "kind": kind,
        "nodes": nodes,
        "structure": inv.structure_signature(nodes),
    }


def _inventory(files: list[dict], source_id: str = "demo_data") -> dict:
    return {
        source_id: {
            "schema": 1,
            "tool": inv.TOOL,
            "source_id": source_id,
            "files": files,
        }
    }


def test_members_that_share_a_structure_are_grouped():
    members = [
        _member("runs/c.h5", [_node("/x", [11, 3])]),
        _member("runs/a.h5", [_node("/x", [10, 3])]),
        _member("runs/b.h5", [_node("/x", [12, 3])]),
        _member("other.h5", [_node("/y", [4])]),
    ]
    files = [{"name": "data.zip", "kind": "zip", "members": members}]
    block = fb.render("inventory", _inputs(inventories=_inventory(files)))
    assert "3 files with this structure" in block
    assert "from `runs/a.h5` to `runs/c.h5`" in block
    assert "[10–12, 3]" in block
    assert "runs/b.h5" not in block
    assert "Member `other.h5`" in block and "[4]" in block
    assert block.count("| `/x` |") == 1


def test_units_are_shown_only_as_stated_or_documented():
    nodes = [
        _node("/a", [3], attrs={"Units": "furlong"}),
        _node("/b", [3]),
        _node("/c", [3], attrs={"units": "furlong", "long_name": "made up"}),
    ]
    files = [{"name": "main.h5", "kind": "hdf5", "nodes": nodes}]
    documented = FieldUnit(
        name="demo_field_unit",
        data_source_id="demo_data",
        file="main.h5",
        path="/c",
        doc_source_id="demo_data",
        doc_file="readme.txt",
        locator="line 3",
        unit="widget",
        quote="c: the made-up heft, in widget",
    )
    block = fb.render(
        "inventory", _inputs(inventories=_inventory(files), field_units=[documented])
    )
    cells = {
        line.split(" | ")[0].strip("| `"): line.split(" | ")[4]
        for line in block.splitlines()[6:]
    }
    assert cells == {
        "/a": "furlong [file]",
        "/b": "",
        "/c": "furlong [file]; widget [doc]",
    }
    assert "made up" not in block


def test_a_documented_unit_of_another_file_or_member_is_not_shown():
    files = [
        {"name": "main.h5", "kind": "hdf5", "nodes": [_node("/c", [3])]},
        {
            "name": "data.zip",
            "kind": "zip",
            "members": [_member("m.h5", [_node("/c", [3])])],
        },
    ]
    documented = FieldUnit(
        name="demo_field_unit",
        data_source_id="demo_data",
        file="data.zip",
        member="m.h5",
        path="/c",
        doc_source_id="demo_data",
        doc_file="readme.txt",
        locator="line 3",
        unit="widget",
        quote="c: the made-up heft, in widget",
    )
    block = fb.render(
        "inventory", _inputs(inventories=_inventory(files), field_units=[documented])
    )
    assert block.count("widget [doc]") == 1
    assert block.index("widget [doc]") > block.index("Member `m.h5`")


def test_members_without_nodes_are_grouped_by_kind():
    members = [
        _member("a.pdf", [], "pdf"),
        _member("b.pdf", [], "pdf"),
        _member("c.pkl", [], "pickle"),
        _member("inner.zip", [], "zip"),
    ]
    files = [{"name": "data.zip", "kind": "zip", "members": members}]
    block = fb.render("inventory", _inputs(inventories=_inventory(files)))
    assert "2 files with this structure (pdf), from `a.pdf` to `b.pdf`" in block
    assert "Member `c.pkl` (pickle)" in block
    assert "Member `inner.zip` (zip)" in block


@pytest.mark.parametrize("order", [(1, 3), (3, 1)])
def test_the_sampled_note_covers_every_member_of_a_group(order):
    def struct(elements):
        node = {"path": "/s", "node": "struct"}
        if elements > 1:
            node.update(elements=elements, sampled=True)
        return [node, _node("/s/x", [1, 4])]

    members = [
        _member("a.mat", struct(order[0]), "mat5"),
        _member("b.mat", struct(order[1]), "mat5"),
    ]
    assert members[0]["structure"] == members[1]["structure"]
    files = [{"name": "data.zip", "kind": "zip", "members": members}]
    block = fb.render("inventory", _inputs(inventories=_inventory(files)))
    row = next(line for line in block.splitlines() if "`/s` |" in line)
    assert "element 0 of 1\u20133" in row


def test_sampled_structs_say_so_and_shapes_show_their_order():
    nodes = [
        {"path": "/s", "node": "struct", "elements": 3, "sampled": True},
        _node("/s/x", [1, 4], shape_order="matlab"),
        {"path": "/l", "node": "link", "link": "soft:/s/x"},
    ]
    files = [
        {"name": "main.mat", "kind": "mat5", "nodes": nodes},
        {"name": "paper.pdf", "kind": "pdf"},
    ]
    block = fb.render("inventory", _inputs(inventories=_inventory(files)))
    row = next(line for line in block.splitlines() if "`/s` |" in line)
    assert "element 0 of 3" in row
    assert "[1, 4] (matlab order)" in block
    assert "link to soft:/s/x" in block
    assert "**`paper.pdf`** (pdf)" in block and "#### `demo_data`" in block
    assert "_No files._" in fb.render("inventory", _inputs(inventories=_inventory([])))


def _cells(block: str, name: str) -> list[str]:
    row = next(line for line in block.splitlines() if line.startswith(f"| `{name}` |"))
    return [cell.strip() for cell in row.strip("|").split(" | ")]


def test_values_render_as_printed_with_their_qualifier_and_basis():
    entries = [
        _rate("plain"),
        _value("tiny", quantity="made_up_mass", value=4.25e-17, unit="kg"),
        _value("whole", value=-12.0),
        _value("small", value=-0.00031),
        _value("bounded", value=-12.0, qualifier="<"),
        _value("span", value=-3.0, value_high=-2.0, qualifier="range"),
        _implied(
            "implied",
            quantity="made_up_mass",
            unit="widget",
            value=-1.25,
            quote='heft="-1.25"',
        ),
        _implied("documented", unit_basis="documented elsewhere"),
        _value("spread", spread=0.125, spread_kind="sd", n=3, n_of="animals"),
        _value("unknown", value=None, quote="", note="printed only in a figure"),
        _count("unitless"),
    ]
    block = fb.render("values", _inputs(sourced=entries))
    assert _cells(block, "plain")[2] == "-317.25 Hz"
    assert _cells(block, "plain")[3] == "cycles per second"
    assert _cells(block, "tiny")[2] == "4.25e-17 kg"
    assert _cells(block, "whole")[2] == "-12 furlong"
    assert _cells(block, "small")[2] == "-0.00031 furlong"
    assert _cells(block, "bounded")[2] == "< -12 furlong"
    assert _cells(block, "span")[2] == "-3 to -2 furlong"
    assert _cells(block, "implied")[2] == "-1.25 widget [implied]"
    assert _cells(block, "documented")[2] == "-0.00037 s [doc]"
    assert _cells(block, "spread")[4:6] == ["0.125 sd", "3 animals"]
    assert _cells(block, "unknown")[2] == "None"
    assert _cells(block, "unknown")[-1] == "printed only in a figure"
    assert _cells(block, "unitless")[2] == "7919"
    header = [cell.strip() for cell in block.splitlines()[0].strip("|").split(" | ")]
    assert header == [
        "Name", "Quantity", "Value", "Convention", "Spread", "n", "Subject", "Species",
        "Condition", "Side", "Retargeted", "Source", "File", "Locator", "Kind", "Effective",
        "Note",
    ]  # fmt: skip
    plain = _cells(block, "plain")
    assert plain[6:12] == [
        "animal",
        "D. hydei",
        "hovering",
        "not applicable",
        "no",
        "`demo_paper`",
    ]
    assert plain[12:16] == [
        "main.pdf",
        "Table 2, row 3, column 4",
        "primary",
        "not applicable",
    ]
    member = _cells(
        fb.render(
            "values", _inputs(sourced=[_value("zipped", file="d.zip", member="m.h5")])
        ),
        "zipped",
    )
    assert member[12] == "d.zip: m.h5"


def test_conflicting_entries_are_shown_together():
    entries = [
        _value("first", conflict_group="demo_group"),
        _value("between"),
        _value("second", value=-0.75, conflict_group="demo_group"),
    ]
    lines = fb.render("values", _inputs(sourced=entries)).splitlines()
    heading = lines.index("Conflict group `demo_group`:")
    first = next(i for i, line in enumerate(lines) if line.startswith("| `first` |"))
    second = next(i for i, line in enumerate(lines) if line.startswith("| `second` |"))
    between = next(
        i for i, line in enumerate(lines) if line.startswith("| `between` |")
    )
    assert second == first + 1 and first > heading > between
    only_group = fb.render(
        "values", _inputs(sourced=[entries[0], entries[2]])
    ).splitlines()
    assert only_group[0] == "Conflict group `demo_group`:"


def test_the_statements_block_lists_each_statement():
    statements = [
        _statement(),
        _statement(
            "in_member",
            file="data.zip",
            member="README.txt",
            kind="secondary",
            note="quoted from another paper",
        ),
    ]
    block = fb.render("statements", _inputs(statements=statements))
    assert _cells(block, "demo_statement") == [
        "`demo_statement`",
        "Which species does the data of this source come from?",
        "D. hydei",
        "`demo_paper`",
        "main.pdf",
        "Methods, the sentence beginning 'Flies were'",
        "primary",
        "",
    ]
    member = _cells(block, "in_member")
    assert member[4] == "data.zip :: README.txt"
    assert member[6:] == ["secondary", "quoted from another paper"]


def _finding(**changes) -> dict:
    finding = {
        "id": "demo_finding",
        "question": "Does the made-up file hold a time axis?",
        "status": "confirmed",
        "answer": "Yes, `/t` is listed.",
        "evidence": [
            {"inventory": {"source_id": "demo_data", "file": "main.h5", "path": "/t"}},
            {
                "inventory": {
                    "source_id": "demo_data",
                    "file": "data.zip",
                    "member": "m.h5",
                    "path": "/t",
                }
            },
            {"registry": "demo_value"},
            {"statement": "demo_statement"},
        ],
        "note": "",
    }
    finding.update(changes)
    return finding


def test_the_findings_block_lists_each_finding():
    block = fb.render("findings", _inputs(findings=(_finding(),)))
    cells = _cells(block, "demo_finding")
    assert cells[1:4] == [
        "Does the made-up file hold a time axis?",
        "confirmed",
        "Yes, `/t` is listed.",
    ]
    assert cells[4] == (
        "demo_data/main.h5 `/t`; demo_data/data.zip::m.h5 `/t`; registry `demo_value`; "
        "statement `demo_statement`"
    )


def _check_record(**changes) -> dict:
    record = {
        "code_sha256": "0" * 64,
        "conditions": {"agree": "within 0.1 of 1", "count": "exactly three items"},
        "failed": ["agree"],
        "id": "demo_check",
        "inputs": [],
        "kind": "pass-fail",
        "registry": {},
        "result": "fail",
        "role": "convention",
        "test": "tests/test_demo.py::test_demo_check_on_data",
        "values": {"gap": -0.25, "n": 3, "label": "rad/s", "series": [1.5, 2.0]},
    }
    record.update(changes)
    return record


def test_the_checks_block_lists_each_record():
    block = fb.render("checks", _inputs(results=(_check_record(),)))
    assert block.splitlines()[0] == (
        "| Id | Role | Kind | Result | Failed | Conditions | Values |"
    )
    assert _cells(block, "demo_check")[1:] == [
        "convention",
        "pass-fail",
        "fail",
        "agree",
        "agree: within 0.1 of 1; count: exactly three items",
        "gap = -0.25; label = rad/s; n = 3; series = [1.5, 2]",
    ]


CHECK_RECORD_CHANGES = {
    "id": {"id": "demo_other"},
    "role": {"role": "internal"},
    "kind": {"kind": "report", "result": "report", "failed": []},
    "result": {"result": "pass", "failed": []},
    "failed": {"failed": ["count"]},
    "condition-text": {
        "conditions": {"agree": "within 0.2 of 1", "count": "exactly three items"}
    },
    "condition-name": {
        "conditions": {"agrees": "within 0.1 of 1", "count": "exactly three items"}
    },
    "value": {"values": {"gap": -0.26, "n": 3, "label": "rad/s", "series": [1.5, 2.0]}},
    "value-name": {
        "values": {"gaps": -0.25, "n": 3, "label": "rad/s", "series": [1.5, 2.0]}
    },
    "value-in-list": {
        "values": {"gap": -0.25, "n": 3, "label": "rad/s", "series": [1.5, 2.5]}
    },
    "text-value": {
        "values": {"gap": -0.25, "n": 3, "label": "Hz", "series": [1.5, 2.0]}
    },
}


@pytest.mark.parametrize("change", sorted(CHECK_RECORD_CHANGES))
def test_changing_any_rendered_record_field_changes_the_block(change):
    before = fb.render("checks", _inputs(results=(_check_record(),)))
    after = fb.render(
        "checks", _inputs(results=(_check_record(**CHECK_RECORD_CHANGES[change]),))
    )
    assert after != before


def test_a_check_cited_as_evidence_renders_as_check_with_its_id():
    finding = _finding(evidence=[{"check": "demo_check"}, {"registry": "demo_value"}])
    cells = _cells(fb.render("findings", _inputs(findings=(finding,))), "demo_finding")
    assert cells[4] == "check `demo_check`; registry `demo_value`"


def test_the_committed_checks_block_is_rendered_from_the_results_file(tmp_path):
    results = tmp_path / "checks.json"
    results.write_text(
        json.dumps({"checks": [_check_record()], "schema": 1}), encoding="utf-8"
    )
    assert fb.load_results(results) == (_check_record(),)
    assert fb.load_results() == tuple(
        json.loads(fb.RESULTS_PATH.read_text(encoding="utf-8"))["checks"]
    )


def test_table_cells_cannot_break_the_table():
    locator = "Table 2 | row 3\ncolumn 4"
    answer = "Yes | no\r\nperhaps"
    citation = "A | B\nC"
    inputs = _inputs(
        manifest=_manifest([_source_record(citation=citation)]),
        sourced=[_value(locator=locator, file="a | b\n.pdf")],
        statements=[_statement(locator=locator)],
        findings=(_finding(answer=answer),),
        results=(_check_record(values={"label": "a | b\nc"}),),
    )
    for name, columns in (
        ("sources", 7),
        ("values", 17),
        ("statements", 8),
        ("findings", 6),
        ("checks", 7),
    ):
        lines = fb.render(name, inputs).splitlines()
        assert len(lines) == 3, name
        for line in lines:
            unescaped = line.replace("\\|", "")
            assert unescaped.count("|") == columns + 1, name
    assert "Table 2 \\| row 3<br>column 4" in fb.render("values", inputs)
    assert "a \\| b<br>.pdf" in fb.render("values", inputs)
    assert "Yes \\| no<br>perhaps" in fb.render("findings", inputs)
    assert "label = a \\| b<br>c" in fb.render("checks", inputs)


@pytest.mark.parametrize(
    "name",
    ["inventory", "sources", "findings", "values", "statements", "review", "checks"],
)
def test_text_from_a_file_or_a_record_cannot_forge_a_marker(pages, name):
    forged = fb.end(name)
    opener = fb.begin(name) + " <!-- x -->"
    nodes = [
        _node("/x", [3], attrs={"units": forged}),
        _node("/" + forged, [3]),
        {"path": "/l", "node": "link", "link": "soft:" + opener},
    ]
    files = [{"name": "main.h5", "kind": "hdf5", "nodes": nodes}]
    inputs = _inputs(
        manifest=_manifest(
            [_source_record(citation=forged)], [{"id": "gone", "reason": opener}]
        ),
        inventories=_inventory(files),
        sourced=[_value(locator="Table 2, row 3 " + forged, note=opener)],
        statements=[_statement(locator="the sentence " + forged)],
        findings=(_finding(answer=forged, note=opener),),
        results=(
            _check_record(
                conditions={"agree": opener}, values={"label": forged, "n": 3}
            ),
        ),
    )
    for block in fb.BLOCKS:
        assert "<!--" not in fb.render(block, inputs), block
    fb.rewrite(pages, inputs)
    first = {key: path.read_bytes() for key, path in pages.items()}
    fb.check(pages, inputs)
    fb.rewrite(pages, inputs)
    assert {key: path.read_bytes() for key, path in pages.items()} == first
    for path in pages.values():
        text = path.read_text(encoding="utf-8")
        assert text.count(forged) <= 1 and text.count(fb.begin(name)) <= 1


# ----------------------------------------------------------------------------------------------
# The restatement scan
# ----------------------------------------------------------------------------------------------


def _hits(entries, text: str, path: str = "docs/fly/notes.md") -> list[dict]:
    return fb.restatement_review(_registry(*entries), {path: text})


def _printed() -> list[FlyValue]:
    return [
        _rate("rate"),
        _value(
            "frames",
            quantity="made_up_rate",
            value=-1234.5,
            unit="fps",
            convention="frames per second",
        ),
        _value("length", value=-12.125, unit="mm"),
        _value("mass", quantity="made_up_mass", value=4.25e-17, unit="kg"),
    ]


PRINTED_FORMS = [
    ("no space", "The rate was -317.25Hz there.", "rate"),
    ("no-break space", f"The rate was -317.25{NBSP}Hz there.", "rate"),
    ("thin space", f"The rate was -317.25{THIN}Hz there.", "rate"),
    ("hyphen", "A -12.125-mm length there.", "length"),
    ("trailing zero", "The rate was -317.250 Hz there.", "rate"),
    ("wrapped line", "The rate was -317.25\nHz there.", "rate"),
    ("alias", "The rate was -317.25 hertz there.", "rate"),
    ("thousands", "Filmed at -1,234.5 fps there.", "frames"),
    ("unicode minus", f"A length of {MINUS}12.125 mm there.", "length"),
    ("capital exponent", "A mass of 4.25E-17 kg there.", "mass"),
    ("times ten", "A mass of 4.25 × 10⁻¹⁷ kg there.", "mass"),
]


@pytest.mark.parametrize(
    ("text", "name"),
    [(t, n) for _, t, n in PRINTED_FORMS],
    ids=[i for i, _, _ in PRINTED_FORMS],
)
def test_each_printed_form_of_a_restated_value_is_caught(text, name):
    assert _hits(_printed(), text) == [
        {"path": "docs/fly/notes.md", "line": 1, "name": name}
    ]


@pytest.mark.parametrize(
    "text",
    [
        "The rate was -2317.25 Hz there.",
        "The rate was -317.25 there, in Hz.",
        "The rate was -317.25 kHz there.",
        "The rate was -317.25 fps there.",
        "The rate was -317.26 Hz there.",
        "The rate, in Hz, was high.",
    ],
)
def test_a_longer_number_or_another_unit_is_not_a_hit(text):
    assert _hits([_rate("rate")], text) == []


def test_unitless_values_are_matched_by_whole_word_keyword():
    entries = [_count("count")]
    assert len(_hits(entries, "7919 runs")) == 1
    assert len(_hits(entries, "7919 RUNS")) == 1
    assert len(_hits(entries, "In all, the runs numbered 7919.")) == 1
    assert _hits(entries, "7919 apples") == []
    assert _hits(entries, "7919 reruns") == []
    assert _hits(entries, "7919 runs_total") == []


def test_an_implied_unit_is_matched_by_unit_or_keyword():
    entries = [_implied("step")]
    assert len(_hits(entries, "step_dt=-0.00037")) == 1
    assert len(_hits(entries, "The value of `step_dt` = -0.00037 in the model.")) == 1
    assert len(_hits(entries, "-0.00037 s")) == 1
    assert _hits(entries, "-0.00037 apples") == []
    # A printed unit is matched by the unit only, never by a keyword.
    printed = [_value("printed", quantity="made_up_time", value=-0.00037, unit="s")]
    assert _hits(printed, "step_dt=-0.00037") == []
    assert len(_hits(printed, "-0.00037 s")) == 1


def test_list_item_labels_and_backticked_identifiers_are_not_numbers():
    entries = [_count("count")]
    assert _hits(entries, "- [ ] 7919 Count the runs") == []
    assert _hits(entries, "- [x] 7919. Count the runs") == []
    assert _hits(entries, "7919. Count the runs") == []
    assert _hits(entries, "The port `lpt7919` is used in all runs.") == []
    assert _hits(entries, "The port `lpt.7919` is used in all runs.") == []
    # A number after the label, or in a backtick span that is not an identifier, is read.
    assert len(_hits(entries, "- [ ] 8.6 Count the 7919 runs")) == 1
    assert len(_hits(entries, "3. Count the 7919 runs")) == 1
    assert len(_hits(entries, "- 7919 runs")) == 1
    assert len(_hits(entries, "There were `7919` runs.")) == 1
    assert fb.drop_label("- [ ] 8.6 Count") == "Count"
    assert fb.drop_label("  7. Count") == "Count"
    assert fb.drop_label("a - b 7. c") == "a - b 7. c"


def test_only_a_label_at_the_start_of_a_line_is_dropped():
    count = [_count("count")]
    text = "The number of runs was 7919. Those were repeated."
    assert len(_hits(count, text)) == 1
    span = [_value("span", value=2.5)]
    assert len(_hits(span, "It spans 1 - 2.5 furlong.")) == 1
    joined = [_value("joined", value=12.5), _value("wide", value=510.0)]
    assert _hits(joined, "It spans 1 - 2.5 furlong.") == []
    assert _hits(joined, "Margins of 5 - 10 furlong.") == []
    assert len(_hits(span, "- 1. see 2.5 furlong")) == 1
    assert (
        fb.mask_identifiers("`lpt7919` and `7919` and 7919")
        == "`lpt####` and `7919` and 7919"
    )


def test_the_upper_bound_of_a_range_is_matched_too():
    entries = [_value("span", value=-3.5, value_high=-2.5, qualifier="range")]
    assert len(_hits(entries, "up to -2.5 furlong")) == 1
    assert len(_hits(entries, "from -3.5 furlong")) == 1
    unknown = [_value("unknown", value=None, quote="", note="printed only in a figure")]
    assert _hits(unknown, "None furlong 0") == []


def test_plans_and_mosquito_pages_are_not_scanned(tmp_path):
    line = "The rate was -317.25 Hz there.\n"
    inside = f"# Page\n\n{fb.begin('values')}\n{line}{fb.end('values')}\n"
    files = {
        "docs/superpowers/plans/2026-12-08-fly-plan.md": line,
        "docs/mosquito-flight-scale.md": line,
        "docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md": line,
        "docs/superpowers/specs/2026-07-28-other-design.md": line,
        "docs/fly/sourced-values.md": inside,
        "docs/fly/deep/er/notes.txt": line,
        "openspec/changes/add-other/proposal.md": line,
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert fb.fly_document_paths(tmp_path) == [
        "docs/fly/sourced-values.md",
        "docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md",
    ]
    items = fb.restatement_review(_registry(_rate("rate")), fb.fly_documents(tmp_path))
    assert items == [
        {
            "path": "docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md",
            "line": 1,
            "name": "rate",
        }
    ]


def test_every_kind_of_fly_document_is_selected(tmp_path):
    names = [
        "docs/fly/a.md",
        "docs/fly/deep/b.md",
        "docs/superpowers/specs/2026-fly-x.md",
        "openspec/changes/add-fly-data-inventory/proposal.md",
        "openspec/changes/add-fly-data-inventory/specs/fly-data-inventory/spec.md",
        "openspec/specs/fly-data-inventory/spec.md",
    ]
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("The rate was -317.25 Hz there.\n", encoding="utf-8")
    assert fb.fly_document_paths(tmp_path) == sorted(names)
    items = fb.restatement_review(_registry(_rate("rate")), fb.fly_documents(tmp_path))
    assert [item["path"] for item in items] == sorted(names)


def test_the_committed_fly_documents_are_found():
    names = fb.fly_document_paths(fb.DATA_PAGE.parents[2])
    assert (
        "docs/fly/data-inventory.md" in names and "docs/fly/sourced-values.md" in names
    )
    assert all("/plans/" not in name for name in names)
    assert "openspec/specs/fly-data-inventory/spec.md" in names
    assert all("/archive/" not in name for name in names)


def test_finding_answers_are_scanned():
    findings = [
        _finding(answer="The rate is\n-317.25 Hz, as `demo_rate` says."),
        _finding(id="other_finding", note="Settled by a rate of -317.25 hertz."),
        _finding(id="clean_finding"),
    ]
    items = fb.restatement_review(_registry(_rate("rate")), {}, findings)
    assert items == [
        {"finding": "demo_finding", "field": "answer", "name": "rate"},
        {"finding": "other_finding", "field": "note", "name": "rate"},
    ]


def test_the_scan_reads_each_line_once_whatever_the_number_of_entries(monkeypatch):
    # #279: the scan read each line's numbers once per registry entry, so each render grew with
    # lines times entries, and the per-entry test with that times entries again.
    calls: list[str] = []
    original = fb.number_tokens

    def counted(text):
        calls.append(text)
        return original(text)

    monkeypatch.setattr(fb, "number_tokens", counted)
    entries = [_rate(f"rate_{i}") for i in range(5)]
    text = "The rate is -317.25 Hz.\n\nAnother line, 4 of them.\n"
    findings = [_finding(answer="A rate of -317.25 Hz.")]
    items = fb.restatement_review(
        _registry(*entries), {"docs/fly/n.md": text}, findings
    )
    lines = len(fb.scan_lines(text))
    assert len(calls) == lines + len(fb.FINDING_FIELDS)
    assert {item["name"] for item in items} == {f"rate_{i}" for i in range(5)}
    assert len(items) == 10


def test_the_scan_tests_only_the_entries_whose_value_a_line_holds(monkeypatch):
    # #279: each scan line was tested against every registry entry; a line is now tested only
    # against the entries whose value or upper value it holds, so the items stay the same.
    tested: list[str] = []
    original = fb._restates

    def counted(scanned, entry):
        tested.append(entry.name)
        return original(scanned, entry)

    monkeypatch.setattr(fb, "_restates", counted)
    entries = [_rate("rate_0")]
    entries += [_rate(f"rate_{i}", value=-317.25 - i) for i in range(1, 5)]
    entries += [
        _rate("rate_high", value=-340.25, value_high=-317.25, qualifier="range")
    ]
    entries += [_rate("rate_none", value=None, note="not printed")]
    text = "The rate is -317.25 Hz.\n\nAnother line, 4 of them.\n\nNo numbers here.\n"
    findings = [_finding(answer="A rate of -319.25 Hz.")]
    items = fb.restatement_review(
        _registry(*entries), {"docs/fly/n.md": text}, findings
    )
    assert sorted(tested) == ["rate_0", "rate_2", "rate_high"]
    assert items == [
        {"path": "docs/fly/n.md", "line": 1, "name": "rate_0"},
        {"path": "docs/fly/n.md", "line": 1, "name": "rate_high"},
        {"finding": "demo_finding", "field": "answer", "name": "rate_2"},
    ]


def test_an_item_names_its_file_line():
    text = (
        "# Notes\n"
        "\n"
        "A first paragraph.\n"
        "\n"
        "A paragraph that starts on line five and wraps\n"
        "over three lines before it says that the rate\n"
        "was -317.25 Hz in the end.\n"
        "\n"
        "- a list item\n"
        "  that wraps, with -317.25 Hz in it\n"
        "- another item\n"
        "\n"
        "| a | -317.25 Hz |\n"
        "| b | 1 Hz |\n"
    )
    items = _hits([_rate("rate")], text)
    assert items == [
        {"path": "docs/fly/notes.md", "line": 5, "name": "rate"},
        {"path": "docs/fly/notes.md", "line": 9, "name": "rate"},
        {"path": "docs/fly/notes.md", "line": 13, "name": "rate"},
    ]
    assert "317.25" not in json.dumps(items)


def test_the_scan_resumes_after_each_generated_block():
    text = (
        "Before: -317.25 Hz.\n"
        "\n"
        + fb.begin("values")
        + "\n| inside | -317.25 Hz |\n"
        + fb.end("values")
        + "\n\nBetween: -317.25 Hz.\n\n"
        + fb.begin("review")
        + "\n- inside -317.25 Hz\n"
        + fb.end("review")
        + "\nAfter: -317.25 Hz.\n"
    )
    lines = [item["line"] for item in _hits([_rate("rate")], text)]
    assert lines == [1, 7, 12]


def test_a_marker_quoted_in_prose_does_not_stop_the_scan():
    text = (
        "The block starts at `" + fb.begin("values") + "` on the page.\n"
        "\n"
        "Later the rate was -317.25 Hz.\n"
    )
    assert [item["line"] for item in _hits([_rate("rate")], text)] == [3]


def test_scan_lines_do_not_join_what_is_apart():
    text = (
        "The rate was -317.25\n\nHz is a unit.\n- -317.25\n- Hz\n| -317.25 |\n| Hz |\n"
    )
    assert _hits([_rate("rate")], text) == []
    assert fb.scan_lines("a\nb\n\n# c\nd\n") == [(1, "a b"), (4, "# c"), (5, "d")]


def test_two_entries_on_one_line_are_two_items():
    entries = [_rate("rate"), _count("count")]
    items = _hits(entries, "At -317.25 Hz there were 7919 runs.")
    assert [item["name"] for item in items] == ["count", "rate"]


# ----------------------------------------------------------------------------------------------
# The review block
# ----------------------------------------------------------------------------------------------


def _review_inputs(restated: bool = True, others: bool = True) -> fb.Inputs:
    first = _rate("rate_b", locator="Table 2, row 1")
    second = _rate(
        "rate_a", locator="Table 3, row 1", value=-318.5 if others else -317.25
    )
    third = _rate(
        "rate_c",
        locator="Table 4, row 1",
        unit="fps",
        value=-319.5,
        convention="frames per second",
    )
    sourced = _registry(first, second, *([third] if others else []))
    description = "the rate in Hz" if others else "the made-up rate"
    reads = {
        "demo_paper": {
            "rate_a": {
                "prompt": {
                    "name": "rate_a",
                    "description": description,
                    "file": "main.pdf",
                    "locator": second.locator,
                },
                "answer": {},
            }
        }
    }
    text = "The rate was -317.25 Hz there.\n" if restated else "Nothing here.\n"
    return fb.Inputs(
        manifest=fb.empty_manifest(),
        sourced=sourced,
        reads=reads,
        documents={"docs/fly/notes.md": text},
        findings=(_finding(answer="About -319.5 fps.") if others else _finding(),),
    )


def test_review_items_are_rendered_without_values():
    block = fb.render("review", _review_inputs())
    assert block.splitlines() == [
        "#### Entries that may disagree",
        "",
        "- `rate_a` and `rate_b`",
        "- `rate_a` and `rate_c` (units differ)",
        "- `rate_b` and `rate_c` (units differ)",
        "",
        "#### Prompts that may give the answer",
        "",
        "- `rate_a`: description, unit",
        "",
        "#### Possible restatements",
        "",
        "- `docs/fly/notes.md` line 1: `rate_b`",
        "- finding `demo_finding` (answer): `rate_c`",
    ]
    for value in ("317.25", "318.5", "319.5"):
        assert value not in block


def test_a_review_block_with_one_kind_of_item_says_none_under_the_others():
    block = fb.render("review", _review_inputs(others=False))
    assert block.splitlines() == [
        "#### Entries that may disagree",
        "",
        "_None._",
        "",
        "#### Prompts that may give the answer",
        "",
        "_None._",
        "",
        "#### Possible restatements",
        "",
        "- `docs/fly/notes.md` line 1: `rate_a`",
        "- `docs/fly/notes.md` line 1: `rate_b`",
    ]
    nothing = fb.render("review", _review_inputs(restated=False, others=False))
    assert nothing == "_None yet._"


def test_review_items_fail_no_check():
    inputs = _review_inputs()
    disagree, prompts, restated = fb.review_items(inputs)
    assert disagree and prompts and restated
    for name, entry in inputs.sourced.items():
        assert reg.value(name, inputs.sourced, {}) == entry.value


def test_a_new_review_item_makes_the_committed_page_stale(pages):
    before = _review_inputs(restated=False, others=False)
    fb.rewrite(pages, before)
    fb.check(pages, before)
    after = _review_inputs(restated=True, others=False)
    with pytest.raises(AssertionError) as caught:
        fb.check(pages, after)
    assert "review" in str(caught.value)
    assert fb.mismatched(pages, after) == ["review"]
    fb.rewrite(pages, after)
    fb.check(pages, after)
    assert "`docs/fly/notes.md` line 1" in pages["values"].read_text(encoding="utf-8")


def test_a_restatement_in_a_page_copy_is_scanned(pages, monkeypatch):
    """With the committed inputs, the pages given to ``check`` are the ones scanned."""
    monkeypatch.setattr(reg, "SOURCED", _registry(_rate("rate")))
    with open(pages["values"], "a", encoding="utf-8", newline="\n") as handle:
        handle.write("\nThe copy says -317.25 Hz.\n")
    inputs = fb.committed_inputs(pages)
    restated = fb.restatement_review(inputs.sourced, inputs.documents)
    on_pages = [item for item in restated if item["path"].startswith("docs/fly/")]
    line = len(pages["values"].read_text(encoding="utf-8").splitlines())
    assert on_pages == [
        {"path": "docs/fly/sourced-values.md", "line": line, "name": "rate"}
    ]
    assert inputs.documents["docs/fly/sourced-values.md"] == pages["values"].read_text(
        encoding="utf-8"
    )
    assert inputs.documents["docs/fly/data-inventory.md"] == pages["data"].read_text(
        encoding="utf-8"
    )


# ----------------------------------------------------------------------------------------------
# Every registry entry reaches its block
# ----------------------------------------------------------------------------------------------


def _changed(record, **fields):
    """A copy of a frozen record with fields set, bypassing the construction checks."""
    clone = copy.copy(record)
    for name, value in fields.items():
        object.__setattr__(clone, name, value)
    return clone


def _variants(sourced, statements):
    """Yield ``(block, sourced, statements)`` with one entry changed each time."""
    for name, entry in sourced.items():
        if entry.value is None:
            changed = _changed(entry, note=entry.note + "x")
        else:
            changed = _changed(entry, value=entry.value + 1)
        yield "values", {**sourced, name: changed}, statements
    for name, statement in statements.items():
        other = next(
            option for option in statement.options if option != statement.reading
        )
        yield (
            "statements",
            sourced,
            {**statements, name: _changed(statement, reading=other)},
        )


def _stale_blocks(pages, base: fb.Inputs) -> list[tuple[str, list[str]]]:
    found = []
    for block, sourced, statements in _variants(base.sourced, base.statements):
        changed = fb.Inputs(
            manifest=base.manifest,
            inventories=base.inventories,
            findings=base.findings,
            sourced=sourced,
            field_units=base.field_units,
            statements=statements,
            reads=base.reads,
            documents=base.documents,
        )
        found.append((block, fb.mismatched(pages, changed)))
    return found


def test_every_committed_registry_entry_reaches_its_block():
    pages = {"data": fb.DATA_PAGE, "values": fb.VALUES_PAGE, "checks": fb.CHECKS_PAGE}
    base = fb.committed_inputs()
    results = _stale_blocks(pages, base)
    assert len(results) == len(reg.SOURCED) + len(reg.STATEMENTS)
    for block, stale in results:
        assert block in stale


def test_every_synthetic_registry_entry_reaches_its_block(pages):
    base = _inputs(
        sourced=[
            _rate("plain"),
            _value("unknown", value=None, quote="", note="printed only in a figure"),
            _value("grouped", conflict_group="demo_group"),
        ],
        statements=[
            _statement(),
            _statement("unstated", reading="not stated", quote=""),
        ],
    )
    fb.rewrite(pages, base)
    fb.check(pages, base)
    results = _stale_blocks(pages, base)
    assert [block for block, _ in results] == ["values"] * 3 + ["statements"] * 2
    for block, stale in results:
        assert stale == [block]


@pytest.mark.parametrize(
    "line",
    [
        "{marker} (end of table)",
        "> {marker}",
        "- {marker}",
        "text {marker}",
    ],
)
@pytest.mark.parametrize("which", ["begin", "end"])
def test_a_marker_that_is_not_a_whole_line_is_refused(line, which):
    markers = {"begin": fb.begin("values"), "end": fb.end("values")}
    good = markers["begin"] + "\nbody\n" + markers["end"] + "\n"
    assert fb.bounds(good, "values") == (
        len(markers["begin"]),
        good.index(markers["end"]),
    )
    with pytest.raises(AssertionError, match="values.*line of its own"):
        fb.bounds(
            good.replace(markers[which], line.format(marker=markers[which])), "values"
        )


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_markers_may_be_indented_or_followed_by_spaces(ending):
    text = ending.join(
        ["top", "  " + fb.begin("values") + " \t", "body", fb.end("values") + "  ", ""]
    )
    start, stop = fb.bounds(text, "values")
    assert text[start:stop].strip() == "body"


def test_blocks_one_line_apart_lie_apart():
    text = (
        fb.begin("values")
        + "\n"
        + fb.end("values")
        + "\n"
        + fb.begin("statements")
        + "\n"
        + fb.end("statements")
        + "\n"
    )
    names = {"values": "here", "statements": "here"}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(fb, "BLOCKS", names)
        fb.check_layout(text, "here")
        swapped = text.replace(
            fb.end("values") + "\n" + fb.begin("statements"),
            fb.begin("statements") + "\n" + fb.end("values"),
        )
        with pytest.raises(AssertionError, match="inside"):
            fb.check_layout(swapped, "here")


def test_a_block_that_never_ends_hides_nothing_from_the_scan():
    text = (
        fb.begin("values")
        + "\n| inside | -317.25 Hz |\n"
        + fb.end("values")
        + " (end of table)\n\nAfter: -317.25 Hz.\n"
    )
    assert [item["line"] for item in _hits([_rate("rate")], text)] == [2, 5]
    unknown = "<!-- fly:notes begin (generated by tests/_fly_blocks.py) -->"
    text = unknown + "\n\nAfter: -317.25 Hz.\n"
    assert [item["line"] for item in _hits([_rate("rate")], text)] == [3]


@pytest.mark.parametrize(
    "text",
    [
        "The rate is **–317.25 Hz**.",
        "| rate | –317.25 Hz |",
        "The rate is `–317.25 Hz`.",
        "The rate was “–317.25 Hz”.",
    ],
)
def test_an_en_dash_minus_inside_markdown_marks_is_still_a_restatement(text):
    assert len(_hits([_rate("rate")], text)) == 1
