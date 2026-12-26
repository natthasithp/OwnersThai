# OwnersThai

**Thai mail that arrives as `ãºàÊ¹ÍÃÒ¤Ò` or `������`, read correctly.** The sender's program wrote the wrong charset name, none,
or one Python does not know. OwnersThai reads the bytes, and says so when it is not sure. No model, no network, no dependencies.

**Limits first: this version reads Thai mail, and nothing else about Thai. It is not a general charset detector.** It never finds out which other language a text is in. Other
languages are left as their charset name reads them, or marked `sure=False`:

- Russian, Greek, Hebrew, Arabic, Chinese, Japanese or Korean **without** a name comes back unreadable, `sure=False`.
- The same **under the wrong name `iso-8859-1`** comes back garbled, and is `sure=False` when whole words are made of accented letters and signs
  (`Ïðèâåò`). Not seen: one such letter alone, now and then two letters, and part of the texts in Shift-JIS and Big5.
- Polish, Czech or Turkish under the wrong name `iso-8859-1` (also Vietnamese, Lithuanian, Latvian) has a few wrong letters (`¿ó³ty`) and is still
  `sure`: it looks like western text.
- Any other charset name is believed, also when it is wrong: Russian marked `iso-8859-15` or `windows-1250` stays garbled and `sure`.
- A Chinese, Japanese or Korean word can look like Thai by chance and be `sure`: fewer than 1 word in 1,000. In lists of 25,000 words of Russian,
  Ukrainian, Bulgarian, Macedonian, Greek, Hebrew and Arabic there was none.
- Very short Thai stays a guess: check `sure`, and see `other`. One Thai letter alone, also with a dot, is not seen under a western name.

```python
from ownersthai import read_bytes

raw = "ใบเสนอราคา กล้วยหอม".encode("cp874")        # what a Thai mail program sends ...
print(read_bytes(raw, "iso-8859-1"))              # ... under a wrong name

got = read_bytes("ถนน".encode("cp874"), "iso-8859-1")
print(got.text, got.sure, got.other)              # three letters could be both
```

```
ใบเสนอราคา กล้วยหอม
¶¹¹ False ถนน
```

`pip install ownersthai` · Python 3.10 or newer · MIT

## A whole mail

```python
import email
from ownersthai import read_filename, read_header, read_part

def read_mail(raw: bytes):
    mail = email.message_from_bytes(raw)
    out = {"subject": read_header(mail["Subject"]), "texts": [], "files": []}
    for part in mail.walk():
        if part.is_multipart():
            continue
        name = read_filename(part)
        if name.text:
            out["files"].append(name)
        elif part.get_content_maintype() == "text":
            out["texts"].append(read_part(part))
    return out
```

| Function | Takes | Handles |
|---|---|---|
| `read_bytes(raw, charset=None)` | bytes and the name the sender wrote | everything below rests on it |
| `read_header(value)` | `str`, `Header` or bytes | encoded words, raw 8-bit bytes, both mixed |
| `read_part(part)` | one part that is not multipart | base64, quoted-printable, 8bit; HTML stays HTML |
| `read_filename(part)` | one part | raw 8-bit names, encoded words, RFC 2231, `name=` |
| `register_codecs()` | nothing | teaches Python itself `windows-874` and relatives, for the whole process; never done on import |

With `policy=email.policy.default`, take the subject from `mail.raw_items()`: `mail["Subject"]` has already lost raw bytes there.

Each reading has `text` (always the best one), `sure`, `other` (the second possible reading, or `None`), `encoding` and `why`.
None of the functions raises on a broken mail.

## How it decides

1. Plain ASCII is what it is. Valid UTF-8 is UTF-8 if the name is one of rule 4, or if Thai comes out, whatever the name says.
2. A Thai name (`windows-874`, `tis-620`, `iso-8859-11` and relatives) is read as Windows Thai, curly quotes included.
3. A name that says something (`gb2312`, `windows-1251`, `iso-8859-15`) is believed, also when it is wrong.
4. A name that programs write without looking (`iso-8859-1`, `us-ascii`, `utf-8`), an unknown one or none: the bytes are Thai if they
   follow Thai spelling and stand apart from Latin letters: `café` has its accent inside a word. Thai typed against an English word
   (`ส่งInvoiceแล้วครับ`) is read as Thai too; when it is short and has a western name it stays western, not `sure`, with the Thai in `other`.
