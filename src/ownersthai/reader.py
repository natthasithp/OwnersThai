# SPDX-License-Identifier: MIT
"""The order of trust: plain ASCII, UTF-8 that proves itself, a charset name that says something, then the bytes themselves."""
from __future__ import annotations

import codecs
import logging
import re
from dataclasses import dataclass
from email.header import Header, decode_header
from email.message import Message

LOG = logging.getLogger(__name__)

# cp874 = windows-874 = TIS-620 plus the Windows punctuation (curly quotes, dash, ellipsis, euro): every Thai name is read with it
_THAI_NAMES = frozenset({
    "windows-874", "x-windows-874", "win-874", "windows874", "cp874", "cp-874", "874", "ms874", "ms-874", "ibm874", "ibm-874",
    "tis-620", "tis620", "tis-620-0", "tis-620-2533", "tis620-2533", "tis620.2533", "iso-ir-166", "iso-8859-11", "iso8859-11"})
# names that programs write without looking at the text
_ASCII_NAMES = frozenset({"us-ascii", "ascii"})
_WESTERN_NAMES = frozenset({"iso-8859-1", "iso8859-1", "latin-1", "latin1", "windows-1252", "cp1252"})
_UTF8_NAMES = frozenset({"utf-8", "utf8"})
_NO_NAME = frozenset({"", "unknown-8bit", "unknown", "x-unknown"})
_WEAK_NAMES = _ASCII_NAMES | _WESTERN_NAMES | _UTF8_NAMES | _NO_NAME
# Python codecs that are no charset of a mail: they run escapes, or take very long on long input
_NOT_A_CHARSET = frozenset({"idna", "punycode", "unicode-escape", "raw-unicode-escape", "undefined", "mbcs", "oem"})

_CONSONANT = "\u0e01-\u0e2e"
_LETTER = "\u0e01-\u0e3a\u0e3f-\u0e5b"
_SPELT = "\u0e01-\u0e3a\u0e40-\u0e4e"                                            # letters and marks, no digits
_THAI = re.compile("[%s]" % _LETTER)
_RUN = re.compile("(?<![A-Za-z{0}])[{0}]+(?![A-Za-z{0}])".format(_LETTER))
_MARK = re.compile("[\u0e30-\u0e39\u0e40-\u0e4e]")                              # vowels and tone marks
_PLAIN_CONSONANT = re.compile("[\u0e01\u0e02\u0e04\u0e06-\u0e2e]")               # without the two letters out of use: bytes of the pound and yen signs
_ABBREVIATION = re.compile("(?<![A-Za-z{0}])(?:[{0}]{{1,4}}\\.){{2}}".format(_LETTER))
# what Thai spelling never has
_MISSPELT = re.compile(
    "(?:(?<![{c}])[\u0e31\u0e34-\u0e3a\u0e47]"                                   # a vowel above or below, on no consonant
    "|(?<![{c}\u0e31\u0e34-\u0e39\u0e4d])[\u0e48-\u0e4b]|(?<![{c}])\u0e4d"          # a tone mark or ring on nothing
    "|(?<![{c}\u0e34\u0e38])\u0e4c"                                              # a silencer on nothing
    "|(?<![{c}\u0e48-\u0e4b\u0e32])\u0e30|(?<![{c}\u0e48-\u0e4b\u0e4d])[\u0e32\u0e33]"  # a following vowel after nothing
    "|(?<![\u0e24\u0e26])\u0e45"
    "|[\u0e40-\u0e44](?![\u0e40-\u0e44]{{0,2}}[{c}])"                                 # a leading vowel with no consonant behind it (one typed twice is common)
    "|[\u0e03\u0e05\u0e4e\u0e4f\u0e5a\u0e5b]"                                    # letters and signs out of use
    "|(?<=[{c}\u0e30-\u0e39\u0e47-\u0e4c])\u0e3f(?=[{c}\u0e30-\u0e4e])"                              # a baht sign inside a word
    "|[\u0e50-\u0e59](?=[\u0e30-\u0e4e])|(?<=[\u0e40-\u0e44])[\u0e50-\u0e59])".format(c=_CONSONANT))
