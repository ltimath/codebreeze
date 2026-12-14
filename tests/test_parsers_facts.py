"""The helpers every parser shares (design/02)."""

from codebreeze.parsers.facts import SUMMARY_MAX, DeclKind, doc_text, summary


def test_doc_text_drops_markers_and_link_brackets():
    assert doc_text("/**\n * Uses [Foo] and {@link bar}.\n * More.\n */") == "Uses Foo and bar. More."
    assert doc_text("// One.\n// Two.") == "One. Two."


def test_summary_adds_sentences_until_long_enough_and_drops_tags():
    short = "Short. " * 3
    assert summary(short + "@param x the x") == "Short. Short. Short."
    long = "A first sentence that is long enough on its own to make a summary of ninety characters or more. Second."
    assert summary(long) == long.removesuffix(" Second.")


def test_summary_runs_past_a_colon():
    assert summary("Does this: one thing. And then the other thing, which is longer than the first by quite a lot.") \
        == "Does this: one thing. And then the other thing, which is longer than the first by quite a lot."


def test_summary_is_cut_at_the_limit():
    text = "word " * 200
    out = summary(text)
    assert len(out) <= SUMMARY_MAX + 1 and out.endswith("…")


def test_types_and_values():
    assert {k for k in DeclKind if k.is_type} == {
        DeclKind.CLASS, DeclKind.DATA_CLASS, DeclKind.SEALED_CLASS, DeclKind.SEALED_INTERFACE, DeclKind.ENUM,
        DeclKind.INTERFACE, DeclKind.OBJECT, DeclKind.TYPE_ALIAS,
    }
