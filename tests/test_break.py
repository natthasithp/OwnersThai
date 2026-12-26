# SPDX-License-Identifier: MIT
"""Any input: no exception, clean text, linear time."""
import time

from hypothesis import example, given, settings, strategies as st

from ownersthai import read_bytes, read_header

NAMES = st.sampled_from([None, "", "utf-8", "us-ascii", "iso-8859-1", "windows-874", "tis-620", "gb2312", "utf-7", "utf-16", "punycode", "made-up", "\x00", "ก"])
THAI = st.text(st.sampled_from([chr(c) for c in range(0xE01, 0xE5C) if c not in range(0xE3B, 0xE3F)] + list(" .-/09Az")), min_size=1, max_size=60)


@settings(max_examples=400, deadline=None)
@given(st.binary(max_size=80), NAMES)
def test_never_raises_on_bytes(raw, name):
    got = read_bytes(raw, name)
    got.text.encode("utf-8")
    assert got.why and (not got.sure or got.other is None)
    assert got.other is None or got.other != got.text


@settings(max_examples=400, deadline=None)
@given(st.text(max_size=60) | st.binary(max_size=60) | st.text("=?BbQq-wx874utf8 \r\n\t", max_size=60))
def test_never_raises_on_headers(value):
    read_header(value).text.encode("utf-8")


@settings(max_examples=400, deadline=None)
@given(THAI)
def test_a_right_name_gives_the_text_back(text):
    assert read_bytes(text.encode("cp874"), "windows-874").text == text or not text.encode("cp874").isascii() and _is_utf8(text.encode("cp874"))
    assert read_bytes(text.encode("utf-8"), "windows-874").text == text


def _is_utf8(raw):
    try:
        return any("\u0e00" < c < "\u0e7f" for c in raw.decode("utf-8"))
    except UnicodeDecodeError:
        return False


ACCENTS = st.text(st.sampled_from("éèàçñöüßØÆÉÈÀÇÑÖÜåÅ"), max_size=3)
WORD = st.tuples(ACCENTS, st.sampled_from("abcXYZ"), ACCENTS).map("".join)


@example("aÀÑÑ « « aÀÀÑ")
@settings(max_examples=400, deadline=None)
@given(st.lists(WORD | st.sampled_from(["€5", "£20", "–", "10 °C", "«", "»", "¿"]), min_size=1, max_size=8).map(" ".join))
def test_western_words_with_their_name_never_become_thai(text):
    raw = text.encode("cp1252")
    assert read_bytes(raw, "windows-1252").text in (text, raw.decode("utf-8", "ignore"))


def test_long_input_takes_linear_time():
    for unit in ("ก", "กา ", "เ", "ก.", "่", "é ", "éa", "à", "àé ", "Àé"):
        raw = (unit.encode("cp874") if ord(unit[0]) > 0xE00 else unit.encode("cp1252")) * 40_000
        for name in ("", "iso-8859-1", "windows-874"):
            start = time.process_time()
            read_bytes(raw, name)
            assert time.process_time() - start < 2, (unit, name)
    for text in ("=?" * 50_000, "=?utf-8?q?a?= " * 2_000, "\r\n " * 50_000, " " * 100_000, "a" + "\t" * 100_000 + "b", " \r" * 50_000):
        start = time.process_time()
        read_header(text)
        assert time.process_time() - start < 2, text[:12]
