"""The change set (design/07)."""

from codebreeze.builder import build
from codebreeze.changes import ChangeKind, DependencyChange, FileStatus, Mark, change_set
from codebreeze.defaults import mirror_of, module_of
from codebreeze.snapshot import Snapshot

KT = """package p
/** Adds. */
fun add(a: Int, b: Int): Int {
    return a + b
}

/** A box. */
class Box(val x: Int) {
    fun get(): Int {
        return x
    }

    fun put(y: Int) {
        println(y)
    }
}

fun untouched() = 1
"""


def changes(repo, base_files, head_files, remove=()):
    base = repo.commit(base_files)
    repo.git("checkout", "-q", "-b", "pr")
    for path in remove:
        repo.git("rm", "-q", path)
    head = repo.commit(head_files)
    with Snapshot.open(repo.path, base) as b, Snapshot.open(repo.path, head) as h:
        return change_set(repo.path, b.commit, h.commit, build(b, module_of, mirror_of), build(h, module_of, mirror_of))


def marks(file_change):
    return [(n.decl.owner, n.decl.name, n.mark) for n in file_change.names]


def test_a_changed_body_signature_or_doc_marks_only_that_name(repo):
    head = (KT.replace("return a + b", "return b + a")
              .replace("fun put(y: Int)", "fun put(y: Long)")
              .replace("/** A box. */", "/** A box of one. */"))
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": head})
    [f] = cs.files
    assert (f.path, f.status, f.added, f.removed, f.module) == ("m/F.kt", FileStatus.CHANGED, 3, 3, "m")
    assert marks(f) == [(None, "add", Mark.CHANGED), (None, "Box", Mark.CHANGED), ("Box", "put", Mark.CHANGED)]


def test_a_member_change_does_not_mark_its_class(repo):
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": KT.replace("return x", "return x * 2")})
    assert marks(cs.files[0]) == [("Box", "get", Mark.CHANGED)]
    assert cs.files[0].lines_outside_names == 0


def test_changes_to_private_code_are_counted_outside_the_names(repo):
    base = "package p\nfun shown() = helper()\n\nprivate fun helper(): Int {\n    return 1\n}\n"
    cs = changes(repo, {"m/F.kt": base}, {"m/F.kt": base.replace("return 1", "return 2").replace("package p\n", "package p\n// note\n")})
    [f] = cs.files
    assert f.names == ()
    assert f.lines_outside_names == 2


def test_new_and_removed_names(repo):
    head = KT.replace("fun untouched() = 1\n", "fun added() = 2\n")
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": head})
    assert marks(cs.files[0]) == [(None, "added", Mark.NEW), (None, "untouched", Mark.REMOVED)]
    removed = cs.files[0].names[-1].decl
    assert removed.line == 18  # its line at the base


def test_added_removed_and_renamed_files(repo):
    base = {"m/Old.kt": "package p\nfun old() = 1\n", "m/Moved.kt": KT}
    head = {"m/New.kt": "package p\nfun fresh() = 1\n",
            "m/Moving.kt": KT.replace("return x", "return x + 0")}
    cs = changes(repo, base, head, remove=("m/Old.kt", "m/Moved.kt"))
    by_path = {f.path: f for f in cs.files}
    assert by_path["m/New.kt"].status is FileStatus.ADDED
    assert marks(by_path["m/New.kt"]) == [(None, "fresh", Mark.NEW)]
    assert by_path["m/Old.kt"].status is FileStatus.REMOVED
    assert marks(by_path["m/Old.kt"]) == [(None, "old", Mark.REMOVED)]
    moved = by_path["m/Moving.kt"]
    assert (moved.status, moved.old_path) == (FileStatus.RENAMED, "m/Moved.kt")
    assert marks(moved) == [("Box", "get", Mark.CHANGED)]