# what people do type now and then, but bytes of other languages show far more often: never in a text that is surely Thai
_DOUBTFUL = re.compile(
    "(?:\u0e31(?![\u0e48-\u0e4b]?[%s])"                                          # the short a that needs a letter behind it
    "|(?<![\u0e01\u0e08\u0e0e\u0e0f\u0e14\u0e15\u0e1a\u0e1b\u0e2d])[\u0e34-\u0e39]?[\u0e4a\u0e4b]"   # the third and fourth tone mark on a letter that never has them
    "|[\u0e40-\u0e44]{2}|[%s][\u0e50-\u0e59]|[\u0e50-\u0e59][%s])" % (_CONSONANT, _SPELT, _SPELT))
_RARE = re.compile("[\u0e03\u0e05\u0e06\u0e0c\u0e0e-\u0e12\u0e24\u0e26\u0e2c\u0e2e\u0e2f\u0e45\u0e46\u0e4d]")
_EARLY = re.compile("[\u0e01-\u0e1e]")                                             # bytes below 0xC0: many in Thai, hardly any in Cyrillic, Greek or Arabic words
_LETTERS = re.compile("[%s]+" % _LETTER)
_TWICE = re.compile("([\u0e30-\u0e3a\u0e47-\u0e4e])\\1+")
_SURROGATE = re.compile("[\ud800-\udfff]")
_WORD = re.compile(r"=\?[^?]*\?[bBqQ]\?[^?\s]+\?=")                                # an encoded word that is not empty
_BYTE_SURROGATE = re.compile("[\udc80-\udcff]")
_FOLD = re.compile("(?<![ \t])[ \t]*[\r\n][ \t\r\n]*")                             # a line break in a header, with the blanks around it
# letters and signs outside ASCII; blanks, quotes and dashes part them
_HIGH = ("\u0080-\u009f\u00a2-\u00aa\u00ac-\u00b6\u00b8-\u00ba\u00bc-\u00be\u00c0-\u0192\u02c6\u02dc\u2020\u2021\u2030\u20ac\u2122")
_ACCENT = "\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u00ff\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192"
_ACCENTED = re.compile("[%s]" % _ACCENT)
_FOREIGN = re.compile("(?<![A-Za-z{0}])[{0}]{{2,}}(?![A-Za-z{0}])".format(_HIGH))   # a word without any plain letter
_ALONE = re.compile("(?<![A-Za-z{0}])[{1}](?![A-Za-z{0}])".format(_HIGH, _ACCENT))   # one accented letter by itself
_LONG = re.compile("[%s]{4,}" % _HIGH)                                            # so many in a row are in no western word
_MANY_WORDS = 5000                                                               # encoded words in a header: decode_header takes long on more


@dataclass(frozen=True)
class Reading:
    """What was read. `text` is always the best reading; when `sure` is False, show it with care or ask.
    `other` is the second possible reading, `encoding` the codec used, `why` one short English line."""
    text: str
    sure: bool = True
    encoding: str = "ascii"
    other: str | None = None
    why: str = ""

    def __post_init__(self):
        if self.sure and "\ufffd" in self.text:                                  # lost before it came here, or while reading: never sure
            object.__setattr__(self, "sure", False)
            object.__setattr__(self, "why", "a character is lost")

    def __str__(self) -> str:
        return self.text


def _norm(name) -> str:
    return str(name or "").strip().strip("\"'").lower().replace("_", "-")


def _strict(raw: bytes, codec: str) -> str | None:
    try:
        return raw.decode(codec)
    except UnicodeDecodeError:
        return None


def _count(letter: re.Pattern, text: str) -> int:
    """how many characters match, without a list of them all"""
    return len(text) - len(letter.sub("", text))


def _well_spelt(text: str, letters: int = 12) -> bool:
    """at most one break of Thai spelling per so many letters: people make typing mistakes too. A mark typed twice is no break."""
    return sum(1 for _ in _MISSPELT.finditer(_TWICE.sub(r"\1", text))) * letters <= _count(_THAI, text)


def _surely_thai(text: str, marked: list[str]) -> bool:
    """enough text, spelt well, with the share of vowels, tone marks and everyday letters that Thai has. Bytes of other
    languages can pass for spelling by chance, but Chinese, Japanese and Korean spread over all letters, the others keep to the late ones."""
    total, marks = _count(_THAI, text), _count(_MARK, text)
    return (sum(map(len, marked)) >= 6 and marks >= 3 and marks * 4 >= total and _count(_RARE, text) * 10 <= total
            and _count(_EARLY, "".join(marked)) * 6 >= sum(map(len, marked)) and _well_spelt(text, 25)
            and sum(1 for _ in _DOUBTFUL.finditer(text)) * 40 <= total)


