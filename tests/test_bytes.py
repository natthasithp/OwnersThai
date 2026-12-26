# SPDX-License-Identifier: MIT
import pytest

from ownersthai import Reading, read_bytes

LONG = "เรียนทุกท่าน ประชุมเลื่อนเป็นวันศุกร์หน้า เวลา 10.00 น. ที่ห้อง “Blue”…"
THAI_NAMES = ["windows-874", "WINDOWS-874", "x-windows-874", "tis-620", "TIS_620", "iso-8859-11", "cp874", '"windows-874"', "tis620-2533"]
WRONG_NAMES = [None, "", "us-ascii", "utf-8", "iso-8859-1", "windows-1252", "x-made-up", "unknown-8bit", "punycode", "idna", "unicode_escape", "base64"]


def thai(text, name=None, **more):
    return read_bytes(text.encode("cp874"), name, **more)


def western(text, name=None, **more):
    return read_bytes(text.encode("cp1252"), name, **more)


@pytest.mark.parametrize("name", THAI_NAMES + WRONG_NAMES)
def test_a_thai_sentence_is_read_under_any_name(name):
    got = thai(LONG, name)
    assert (got.text, got.sure, got.encoding, got.other) == (LONG, True, "cp874", None) and str(got) == LONG


@pytest.mark.parametrize("name", THAI_NAMES + WRONG_NAMES)
def test_utf8_is_seen_under_any_name(name):
    got = read_bytes(LONG.encode(), name)
    assert (got.text, got.sure, got.encoding) == (LONG, True, "utf-8")


@pytest.mark.parametrize("name", ["", "us-ascii", "utf-8", "iso-8859-1"])
@pytest.mark.parametrize("text", ["ได้", "ค่ะ", "ขอบคุณ", "สวัสดี", "ราคา 500 บาท", "Invoice เดือนมีนาคม", "Re: ใบเสนอราคา", "Hello สวัสดี", "นํ้าดื่ม", "เเมว",
                                  "น้้ำปลา", "ใบเสนอราาคา", "฿500 ค่าส่ง", "Room 5 ชั้น๒", "มาก ๆเลย", "ฤๅษี"])
def test_short_thai_with_a_vowel_or_tone_mark(text, name):
    assert thai(text, name).text == text


@pytest.mark.parametrize("text", ["รถเมล์ ก", "บจก.", "น.ส.", "ถนน", "คน", "ขนม", "กทม.", "พ.ศ.", "หมด"])
def test_thai_without_any_mark_is_never_called_sure(text):
    named, unnamed = thai(text, "iso-8859-1"), thai(text)
    assert not named.sure and text in (named.text, named.other)
    assert not unnamed.sure and unnamed.text == text


@pytest.mark.parametrize("text", ["กก.", "ฯลฯ", "รถ", "ผม"])
def test_the_hardest_words_keep_thai_as_the_other_reading(text):
    for name in ("", "iso-8859-1", "utf-8"):
        got = thai(text, name)
        assert not got.sure and text in (got.text, got.other)


WEST = ["Zoë à Genève", "café crème déjà vu", "Größe", "Straße 5, München", "ÉTÉ À LA PLAGE", "NIÑO", "¿Qué tal?", "São Paulo – coração", "Ærø", "£500", "30 °C",
        "Señor Núñez pagó 40 €", "«Voilà»", "HÔTEL", "Åse", "É", "ß", "Œuvre", "5 ½ años", "¥1000 £20", "à"]


@pytest.mark.parametrize("name", ["iso-8859-1", "Latin-1", "windows-1252", "cp1252"])
@pytest.mark.parametrize("text", WEST)
def test_western_text_with_its_name_is_left_alone(text, name):
    got = western(text, name)
    assert (got.text, got.sure) == (text, True)


@pytest.mark.parametrize("text", WEST)
def test_western_text_without_a_name_is_shown_but_not_sure(text):
    got = western(text)
    assert (got.text, got.sure, got.encoding) == (text, False, "cp1252")


@pytest.mark.parametrize("text", ["ÀÉÈÊ ÇA", "ÉÉÉÉ"])
def test_western_text_made_only_of_accents_stays_with_its_name(text):
    got = western(text, "iso-8859-1")
    assert got.text == text and not got.sure and got.other


