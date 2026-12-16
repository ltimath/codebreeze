"""The architecture layer: reading a layer's files, module rules, laying a layer over the defaults (design/10)."""

import json

from codebreeze import site
from codebreeze.config import (Key, MapConfig, ModuleInfo, ModuleRule, Reference, Source, Subject, Text, Track,
                               apply, module_rule, read_layer)
from codebreeze.defaults import default_diagram
from codebreeze.run import Exit, main
from codebreeze.snapshot import Snapshot

LAYER = """# Track: t
Name: The track
Columns: Entry | Core

How the track works.
Over two lines.

## Module: t/a
Label: Alpha
Column: Core
Owns: The alpha state
Never: Call beta
See: design/01-a.md; spec 3

Alpha does things: many of them.

## Module: t/missing
Label: Ghost

# Track: empty
Name: Nobody
"""


def no_project(_path):
    return None


def test_reading_sections_fields_and_prose():
    layer = read_layer({"t.md": LAYER}, Source.STATED, no_project)
    track, alpha, ghost, empty = layer.sections
    assert (track.subject, track.id, track.fields[Key.NAME], track.fields[Key.COLUMNS]) == \
        (Subject.TRACK, "t", "The track", "Entry | Core")
    assert track.prose == "How the track works. Over two lines."
    assert (alpha.subject, alpha.id, alpha.fields[Key.LABEL], alpha.line) == (Subject.MODULE, "t/a", "Alpha", 8)
    # A blank line ends the fields: prose that looks like "Words: more" stays prose.
    assert alpha.prose == "Alpha does things: many of them."
    assert layer.problems == ()


def test_unknown_fields_and_bad_settings_are_problems():
    layer = read_layer({"t.md": "## Module: x\nColour: red\n", "config.toml": "[[module]]\nid = 3\n"},
                       Source.STATED, no_project)
    assert any("unknown field 'Colour'" in p for p in layer.problems)
    assert any("needs an id and a list of files" in p for p in layer.problems)


def test_module_rules_use_globs_and_come_before_the_fallback():
    layer = read_layer({"config.toml": '[[module]]\nid = "t/wiring"\nfiles = ["t/src/app.ts", "t/src/*.config.ts"]\n'
                                       '[[module]]\nid = "t/deep"\nfiles = ["t/lib/**/*.kt"]\n'}, Source.STATED, no_project)
    assert layer.rules == (ModuleRule("t/wiring", ("t/src/app.ts", "t/src/*.config.ts")),
                           ModuleRule("t/deep", ("t/lib/**/*.kt",)))
    of = module_rule((layer,), lambda p: None if "node_modules" in p else p.rsplit("/", 1)[0])
    assert of("t/src/app.ts") == "t/wiring"
    assert of("t/src/vite.config.ts") == "t/wiring"
    assert of("t/src/sub/x.config.ts") == "t/src/sub"
    assert of("t/lib/a/b/C.kt") == "t/deep" and of("t/lib/C.kt") == "t/deep"
    folder = read_layer({"config.toml": '[[module]]\nid = "all"\nfiles = ["t/lib/**"]\n'}, Source.STATED, no_project)
    assert folder.rules[0].matches("t/lib") and folder.rules[0].matches("t/lib/x/y.kt")
    assert not folder.rules[0].matches("t/library/y.kt")
    assert of("t/src/node_modules/app.ts") is None


def test_explicit_rules_win_over_implied_ones():
    implied = read_layer({"config.toml": '[[module]]\nid = "from-docs"\nfiles = ["a/*"]\n'}, Source.DOCS, no_project)
    explicit = read_layer({"config.toml": '[[module]]\nid = "stated"\nfiles = ["a/*"]\n'}, Source.STATED, no_project)
    assert module_rule((implied, explicit), lambda p: "x")("a/f.ts") == "stated"


def config_of(*modules):
    infos = {m: ModuleInfo("t", m, column, row, Text(f"default {m}", Source.CODE, ""))
             for row, (m, column) in enumerate(modules)}
    return MapConfig((Track("t", "t", Text("", Source.CODE, ""), ()),), infos)


