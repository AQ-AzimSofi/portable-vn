"""Splits Japanese text into pieces, each with the reading to show above its kanji."""

import re

from sudachipy import Dictionary, SplitMode

KANJI = r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々〆ヶ]"
KANJI_OR_KANA_RUN = re.compile(rf"{KANJI}+|(?:(?!{KANJI}).)+", re.DOTALL)
SENTENCE_ENDINGS = "。！？!?」』）)…―♡♥"
KATAKANA_TO_HIRAGANA = {code: code - 0x60 for code in range(ord("ァ"), ord("ヶ"))}

tokenizer = Dictionary().create()


def to_hiragana(text):
    return text.translate(KATAKANA_TO_HIRAGANA)


def has_kanji(text):
    return re.search(KANJI, text) is not None


def join_wrapped_lines(text):
    """Games break lines to fit their own window, often in the middle of a word."""
    lines = [line.strip(" \u3000") for line in text.split("\n")]
    joined = ""
    for line in filter(None, lines):
        needs_break = joined and joined[-1] in SENTENCE_ENDINGS
        joined += ("\n" if needs_break else "") + line
    return joined


def split_word(surface, reading):
    """食べ物 + たべもの -> 食(た) べ 物(もの), so ruby sits only above kanji."""
    if not has_kanji(surface):
        return [(surface, None)]
    runs = KANJI_OR_KANA_RUN.findall(surface)
    pattern = "".join("(.+?)" if has_kanji(run) else re.escape(to_hiragana(run)) for run in runs)
    match = re.fullmatch(pattern, reading)
    if match is None:
        return [(surface, reading or None)]
    kanji_readings = iter(match.groups())
    return [(run, next(kanji_readings) if has_kanji(run) else None) for run in runs]


def add_ruby(text):
    return [
        piece
        for word in tokenizer.tokenize(text, SplitMode.C)
        for piece in split_word(word.surface(), to_hiragana(word.reading_form()))
    ]
