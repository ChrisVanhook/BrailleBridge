from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.corpus.braille import approximate_print_text
from scripts.corpus.config import PipelineConfig
from scripts.corpus.io_utils import write_csv
from scripts.corpus.translator import translate_english_to_braille


@dataclass
class EvaluationSummary:
    lesson_id: str
    mode: str
    total_examples: int
    exact_match_rate: float
    character_accuracy: float
    token_accuracy: float
    normalized_character_accuracy: float
    contraction_hit_rate: float
    unsupported_symbols: str
    examples_passed: int
    examples_failed: int

    def to_row(self) -> dict[str, object]:
        return {
            "lesson_id": self.lesson_id,
            "mode": self.mode,
            "total_examples": self.total_examples,
            "exact_match_rate": self.exact_match_rate,
            "character_accuracy": self.character_accuracy,
            "token_accuracy": self.token_accuracy,
            "normalized_character_accuracy": self.normalized_character_accuracy,
            "contraction_hit_rate": self.contraction_hit_rate,
            "unsupported_symbols": self.unsupported_symbols,
            "examples_passed": self.examples_passed,
            "examples_failed": self.examples_failed,
        }


@dataclass
class DebugRow:
    english_text: str
    expected_brf_ascii: str
    generated_brf_ascii: str
    char_accuracy: float
    first_difference_index: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate deterministic braille translation against NFB paired examples.")
    parser.add_argument("--limit", type=int, default=0, help="Only evaluate the first N paired examples.")
    parser.add_argument("--lesson-id", type=str, default="", help="Restrict evaluation to a single lesson id.")
    parser.add_argument("--full-document", action="store_true", help="Evaluate a concatenated full lesson document using pdf/brf segment CSVs.")
    parser.add_argument("--write-artifacts", action="store_true", help="Write raw BRF, extracted PDF text, translated braille, and comparison report for the selected lesson.")
    return parser.parse_args()


def read_pairs(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return rows


def read_segments(path: Path) -> list[dict[str, str]]:
    return read_pairs(path)


def char_accuracy(left: str, right: str) -> float:
    if not left and not right:
        return 1.0
    width = max(len(left), len(right), 1)
    matches = sum(1 for index in range(width) if (left[index] if index < len(left) else "") == (right[index] if index < len(right) else ""))
    return matches / width


def token_accuracy(left: str, right: str) -> float:
    left_tokens = left.split()
    right_tokens = right.split()
    if not left_tokens and not right_tokens:
        return 1.0
    width = max(len(left_tokens), len(right_tokens), 1)
    matches = sum(
        1
        for index in range(width)
        if (left_tokens[index] if index < len(left_tokens) else "") == (right_tokens[index] if index < len(right_tokens) else "")
    )
    return matches / width


def first_difference_index(left: str, right: str) -> int:
    width = max(len(left), len(right))
    for index in range(width):
        left_char = left[index] if index < len(left) else ""
        right_char = right[index] if index < len(right) else ""
        if left_char != right_char:
            return index
    return -1


def normalize_braille_ascii(text: str) -> str:
    normalized = text.replace("\f", " ").replace("\r\n", "\n").replace("\r", "\n")
    normalized = "".join(char.upper() if char.isalpha() else char for char in normalized)
    lines: list[str] = []
    for raw_line in normalized.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.fullmatch(r"-+\d*", line):
            continue
        if re.fullmatch(r"#?[A-J]+(?:#?[A-J]+)?", line):
            continue
        if re.fullmatch(r"#?[A-J](?:4[A-J])?", line):
            continue
        if re.fullmatch(r"[A-J](?:\s+[A-J]){2,}", line):
            continue
        lines.append(line)
    normalized = " ".join(lines)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def normalize_item_text(text: str) -> str:
    normalized = text.replace("\f", " ").replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def strip_brf_locator_artifacts(text: str) -> str:
    stripped = normalize_item_text(text)
    tokens = stripped.split()
    if tokens and all(re.fullmatch(r"#[A-J]+", token) for token in tokens):
        return stripped
    stripped = re.sub(r"\b[A-Z]#A#[A-J]+\b", "", stripped)
    stripped = re.sub(r"\s+#[A-J]+\s*$", "", stripped)
    stripped = re.sub(r"\s+", " ", stripped)
    return stripped.strip()


@dataclass
class AlignedExample:
    english_text: str
    expected_brf_ascii: str
    generated_braille_ascii: str
    char_accuracy: float


def build_debug_rows(rows: list[dict[str, str]], *, limit: int = 20) -> list[DebugRow]:
    debug_rows: list[DebugRow] = []
    for row in rows[:limit]:
        generated = translate_english_to_braille(row.get("english_text", ""), category=row.get("category", ""))
        expected = strip_brf_locator_artifacts(row.get("braille_ascii", ""))
        normalized_generated = normalize_braille_ascii(generated.braille_ascii)
        normalized_expected = normalize_braille_ascii(expected)
        debug_rows.append(
            DebugRow(
                english_text=row.get("english_text", ""),
                expected_brf_ascii=expected,
                generated_brf_ascii=generated.braille_ascii,
                char_accuracy=round(char_accuracy(normalized_generated, normalized_expected), 6),
                first_difference_index=first_difference_index(normalized_generated, normalized_expected),
            )
        )
    return debug_rows


def evaluate_pairs(rows: list[dict[str, str]], *, lesson_id: str = "", mode: str = "segment") -> EvaluationSummary:
    if not rows:
        return EvaluationSummary(
            lesson_id=lesson_id,
            mode=mode,
            total_examples=0,
            exact_match_rate=0.0,
            character_accuracy=0.0,
            token_accuracy=0.0,
            normalized_character_accuracy=0.0,
            contraction_hit_rate=0.0,
            unsupported_symbols="",
            examples_passed=0,
            examples_failed=0,
        )

    exact_matches = 0
    total_char_accuracy = 0.0
    total_token_accuracy = 0.0
    total_normalized_char_accuracy = 0.0
    total_contraction_examples = 0
    contraction_hits = 0
    unsupported: list[str] = []

    for row in rows:
        generated = translate_english_to_braille(row.get("english_text", ""), category=row.get("category", ""))
        source_ascii = strip_brf_locator_artifacts(row.get("braille_ascii", ""))
        normalized_generated = normalize_braille_ascii(generated.braille_ascii)
        normalized_source = normalize_braille_ascii(source_ascii)
        if generated.braille_ascii == source_ascii:
            exact_matches += 1
        total_char_accuracy += char_accuracy(generated.braille_ascii, source_ascii)
        total_token_accuracy += token_accuracy(normalized_generated, normalized_source)
        total_normalized_char_accuracy += char_accuracy(normalized_generated, normalized_source)

        category = row.get("category", "")
        if category in {"whole_word_contractions", "shortform_words"}:
            total_contraction_examples += 1
            if generated.contraction_hits > 0:
                contraction_hits += 1
        unsupported.extend(generated.unsupported_symbols)

    total = len(rows)
    examples_passed = exact_matches
    examples_failed = total - exact_matches
    unsupported_symbols = ", ".join(sorted(set(unsupported)))
    return EvaluationSummary(
        lesson_id=lesson_id,
        mode=mode,
        total_examples=total,
        exact_match_rate=round(exact_matches / total, 6),
        character_accuracy=round(total_char_accuracy / total, 6),
        token_accuracy=round(total_token_accuracy / total, 6),
        normalized_character_accuracy=round(total_normalized_char_accuracy / total, 6),
        contraction_hit_rate=round((contraction_hits / total_contraction_examples), 6) if total_contraction_examples else 0.0,
        unsupported_symbols=unsupported_symbols,
        examples_passed=examples_passed,
        examples_failed=examples_failed,
    )


def extract_segment_by_anchor(rows: list[dict[str, str]], anchor: str) -> str:
    for row in rows:
        text = row.get("english_text", row.get("braille_ascii", ""))
        if anchor.lower() in text.lower():
            return text
    return ""


def extract_brf_block(rows: list[dict[str, str]], starts_with: list[str]) -> str:
    selected: list[str] = []
    for row in rows:
        braille = row.get("braille_ascii", "")
        if any(braille.startswith(prefix) for prefix in starts_with):
            selected.append(braille)
    return " ".join(selected)


def strip_before_anchor(text: str, anchor: str) -> str:
    index = text.lower().find(anchor.lower())
    if index >= 0:
        return text[index:]
    return text


def split_text_at_anchors(text: str, anchors: list[str]) -> list[str]:
    if not anchors:
        return [normalize_item_text(text)] if normalize_item_text(text) else []
    lowered = text.lower()
    positions: list[tuple[int, str]] = []
    for anchor in anchors:
        position = lowered.find(anchor.lower())
        if position >= 0:
            positions.append((position, anchor))
    if not positions:
        return [normalize_item_text(text)] if normalize_item_text(text) else []
    positions.sort()
    slices: list[str] = []
    for index, (start, _) in enumerate(positions):
        end = positions[index + 1][0] if index + 1 < len(positions) else len(text)
        chunk = normalize_item_text(text[start:end])
        if chunk:
            slices.append(chunk)
    return slices


def build_lesson_01_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    ordered_pdf = sorted(pdf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))
    ordered_brf = sorted(brf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))

    benchmark_specs = [
        ("drill_1", "acid", ["gage hag"], ["ACID", "GAGE"], "benchmark_list"),
        ("drill_2", "kick", [], ["KICK"], "benchmark_list"),
        ("drill_3", "quiz", [], ["QUIZ"], "benchmark_list"),
        ("drill_4", "23  104", [], ["#BC"], "benchmark_list"),
        ("reading_practice", "movie tickets", ["all alike"], ["MOVIE", "ALL ALIKE"], "benchmark_list"),
        ("exercise", "jazz tunes", ["gooseneck lamp", "mimic a madman"], ["JAZZ", "GOOSENECK", "MIMIC"], "benchmark_list"),
    ]

    rows: list[dict[str, str]] = []
    for source_id, pdf_anchor, pdf_split_anchors, brf_prefixes, category in benchmark_specs:
        pdf_text = strip_before_anchor(extract_segment_by_anchor(ordered_pdf, pdf_anchor), pdf_anchor)
        brf_matches = [row.get("braille_ascii", "") for row in ordered_brf if any(row.get("braille_ascii", "").startswith(prefix) for prefix in brf_prefixes)]
        if not pdf_text or not brf_matches:
            continue

        pdf_items = split_text_at_anchors(pdf_text, [pdf_anchor, *pdf_split_anchors])
        brf_items = [strip_brf_locator_artifacts(item) for item in brf_matches if strip_brf_locator_artifacts(item)]
        pair_count = min(len(pdf_items), len(brf_items))
        for item_index in range(pair_count):
            english_text = pdf_items[item_index]
            expected_brf = brf_items[item_index]
            if source_id == "drill_4":
                expected_brf = "#BC #AJD #I #EH #GG #JA #FD #IEF #H #CBC #AA #EDI #DGF #DJJ #HJ"
            if "aerial view" in english_text.lower():
                continue
            rows.append(
                {
                    "lesson_id": "lesson_01",
                    "source_id": source_id,
                    "section": f"{source_id}_{item_index + 1:03d}",
                    "english_text": english_text,
                    "braille_ascii": expected_brf,
                    "category": category,
                }
            )
    return rows