def test_overloads_are_told_apart(repo):
    base = "package p\nfun f(a: Int) = a\nfun f(a: String) = a\n"
    cs = changes(repo, {"m/F.kt": base}, {"m/F.kt": base.replace("fun f(a: String) = a", "fun f(a: String) = a + a")})
    [n] = cs.files[0].names
    assert (n.decl.name, n.decl.signature, n.mark) == ("f", "fun f(a: String)", Mark.CHANGED)


def test_other_files_and_tests(repo):
    base = {"web/src/a.ts": "export const a = 1;\n", "README.md": "Hi\n"}
    head = {"README.md": "Hello\n", "web/src/a.test.ts": 'import { a } from "./a.ts";\n', "logo.png": b"\x89PNG\x00\xff"}
    cs = changes(repo, base, head)
    assert cs.files == ()
    others = {o.path: o for o in cs.others}
    assert (others["README.md"].status, others["README.md"].added, others["README.md"].removed) == (FileStatus.CHANGED, 1, 1)
    assert others["web/src/a.test.ts"].tests_module == "web/src"
    assert (others["logo.png"].status, others["logo.png"].added, others["logo.png"].tests_module) == (FileStatus.ADDED, 0, None)


def test_dependencies_and_modules_added_and_removed(repo):
    base = {"t/ui/a.ts": 'import { b } from "../old/b.ts";\nexport const a = 1;\n', "t/old/b.ts": "export const b = 1;\n"}
    head = {"t/ui/a.ts": 'import { c } from "../core/c.ts";\nexport const a = 1;\n', "t/core/c.ts": "export const c = 1;\n"}
    cs = changes(repo, base, head, remove=("t/old/b.ts",))
    assert cs.dependencies == (DependencyChange("t/ui", "t/core", 1, Mark.NEW),
                               DependencyChange("t/ui", "t/old", 1, Mark.REMOVED))
    assert (cs.modules_added, cs.modules_removed) == (("t/core",), ("t/old",))
    # Only the import line changed in a.ts: its one name is untouched.
    assert [f.path for f in cs.files if f.names] == ["t/core/c.ts", "t/old/b.ts"]


def kinds(file_change):
    return [(n.decl.name, n.kind.value) for n in file_change.names]


def test_a_comment_or_doc_change_is_comments_only(repo):
    head = KT.replace("    return a + b", "    // the sum\n    return a + b").replace("/** Adds. */", "/** Adds two numbers. */")
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": head})
    [f] = cs.files
    assert f.kind is ChangeKind.COMMENTS
    assert kinds(f) == [("add", "comments only")]


def test_a_code_change_is_code(repo):
    head = KT.replace("fun untouched() = 1", "\nfun untouched() = 2")
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": head})
    assert cs.files[0].kind is ChangeKind.CODE
    assert kinds(cs.files[0]) == [("untouched", "code")]


def test_blank_lines_only_are_comments_only(repo):
    cs = changes(repo, {"m/G.kt": KT}, {"m/G.kt": KT.replace("\n\n/** A box. */", "\n\n\n/** A box. */")})
    assert cs.files[0].kind is ChangeKind.COMMENTS
    assert cs.files[0].names == ()


def test_deleting_a_line_of_code_is_code(repo):
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": KT.replace("        println(y)\n", "")})
    assert cs.files[0].kind is ChangeKind.CODE
    assert kinds(cs.files[0]) == [("put", "code")]


def test_replacing_code_with_a_comment_is_code(repo):
    cs = changes(repo, {"m/F.kt": KT}, {"m/F.kt": KT.replace("        println(y)", "        // println(y)")})
    assert kinds(cs.files[0]) == [("put", "code")]


def test_a_pure_rename_has_no_kind(repo):
    cs = changes(repo, {"m/Old.kt": KT}, {"m/New.kt": KT}, remove=("m/Old.kt",))
    [f] = cs.files
    assert (f.status, f.kind, f.names) == (FileStatus.RENAMED, None, ())