def test_apply_lays_a_layer_over_the_defaults():
    layer = read_layer({"codebreeze/t.md": LAYER}, Source.STATED, no_project)
    applied = apply(config_of(("t/a", 0), ("t/b", 3)), layer, frozenset({"design/01-a.md"}))
    c = applied.config
    assert [(t.id, t.name, t.columns) for t in c.tracks] == [("t", "The track", ("Entry", "Core"))]
    assert c.tracks[0].intro == Text("How the track works. Over two lines.", Source.STATED, "codebreeze/t.md")
    a = c.modules["t/a"]
    assert (a.label, a.column) == ("Alpha", 1)
    assert a.description == Text("Alpha does things: many of them.", Source.STATED, "codebreeze/t.md")
    assert a.owns.value == "The alpha state" and a.never.value == "Call beta"
    assert a.references == (Reference("design/01-a.md", "design/01-a.md"), Reference("spec 3", None))
    # Unstated fields keep the defaults; a column past the track's last is brought into it.
    b = c.modules["t/b"]
    assert (b.label, b.column, b.description.source) == ("t/b", 1, Source.CODE)
    # A module the layer places in a column comes first in it.
    assert (a.row, b.row) == (0, 1)
    assert any("no module 't/missing'" in p for p in applied.problems)
    assert any("track 'empty' has no modules" in p for p in applied.problems)


def test_implied_text_carries_no_link():
    layer = read_layer({"t.md": LAYER}, Source.DOCS, no_project)
    a = apply(config_of(("t/a", 0)), layer, frozenset()).config.modules["t/a"]
    assert a.description == Text("Alpha does things: many of them.", Source.DOCS, "")


def test_column_by_number_and_unknown_column():
    layer = read_layer({"t.md": "# Track: t\nColumns: A | B | C\n\n## Module: t/a\nColumn: 3\n\n## Module: t/b\nColumn: Z\n"},
                       Source.STATED, no_project)
    applied = apply(config_of(("t/a", 0), ("t/b", 1)), layer, frozenset())
    assert applied.config.modules["t/a"].column == 2
    assert applied.config.modules["t/b"].column == 1
    assert any("no column 'Z'" in p for p in applied.problems)


def test_a_module_can_move_to_another_track():
    layer = read_layer({"t.md": "## Module: t/a\nTrack: other\n"}, Source.STATED, no_project)
    c = apply(config_of(("t/a", 0), ("t/b", 0)), layer, frozenset()).config
    assert [t.id for t in c.tracks] == ["t", "other"]
    assert c.modules["t/a"].track == "other"


def test_diagram_from_the_settings_or_the_architecture_doc(repo):
    doc = "# Arch\n\n```mermaid\nflowchart LR\n  A --> B\n```\n"
    repo.commit({"design/00-architecture.md": doc, "x.ts": "export const x = 1;\n"})
    with Snapshot.open(repo.path, "main") as snap:
        assert default_diagram(snap) == Text("flowchart LR\n  A --> B", Source.DOCS, "design/00-architecture.md")
    layer = read_layer({"config.toml": 'diagram = "docs/system.mmd"'}, Source.STATED,
                       {"docs/system.mmd": "flowchart TD\n  X --> Y\n"}.get)
    assert layer.diagram == Text("flowchart TD\n  X --> Y", Source.STATED, "docs/system.mmd")


def test_run_draws_with_the_repository_layer_and_an_implied_one(repo, tmp_path, capsys):
    repo.commit({
        "t/src/app.ts": 'import { b } from "./b.ts";\nexport const a = 1;\n',
        "t/src/b.ts": "export const b = 1;\n",
        "codebreeze/config.toml": '[[module]]\nid = "t/wiring"\nfiles = ["t/src/app.ts"]\n',
        "codebreeze/t.md": "# Track: t\nColumns: Entry | Core\n\n## Module: t/wiring\nLabel: Wiring\nColumn: Entry\n"
                           "Owns: The app\n\nWires it.\n",
    })
    implied = tmp_path / "implied"
    implied.mkdir()
    (implied / "t.md").write_text("## Module: t/wiring\nLabel: From docs\nNever: Sell\n\n## Module: t/src\nLabel: Core code\n"
                                  "Column: Core\n\n## Module: t/nope\n")
    assert main(["--repo", str(repo.path), "--out", str(tmp_path / "out"), "--implied", str(implied)]) == Exit.OK
    assert "there is no module 't/nope'" in capsys.readouterr().err
    data = json.loads((tmp_path / "out" / site.DATA).read_text())
    mods = {m["id"]: m for m in data["modules"]}
    wiring = mods["t/wiring"]
    assert (wiring["label"], wiring["column"]) == ("Wiring", 0)  # stated beats implied
    assert wiring["owns"] == {"text": "The app", "source": "stated", "origin": "codebreeze/t.md"}
    assert wiring["never"] == {"text": "Sell", "source": "docs", "origin": ""}  # implied fills what isn't stated
    assert (mods["t/src"]["label"], mods["t/src"]["column"]) == ("Core code", 1)
    assert data["tracks"][0]["columns"] == ["Entry", "Core"]
    assert data["dependencies"] == [["t/wiring", "t/src", 1]]
    assert data["diagram"] == {"text": "", "source": "code", "origin": ""}
    assert (tmp_path / "out" / "implied" / "t.md").read_text().startswith("## Module: t/wiring")