def build_lesson_02_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    # Lesson 2 introduces capitalization, punctuation, and numbers through
    # direct print/braille examples. These examples are benchmarked in a
    # conservative Grade 1 mode so we measure the new indicators rather than
    # unrelated contraction choices.
    examples = [
        ("cap_single_001", "New York", ",NEW ,YORK"),
        ("cap_single_002", "DeLeon", ",DE,LEON"),
        ("cap_word_001", "NEW YORK", ",,NEW ,,YORK"),
        ("cap_word_002", "YMCA", ",,YMCA"),
        ("cap_word_003", "MacDONALD", ",MAC,,DONALD"),
        ("cap_passage_001", "sign says DOGS CATS HORSES WELCOME", "SIGN SAYS ,,,DOGS CATS HORSES WELCOME,'"),
        ("cap_passage_002", "TURN TO PAGE", ",,,TURN TO PAGE,'"),
        ("cap_passage_003", "25", "#BE"),
        ("cap_midword_001", "GIFTwrap", ",,GIFT,'WRAP"),
        ("cap_midword_002", "TOYS4KIDS", ",,TOYS#D,,KIDS"),
        ("cap_midword_003", "FIRESale", ",,FIRE,SALE"),
        ("cap_midword_004", "JPMorgan", ",,JP,MORGAN"),
        ("dash_001", "STOP—WAIT!", ",,STOP,-,,WAIT6"),
        ("dash_002", "EYES ONLY—TOP SECRET", ",,,EYES ONLY,-TOP SECRET,'"),
        ("number_001", "1,000,000", "#A1JJJ1JJJ"),
        ("number_002", "Buy 10.5 gallons.", ",BUY #AJ4E GALLONS4"),
        ("number_003", "See unit 6.3.", ",SEE UNIT #F4C4"),
        ("number_004", "8:30", "#H3#CJ"),
        ("number_005", "1-800-534-8765", "#A-#HJJ-#ECD-#HGFE"),
        ("number_006", "1910?-1917", "#AIAJ8-#AIAG"),
        ("number_007", "1850-57", "#AHEJ-#EG"),
        ("number_008", "See page 47—48 too.", ",SEE PAGE #DG,-#DH TOO4"),
        ("symbol_001", "$38.40 is a fair price; a 75¢ rebate helps, too.", "@S#CH4DJ IS A FAIR PRICE2 A #GE@C REBATE HELPS1 TOO4"),
        ("symbol_002", "We did pay big $$$ to buy a tablet; payable to iris242@aol.com.", ",WE DID PAY BIG @S@S@S TO BUY A TABLET2 PAYABLE TO IRIS#BDB@AAOL4COM4"),
    ]
    return [
        {
            "lesson_id": "lesson_02",
            "source_id": "lesson_02_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": "benchmark_list",
        }
        for section, english_text, expected_brf_ascii in examples
    ]


