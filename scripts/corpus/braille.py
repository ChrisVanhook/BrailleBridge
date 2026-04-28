from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path


BRAILLE_ASCII_TO_UNICODE = {
    " ": " ",
    "!": "⠮",
    '"': "⠐",
    "#": "⠼",
    "$": "⠫",
    "%": "⠩",
    "&": "⠯",
    "'": "⠄",
    "(": "⠷",
    ")": "⠾",
    "*": "⠡",
    "+": "⠬",
    ",": "⠠",
    "-": "⠤",
    ".": "⠨",
    "/": "⠌",
    "0": "⠴",
    "1": "⠂",
    "2": "⠆",
    "3": "⠒",
    "4": "⠲",
    "5": "⠢",
    "6": "⠖",
    "7": "⠶",
    "8": "⠦",
    "9": "⠔",
    ":": "⠱",
    ";": "⠰",
    "<": "⠣",
    "=": "⠿",
    ">": "⠜",
    "?": "⠹",
    "@": "⠈",
    "A": "⠁",
    "B": "⠃",
    "C": "⠉",
    "D": "⠙",
    "E": "⠑",
    "F": "⠋",
    "G": "⠛",
    "H": "⠓",
    "I": "⠊",
    "J": "⠚",
    "K": "⠅",
    "L": "⠇",
    "M": "⠍",
    "N": "⠝",
    "O": "⠕",
    "P": "⠏",
    "Q": "⠟",
    "R": "⠗",
    "S": "⠎",
    "T": "⠞",
    "U": "⠥",
    "V": "⠧",
    "W": "⠺",
    "X": "⠭",
    "Y": "⠽",
    "Z": "⠵",
    "[": "⠪",
    "\\": "⠳",
    "]": "⠻",
    "^": "⠘",
    "_": "⠸",
}

BRAILLE_ASCII_TO_PRINT = {
    "A": "a",
    "B": "b",
    "C": "c",
    "D": "d",
    "E": "e",
    "F": "f",
    "G": "g",
    "H": "h",
    "I": "i",
    "J": "j",
    "K": "k",
    "L": "l",
    "M": "m",
    "N": "n",
    "O": "o",
    "P": "p",
    "Q": "q",
    "R": "r",
    "S": "s",
    "T": "t",
    "U": "u",
    "V": "v",
    "W": "w",
    "X": "x",
    "Y": "y",
    "Z": "z",
    ",": ",",
    ";": ";",
    ":": ":",
    ".": ".",
    "!": "the",
    "?": "th",
    "&": "and",
    ")": "with",
    "=": "for",
    "(": "of",
    "*": "ch",
    "%": "sh",
    ":": "wh",
    "]": "er",
    "+": "ing",
    "1": "ea",
    "3": "con",
    "5": "en",
    "9": "in",
    "<": "gh",
    ">": "ar",
    "$": "ed",
    "[": "ow",
    "\\": "ou",
    "-": "-",
    "'": "'",
    "/": "st",
    " ": " ",
}

NUMBER_MAP = {
    "A": "1",
    "B": "2",
    "C": "3",
    "D": "4",
    "E": "5",
    "F": "6",
    "G": "7",
    "H": "8",
    "I": "9",
    "J": "0",
}

WHOLE_WORD_CONTRACTIONS = {
    "afn": "afternoon",
    "&": "and",
    "!": "the",
    ")": "with",
    "=": "for",
    "(": "of",
    "x": "it",
}

PART_WORD_CONTRACTIONS = {
    "*": "ch",
    "%": "sh",
    "?": "th",
    ":": "wh",
    "]": "er",
    "+": "ing",
    "1": "ea",
    "3": "con",
    "5": "en",
    "9": "in",
    "<": "gh",
    ">": "ar",
    "$": "ed",
    "[": "ow",
    "\\": "ou",
    "/": "st",
}

WHOLE_WORD_PATTERNS = {
    "afternoon": re.compile(r"(?<!\S)afn(?!\S)", re.IGNORECASE),
    "and": re.compile(r"(?<!\S)&(?!\S)"),
    "the": re.compile(r"(?<!\S)!(?!\S)"),
    "with": re.compile(r"(?<!\S)\)(?!\S)"),
    "for": re.compile(r"(?<!\S)=(?!\S)"),
    "of": re.compile(r"(?<!\S)\((?!\S)"),
    "it": re.compile(r"(?<!\S)x(?!\S)", re.IGNORECASE),
}

