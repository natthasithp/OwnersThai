# SPDX-License-Identifier: MIT
import base64
import email
import email.policy
import subprocess
import sys
import time
from urllib.parse import quote

import pytest

from ownersthai import read_filename, read_header, read_part

NAME, WEST = "ใบเสนอราคา กล้วยหอม.pdf", "Größe déjà vu.pdf"
POLICIES = [email.policy.compat32, email.policy.default]
CASES = [(NAME, "cp874", n) for n in ("windows-874", "tis-620", "iso-8859-11", "iso-8859-1", "us-ascii", "utf-8", "x-made-up")] + [
    (NAME, "utf-8", "windows-874"), (NAME, "utf-8", "iso-8859-1"), (NAME, "utf-8", "utf-8"), (WEST, "cp1252", "iso-8859-1"), (WEST, "cp1252", "windows-1252"),
    (WEST, "utf-8", "utf-8")]


def word(raw, name, how="B"):
    body = base64.b64encode(raw) if how == "B" else b"".join(b"=%02X" % c for c in raw)
    return b"=?%s?%s?%s?=" % (name.encode(), how.encode(), body)


def parts(head, disposition, body=b"x", charset=b"", policy=email.policy.compat32, cte=b"base64", kind=b"application/pdf"):
    if cte == b"base64":
        body = base64.encodebytes(body)
    raw = (b"From: a@example.com\r\nSubject: " + head + b'\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary="q"\r\n\r\n--q\r\n'
           b"Content-Type: text/plain" + charset + b"\r\nContent-Transfer-Encoding: " + cte + b"\r\n\r\n" + body + b"\r\n--q\r\nContent-Type: " + kind
           + (b"\r\nContent-Disposition: " + disposition if disposition else b"") + b"\r\n\r\nx\r\n--q--\r\n")
    msg = email.message_from_bytes(raw, policy=policy)
    subject = next(v for k, v in msg.raw_items() if k == "Subject")
    return subject, *msg.get_payload()


@pytest.mark.parametrize("policy", POLICIES, ids=["compat32", "default"])
@pytest.mark.parametrize("text,codec,name", CASES)
def test_a_whole_mail(text, codec, name, policy):
    raw = text.encode(codec)
    charset = b'; charset="%s"' % name.encode()
    for how in "BQ":
        subject, body, file = parts(word(raw, name, how), b'attachment; filename="' + word(raw, name, how) + b'"', raw, charset, policy)
        assert (read_header(subject).text, read_part(body).text.strip(), read_filename(file).text) == (text, text, text)
    subject, body, file = parts(raw, b'attachment; filename="' + raw + b'"', raw, charset, policy, b"8bit")
    assert (read_header(subject).text, read_part(body).text.strip(), read_filename(file).text) == (text, text, text)
    file = parts(b"x", b"attachment; filename*=" + name.encode() + b"''" + quote(raw).encode(), policy=policy)[2]
    assert read_filename(file).text == text


@pytest.mark.parametrize("policy", POLICIES, ids=["compat32", "default"])
def test_other_places_of_a_file_name(policy):
    raw = NAME.encode("cp874")
    assert read_filename(parts(b"x", None, kind=b'application/pdf; name="' + raw + b'"', policy=policy)[2]).text == NAME
    half = quote(raw[:7]).encode(), quote(raw[7:]).encode()
    split = b"attachment; filename*0*=windows-874''" + half[0] + b"; filename*1*=" + half[1]
    assert read_filename(parts(b"x", split, policy=policy)[2]).text == NAME
    assert read_filename(parts(b"x", b'attachment; filename="a b.pdf"', policy=policy)[2]).text == "a b.pdf"
    nothing = read_filename(parts(b"x", b"inline", policy=policy)[2])
    assert nothing.text == "" and nothing.sure


def test_header_as_the_email_package_gives_it():
    raw = b"Subject: " + "ใบสั่งซื้อ".encode("cp874") + b"\r\n\r\n"
    assert read_header(email.message_from_bytes(raw)["subject"]).text == "ใบสั่งซื้อ"                 # a Header object
    assert read_header("ใบสั่งซื้อ".encode("cp874")).text == "ใบสั่งซื้อ"
    assert read_header(None).text == read_header("").text == "" and read_header("Re: PO 7").text == "Re: PO 7"


def test_spaces_between_words_and_plain_text():
    w = word("แมว".encode("cp874"), "windows-874").decode()
    assert read_header("=?utf-8?q?a?= plain " + w).text == "a plain แมว"
    assert read_header(w + " " + w).text == "แมวแมว"                                              # RFC 2047: the blank between two words is none
    assert read_header(w + "\r\n " + w).text == "แมวแมว"
    assert read_header(w + " <a@example.com>").text == "แมว <a@example.com>"
    assert read_header(w + "<a@example.com>").text == "แมว <a@example.com>"
    assert read_header("a long subject\r\n that goes on").text == "a long subject that goes on"
    assert read_header("ส้ม " + w).text == "ส้ม แมว"


def test_a_letter_cut_in_two_by_the_sender():
    raw = "กล้วยหอม".encode()
    assert read_header((word(raw[:7], "utf-8") + b" " + word(raw[7:], "utf-8")).decode()).text == "กล้วยหอม"


def test_doubt_in_one_word_is_doubt_in_the_header():
    got = read_header((b"Re: " + word("ถนน".encode("cp874"), "iso-8859-1")).decode())
    assert not got.sure and got.other == "Re: ถนน"
    assert read_header((b"Re: " + word("café".encode("latin-1"), "iso-8859-1")).decode()).sure
    mixed = read_header("ถนน ".encode("cp874") + word("แมว".encode(), "utf-8"))
    assert (mixed.text, mixed.sure) == ("ถนน แมว", False)
    file = parts(b"x", b'attachment; filename="' + "ถนน".encode("cp874") + b'"')[2]
    got = read_filename(file)
    assert (got.text, got.sure) == ("ถนน", False)