@pytest.mark.parametrize("text,name", [("Привет, цена", "windows-1251"), ("Привет", "koi8-r"), ("报价单 玉米", "gb2312"), ("報價單", "big5"), ("見積書", "shift_jis"),
                                       ("見積書", "iso-2022-jp"), ("견적서", "euc-kr"), ("Τιμή", "iso-8859-7"), ("źdźbło", "iso-8859-2"), ("מחיר", "windows-1255"),
                                       ("سعر", "windows-1256"), ("ดี", "utf-16")])
def test_a_charset_name_that_says_something_is_believed(text, name):
    got = read_bytes(text.encode(name), name)
    assert (got.text, got.sure) == (text, True)


@pytest.mark.parametrize("text,codec", [("Привет, это письмо о цене и доставке", "cp1251"), ("Καλημέρα, στείλτε μας την τιμή", "cp1253"), ("שלום, מה המחיר של המשלוח", "cp1255"),
                                       ("Привет, это письмо о цене", "koi8-r"), ("السلام عليكم ما هو السعر", "cp1256"), ("źdźbło żółte łąki", "cp1250"),
                                       ("您好,请发报价单给我们,谢谢", "gb18030"), ("안녕하세요 견적서를 보내 주세요", "cp949"), ("お世話になっております。見積書です", "euc_jp")])
@pytest.mark.parametrize("name", ["", "iso-8859-1"])
def test_other_languages_with_a_lost_name_are_never_surely_thai(text, codec, name):
    got = read_bytes(text.encode(codec), name)
    assert not (got.sure and got.encoding == "cp874")


def test_damaged_utf8_is_not_turned_into_thai():
    for text in ("报价单玉米大豆", "ใบเสนอราคากล้วยหอม", "Привет, цена", "Καλημέρα"):
        got = read_bytes(text.encode()[:-1], "utf-8")
        assert got.text[:-1] == text[:-1] and not got.sure


@pytest.mark.parametrize("text", ["จักรพาก.pdf", "ทรทึง", "พุทฺธ"])
def test_thai_that_looks_like_damaged_utf8(text):
    assert all(thai(text, name).text == text for name in ("", "iso-8859-1", "utf-8"))


def test_a_thai_name_on_other_bytes_is_not_sure():
    got = western("café crème", "windows-874")
    assert not got.sure and got.other == "café crème"
    assert not read_bytes(b"\xfc\xfd\xfe\xff", "tis-620").sure


def test_a_name_that_fits_only_in_part_is_not_sure():
    got = thai(LONG, "gb2312")
    assert not got.sure and got.other == LONG
    assert not read_bytes(b"\xff", "iso-2022-jp").sure


def test_fallback_chooses_how_unexplained_bytes_are_shown():
    assert western("Zoë").text == "Zoë" and western("Zoë", fallback="utf-8").text == "Zo\ufffd"
    assert western("Zoë", "iso-8859-1", fallback="utf-8").text == "Zoë"
    assert read_bytes("Привет".encode("cp1251"), fallback="cp1251").text == "Привет"
    assert thai(LONG, fallback="cp1251").text == LONG


def test_nothing_ascii_and_text():
    assert read_bytes(b"").text == read_bytes(None).text == "" and read_bytes(b"").sure
    assert read_bytes(b"plain", "windows-874").text == "plain" and read_bytes("แมว").text == "แมว"
    assert read_bytes(bytearray(LONG.encode("cp874"))).text == LONG == read_bytes(memoryview(LONG.encode("cp874"))).text


def test_no_lone_surrogates_come_out():
    for name in ("utf-7", "utf-16-le", "utf-8", "cp874", "unicode_escape"):
        for raw in (b"+2AA-", b"\x00\xd8", b"\xed\xa0\x80", b"\\ud800"):
            read_bytes(raw, name).text.encode("utf-8")


@pytest.mark.parametrize("text", [
    "กรดี กรดู กรปี กรกนมดลผสวบทพยตงจคช",                                                     # hardly any vowel for so many consonants
    "ฆาฎีฏูฐาฑีฒูฮาฬี",                                                                    # only letters that are rare in Thai
    "ราคากล้วย ัดี",                                                                       # a mark that stands on nothing
    "เนื้อ"])                                                                              # five letters