5. What is left keeps its name. Under a western name it is `sure` only if it looks western: whole words of accented letters and signs are
   another alphabet. Without a usable name it is shown with `fallback="cp1252"` and is never `sure`.

A folded header or file name comes back as one line, without a doubled blank beside an encoded word.

## What it does not do

- **It does not find out other languages** (see the limits at the top). Combine it with a detector if you need that: `if not got.sure: ...`.
  Of words from 9 such languages under the wrong name `iso-8859-1`, 95 to 99 in 100 are `sure=False` for Russian, Ukrainian, Bulgarian, Greek,
  Hebrew, Arabic and Korean and for Chinese in GBK; about half for Shift-JIS and Big5. Of lines of four words nearly all, but for these two.
- **A few western words have no plain letter** (`öö`, `çà`, `ÄÖÜ`). Alone under a western name they are shown right with `sure=False`, and so are
  signs in a row (`©®™`).
- **A header with more than 5,000 encoded words is not decoded**, but shown as it came with `sure=False`.
- **Very short text stays a guess.** Fewer than half of single Thai words are `sure`, of three words in a row about 9 in 10. Without a vowel or tone mark, under the name `iso-8859-1`, the
  text stays western and the Thai is in `other`.
- **Rare western text gets a wrong first reading.** Three or more accented letters alone, such as `ÅÄÖ`, come back as Thai with
  `sure=False` and the western text in `other`.
- **By chance other bytes can look Thai.** Of random lines of Chinese, Japanese or Korean words without a name, about 1 in 1,000 or
  fewer were `sure` Thai, but up to 4 in 10 came back as Thai with `sure=False`. Check `sure`.
- It needs the bytes. If you only have the garbled text and nothing is lost in it, `read_bytes(text.encode("latin-1"), "iso-8859-1")`
  often works; `�` cannot be brought back.
- It holds a whole text in memory, for a moment up to about 90 times its size: limit the size of a body you pass in.
- It does not read the charset in an HTML `<meta>` tag, and does not make text or file names safe.

## How this differs

Measured on 25 December 2026 with invented mails: 12 pairs of real and written charset, each as encoded words, raw 8-bit and RFC 2231;
subject, body and attachment name counted apart (108 in all).

| | Right | |
|---|---|---|
| `email` (Python 3.12) | 52 | believes the name; does not know `windows-874` before Python 3.14 |
| mail-parser 4.17.0 | 51 | the same, falls back to UTF-8 |
| imap-tools 1.17.2 | 54 | the same |
| fast-mail-parser 0.10.0 | 59 | knows `windows-874`, believes wrong names |
| **ownersthai 0.1.0** | 108 | |

Charset detectors solve another part: they guess from bytes alone and do not know mails, headers or the sender's name.
Dictionary words in random order, bytes named `iso-8859-1`, in % read right (each detector with UTF-8 and believable names handled first):

| | 1 Thai word | 3 Thai words | 1 western word | in capitals | says "not sure" |
|---|---|---|---|---|---|
| chardet 7.8.0, limited to Thai and western | 98.9 | 100 | 99.1 | 91.5 | a confidence, below 0.3 for nearly every single word |
| charset-normalizer 3.5.3, limited the same way | 95.7 | 100 | 96.5 | 94.1 | no |
| chardetng 0.3.5 with the hint `th` | 98.5 | 100 | 85.2 | 85.3 | yes or no |
| **ownersthai 0.1.0** | 96.0 | 100 | 100 | 100 | yes, with the second reading |

**If all you have is bytes without a name, chardet is a good choice too**: limited like this it is as good on Thai (98.9 % of single
words, both), and it knows many more languages. Under a western name it finds more single Thai words, and spoils some western ones. ftfy repairs other mix-ups, not Thai. PyThaiNLP's `tis620_to_utf8` turns every
western accent into Thai as well.

Part of the same family: [OwnersWord](https://github.com/natthasithp/OwnersWord) (the person's yes before an agent acts),
[OwnersNumbers](https://github.com/natthasithp/OwnersNumbers) (is every figure in its source?) and
[OwnersTrace](https://github.com/natthasithp/OwnersTrace) (did your tests call the library you upgrade?). None needs another.