def _thai(raw: bytes, western_name: bool, like_utf8: bool = False) -> tuple[str | None, bool, str | None]:
    """(the text if it is to be read as Thai, sure, the Thai text if it is at least possible).
    An accent of a western text stands next to Latin letters (café). A Thai run follows Thai spelling and stands apart. Thai typed
    against an English word has longer runs than accents do; under a western name it must be surely Thai as well, and never look like UTF-8."""
    text = _strict(raw, "cp874")
    if text is None or not _well_spelt(text, 4):
        return None, False, None
    runs, total = _RUN.findall(text), _count(_THAI, text)
    glued = sum(map(len, runs)) * 2 < total
    if glued:
        runs = [r for r in _LETTERS.findall(text) if len(r) >= 3 and _MARK.search(r)]
    apart = sum(map(len, runs))
    if apart * 2 < total:
        return None, False, None
    marked = [r for r in runs if len(r) >= 3 and _MARK.search(r)]
    kinds = len(set(_PLAIN_CONSONANT.findall("".join(runs))))
    pair = max(map(len, runs), default=0) >= 2 or _ABBREVIATION.search(text)
    possible = text if marked or pair else None
    if not _well_spelt(text):
        return None, False, possible
    if marked and glued and (like_utf8 or western_name and not _surely_thai(text, marked)):
        return None, False, text
    if marked:
        return text, _surely_thai(text, marked), text
    return text if not western_name and kinds >= 2 else None, False, possible


def _foreign(text: str) -> bool:
    """text read by a western name that looks like another alphabet: whole words of accented letters and signs. A western word has
    plain letters around its accents; only a few very short ones (\u00f6\u00f6, \u00e7\u00e0, \u00e0) have none, so those count only when they are most of it."""
    if any(len(set(w)) >= 3 for w in _LONG.findall(text)):
        return True
    words = [w for w in _FOREIGN.findall(text) if len(set(w)) >= 3 or len(w) >= 2 and _count(_ACCENTED, w) >= (1 if len(set(w)) > 1 else 2)]
    alone = _ALONE.findall(text)
    western = _count(_ACCENTED, text) - len(alone) - sum(_count(_ACCENTED, w) for w in words)
    return sum(map(len, words)) > western or western == 0 and len(set(alone)) >= 2


def _codec(name: str) -> str | None:
    """Python's own name of a charset, None when it has none"""
    try:
        return codecs.lookup(name).name
    except (LookupError, ValueError):
        return None                                                              # an unknown name is ordinary here: the bytes decide


def _named(raw: bytes, name: str) -> Reading | None:
    """a charset name that says something (gb2312, windows-1251, ...) is believed; None when Python cannot use it"""
    try:
        if _norm(codecs.lookup(name).name) in _NOT_A_CHARSET:
            return None
        text = raw.decode(name, "replace")
        exact = _strict(raw, name) is not None
    except (LookupError, ValueError) as e:
        LOG.info("charset name %r cannot be used (%s)", name[:40], type(e).__name__)
        return None
    if _SURROGATE.search(text):
        text, exact = _SURROGATE.sub("\ufffd", text), False
    if exact:
        return Reading(text, True, name, None, "the charset name fits the bytes")
    return Reading(text, False, name, _thai(raw, True)[2], "the charset name does not fit every byte")