def test_a_part_parsed_from_text():
    assert read_part(email.message_from_string("Content-Type: text/plain; charset=windows-874\n\nแมวส้ม")).text == "แมวส้ม"


@pytest.mark.parametrize("broken", ["=?windows-874?B?a?=", "=?windows-874?B?====?=", "=??B??=", "=?x?Q?=ZZ?=", "=?utf-8*th?Q?=E0=B8=81?=", "=?", "\udcff\udcfe=?a?b?c?=", "\ud800"])
def test_broken_headers_do_not_raise(broken):
    for value in (broken, broken.encode("utf-8", "surrogatepass")):
        read_header(value).text.encode("utf-8")


def test_strange_parts_do_not_raise():
    whole = email.message_from_bytes(b"Content-Type: multipart/mixed; boundary=q\r\n\r\n--q\r\n\r\nx\r\n--q--")
    assert read_part(whole).text == "" and read_filename(whole).text == ""
    for part in (None, 5, email.message_from_bytes(b""), email.message_from_bytes(b"Content-Type: ;;;name*=x'y\r\n\r\n")):
        assert isinstance(read_part(part).text, str) and isinstance(read_filename(part).text, str)


def test_python_learns_the_names_only_when_asked():
    code = ("import ownersthai as o\ntry:\n    b'\\xa1'.decode('x-windows-874'); print('known')\nexcept LookupError:\n    print('unknown')\n"
            "o.register_codecs(); o.register_codecs(); print(ascii(b'\\xa1'.decode('windows-874')), ascii(b'\\xa1'.decode('x-windows-874')))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()
    assert out[0] == "unknown" and out[1:] == ["'\\u0e01'"] * 2


def test_the_default_policy_has_lost_the_subject_already():
    mail = email.message_from_bytes(b"Subject: " + "ราคา".encode("cp874") + b"\n\nx", policy=email.policy.default)
    assert not read_header(mail["Subject"]).sure
    assert read_header(dict(mail.raw_items())["Subject"]).text == "ราคา"


def test_no_blank_is_added_beside_an_encoded_word():
    word = "=?utf-8?B?4LiZ4Lih?="
    assert read_header("(%s)" % word).text == "(นม)"
    assert read_header("a%sb" % word).text == "aนมb"
    assert read_header("[%s]" % word).text == "[นม]" and read_header("%s.pdf" % word).text == "นม.pdf"
    assert read_header('"%s" <a@example.com>' % word).text == '"นม" <a@example.com>'


@pytest.mark.parametrize("value, text", [("=?x?b?!!!?=", ""), ("Re: =?utf-8?b?!!!?=", "Re: ")])
def test_an_encoded_word_that_cannot_be_decoded_is_not_sure(value, text):
    got = read_header(value)
    assert (got.text, got.sure, got.other) == (text, False, value)
    assert read_header("=?utf-8?b??=").sure


@pytest.mark.parametrize("value, text", [
    ("Order for the\r\n long list", "Order for the long list"), ("Order\n\tnext", "Order next"), ("Order \r\n  next", "Order next"), ("ส้ม\r\n แมว", "ส้ม แมว"),
    ("a\r\n \r\n b", "a b"), ("=?utf-8?Q?Order_?= 123", "Order 123"), ("=?utf-8?Q?=E0=B8=81_?=\r\n plain", "ก plain"), ("Re: \r\n =?utf-8?Q?_a?=", "Re: a"),
    ("=?utf-8?Q?Order_?=\r\n =?utf-8?Q?two?=", "Order two"), ("=?utf-8?Q?a=0D=0A_b?=", "a b"), ("a  b", "a  b"), ("(=?utf-8?Q?_a_?=)", "( a )"), ("=?utf-8?Q?Order_?=9\r\n =?utf-8?Q?_kg?=", "Order 9 kg"), ("=?utf-8?Q?Order_?=x-9.pdf", "Order x-9.pdf"),
    ("No.=?utf-8?Q?_9_?= =?utf-8?Q?kg_?= x", "No. 9 kg x"), ("=?utf-8?Q?Order_?=<a@example.com>", "Order <a@example.com>"),
    ("a =?utf-8?Q?b?= c", "a b c"), ("a\r\n", "a"), ("\r\n a", "a"), ("a\r\n\t", "a"), ("\r\n =?utf-8?Q?a?=\r\n ", "a"), (" a ", " a "), ("=?utf-8?Q?_a_?=", " a ")])
def test_a_folded_header_is_one_line_without_doubled_blanks(value, text):
    assert read_header(value).text == text


def test_folded_file_names_and_the_second_reading():
    assert read_filename(parts(b"x", b'attachment; filename="long\r\n name.pdf"')[2]).text == "long name.pdf"
    assert read_filename(parts(b"x", b"attachment; filename*=utf-8''a%0D%0A%20b.pdf")[2]).text == "a b.pdf"
    got = read_header("ถนน\r\n ถนน".encode("cp874"))
    assert (got.text, got.sure) == ("ถนน ถนน", False) and "\n" not in got.other
    got = read_header(word("ถนน ".encode("cp874"), "iso-8859-1").decode() + " 5")
    assert got.other == "ถนน 5"


def test_a_header_of_endless_encoded_words_is_shown_as_it_came():
    value = "(=?a?q?b?=)" * 40_000
    start = time.process_time()
    got = read_header(value)
    assert (got.text, got.sure) == (value, False) and time.process_time() - start < 2
    assert read_header("=?utf-8?q?a?= " * 2_000).text.strip() == "a" * 2_000
