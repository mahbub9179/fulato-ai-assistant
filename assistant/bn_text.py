"""bn_text.py - Bangla text normalisation for TTS (own code, MIT-style, no third-party text).

normalize(text) -> text ready for the Bangla Chatterbox model:
  * NFC, stray ZWJ/ZWNJ cleanup, '|' -> '।', spaces collapsed
  * numbers (Bangla or ASCII digits) -> Bangla words, with হাজার / লাখ / কোটি grouping
  * years 1100-1999 followed by সাল/সালে/খ্রিস্টাব্দ, or 4-digit numbers in that range on their own,
    read as "উনিশশো একাত্তর"
  * decimals "৩.৫" -> "তিন দশমিক পাঁচ", ৳ / টাকা, % -> শতাংশ
"""
import re
import unicodedata

ONES = ("শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চোদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ "
        "বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আঠাশ ঊনত্রিশ ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ "
        "ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ "
        "আটচল্লিশ ঊনপঞ্চাশ পঞ্চাশ একান্ন বাহান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট ষাট একষট্টি "
        "বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর "
        "পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি ঊননব্বই "
        "নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই").split()
assert len(ONES) == 100
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def words(n: int) -> str:
    if n < 0:
        return "মাইনাস " + words(-n)
    if n < 100:
        return ONES[n]
    parts = []
    for unit, name in ((10 ** 7, "কোটি"), (10 ** 5, "লাখ"), (1000, "হাজার")):
        if n >= unit:
            q, n = divmod(n, unit)
            parts.append(f"{words(q)} {name}")
    if n >= 100:
        q, n = divmod(n, 100)
        parts.append(f"{ONES[q]}শো")
    if n:
        parts.append(ONES[n])
    return " ".join(parts)


def year_words(y: int) -> str:
    if 1100 <= y <= 1999:
        hi, lo = divmod(y, 100)
        return f"{ONES[hi]}শো" + (f" {ONES[lo]}" if lo else "")
    return words(y)


def _num(m):
    raw = m.group(0)
    s = raw.translate(BN_DIGITS).replace(",", "")
    after = m.string[m.end():m.end() + 12]
    if "." in s:
        a, b = s.split(".", 1)
        return words(int(a or 0)) + " দশমিক " + " ".join(ONES[int(d)] for d in b)
    n = int(s)
    if len(s) == 4 and 1100 <= n <= 1999 and (re.match(r"\s*(সাল|সালে|সালের|খ্রি)", after) or "," not in raw):
        return year_words(n)
    return words(n)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    t = t.replace("|", "।").replace("‌", "").replace(" ", " ")
    NUM = r"([০-৯0-9][০-৯0-9,]*[০-৯0-9]|[০-৯0-9])(?:\.([০-৯0-9]+))?"

    def _taka(m):
        a = int(m.group(1).translate(BN_DIGITS).replace(",", ""))
        p = m.group(2)
        out = f"{words(a)} টাকা"
        if p and int(p.translate(BN_DIGITS)):
            out += f" {words(int(p.translate(BN_DIGITS)[:2].ljust(2, '0')))} পয়সা"
        return out
    t = re.sub(r"৳\s*" + NUM, _taka, t)
    t = re.sub(NUM + r"\s*%", lambda m: m.group(0)[:-1].strip() + " শতাংশ", t)
    t = re.sub(r"[০-৯0-9][০-৯0-9,]*(\.[০-৯0-9]+)?", _num, t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


if __name__ == "__main__":
    import sys
    for line in (sys.argv[1:] or ["১৯৭১ সালে ২৫০০০ মানুষ, দাম ৳১২০.৫০, ৮৫% পাস, ১২৩৪৫৬৭ টাকা"]):
        print(normalize(line))