def read_bytes(raw, charset=None, *, fallback: str = "cp1252") -> Reading:
    """bytes and the charset name the sender wrote (or None) -> Reading. Does not raise on any bytes or name.
    `fallback`: the codec that shows bytes which nothing explains; the reading is then never `sure`."""
    if not raw:
        return Reading("", why="empty")
    if isinstance(raw, str):
        return Reading(raw, encoding="", why="text already")
    raw, name = bytes(raw), _norm(charset)
    if name not in _THAI_NAMES | _WEAK_NAMES and _codec(name) in ("iso8859-1", "cp1252"):
        name = "iso-8859-1"                                                      # its other names: l1, cp819, ...
    known = name in _THAI_NAMES or name in _WEAK_NAMES
    if known and raw.isascii():
        return Reading(raw.decode("ascii"), why="plain ASCII")
    utf8 = _strict(raw, "utf-8")

    if name in _THAI_NAMES:
        # a short Thai word can be valid UTF-8 by chance: only Thai that comes out proves UTF-8
        if utf8 is not None and _THAI.search(utf8):
            return Reading(utf8, True, "utf-8", None, "UTF-8 under a Thai charset name")
        text = _strict(raw, "cp874")
        if text is not None and _well_spelt(text):
            return Reading(text, True, "cp874", None, "the charset name fits the bytes")
        return Reading(raw.decode("cp874", "replace"), False, "cp874", utf8 or _strict(raw, "cp1252"), "not spelt like Thai under a Thai charset name")

    if not known and utf8 is not None and _count(_THAI, utf8) >= 2:
        return Reading(utf8, True, "utf-8", None, "Thai in UTF-8 under another charset name")
    if not known:
        found = _named(raw, name)
        if found is not None:
            return found
    if utf8 is not None:
        other = _thai(raw, False)[2] if len(raw) <= 12 else None                # two or three Thai letters can be valid UTF-8 by chance
        return Reading(utf8, other is None, "utf-8", other, "valid UTF-8" if other is None else "short: valid UTF-8, and Thai letters as well")
    western = name in _WESTERN_NAMES
    damaged = raw.decode("utf-8", "replace")
    lost = damaged.count("\ufffd")
    whole = sum(c > "\x7f" for c in damaged) - lost
    thai, sure, possible = _thai(raw, western, whole >= 2 * lost)
    if whole >= (2 if thai is None else 4) * lost:                               # Thai letters make a few such characters by chance
        return Reading(damaged, False, "utf-8", thai or possible, "UTF-8 with damaged bytes")
    shown = "cp1252" if western or name in _ASCII_NAMES else fallback
    rest = raw.decode(shown, "replace")
    if thai is not None:
        sure = sure and whole < lost
        return Reading(thai, sure, "cp874", None if sure else rest, "the bytes read as Thai" if sure else "short: the bytes read as Thai, maybe by chance")
    if western:
        if possible is not None:
            return Reading(rest, False, "cp1252", possible, "western by its name, Thai letters as well")
        if _foreign(rest):
            return Reading(rest, False, "cp1252", None, "western by its name, but it looks like another alphabet")
        return Reading(rest, True, "cp1252", None, "the charset name fits the bytes")
    return Reading(rest, False, shown, possible, "no usable charset name, and not Thai")


def _join(parts: list[Reading]) -> Reading:
    """several readings in a row -> one; sure only when all are"""
    if len(parts) == 1:
        return parts[0]
    doubt = [p for p in parts if not p.sure]
    text = "".join(p.text for p in parts)
    if doubt:
        other = "".join(p.text if p.other is None else p.other for p in parts)
        return Reading(text, False, doubt[0].encoding, other if other != text else None, doubt[0].why)
    odd = [p for p in parts if p.encoding not in ("ascii", "")] or parts
    return Reading(text, True, odd[0].encoding, None, odd[0].why)


def _one_line(got: Reading) -> Reading:
    """a header folded over several lines -> one line; a line break at either end goes away with its blanks"""
    text, other = (t and _FOLD.sub(lambda m: " " if m.start() and m.end() < len(m.string) else "", t) for t in (got.text, got.other))
    return Reading(text, got.sure, got.encoding, other if other != text else None, got.why)


def _trim(got: Reading, left: bool, right: bool) -> Reading:
    """without the blank inside an encoded word, on the sides where the plain text beside it has its own"""
    def cut(text):
        text = text.lstrip() if left and text else text
        return text.rstrip() if right and text else text
    return Reading(cut(got.text), got.sure, got.encoding, cut(got.other), got.why)


