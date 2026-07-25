"""Tests for the tokenizer abstraction."""

import math

import pytest

from repolens.tokenizer import (
    CharTokenizer,
    HeuristicTokenizer,
    Tokenizer,
    available_tokenizers,
    get_tokenizer,
    register_tokenizer,
)


@pytest.mark.parametrize("name", ["heuristic", "char"])
def test_registered_names_available(name):
    assert name in available_tokenizers()


def test_get_default_is_heuristic():
    assert get_tokenizer().name == "heuristic"


def test_get_unknown_raises():
    with pytest.raises(KeyError):
        get_tokenizer("does-not-exist")


@pytest.mark.parametrize("tok_name", ["heuristic", "char"])
def test_empty_string_zero_tokens(tok_name):
    assert get_tokenizer(tok_name).count("") == 0


@pytest.mark.parametrize(
    "text",
    ["a", "hello", "hello world", "a=b", "x + y", "def foo(): pass", "π≈3.14", "\n\n\n"],
)
def test_counts_are_nonnegative_int(text):
    for tok_name in ("heuristic", "char"):
        n = get_tokenizer(tok_name).count(text)
        assert isinstance(n, int)
        assert n >= 0


@pytest.mark.parametrize(
    "text",
    ["hello", "a b c", "x=1", "some_long_identifier_name", "()[]{}", "line\nline\n"],
)
def test_deterministic_counts(text):
    for tok_name in ("heuristic", "char"):
        t = get_tokenizer(tok_name)
        assert t.count(text) == t.count(text)


@pytest.mark.parametrize("ratio", [1, 2, 3, 4, 5, 8, 10])
def test_char_tokenizer_ratio(ratio):
    tok = CharTokenizer(ratio)
    text = "x" * 20
    assert tok.count(text) == math.ceil(20 / ratio)


def test_char_tokenizer_nonempty_at_least_one():
    assert CharTokenizer(100).count("ab") == 1


@pytest.mark.parametrize("bad", [0, -1, -0.5])
def test_char_tokenizer_rejects_nonpositive(bad):
    with pytest.raises(ValueError):
        CharTokenizer(bad)


def test_char_spec_string_form():
    tok = get_tokenizer("char:5")
    assert isinstance(tok, CharTokenizer)
    assert tok.chars_per_token == 5.0


def test_whitespace_is_free_heuristic():
    tok = HeuristicTokenizer()
    assert tok.count("   \n\t  ") == 0


@pytest.mark.parametrize(
    "punct,expected",
    [("(", 1), ("()", 2), ("[]{}", 4), ("a+b", 3), ("x=y", 3)],
)
def test_heuristic_punctuation_counts(punct, expected):
    assert HeuristicTokenizer().count(punct) == expected


@pytest.mark.parametrize(
    "word,expected",
    [("a", 1), ("abcd", 1), ("abcde", 2), ("abcdefgh", 2), ("abcdefghi", 3)],
)
def test_heuristic_word_chunking(word, expected):
    assert HeuristicTokenizer().count(word) == expected


def test_heuristic_encode_reassembles_words():
    tok = HeuristicTokenizer()
    pieces = tok.encode("hello world +")
    assert "".join(pieces) == "helloworld+"


def test_heuristic_encode_count_consistency():
    tok = HeuristicTokenizer()
    text = "def compute(a, b): return a + b"
    assert len(tok.encode(text)) == tok.count(text)


def test_char_encode_not_implemented():
    with pytest.raises(NotImplementedError):
        CharTokenizer().encode("x")


def test_base_count_not_implemented():
    with pytest.raises(NotImplementedError):
        Tokenizer().count("x")


def test_register_custom_tokenizer():
    class Const(Tokenizer):
        name = "const7"

        def count(self, text):
            return 7

    register_tokenizer("const7", Const)
    assert get_tokenizer("const7").count("anything") == 7
    assert "const7" in available_tokenizers()


def test_register_empty_name_rejected():
    with pytest.raises(ValueError):
        register_tokenizer("", HeuristicTokenizer)


@pytest.mark.parametrize("n", [1, 10, 100, 1000])
def test_char_scales_linearly(n):
    tok = CharTokenizer(1)
    assert tok.count("z" * n) == n


def test_longer_text_not_fewer_tokens_heuristic():
    tok = HeuristicTokenizer()
    short = tok.count("word")
    longer = tok.count("word word word")
    assert longer >= short


def test_repr_contains_name():
    assert "heuristic" in repr(HeuristicTokenizer())
