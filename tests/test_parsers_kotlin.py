"""The Kotlin parser (design/02)."""

from codebreeze.parsers import DeclKind, kotlin


def parse(text, path="src/main/kotlin/a/File.kt"):
    return kotlin.parse(path, text)


def names(facts):
    return [(d.name, d.kind, d.owner) for d in facts.decls]


def test_every_kind_of_top_level_name():
    f = parse("""package a
class C
data class D(val x: Int)
sealed class S
sealed interface SI
enum class E { A }
interface I
fun interface F {
    fun run()
}
object O
fun f() = 1
val v = 1
const val K = 2
var w = 3
typealias T = Int
""")
    assert names(f)[:14] == [
        ("C", DeclKind.CLASS, None), ("D", DeclKind.DATA_CLASS, None), ("S", DeclKind.SEALED_CLASS, None),
        ("SI", DeclKind.SEALED_INTERFACE, None), ("E", DeclKind.ENUM, None), ("I", DeclKind.INTERFACE, None),
        ("F", DeclKind.INTERFACE, None), ("run", DeclKind.FUNCTION, "F"), ("O", DeclKind.OBJECT, None),
        ("f", DeclKind.FUNCTION, None), ("v", DeclKind.VALUE, None), ("K", DeclKind.VALUE, None),
        ("w", DeclKind.VARIABLE, None), ("T", DeclKind.TYPE_ALIAS, None),
    ]


def test_hidden_names_and_their_members_are_left_out():
    f = parse("""package a
private class P {
    fun inside() {}
}
internal fun i() {}
class C {
    private fun hidden() {}
    protected fun guarded() {}
    fun shown() {}
}
""")
    assert names(f) == [("C", DeclKind.CLASS, None), ("shown", DeclKind.FUNCTION, "C")]


def test_members_are_functions_and_types_of_top_level_types_only():
    f = parse("""package a
class C(val field: Int) {
    val property = 1
    fun method() {}
    data class Nested(val x: Int) {
        fun deeper() {}
    }
    object Single
    companion object {
        fun make() = C(1)
    }
}
""")
    assert names(f) == [
        ("C", DeclKind.CLASS, None), ("method", DeclKind.FUNCTION, "C"),
        ("Nested", DeclKind.DATA_CLASS, "C"), ("Single", DeclKind.OBJECT, "C"),
    ]


def test_a_syntax_error_is_flagged_and_names_before_it_are_kept():
    """Names after an error may be lost (design/02, "Failure cases"), so the file is flagged."""
    f = parse("package a\nclass Before\nclass Broken {\n    fun (\n}\nclass After\n")
    assert f.has_errors
    assert "Before" in {d.name for d in f.decls}


def test_an_extension_function_is_named_by_its_own_name():
    f = parse("package a\nfun <T> String.pad(t: T): String = this\n")
    assert names(f) == [("pad", DeclKind.FUNCTION, None)]


def test_line_signature_and_doc():
    f = parse("""package a

/**
 * Makes a [Thing] from its [id]. It is the only way to make one, so every Thing in the app comes from here.
 * More.
 */
@Deprecated("x")
fun make(
    id: Int,
): Thing = Thing(id)
""")
    d = f.decls[0]
    assert d.line == 8
    assert d.signature == '@Deprecated("x") fun make( id: Int, ): Thing'
    assert d.doc == "Makes a Thing from its id. It is the only way to make one, so every Thing in the app comes from here."


def test_a_doc_comment_belongs_only_to_the_declaration_right_after_it():
    f = parse("package a\n/** For a. */\nfun a() {}\nfun b() {}\n")
    assert [(d.name, d.doc) for d in f.decls] == [("a", "For a."), ("b", "")]


def test_header_is_the_leading_comment_first():
    f = parse("// The file's job.\n// More.\npackage a\n/** Doc of File. */\nclass File\n")
    assert f.header == "The file's job. More."


def test_header_falls_back_to_the_type_named_like_the_file_then_the_first_type():
    assert parse("package a\n/** Other. */\nclass Other\n/** Mine. */\nclass File\n").header == "Mine."
    assert parse("package a\nfun f() {}\n/** First type. */\nclass Other\n").header == "First type."
    assert parse("package a\nfun f() {}\n").header == ""


def test_imports_namespace_and_errors():
    f = parse("package a.b\nimport x.Y\nimport x.z.*\nimport q.R as S\nclass C\n")
    assert f.imports == ("x.Y", "x.z.*", "q.R")
    assert f.namespace == "a.b"
    assert not f.has_errors
    assert parse("package a\nclass C {\n").has_errors


def test_test_files():
    assert kotlin.is_test("app/src/test/kotlin/a/ATest.kt")
    assert kotlin.is_test("app/src/androidTest/kotlin/a/ATest.kt")
    assert kotlin.is_test("app/src/testDebug/kotlin/a/ATest.kt")
    assert not kotlin.is_test("app/src/main/kotlin/a/test/Helper.kt")


def test_resolver():
    facts = {
        "a/Types.kt": parse("package p.a\nclass Type {\n    class Nested\n}\nfun helper() {}\n"),
        "a/More.kt": parse("package p.a\nobject More\n"),
        "b/Other.kt": parse("package p.b\nclass Other\n"),
    }
    resolve = kotlin.resolver(facts, None)
    assert resolve("p.a.Type", "x") == {"a/Types.kt"}
    assert resolve("p.a.Type.Nested", "x") == {"a/Types.kt"}
    assert resolve("p.a.helper", "x") == {"a/Types.kt"}
    assert resolve("p.a.*", "x") == {"a/Types.kt", "a/More.kt"}
    assert resolve("p.a.Type.*", "x") == {"a/Types.kt"}
    assert resolve("kotlinx.coroutines.flow.Flow", "x") == frozenset()
