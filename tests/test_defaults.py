"""The default layer (design/04)."""

from codebreeze.builder import build
from codebreeze.config import Source, Text
from codebreeze.defaults import MAX_COLUMNS, default_config, mirror_of, module_of
from codebreeze.snapshot import Snapshot


def config(repo, files):
    repo.commit(files)
    with Snapshot.open(repo.path, "main") as snap:
        return default_config(build(snap, module_of, mirror_of), snap)


def ts(*imports, header=""):
    head = f"// {header}\n" if header else ""
    return head + "".join(f'import {{ x }} from "{i}";\n' for i in imports) + "export const x = 1;\n"


def test_one_track_per_top_level_folder(repo):
    c = config(repo, {"web/a.ts": ts(), "server/b.ts": ts(), "root.ts": ts()})
    assert [(t.id, t.name) for t in c.tracks] == [(".", "(root)"), ("server", "server"), ("web", "web")]
    assert {m: i.track for m, i in c.modules.items()} == {".": ".", "server": "server", "web": "web"}


def test_labels_drop_layout_segments_and_keep_what_tells_modules_apart(repo):
    k = "src/main/kotlin/app/x"
    c = config(repo, {
        f"m/core/{k}/core/sale/S.kt": "package app.x.core.sale\nclass S\n",
        f"m/core/{k}/core/plc/profile/P.kt": "package app.x.core.plc.profile\nclass P\n",
        f"m/app/{k}/sale/T.kt": "package app.x.sale\nclass T\n",
        f"m/app/{k}/A.kt": "package app.x\nclass A\n",
        f"m/serial/{k}/serial/Port.kt": "package app.x.serial\nclass Port\n",
        "web/src/a.ts": ts(), "web/src/api/b.ts": ts(), "web/vite.config.ts": ts(),
    })
    labels = {m: i.label for m, i in c.modules.items()}
    assert labels[f"m/core/{k}/core/sale"] == "core/sale"
    assert labels[f"m/core/{k}/core/plc/profile"] == "core/profile"
    assert labels[f"m/app/{k}/sale"] == "app/sale"
    assert labels[f"m/app/{k}"] == "app/x"
    assert labels[f"m/serial/{k}/serial"] == "serial"
    assert labels["web/src/api"] == "api"
    # web/src and web itself would both be "web": web/src shows its path within the track.
    assert (labels["web"], labels["web/src"]) == ("web", "src")


def test_columns_follow_dependency_order(repo):
    c = config(repo, {
        "t/ui/a.ts": ts("../logic/b.ts"),
        "t/logic/b.ts": ts("../core/c.ts", "../util/d.ts"),
        "t/core/c.ts": ts("../util/d.ts"),
        "t/util/d.ts": ts(),
        "t/alone/e.ts": ts(),
    })
    cols = {m: i.column for m, i in c.modules.items()}
    assert cols == {"t/ui": 0, "t/logic": 1, "t/core": 2, "t/util": 3, "t/alone": 3}
    assert [m for m, i in sorted(c.modules.items(), key=lambda x: x[1].row) if i.column == 3] == ["t/alone", "t/util"]


def test_modules_that_import_each_other_share_a_column(repo):
    c = config(repo, {"t/a/a.ts": ts("../b/b.ts"), "t/b/b.ts": ts("../a/a.ts", "../c/c.ts"), "t/c/c.ts": ts()})
    cols = {m: i.column for m, i in c.modules.items()}
    assert cols["t/a"] == cols["t/b"] == 0 and cols["t/c"] == 1


def test_a_deep_order_is_squeezed_into_the_maximum(repo):
    n = MAX_COLUMNS + 4
    files = {f"t/m{i}/f.ts": ts(f"../m{i + 1}/f.ts") if i < n - 1 else ts() for i in range(n)}
    cols = {m: i.column for m, i in config(repo, files).modules.items()}
    assert min(cols.values()) == 0 and max(cols.values()) == MAX_COLUMNS - 1
    assert [cols[f"t/m{i}"] for i in range(n)] == sorted(cols[f"t/m{i}"] for i in range(n))


def test_descriptions_come_from_readme_then_main_file_then_largest_file(repo):
    c = config(repo, {
        "t/a/README.md": "# Title\n\n![badge](x)\n\nThe a module.\nIt does a.\n\nMore.\n",
        "t/a/x.ts": ts(header="Not this."),
        "t/b/index.ts": ts(header="The b module."),
        "t/b/big.ts": ts(header="Bigger, but not the main file.") + "// " + "x" * 200 + "\n",
        "t/c/small.ts": ts(header="Small."),
        "t/c/large.ts": ts(header="Large.") + "// " + "x" * 200 + "\n",
        "t/d/plain.ts": ts(),
        "t/README.md": "The track.\n",
    })
    d = {m: i.description for m, i in c.modules.items()}
    assert d["t/a"] == Text("The a module. It does a.", Source.CODE, "t/a/README.md")
    assert d["t/b"] == Text("The b module.", Source.CODE, "t/b/index.ts")
    assert d["t/c"] == Text("Large.", Source.CODE, "t/c/large.ts")
    assert d["t/d"] == Text("", Source.CODE, "")
    assert c.tracks[0].intro == Text("The track.", Source.CODE, "t/README.md")


def test_a_file_named_like_its_folder_is_the_main_file(repo):
    c = config(repo, {"t/sale/Sale.kt": "// The sale.\npackage s\nclass Sale\n",
                      "t/sale/Bigger.kt": "// Bigger.\npackage s\nclass Bigger\n" + "// x\n" * 50})
    assert c.modules["t/sale"].description.origin == "t/sale/Sale.kt"