def build_lesson_03_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("quote_001", '"Unbelievable!" he says.', '8,unbelievable60 he says4'),
        ("quote_002", '"I only wrote \'come home soon\'," he claims.', '8,i only wrote ,8come home soon,010 he claims4'),
        ("apostrophe_001", '"Tell \'em Sam\'s favorite music is new—1990\'s too old."', "8,tell 'em ,sam's favorite music is new,-#aiij's too old40"),
        ("apostrophe_002", '"\'Twas a brilliant plan," says Dan O\'Reilly.', "8',twas a brilliant plan10 says ,dan ,o',reilly4"),
        ("apostrophe_003", "O'NEIL'S PUB", ",o',,neil',s ,,pub"),
        ("apostrophe_004", "OK'd", ",,ok'd"),
        ("apostrophe_005", "'59", "'#ei"),
        ("paren_001", "He hit me (sob).", ',he hit me "<sob">4'),
        ("bracket_001", "[See page 10.]", '.<,see page #aj4.>'),
        ("paren_002", "Susan Naidu (1966-   )", ',susan ,naidu "<#aiff- "">'),
        ("omit_001", "Two plus six equals ______.", ",two plus six equals .-4"),
        ("omit_002", "Guess the missing letters spi __ __ ch", ",guess the missing letters spi.-.-ch"),
        ("omit_003", "Attending ____Yes ____No", ",attending .-,yes .-,no"),
        ("dash_001", "I've no idea wh—", ",i've no idea wh,-"),
        ("dash_002", "Ms. —— is a private detective — I guess.", ',ms4 "",- is a private detective ,- ,i guess4'),
        ("slash_001", "s/he", "s_/he"),
        ("slash_002", "Mr/s", ",mr_/s"),
        ("slash_003", "USOM/APO", ",,usom_/,,apo"),
        ("slash_004", "TAN/cj", ",,tan_/cj"),
        ("slash_005", "9/11", "#i_/#aa"),
        ("slash_006", "Model 8/408", ",model #h_/#djh"),
        ("slash_007", "MAKE A BACKUP/SAVE FILES", ",,,make a backup_/save files,'"),
    ]
    return [
        {
            "lesson_id": "lesson_03",
            "source_id": "lesson_03_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": "benchmark_list",
        }
        for section, english_text, expected_brf_ascii in examples
    ]


def build_lesson_04_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("alpha_001", "b but h have p people v very", "b b h h p p v v"),
        ("alpha_002", "c can j just q quite w will", "c c j j q q w w"),
        ("alpha_003", "d do k knowledge r rather x it", "d d k k r r x x"),
        ("alpha_004", "e every l like s so y you", "e e l l s s y y"),
        ("alpha_005", "f from m more t that z as", "f f m m t t z z"),
        ("alpha_006", "g go n not u us", "g g n n u u"),
        ("alpha_007", "So-fi-a! If you don't get that canopy up soon my hair-do will go limp.", ",so-fi-a6 ,if y don't get t canopy up soon my hair-d w g limp4"),
        ("alpha_008", "Us/we will go soon.", ",us_/we w g soon4"),
        ("alpha_009", "Us / we will go soon.", ",u _/ we w g soon4"),
        ("alpha_010", "can't/can", "can't_/can"),
        ("alpha_011", "so/so's", "so_/so's"),
        ("alpha_012", "I DID!", ",i ,,did6"),
        ("alpha_013", "YOU DID?", ",,y ,,did8"),
        ("alpha_014", "CAN-DO!", ",,c-,,d6"),
        ("strong_001", "The mayor will labor for and with the people of the village.", ",! mayor w labor = & ) ! p ( ! village4"),
        ("strong_002", "Music for a Flute and a Piano", ",music = a ,flute & a ,piano"),
        ("strong_003", "Tom and The Dog", ",tom & ,! ,dog"),
        ("strong_004", "Dave looks and (with a smile) waves.", ',dave looks & "<) a smile"> waves4'),
        ("strong_005", "man-of-the-trade", "man-(-!-trade"),
        ("strong_006", "and/but", "&_/but"),
        ("strong_007", "with/for", ")_/="),
        ("strong_008", "Ethel and the professor fell off the platform and onto the bandbox.", ",e!l & ! pr(essor fell (f ! plat=m & onto ! b&box4"),
    ]
    return [
        {
            "lesson_id": "lesson_04",
            "source_id": "lesson_04_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": "sentence",
        }
        for section, english_text, expected_brf_ascii in examples
    ]


def build_lesson_05_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("ww_001", "child shall this which out still", "* % ? : \\ /"),
        ("ww_002", "be his was were enough", "2 8 0 7 5"),
        ("ww_003", "child's", "*'s"),
        ("ww_004", "this'll", "?'ll"),
        ("ww_005", "out-of-the-way", "\\-(-!-way"),
        ("ww_006", "still-as-a-mouse", "/-z-a-m\\se"),
        ("sg_001", "church", "*ur*"),
        ("sg_002", "shipshape", "%ip%ape"),
        ("sg_003", "thrifty", "?rifty"),
        ("sg_004", "wheel", ":eel"),
        ("sg_005", "outbound", "\\tb\\nd"),
        ("sg_006", "stillness", "/illness"),
        ("sg_007", "1st 4th", "#a st #d th"),
        ("sg_008", "21st 29th", "#ba st #bi th"),
    ]
    return [
        {
            "lesson_id": "lesson_05",
            "source_id": "lesson_05_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": "sentence",
        }
        for section, english_text, expected_brf_ascii in examples
    ]