def read_header(value, *, fallback: str = "cp1252") -> Reading:
    """a header value as the email package hands it over (str or Header), or its raw bytes -> Reading. Does not raise.
    Encoded words (=?charset?B?...?=) and raw 8-bit bytes may be mixed."""
    if not value:
        return Reading("", why="empty")
    try:
        first = Reading("")
        if isinstance(value, Header):                                            # raw 8-bit header, compat32 policy
            first = _join([read_bytes(b, c, fallback=fallback) for b, c in decode_header(value)])
        elif isinstance(value, (bytes, bytearray)):
            first = read_bytes(value, fallback=fallback)
        elif _BYTE_SURROGATE.search(str(value)):                                 # the same bytes, hidden in a str
            first = read_bytes(str(value).encode("utf-8", "surrogateescape"), fallback=fallback)
        else:
            first = Reading(_SURROGATE.sub("\ufffd", str(value)), not _SURROGATE.search(str(value)), "")
        first = _one_line(first)
        text = first.text
        if "=?" not in text:
            return first
        if text.count("=?") > _MANY_WORDS:
            return Reading(text, False, "", None, "too many encoded words")
        parts, before, empty = [], None, False
        pieces = decode_header(text)
        for i, (piece, name) in enumerate(pieces):
            if isinstance(piece, bytes) and name is None:                        # text between encoded words, escaped by decode_header
                piece = piece.decode("ascii") if text.isascii() else piece.decode("raw-unicode-escape")
            word = name is not None
            if not word:
                got = Reading(piece)
            else:
                got = _trim(read_bytes(piece, name, fallback=fallback), before is False and parts[-1].text[-1:].isspace(),
                            i + 1 < len(pieces) and pieces[i + 1][1] is None and pieces[i + 1][0][:1].isspace())
            ends = parts[-1].text[-1:] if parts else "", got.text[:1]
            if before and not word and ends[1] == "<" and not ends[0].isspace():     # name<address>
                parts.append(Reading(" "))
            parts.append(got)
            empty |= word and not piece
            before = word
        done = _one_line(_join(parts or [Reading("")]))
        if empty and _WORD.search(text):
            return Reading(done.text, False, "", text, "the encoded text cannot be decoded")
        return done if first.sure else Reading(done.text, False, first.encoding, done.other, first.why)
    except Exception as e:                                                       # noqa: BLE001  a header is outside input: show it as it came
        LOG.warning("read_header: %s", type(e).__name__)
        return Reading(_SURROGATE.sub("\ufffd", str(value)), False, "", None, "the header is broken")


def read_filename(part, *, fallback: str = "cp1252") -> Reading:
    """the attachment name of one mail part, an empty text when it has none. Does not raise. The name is not made safe for a disk."""
    try:
        clean, doubt = Message(), None
        for key, value in part.raw_items():                                      # get_filename() has lost raw 8-bit bytes already
            if key.lower() in ("content-disposition", "content-type"):
                value = str(value)
                if _BYTE_SURROGATE.search(value):
                    got = read_bytes(value.encode("utf-8", "surrogateescape"), fallback=fallback)
                    value, doubt = got.text, None if got.sure else got
                clean[key] = value
        for key, param in (("content-disposition", "filename"), ("content-type", "name")):
            name = clean.get_param(param, None, key)
            if name is None:
                continue
            if isinstance(name, tuple):                                          # RFC 2231: charset'language'percent-encoded bytes
                return _one_line(read_bytes(name[2].encode("latin-1", "replace"), name[0], fallback=fallback))
            found = read_header(name, fallback=fallback)
            if doubt is None:
                return found
            other = None
            if doubt.other:
                second = Message()
                second[key] = doubt.other
                other = second.get_param(param, None, key)
            return Reading(found.text, False, doubt.encoding, other if isinstance(other, str) else None, doubt.why)
        return Reading("", why="no name")
    except Exception as e:                                                       # noqa: BLE001  a mail part is outside input
        LOG.warning("read_filename: %s", type(e).__name__)
        return Reading("", False, "", None, "the header is broken")


def read_part(part, *, fallback: str = "cp1252") -> Reading:
    """the text of one part that is not multipart -> Reading. Does not raise. HTML stays HTML."""
    try:
        raw = part.get_payload(decode=True)
        if raw is None:
            return Reading("", why="no text of its own")
        stored = getattr(part, "_payload", None)                               # get_payload() would decode it, with losses
        if isinstance(stored, str) and not stored.isascii() and not _SURROGATE.search(stored):
            return Reading(stored, encoding="", why="text already")              # the mail was parsed from a str, not from bytes
        return read_bytes(raw, part.get_content_charset(), fallback=fallback)
    except Exception as e:                                                       # noqa: BLE001  a mail part is outside input
        LOG.warning("read_part: %s", type(e).__name__)
        return Reading("", False, "", None, "the part is broken")


def _search(name: str):
    return codecs.lookup("cp874") if _norm(name) in _THAI_NAMES - {"cp874"} else None


_registered = False


def register_codecs() -> None:
    """Optional: teach Python itself the name windows-874 and its relatives, for bytes.decode() and the email package.
    It counts for the whole process, so importing this package does not do it."""
    global _registered
    if not _registered:
        codecs.register(_search)
        _registered = True
