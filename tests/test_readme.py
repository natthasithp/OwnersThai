# SPDX-License-Identifier: MIT
"""The README is run, so it cannot drift from the code."""
import os
import re

from ownersthai import read_bytes

README = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md"), encoding="utf-8").read()


def test_the_examples_run(capsys):
    first, mail = re.findall(r"```python\n(.*?)```", README, re.S)
    exec(first, {})
    assert capsys.readouterr().out == re.search(r"```\n\n```\n(.*?)```", README, re.S)[1]
    names: dict = {}
    exec(mail, names)
    raw = ("Subject: ใบสั่งซื้อ\r\nContent-Type: multipart/mixed; boundary=q\r\n\r\n--q\r\nContent-Type: text/plain\r\n\r\nส่งวันศุกร์\r\n--q\r\n"
           "Content-Disposition: attachment; filename=\"กล้วย.pdf\"\r\n\r\nx\r\n--q--\r\n").encode("cp874")
    got = names["read_mail"](raw)
    assert (got["subject"].text, [t.text for t in got["texts"]], [f.text for f in got["files"]]) == ("ใบสั่งซื้อ", ["ส่งวันศุกร์"], ["กล้วย.pdf"])


def test_the_garbled_example_and_the_way_back():
    garbled = re.search(r"arrives as `(\S+)`", README)[1]
    assert read_bytes(garbled.encode("latin-1"), "iso-8859-1").text == "ใบเสนอราคา"
