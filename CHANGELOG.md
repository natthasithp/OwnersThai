# Changelog

## 0.1.1 (2026-12-26)

- The blank at the end of an encoded word is kept when plain text follows without one (`=?utf-8?Q?Order_?=9` is `Order 9`); 0.1.0 dropped it.

## 0.1.0 (2026-12-26)

First release.

- `read_bytes`, `read_header`, `read_filename` and `read_part` turn mail bytes and headers into text and say whether they are sure.
- Thai charset names Python does not know (windows-874 and its relatives), wrong names, missing names and unknown names.
- Raw 8-bit headers and attachment names, encoded words, RFC 2231 names.
- Thai spelling rules keep western text as it is. Other languages without a charset name can come back as Thai by chance, then nearly
  always with `sure=False`.
- Another alphabet (Russian, Greek, Hebrew and others) under the wrong name `iso-8859-1` is not `sure`.
- A folded header or file name is one line, without a doubled blank beside an encoded word.