def test_text_that_only_may_be_thai_is_shown_but_not_sure(text):
    got = thai(text)
    assert (got.text, got.sure) == (text, False) and got.other


def test_two_letters_are_too_few_against_a_western_name():
    got = thai("ดี", "iso-8859-1")
    assert (got.text, got.sure, got.other) == ("´Õ", False, "ดี")


def test_accents_inside_words_outweigh_one_odd_group():
    text = "ÉCOLE FRANÇAISE REÇU ÉTUDE LEÇON ÀÊÖ"
    assert western(text, "iso-8859-1").text == text


def test_small_print_of_a_reading():
    assert western("Zoë", "us-ascii", fallback="utf-8").text == "Zoë"
    assert not read_bytes(b"caf\x81", "windows-1252").sure
    assert (read_bytes(b"plain", "windows-874").encoding, read_bytes(b"plain").why) == ("ascii", "plain ASCII")


# --- Thai typed against English words, and other finds of the last check before the first release

@pytest.mark.parametrize("name", ["iso-8859-1", "windows-1252", "us-ascii", "utf-8", None, "l1", "cp819", "iso_8859-1:1987"])
@pytest.mark.parametrize("text", ["ส่งInvoiceแล้วครับ", "ใบเสนอราคาABC.pdf", "โอนผ่านQRแล้วค่ะ", "ใบแจ้งหนี้INV2026", "ราคาพิเศษ฿", "แแล้วพบกันใหม่", "เเเล้วพบกันใหม่", "ไไว", "นอนใใจ"])
def test_thai_against_english_and_typing_habits(text, name):
    assert read_bytes(text.encode("cp874"), name).text == text


@pytest.mark.parametrize("text", ["คุณJohnครับ", "ราคาABCใหม่"])
def test_short_thai_against_english_is_never_sure_western(text):
    got = read_bytes(text.encode("cp874"), "iso-8859-1")
    assert not got.sure and text in (got.text, got.other)
    assert read_bytes(text.encode("cp874")).text == text


@pytest.mark.parametrize("text, codec", [("ΕΠΙΠΛΩΝ", "cp1253"), ("ΑΦΗΣΕΤΕ", "cp1253"), ("ОРГАНИЗУЕТ", "cp1251"), ("الابتسامة", "cp1256")])
@pytest.mark.parametrize("name", ["iso-8859-1", None])
def test_words_of_late_letters_are_never_sure_thai(text, codec, name):
    assert not read_bytes(text.encode(codec), name).sure


@pytest.mark.parametrize("name", ["windows-1251", "iso-8859-15", "gb2312", "euc-kr"])
def test_thai_in_utf8_under_another_name(name):
    got = read_bytes("สวัสดีครับ".encode(), name)
    assert (got.text, got.sure, got.encoding) == ("สวัสดีครับ", True, "utf-8")


@pytest.mark.parametrize("raw", ["a \ufffd b", "a \ufffd b".encode()])
def test_a_character_lost_earlier_is_never_sure(raw):
    assert not read_bytes(raw, "utf-8").sure
    assert not Reading("\ufffd").sure


@pytest.mark.parametrize("text", ["đường phố nước ngoài những người", "Điện thoại được không ạ"])
def test_damaged_vietnamese_utf8_is_never_sure_thai(text):
    raw = text.encode()
    for i in range(len(raw)):
        assert not (got := read_bytes(raw[:i] + raw[i + 1:], "utf-8")).sure or got.encoding != "cp874"


def test_one_run_of_accents_does_not_make_a_western_text_thai():
    text = "aÉb " * 5 + "aÀÀÑb"
    assert read_bytes(text.encode("cp1252")).text == text


def test_a_byte_western_text_does_not_have_is_not_sure():
    assert not read_bytes(b"caf\xe9 \x81", "iso-8859-1").sure


@pytest.mark.parametrize("text, at", [("lũy phạm bắt", 1), ("trặc tám lách", 8)])
def test_vietnamese_with_one_lost_byte_stays_utf8(text, at):
    raw = text.encode()
    assert read_bytes(raw[:at] + raw[at + 1:], "utf-8").encoding == "utf-8"