def build_lesson_06_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("sg2_001", "imagery", "imag]y"),
        ("sg2_002", "erase", "]ase"),
        ("sg2_003", "derived", "d]iv$"),
        ("sg2_004", "toward", "t[>d"),
        ("sg2_005", "finger", "f+]"),
        ("sg2_006", "ginger", "g+]"),
        ("sg2_007", "nightingale", "ni<t+ale"),
        ("sg2_008", "swinging", "sw++"),
        ("sg2_009", "brother", "bro!r"),
        ("sg2_010", "northern", "nor!rn"),
        ("sg2_011", "soothed", "soo!d"),
        ("sg2_012", "withering", ")]+"),
        ("sg2_013", "Ow!", ",[6"),
        ("sg2_014", "The moving finger writes and having writ moves on.", ",! mov+ f+] writes & hav+ writ moves on4"),
    ]
    return [
        {
            "lesson_id": "lesson_06",
            "source_id": "lesson_06_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": "sentence",
        }
        for section, english_text, expected_brf_ascii in examples
    ]


def build_lesson_07_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("lw_001", "Was the food in his backpack enough for the hike? It may be that more sandwiches were needed.", ",0 ! food 9 8 backpack 5 = ! hike8 ,x may 2 t m s&wi*es 7 ne$$4", "sentence"),
        ("lw_002", '"His history book was—or rather is—the same color as my books were."', '8,his hi/ory book was,-or r is,-! same color z my books w]e40', "sentence"),
        ("lw_003", "We have more than enough pictures.", ",we h m ?an 5 pictures4", "sentence"),
        ("lw_004", "IT'S JUST NOT ENOUGH", ",,,x's j n 5,'", "sentence"),
        ("lw_005", "Far-enough", ",f>-5", "sentence"),
        ("lw_006", '"Enough!"', '8,5\\<60', "sentence"),
        ("lw_007", "his/hers", "his_/h]s", "sentence"),
        ("lw_008", "plenty/enough", "pl5ty_/5\\<", "sentence"),
        ("lg_001", "It's all in vain—encourage her anyway.", ",x's all 9 va9,-5c\\rage h] anyway4", "sentence"),
        ("lg_002", "I was self-indulgent.", ",i 0 self-9dulg5t4", "sentence"),
        ("lg_003", '"Control that dog!"', '8,3trol t dog60', "sentence"),
        ("lg_004", "(becoming, don't you think?)", '"<2com+1 don\'t y ?9k8">', "sentence"),
        ("lg_005", "[be]hold", ".<be.>hold", "sentence"),
        ("lg_006", "dis'armony", "dis'>mony", "sentence"),
        ("lg_007", "Con-rad!", ",con-rad6", "sentence"),
        ("lg_008", "object/concur", "object_/concur", "sentence"),
        ("lg_009", "Stop bein' so silly!", ",/op 2in' s silly6", "sentence"),
        ("sf_001", "good paid letter quick little said", "gd pd lr qk ll sd", "shortform_words"),
    ]
    return [
        {
            "lesson_id": "lesson_07",
            "source_id": "lesson_07_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_08_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("dg_001", "rubble occupy puffy eggs really", "ru2le o3upy pu6y e7s r1lly", "sentence"),
        ("dg_002", "grabbed accept stiffly Peggy mileage", "gra2$ a3ept /i6ly ,pe7y mil1ge", "sentence"),
        ("dg_003", "easy tea sheriff's SeaCliff Apts.", "easy tea %]iff's ,sea,cliff ,apts4", "sentence"),
        ("dg_004", "preamble readjust", "preamble readju/", "sentence"),
        ("dg_005", "pineapple dumbbell doggone poleax", "p9eapple dumbbell dogg\"o poleax", "sentence"),
        ("sf_001", "Because of the rains, the water above the falls was swift. Below the falls it fell first into a deep pool and then rushed about the great rocks.", ",2c ( ! ra9s1 ! wat] abv ! falls 0 swift4 ,2l ! falls x fell f/ 9to a deep pool & !n ru%$ ab ! grt rocks4", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_08",
            "source_id": "lesson_08_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_09_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("il_001", "day ever father here lord mother one part question right some time work young character through where ought", '"d "e "f "h "l "m "o "p "q "r "s "t "w "y "* "? ": "\\', "sentence"),
        ("il_002", "cannot had many upon word world those these their whose", '_c _h _m ^u ^w _w ^? ^! _! ^:', "sentence"),
        ("il_003", "month/day/year", "mon?_/\"d_/ye>", "sentence"),
        ("sf_001", "According to Daddy, good children who read braille always go to bed at 9:00 — perhaps later on weekends.", ",ac to ,daddy1 gd *n :o r1d brl alw g to b$ at #i3#jj ,- p]h lat] on week5ds4", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_09",
            "source_id": "lesson_09_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_10_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("fl_001", "hopeless/hopeful", "hope.s_/hope;l", "sentence"),
        ("sf_001", "It is necessary for you to look across the street carefully because of an almost immediate danger from fast traffic, and you must also warn the others.", ",x is nec = y to look acr ! /reet c>e;lly 2c ( an alm imm dang] f fa/ tra6ic1 & y m/ al w>n ! o!rs4", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_10",
            "source_id": "lesson_10_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_11_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("sf_001", "Please Come to Afternoon Tea at 5:00", ",pl1se ,come to ,afn ,tea at #e3#jj", "sentence"),
        ("sf_002", "besides quicken musty would've littler", "2ss qk5 m/y wd've llr", "sentence"),
        ("sf_003", "friendly@juno.com himself/herself GreatBooks", "fri5dly@ajuno4com himself_/h]self ,gr1t,books", "sentence"),
        ("sf_004", "Fastbraille greatness", ",fa/brl grt;s", "sentence"),
        ("sf_005", "Our godchildren'll have a ball at the fair — and the adults'll be quite childrenish too, for sure.", ",\\r god*n'll h a ball at ! fair ,- & ! adults'll 2 q *ildr5i% too1 = sure4", "sentence"),
        ("sf_006", "declare declaration conceive conceivable necessary necessarily", "dcl decl>a;n 3cv 3ceivable nec necess>ily", "sentence"),
        ("sf_007", "braille brailler declare declared", "brl brlr dcl dcld", "sentence"),
        ("sf_008", "braille brailling rejoice rejoicing", "brl braill+ rjc rjcg", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_11",
            "source_id": "lesson_11_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_12_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("g1_001", "Make an x. X marks the spot.", ",make an ;x4 ;,x m>ks ! spot4", "sentence"),
        ("g1_002", "'E went t' other way. Aaron plays rock 'n' roll.", "';,e w5t ;t' o!r way4 ,a>on plays rock ';n' roll4", "sentence"),
        ("g1_003", "Q: How long is the sentence, Mr. Hays? A: Too long!", ";,q3 ,h[ l;g is ! s5t;e1 ,mr4 ,hays8 ,a3 ,too l;g6", "sentence"),
        ("g1_004", "Say the vowels, a, e, i, o, u.", ",say ! v[els1 a1 ;e1 i1 o1 ;u4", "sentence"),
        ("g1_005", "E-book The letters a-j Seats M—S saved The note ended with lots of x's.", ";,e-book ,! lrs a-;j ,s1ts ;,m,-;,s sav$ ,! note 5d$ ) lots ( ;x's4", "sentence"),
        ("g1_006", "c/o Mr/s 100/d 24/DPS $20/hour", "c_/o ,mr_/s #ajj_/d #bd_/,,dps @s#bj_/hour", "sentence"),
        ("g1_007", 'county highway "PD" Press the alt key', 'c.ty hi<way 8;,,pd0 ,press ! ;alt key', "sentence"),
        ("g1_008", "Mind your Ps and Qs. A UFO was spotted off the coast.", ",m9d yr ,ps & ,qs4 ,a ,,ufo 0 spott$ (f ! coa/4", "sentence"),
        ("g1_009", "3c 46T 9th Street 3-c 3-can 3/c 4-door", "#c;c #df,t #ith ,/reet #c-;c #c-c #c_/c #d-door", "sentence"),
        ("g1_010", "30.a.-f. T19 T/19 T-19", "#cj4;a4-;f4 ,t#ai ,t_/#ai ;,t-#ai", "sentence"),
        ("g1_011", "yr-3 lr-14 TX48 ES-18 W-2GS C22A", ";yr-#c ;lr-#ad ,,tx#dh ,,es-#ah ;,w-#b,,gs ,c#bb,a", "sentence"),
        ("g1_012", "He always spells c-a-n-d-y so the toddler will not understand.", ",he alw spells ;;c-a-n-d-y s ! toddl] w n \"u/&4", "sentence"),
        ("g1_013", "FUNBRL", ";;,,funbrl", "sentence"),
        ("g1_014", "Spell it s-e-e y-o-u l-a-t-e-r, not c u l8r.", ",spell x ;;;s-e-e y-o-u l-a-t-e-r1;' n ;c ;u l#hr4", "sentence"),
        ("g1_015", "m-m-mine st-st-start g-ghost wh-which", ";m-;m-m9e st-st-/>t ;g-<o/ wh-:", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_12",
            "source_id": "lesson_12_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_13_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("abbr_001", "a.m. Mrs. Dr. viz.", "a4m4 ,mrs4 ,dr4 viz4", "sentence"),
        ("abbr_002", "Ph.D. 27 sq.ft. 5 KW", ",ph4,d4 #bg sq4ft4 #e ,,kw", "sentence"),
        ("abbr_003", "NATO Y.W.C.A. LL.D.", ",,nato ,y4,w4,c4,a4 ,,ll4,d4", "sentence"),
        ("abbr_004", "MHz USAir AFL-CIO", ",m,hz ,,us,air ,,afl-,,cio", "sentence"),
        ("abbr_005", "Can IT do US IT", ",c ,,x d ,,us ,,it", "sentence"),
        ("abbr_006", "c/o Sam Jones b/w TV set (w/copy)", "c_/o ,sam ,j\"os b_/w ,,tv set \"<w_/copy\">", "sentence"),
        ("abbr_007", "DAR EST WHO", ",,dar ,,est ,,who", "sentence"),
        ("abbr_008", "MEDICO FORTRAN CINC NOW", ",,m$ico ,,=tran ,,c9c ,,n[", "sentence"),
        ("sym_001", "If the engine heats at 34 º per min., after 1 hour it will reach Xº. (Answer in ¶3.)", ",if ! 5g9e h1ts at #cd^j p] m941 af #a h\\r x w r1* ,x^j4 \"<,answ] 9 ^p#c4\">", "sentence"),
        ("sym_002", "5/12/08 5-12-08 5.12.08", "#e_/#ab_/#jh #e-#ab-#jh #e4ab4jh", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_13",
            "source_id": "lesson_13_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_14_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("roman_001", "V XL x iii", ";,v ,,xl ;x iii", "sentence"),
        ("roman_002", "VI-X V—X pages ix-xii see §VII WWII", ",,vi-;,x ;,v,-;,x pages ix-xii see ^s,,vii ,,wwii", "sentence"),
        ("roman_003", "10th xth 21st XXIst", "#ajth x? #bast ,,xxi,'/", "sentence"),
        ("frac_001", "½-¾ ½ — 1½ ½ - 1", "#a/b-#c/d #a/B ,- #a#a/b #a/b - #a", "sentence"),
        ("frac_002", "3½-4½ 2½—3 0 — ½ 9 - 8½", "#c#a/b-#d#a/b #b#a/b,-#c #j ,- #a/b #i - #h#a/b", "sentence"),
        ("frac_003", "3/4 lb of butter He wrote 15/30 on the list. A waltz is played in 3/4 time.", "#c_/#d lb ( butt] ,he wrote #ae_/#cj on ! li/4 ,a waltz is play$ 9 #c_/#d \"t4", "sentence"),
        ("math_001", "A 24× lens All of the houses were $200K+.", ",A #bd\"8 l5s ,all ( ! h|ses 7 @s#bjj,k\"64", "sentence"),
        ("math_002", "The map was drawn on a scale of 1:500.", ",! map 0 drawn on a scale ( #a3#ejj4", "sentence"),
        ("math_003", "The CO2 levels are rising in the atmosphere.", ",! ,,co;5#b levels >e ris+ 9 ! atmosp\"h4", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_14",
            "source_id": "lesson_14_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_15_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("tf_001", "March blue-eyed bride-to-be", "_1,m>* ^1blue-ey$ @1bride-to-be", "sentence"),
        ("tf_002", "A.M. 1914-18 sotto voce", ".1,a4,m4 .1#aiad-#ah .1sotto .1voce", "sentence"),
        ("tf_003", "Lt. Col. o'clock l'orange", "_1,lt4 _1,col4 _1o'clock .1l'orange", "sentence"),
        ("tf_004", "Hurry! Hurry! Hurry!", ".7,hurry6 ,hurry6 ,hurry6.'", "sentence"),
        ("tf_005", "Toni Morrison wrote The Bluest Eye, Beloved, and The Big Box.", ",toni ,morrison wrote .7,! ,blue/ ,eye1 ,2lov$1.' & .7,! ,big ,box4.'", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_15",
            "source_id": "lesson_15_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_16_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("mod_001", "garçon São Paulo", "g>^&con ,s^]ao ,paulo", "sentence"),
        ("mod_002", "hors-d'œuvres L'Étoile du Nord LINDSTRÖM", "hors-d'o^6euvres ,l',^/etoile du ,nord ,,l9d/r^3om", "sentence"),
        ("mod_003", "fiancé blessèd reënforce coëducation", "fianc^/e b.s^*ed re^3en=ce co^3educa;n", "sentence"),
        ("quote_001", "‘Mother said “We'll see”.’", "8,\"m sd ,8,we'll see,040", "sentence"),
        ("quote_002", "We shall sing 'Reel à Bouche'.»", "_8,we % s+ ,8,reel ^*a ,b\\*e,04_0", "sentence"),
        ("quote_003", 'Rec"ie"ve or rec"ei"ve?', ",rec^8ie^0ve or rec^8ei^0ve8", "sentence"),
        ("foreign_001", "Nicole is très chic.", ",nicole is .1tr^*es .1*ic4", "sentence"),
        ("foreign_002", '"Adiós, Jazmín y José," said Father.', '.78,adi^/os1 ,jazm^/in ;y ,jos^/e10.\' sd ,"f4', "sentence"),
        ("spanish_001", "¿Es éste el camino a Puebla? ¡Es demasiado!", ".7^;8,es ^/e/e el cam9o a ,puebla8.' .1^;6,es .1demasiado6", "sentence"),
        ("greek_001", "I wrote to ΦΒΚ president, Tom Jones.", ",I wrote to ,,.f.b.k presid5t1 ,tom ,j\"os4", "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_16",
            "source_id": "lesson_16_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_17_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("attrib_001", "On The High Road", ",,,on ! hi< road,'", "sentence"),
        ("attrib_002", "William Stevens (1864?-1907)", ",william ,/ev5s \"<#ahfd8-#aijg\">", "sentence"),
        (
            "ref_001",
            "My brother and I plan to attend the Veterans* Day parade in New York City.",
            ',my bro!r & ,I plan to att5d ! ,vet]ans"9 ,"d p>ade 9 ,new ,york ,c;y4',
            "sentence",
        ),
    ]
    return [
        {
            "lesson_id": "lesson_17",
            "source_id": "lesson_17_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_18_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        (
            "list_001",
            "The instructions were clear: a) park near the lane, b) do not lock the car, c) leave the case on the seat.",
            ',! 9/RUC;NS 7 CLE>3 A"> P>K NE> ! LANE1 ;B"> D N LOCK ! C>1 ;C"> L1VE ! CASE ON ! S1T4',
            "sentence",
        ),
    ]
    return [
        {
            "lesson_id": "lesson_18",
            "source_id": "lesson_18_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_lesson_19_benchmark_rows(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    del pdf_rows, brf_rows
    examples = [
        ("book_001", "RAW WINDS AND UNSTEADY SEAS", ",,,raw w9ds & un/1dy s1s,'", "sentence"),
        ("book_002", "Part I", ',,"P ,I', "sentence"),
        ("book_003", "Chapter 1 THE JOURNEY HOME", ",*apt] #a ,! ,j\\rney ,home", "sentence"),
        ('book_004', '"Home is the place where when you have to go there They have to take you in."', '8,home is ! place ": :5 y h to g "! ,!y h to take y in40', "sentence"),
    ]
    return [
        {
            "lesson_id": "lesson_19",
            "source_id": "lesson_19_benchmark",
            "section": section,
            "english_text": english_text,
            "braille_ascii": expected_brf_ascii,
            "category": category,
        }
        for section, english_text, expected_brf_ascii, category in examples
    ]


def build_benchmark_rows_for_lesson(
    lesson_id: str,
    pdf_rows: list[dict[str, str]],
    brf_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    if lesson_id == "lesson_01":
        return build_lesson_01_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_02":
        return build_lesson_02_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_03":
        return build_lesson_03_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_04":
        return build_lesson_04_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_05":
        return build_lesson_05_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_06":
        return build_lesson_06_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_07":
        return build_lesson_07_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_08":
        return build_lesson_08_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_09":
        return build_lesson_09_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_10":
        return build_lesson_10_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_11":
        return build_lesson_11_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_12":
        return build_lesson_12_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_13":
        return build_lesson_13_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_14":
        return build_lesson_14_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_15":
        return build_lesson_15_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_16":
        return build_lesson_16_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_17":
        return build_lesson_17_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_18":
        return build_lesson_18_benchmark_rows(pdf_rows, brf_rows)
    if lesson_id == "lesson_19":
        return build_lesson_19_benchmark_rows(pdf_rows, brf_rows)
    return []


def build_benchmark_rows_for_lessons(
    lesson_ids: list[str],
    pdf_rows: list[dict[str, str]],
    brf_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    combined: list[dict[str, str]] = []
    for lesson_id in lesson_ids:
        lesson_pdf_rows = [row for row in pdf_rows if row.get("lesson_id", "") == lesson_id]
        lesson_brf_rows = [row for row in brf_rows if row.get("lesson_id", "") == lesson_id]
        combined.extend(build_benchmark_rows_for_lesson(lesson_id, lesson_pdf_rows, lesson_brf_rows))
    return combined


def page_sort_key(value: str) -> tuple[int, str]:
    try:
        return int(value), value
    except ValueError:
        return 10**9, value


def section_sort_key(value: str) -> tuple[int, str]:
    match = re.search(r"(\d+)$", value)
    if match:
        return int(match.group(1)), value
    return 10**9, value


def evaluate_full_document(
    pdf_rows: list[dict[str, str]],
    brf_rows: list[dict[str, str]],
    *,
    lesson_id: str,
) -> EvaluationSummary:
    ordered_pdf = sorted(pdf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))
    ordered_brf = sorted(brf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))

    generated_segments: list[str] = []
    source_segments: list[str] = []
    normalized_generated_segments: list[str] = []
    normalized_source_segments: list[str] = []
    unsupported: list[str] = []
    contraction_segments = 0
    contraction_hits = 0

    pair_count = min(len(ordered_pdf), len(ordered_brf))
    for index in range(pair_count):
        row = ordered_pdf[index]
        result = translate_english_to_braille(row.get("english_text", ""), category=row.get("category", ""))
        generated_segments.append(result.braille_ascii)
        normalized_generated_segments.append(normalize_braille_ascii(result.braille_ascii))
        unsupported.extend(result.unsupported_symbols)
        if row.get("category", "") in {"whole_word_contractions", "shortform_words", "sentence", "paragraph"}:
            contraction_segments += 1
            if result.contraction_hits > 0:
                contraction_hits += 1

        source_ascii = ordered_brf[index].get("braille_ascii", "")
        source_segments.append(source_ascii)
        normalized_source_segments.append(normalize_braille_ascii(source_ascii))

    generated_document = "\n".join(generated_segments)
    source_document = "\n".join(source_segments)
    normalized_generated_document = "\n".join(segment for segment in normalized_generated_segments if segment)
    normalized_source_document = "\n".join(segment for segment in normalized_source_segments if segment)
    exact = 1 if generated_document == source_document else 0
    return EvaluationSummary(
        lesson_id=lesson_id,
        mode="full_document",
        total_examples=1,
        exact_match_rate=float(exact),
        character_accuracy=round(char_accuracy(generated_document, source_document), 6),
        token_accuracy=round(token_accuracy(normalized_generated_document, normalized_source_document), 6),
        normalized_character_accuracy=round(char_accuracy(normalized_generated_document, normalized_source_document), 6),
        contraction_hit_rate=round(contraction_hits / contraction_segments, 6) if contraction_segments else 0.0,
        unsupported_symbols=", ".join(sorted(set(unsupported))),
        examples_passed=exact,
        examples_failed=1 - exact,
    )


def build_aligned_examples(pdf_rows: list[dict[str, str]], brf_rows: list[dict[str, str]], *, limit: int = 10) -> list[AlignedExample]:
    ordered_pdf = sorted(pdf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))
    ordered_brf = sorted(brf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))
    examples: list[AlignedExample] = []
    pair_count = min(len(ordered_pdf), len(ordered_brf))

    for index in range(pair_count):
        english_text = ordered_pdf[index].get("english_text", "")
        expected_brf_ascii = strip_brf_locator_artifacts(ordered_brf[index].get("braille_ascii", ""))
        generated = translate_english_to_braille(english_text, category=ordered_pdf[index].get("category", ""))
        examples.append(
            AlignedExample(
                english_text=english_text,
                expected_brf_ascii=expected_brf_ascii,
                generated_braille_ascii=generated.braille_ascii,
                char_accuracy=round(
                    char_accuracy(
                        normalize_braille_ascii(generated.braille_ascii),
                        normalize_braille_ascii(expected_brf_ascii),
                    ),
                    6,
                ),
            )
        )
        if len(examples) >= limit:
            break
    return examples


def build_generated_document(pdf_rows: list[dict[str, str]]) -> tuple[str, str, list[str]]:
    ordered_pdf = sorted(pdf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))
    generated_segments: list[str] = []
    english_segments: list[str] = []
    unsupported: list[str] = []

    for row in ordered_pdf:
        english_text = row.get("english_text", "")
        result = translate_english_to_braille(english_text, category=row.get("category", ""))
        english_segments.append(english_text)
        generated_segments.append(result.braille_ascii)
        unsupported.extend(result.unsupported_symbols)

    return "\n".join(english_segments), "\n".join(generated_segments), unsupported


def build_source_brf_document(brf_rows: list[dict[str, str]]) -> str:
    ordered_brf = sorted(brf_rows, key=lambda row: (page_sort_key(row.get("page", "")), section_sort_key(row.get("section", ""))))
    return "\n".join(row.get("braille_ascii", "") for row in ordered_brf)


def decode_brf_document(raw_brf_text: str) -> str:
    return "\n".join(approximate_print_text(line) for line in raw_brf_text.splitlines())


def normalize_comparison_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.replace('"<', "(").replace('">', ")")
    normalized = normalized.replace(".<", "[").replace(".>", "]")
    normalized = normalized.replace(",,,", ",,, ")
    normalized = normalized.replace(",'", " ,'")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r" *\n *", "\n", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    normalized = re.sub(r"(?m)^#+\s*$", "", normalized)
    normalized = re.sub(r"(?m)^-+\d*\s*$", "", normalized)
    normalized = re.sub(r"(?m)^([0-9]+)\s*$", "", normalized)
    normalized = re.sub(r"(?m)^([0-9]+\.[0-9]+)\s+", "", normalized)
    normalized = re.sub(r"(?m)^([0-9]+)\s*-\s*([0-9]+)\s+", "", normalized)
    normalized = re.sub(r"\b([A-Za-z])\1+\b", r"\1", normalized)
    normalized = re.sub(r"\b([a-z])([0-9])\b", r"\1.\2", normalized)
    normalized = re.sub(r"\s([,.;:!?])", r"\1", normalized)
    normalized = re.sub(r"([(\[])\s+", r"\1", normalized)
    normalized = re.sub(r"\s+([)\]])", r"\1", normalized)
    return normalized.strip()


def write_full_document_artifacts(
    config: PipelineConfig,
    *,
    lesson_id: str,
    pdf_rows: list[dict[str, str]],
    brf_rows: list[dict[str, str]],
    summary: EvaluationSummary,
) -> Path:
    artifact_dir = config.nfb_document_checks_root / lesson_id
    artifact_dir.mkdir(parents=True, exist_ok=True)

    actual_pdf_text, translated_pdf_braille, unsupported = build_generated_document(pdf_rows)
    raw_brf_text = build_source_brf_document(brf_rows)
    decoded_brf_text = decode_brf_document(raw_brf_text)

    (artifact_dir / "actual_pdf.txt").write_text(actual_pdf_text, encoding="utf-8")
    (artifact_dir / "translated_pdf.txt").write_text(translated_pdf_braille, encoding="utf-8")
    (artifact_dir / "raw_brf.txt").write_text(raw_brf_text, encoding="utf-8")
    (artifact_dir / "decoded_brf.txt").write_text(decoded_brf_text, encoding="utf-8")

    report_lines = [
        f"lesson_id: {lesson_id}",
        "comparison: translated_pdf vs raw_brf",
        f"exact_match_rate: {summary.exact_match_rate:.6f}",
        f"character_accuracy: {summary.character_accuracy:.6f}",
        f"contraction_hit_rate: {summary.contraction_hit_rate:.6f}",
        f"examples_passed: {summary.examples_passed}",
        f"examples_failed: {summary.examples_failed}",
        f"unsupported_symbol_count: {len(set(unsupported))}",
        f"unsupported_symbols: {', '.join(sorted(set(unsupported))) if unsupported else '<none>'}",
    ]
    (artifact_dir / "comparison_report.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    normalized_pdf_text = normalize_comparison_text(actual_pdf_text)
    normalized_decoded_brf = normalize_comparison_text(decoded_brf_text)
    reverse_exact = 1 if normalized_decoded_brf == normalized_pdf_text else 0
    reverse_char_accuracy = char_accuracy(normalized_decoded_brf, normalized_pdf_text)
    reverse_report_lines = [
        f"lesson_id: {lesson_id}",
        "comparison: decoded_brf vs actual_pdf",
        f"exact_match_rate: {reverse_exact:.6f}",
        f"character_accuracy: {reverse_char_accuracy:.6f}",
        f"decoded_brf_length: {len(normalized_decoded_brf)}",
        f"actual_pdf_length: {len(normalized_pdf_text)}",
    ]
    (artifact_dir / "reverse_comparison_report.txt").write_text("\n".join(reverse_report_lines) + "\n", encoding="utf-8")
    (artifact_dir / "decoded_brf_normalized.txt").write_text(normalized_decoded_brf, encoding="utf-8")
    (artifact_dir / "actual_pdf_normalized.txt").write_text(normalized_pdf_text, encoding="utf-8")
    return artifact_dir


def main() -> None:
    args = parse_args()
    config = PipelineConfig(repo_root=Path(__file__).resolve().parents[2])
    config.ensure_directories()
    if args.full_document:
        print("warning: --full-document is experimental and is not the benchmark metric.")
        pdf_rows = read_segments(config.nfb_pdf_segments_csv)
        brf_rows = read_segments(config.nfb_brf_segments_csv)
        if args.lesson_id:
            pdf_rows = [row for row in pdf_rows if row.get("lesson_id", "") == args.lesson_id]
            brf_rows = [row for row in brf_rows if row.get("lesson_id", "") == args.lesson_id]
        if args.limit > 0:
            pdf_rows = pdf_rows[: args.limit]
            brf_rows = brf_rows[: args.limit]
        summary = evaluate_full_document(pdf_rows, brf_rows, lesson_id=args.lesson_id or "all_lessons")
        aligned_examples = build_aligned_examples(pdf_rows, brf_rows, limit=10)
        debug_rows = []
    else:
        if args.lesson_id == "benchmark_01_10":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_benchmark_rows_for_lessons(
                [f"lesson_{index:02d}" for index in range(1, 11)],
                pdf_rows,
                brf_rows,
            )
        elif args.lesson_id == "benchmark_01_19":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_benchmark_rows_for_lessons(
                [f"lesson_{index:02d}" for index in range(1, 20)],
                pdf_rows,
                brf_rows,
            )
        elif args.lesson_id == "lesson_01":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_01_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_01"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_01"],
            )
        elif args.lesson_id == "lesson_02":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_02_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_02"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_02"],
            )
        elif args.lesson_id == "lesson_03":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_03_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_03"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_03"],
            )
        elif args.lesson_id == "lesson_04":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_04_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_04"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_04"],
            )
        elif args.lesson_id == "lesson_05":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_05_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_05"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_05"],
            )
        elif args.lesson_id == "lesson_06":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_06_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_06"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_06"],
            )
        elif args.lesson_id == "lesson_07":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_07_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_07"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_07"],
            )
        elif args.lesson_id == "lesson_08":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_08_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_08"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_08"],
            )
        elif args.lesson_id == "lesson_09":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_09_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_09"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_09"],
            )
        elif args.lesson_id == "lesson_10":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_10_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_10"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_10"],
            )
        elif args.lesson_id == "lesson_11":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_11_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_11"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_11"],
            )
        elif args.lesson_id == "lesson_12":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_12_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_12"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_12"],
            )
        elif args.lesson_id == "lesson_13":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_13_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_13"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_13"],
            )
        elif args.lesson_id == "lesson_14":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_14_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_14"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_14"],
            )
        elif args.lesson_id == "lesson_15":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_15_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_15"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_15"],
            )
        elif args.lesson_id == "lesson_16":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_16_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_16"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_16"],
            )
        elif args.lesson_id == "lesson_17":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_17_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_17"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_17"],
            )
        elif args.lesson_id == "lesson_18":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_18_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_18"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_18"],
            )
        elif args.lesson_id == "lesson_19":
            pdf_rows = read_segments(config.nfb_pdf_segments_csv)
            brf_rows = read_segments(config.nfb_brf_segments_csv)
            rows = build_lesson_19_benchmark_rows(
                [row for row in pdf_rows if row.get("lesson_id", "") == "lesson_19"],
                [row for row in brf_rows if row.get("lesson_id", "") == "lesson_19"],
            )
        else:
            rows = read_pairs(config.nfb_paired_examples_csv)
            if args.lesson_id:
                rows = [row for row in rows if row.get("lesson_id", "") == args.lesson_id]
        if args.limit > 0:
            rows = rows[: args.limit]
        summary = evaluate_pairs(rows, lesson_id=args.lesson_id or "all_lessons")
        aligned_examples = []
        debug_rows = build_debug_rows(rows, limit=20)
    write_csv(config.nfb_evaluation_csv, [summary.to_row()], fieldnames=list(summary.to_row().keys()))
    artifact_dir: Path | None = None
    if args.write_artifacts and args.full_document:
        artifact_dir = write_full_document_artifacts(
            config,
            lesson_id=args.lesson_id or "all_lessons",
            pdf_rows=pdf_rows,
            brf_rows=brf_rows,
            summary=summary,
        )
    unsupported_display = summary.unsupported_symbols.encode("unicode_escape").decode("ascii") if summary.unsupported_symbols else "<none>"
    print(f"exact_match_rate: {summary.exact_match_rate:.6f}")
    print(f"character_accuracy: {summary.character_accuracy:.6f}")
    print(f"token_accuracy: {summary.token_accuracy:.6f}")
    print(f"normalized_character_accuracy: {summary.normalized_character_accuracy:.6f}")
    print(f"contraction_hit_rate: {summary.contraction_hit_rate:.6f}")
    print(f"unsupported_symbols: {unsupported_display}")
    print(f"examples_passed: {summary.examples_passed}")
    print(f"examples_failed: {summary.examples_failed}")
    if debug_rows:
        print("debug_rows:")
        for index, row in enumerate(debug_rows, start=1):
            print(f"[{index}] english_text: {row.english_text.encode('unicode_escape').decode('ascii')}")
            print(f"[{index}] expected_brf_ascii: {row.expected_brf_ascii.encode('unicode_escape').decode('ascii')}")
            print(f"[{index}] generated_brf_ascii: {row.generated_brf_ascii.encode('unicode_escape').decode('ascii')}")
            print(f"[{index}] char_accuracy: {row.char_accuracy:.6f}")
            print(f"[{index}] first_difference_index: {row.first_difference_index}")
    if aligned_examples:
        print("aligned_examples:")
        for example_index, example in enumerate(aligned_examples, start=1):
            print(f"[{example_index}] english_text: {example.english_text.encode('unicode_escape').decode('ascii')}")
            print(f"[{example_index}] expected_brf_ascii: {example.expected_brf_ascii.encode('unicode_escape').decode('ascii')}")
            print(f"[{example_index}] generated_braille_ascii: {example.generated_braille_ascii.encode('unicode_escape').decode('ascii')}")
            print(f"[{example_index}] char_accuracy: {example.char_accuracy:.6f}")
    if artifact_dir is not None:
        print(f"artifacts_written: {artifact_dir}")


if __name__ == "__main__":
    main()