PART_WORD_PATTERNS = {
    "ch": re.compile(r"(?<=\w)\*(?=\w)|(?<!\S)\*(?=\w)|(?<=\w)\*(?!\S)"),
    "sh": re.compile(r"(?<=\w)%(?=\w)|(?<!\S)%(?=\w)|(?<=\w)%(?!\S)"),
    "th": re.compile(r"(?<=\w)\?(?=\w)|(?<!\S)\?(?=\w)|(?<=\w)\?(?!\S)"),
    "wh": re.compile(r"(?<=\w):(?=\w)|(?<!\S):(?=\w)|(?<=\w):(?!\S)"),
    "er": re.compile(r"(?<=\w)](?=\w)|(?<!\S)](?=\w)|(?<=\w)](?!\S)"),
    "ing": re.compile(r"(?<=\w)\+(?=\w)|(?<!\S)\+(?=\w)|(?<=\w)\+(?!\S)"),
}

BRAILLE_SHORTFORM_PRINT_MAP = {
    "brl": "braille",
    "yr": "your",
    "yrf": "yourself",
    "lr": "letter",
    "lrs": "letters",
    "fst": "first",
    "nec": "necessary",
    "acr": "across",
    "af": "after",
    "abv": "above",
    "ei": "either",
    "shd": "should",
    "ws": "words",
    "w": "work",
}

SECTION_LETTER_TO_DIGIT = {
    "a": "1",
    "b": "2",
    "c": "3",
    "d": "4",
    "e": "5",
    "f": "6",
    "g": "7",
    "h": "8",
    "i": "9",
    "j": "0",
}


@dataclass
class BrailleConversion:
    normalized_ascii_braille: str
    unicode_braille: str
    approximated_print: str
    contraction_count: int
    contraction_label: str
    contraction_confidence: float


PAGE_NUMBER_RE = re.compile(r"^\s*\d+\s*$")
BRAILLE_FORMATTING_RE = re.compile(r"^[\s\-_=*#.,:;/'\"()]+$")
SHORT_HEADER_WITH_NUMBER_RE = re.compile(r"^\s*(?:page|p)?\s*\d+\s*(?:page|p)?\s*$", re.IGNORECASE)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def decode_brf_bytes(payload: bytes) -> str:
    return payload.decode("ascii", errors="ignore").replace("\r\n", "\n").replace("\r", "\n")