@pytest.mark.parametrize("text, at", [("ตรอม", 5), ("อัศว", 11)])
def test_thai_utf8_with_one_lost_byte_is_not_sure(text, at):
    raw = text.encode()
    assert not read_bytes(raw[:at] + raw[at + 1:], "utf-8").sure


# --- a western name on another alphabet: the text stays garbled, but never as sure

FOREIGN = [("Привет", c) for c in ("cp1251", "koi8-r", "iso8859-5", "cp866", "mac-cyrillic")] + [
    ("Re: цена", "cp1251"), ("ЦЕНА 500", "cp1251"), ("Добрый день, пришлите счёт 5", "koi8-r"), ("НАМ", "iso8859-5"), ("Best regards, Иван", "cp1251"),
    ("<p>Привет</p>", "cp1251"), ("Καλημέρα", "cp1253"), ("ΤΙΜΗ", "iso8859-7"), ("τιμή 5 €", "cp1253"), ("שלום", "cp1255"), ("מחיר: 500", "iso8859-8"), ("של", "cp1255"),
    ("السعر", "cp1256"), ("报价单", "gbk"), ("報價單", "big5"), ("見積書", "euc_jp"), ("견적서", "cp949")]


@pytest.mark.parametrize("name", ["iso-8859-1", "windows-1252", "latin1", "l1"])
@pytest.mark.parametrize("text, codec", FOREIGN)
def test_another_alphabet_under_a_western_name_is_never_sure(text, codec, name):
    got = read_bytes(text.encode(codec), name)
    assert not got.sure and got.why


def test_a_name_in_another_alphabet_inside_a_western_mail_is_not_sure():
    raw = "Très bien, à bientôt, Zoë, déjà vu, été, forêt, élève, ".encode("cp1252") + "Сергей".encode("cp1251")
    assert not read_bytes(raw, "iso-8859-1").sure


@pytest.mark.parametrize("text", ["çà et là, déjà", "Öö on pikk, õhtul läks külmaks", "“Ö”", "£5 €6 §7", "l’É", "de 5 à 6", "è", "n° 5 · à", "à\u00a0\u00a0à", "Þórður á ís"])
def test_short_western_words_without_a_plain_letter_stay_sure(text):
    got = western(text, "iso-8859-1")
    assert (got.text, got.sure) == (text, True)


@pytest.mark.parametrize("text", ["ÄÖÜ", "öö", "é/è/ê", "É – È", "©®™"])
def test_nothing_but_accented_letters_is_shown_but_not_sure(text):
    got = western(text, "iso-8859-1")
    assert (got.text, got.sure) == (text, False)


@pytest.mark.parametrize("text, codec", [("цікаві", "cp1251"), ("відділу", "cp1251"), ("вдвічі", "cp1251"), ("최대한", "euc-kr"), ("최소한", "euc-kr"), ("정신과", "euc-kr")])
@pytest.mark.parametrize("name", ["iso-8859-1", None, "utf-8"])
def test_words_that_look_like_thai_by_chance_are_not_sure(text, codec, name):
    assert not read_bytes(text.encode(codec), name).sure


@pytest.mark.parametrize("text", ["ข้อมูล๒ชั้นที่ ", "เเละขอบคุณที่ช่วย", "ขอโทษค๋าที่มาช้า", "ขอบคุณนะคั "])
def test_doubtful_spelling_in_a_short_text_is_not_sure_but_read(text):
    got = thai(text)
    assert (got.text, got.sure) == (text, False)
    assert thai(text + LONG * 3).sure                                                      # people do write so: a longer text is still sure


@pytest.mark.parametrize("text, codec", [("он и я", "cp1251"), ("во", "cp1251"), ("вы", "cp1251"), ("её", "cp1251"), ("ім'я", "cp1251"), ("тiльки", "cp1251"), ("η.π.α", "cp1253")])
def test_short_foreign_words_under_a_western_name_are_not_sure(text, codec):
    assert not read_bytes(text.encode(codec), "iso-8859-1").sure