def normalize_brf_text(raw_text: str) -> str:
    cleaned_lines = []
    for line in raw_text.splitlines():
        filtered = "".join(char for char in line if char == "\t" or char == " " or 32 <= ord(char) <= 95)
        cleaned_lines.append(filtered.rstrip())
    normalized = "\n".join(cleaned_lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip() + "\n"


def braille_ascii_to_unicode(text: str) -> str:
    return "".join(BRAILLE_ASCII_TO_UNICODE.get(char, " ") for char in text)


def approximate_print_text(text: str) -> str:
    result: list[str] = []
    number_mode = False
    capital_mode = False

    for char in text:
        if char == "#":
            number_mode = True
            continue
        if char == ",":
            capital_mode = True
            continue
        if char in {" ", "\n", "\t"}:
            result.append(char)
            number_mode = False
            capital_mode = False
            continue

        if number_mode and char in NUMBER_MAP:
            result.append(NUMBER_MAP[char])
            continue

        mapped = PART_WORD_CONTRACTIONS.get(char, BRAILLE_ASCII_TO_PRINT.get(char, ""))
        if not mapped:
            number_mode = False
            capital_mode = False
            continue

        if capital_mode and mapped:
            mapped = mapped[0].upper() + mapped[1:]
            capital_mode = False

        result.append(mapped)
        if char not in NUMBER_MAP:
            number_mode = False

    approximated = "".join(result)
    if is_literal_letter_sequence_text(approximated):
        return approximated.lower()
    approximated = expand_whole_word_contractions(approximated)
    approximated = expand_braille_shortforms(approximated)
    approximated = normalize_braille_print_formatting(approximated)
    return approximated


def strip_brf_artifacts(text: str) -> str:
    cleaned_lines: list[str] = []
    previous_nonempty = ""

    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue
        if PAGE_NUMBER_RE.match(line):
            continue
        if SHORT_HEADER_WITH_NUMBER_RE.match(line):
            continue
        if BRAILLE_FORMATTING_RE.match(line):
            continue
        if len(line.split()) <= 3 and any(char.isdigit() for char in line):
            continue
        if previous_nonempty and line == previous_nonempty and len(line.split()) <= 8:
            continue
        cleaned_lines.append(line)
        previous_nonempty = line

    return "\n".join(cleaned_lines)


def expand_whole_word_contractions(text: str) -> str:
    expanded = text
    for replacement, pattern in WHOLE_WORD_PATTERNS.items():
        expanded = pattern.sub(replacement, expanded)
    return expanded


def preserve_case_replacement(source: str, replacement: str) -> str:
    if source.isupper():
        return replacement.upper()
    if source[:1].isupper() and source[1:].islower():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def is_literal_letter_sequence_text(text: str) -> bool:
    stripped = " ".join(text.split())
    if not stripped:
        return False
    tokens = stripped.split(" ")
    if len(tokens) < 3:
        return False
    if all(re.fullmatch(r"[A-Z]", token) for token in tokens):
        return True
    if all(re.fullmatch(r"[a-z]", token) for token in tokens):
        return True
    if all(re.fullmatch(r";[A-Z]", token) for token in tokens):
        return True
    return False


def expand_braille_shortforms(text: str) -> str:
    if is_literal_letter_sequence_text(text):
        return text
    expanded = text
    expanded = re.sub(r";([a-z])\b", lambda match: match.group(1), expanded, flags=re.IGNORECASE)
    for shortform, full_text in sorted(BRAILLE_SHORTFORM_PRINT_MAP.items(), key=lambda item: len(item[0]), reverse=True):
        pattern = re.compile(rf"(?<!\w){re.escape(shortform)}(?!\w)", re.IGNORECASE)
        expanded = pattern.sub(lambda match: preserve_case_replacement(match.group(0), full_text), expanded)
    return expanded


def normalize_braille_print_formatting(text: str) -> str:
    if is_literal_letter_sequence_text(text):
        return text.lower()
    normalized = text

    normalized = re.sub(r"gh;([a-z])area", lambda match: f"({match.group(1)})", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r";([a-z])ea\b", lambda match: match.group(1), normalized, flags=re.IGNORECASE)
    normalized = re.sub(r";([a-z])1\b", lambda match: match.group(1), normalized, flags=re.IGNORECASE)
    normalized = re.sub(r";([a-z])ea\b", lambda match: match.group(1), normalized, flags=re.IGNORECASE)
    normalized = re.sub(r";([a-z])\b", lambda match: match.group(1), normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\bthe letter work\b", "the letter w", normalized, flags=re.IGNORECASE)

    def replace_section(match: re.Match[str]) -> str:
        return f"{match.group(1)}.{SECTION_LETTER_TO_DIGIT.get(match.group(2).lower(), match.group(2))}"

    normalized = re.sub(r"(?m)^(\d+)([a-j])\b", replace_section, normalized)
    normalized = re.sub(r"(?m)^Lesson (\d+)\s+([1-9])([0-9])\s+", lambda m: f"{m.group(2)} - {m.group(3)} Lesson {m.group(1)}\n", normalized)
    normalized = re.sub(r"(?m)^Reading Practice\s+(\d+)\s*$", lambda m: f"Reading Practice\n{m.group(1)}", normalized)
    normalized = re.sub(r"(?m)^Exercise\s*$", "EXERCISE", normalized)
    normalized = re.sub(r"(?m)^Drill (\d+)\s*$", lambda m: f"Drill {m.group(1)}", normalized)
    return normalized


def detect_contractions(normalized_braille_ascii: str) -> tuple[int, str, float]:
    whole_word_hits = sum(len(pattern.findall(normalized_braille_ascii)) for pattern in WHOLE_WORD_PATTERNS.values())
    part_word_hits = sum(len(pattern.findall(normalized_braille_ascii)) for pattern in PART_WORD_PATTERNS.values())
    total_hits = whole_word_hits + part_word_hits
    density = total_hits / max(len(normalized_braille_ascii), 1)

    if total_hits == 0:
        return 0, "likely_uncontracted", 0.95
    if whole_word_hits >= 2 or part_word_hits >= 4 or density > 0.003:
        confidence = min(0.99, 0.55 + (whole_word_hits * 0.08) + (part_word_hits * 0.05))
        return total_hits, "likely_contracted", round(confidence, 3)
    confidence = min(0.85, 0.45 + (total_hits * 0.08))
    return total_hits, "possibly_contracted", round(confidence, 3)


def convert_brf_payload(payload: bytes) -> BrailleConversion:
    raw_text = decode_brf_bytes(payload)
    normalized_ascii_braille = normalize_brf_text(raw_text)
    unicode_braille = braille_ascii_to_unicode(normalized_ascii_braille)
    approximated_print = approximate_print_text(normalized_ascii_braille)
    contraction_count, contraction_label, contraction_confidence = detect_contractions(normalized_ascii_braille)
    return BrailleConversion(
        normalized_ascii_braille=normalized_ascii_braille,
        unicode_braille=unicode_braille,
        approximated_print=approximated_print,
        contraction_count=contraction_count,
        contraction_label=contraction_label,
        contraction_confidence=contraction_confidence,
    )
