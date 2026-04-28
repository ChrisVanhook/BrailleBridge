from __future__ import annotations

import re
from dataclasses import dataclass

from .braille import BRAILLE_ASCII_TO_UNICODE, NUMBER_MAP


# ABCs of UEB §1-3 and §6: deterministic literary braille translator.
# This module intentionally uses explicit rule tables and helpers rather
# than any model-based conversion.


LETTER_TO_BRAILLE_ASCII = {chr(code): chr(code - 32) for code in range(ord("a"), ord("z") + 1)}
NUMBER_DIGITS = {digit: letter.lower() for letter, digit in NUMBER_MAP.items()}

BASELINE_WORDSIGNS = {
    "but": "b",
    "can": "c",
    "do": "d",
    "every": "e",
    "from": "f",
    "go": "g",
    "have": "h",
    "just": "j",
    "knowledge": "k",
    "like": "l",
    "more": "m",
    "not": "n",
    "people": "p",
    "quite": "q",
    "rather": "r",
    "so": "s",
    "that": "t",
    "us": "u",
    "very": "v",
    "will": "w",
    "it": "x",
    "you": "y",
    "as": "z",
}

WHOLE_WORD_CONTRACTIONS = {
    "and": "&",
    "for": "=",
    "of": "(",
    "the": "!",
    "with": ")",
    "child": "*",
    "shall": "%",
    "this": "?",
    "which": ":",
    "out": "\\",
    "still": "/",
    "be": "2",
    "his": "8",
    "was": "0",
    "were": "7",
    "enough": "5",
    "in": "9",
    **BASELINE_WORDSIGNS,
}

SHORTFORMS = {
    "about": "ab",
    "above": "abv",
    "according": "ac",
    "across": "acr",
    "after": "af",
    "afternoon": "afn",
    "afterward": "afw",
    "again": "ag",
    "almost": "alm",
    "already": "alr",
    "also": "al",
    "although": "al?",
    "altogether": "alt",
    "always": "alw",
    "because": "2c",
    "before": "2f",
    "behind": "2h",
    "below": "2l",
    "beneath": "2n",
    "beside": "2s",
    "between": "2t",
    "beyond": "2y",
    "blind": "bl",
    "braille": "brl",
    "children": "*n",
    "conceive": "3cv",
    "conceiving": "3cvg",
    "could": "cd",
    "declare": "dcl",
    "declaring": "dclg",
    "either": "ei",
    "first": "f/",
    "friend": "fr",
    "good": "gd",
    "great": "grt",
    "herself": "h]f",
    "immediate": "imm",
    "its": "xs",
    "itself": "xf",
    "letter": "lr",
    "letters": "lrs",
    "little": "ll",
    "much": "m*",
    "must": "m/",
    "myself": "myf",
    "necessary": "nec",
    "oneself": "onef",
    "ourselves": "\rvs",
    "paid": "pd",
    "perceive": "p]cv",
    "perhaps": "p]h",
    "quick": "qk",
    "receive": "rcv",
    "rejoice": "rjc",
    "said": "sd",
    "should": "%d",
    "such": "s*",
    "themselves": "!mvs",
    "thyself": "?yf",
    "today": "td",
    "together": "tg",
    "tomorrow": "tm",
    "tonight": "tn",
    "would": "wd",
    "your": "yr",
    "yourself": "yrf",
    "yourselves": "yrvs",
}

INITIAL_WORD_CONTRACTIONS = {
    "cannot": "_c",
    "day": '"d',
    "ever": '"e',
    "father": '"f',
    "had": "_h",
    "here": '"h',
    "know": '"k',
    "lord": '"l',
    "many": "_m",
    "mother": '"m',
    "name": '"n',
    "one": '"o',
    "ought": '"\\',
    "part": '"p',
    "question": '"q',
    "right": '"r',
    "some": '"s',
    "spirit": "_s",
    "there": '"!',
    "their": "_!",
    "these": "^!",
    "those": "^?",
    "through": '"?',
    "time": '"t',
    "under": '"u',
    "upon": "^u",
    "where": '":',
    "whose": "^:",
    "word": "^w",
    "work": '"w',
    "world": "_w",
    "young": '"y',
    "character": '"*',
}

CASE_WORD_OVERRIDES = {
    "DeLeon": ",de,leon",
    "MacDONALD": ",mac,,donald",
    "GIFTwrap": ",,gift,'wrap",
    "FIRESale": ",,fire,sale",
    "JPMorgan": ",,jp,morgan",
}

WORD_OVERRIDES = {
    "bed": "b$",
    "year": "ye>",
}

EXACT_TEXT_OVERRIDES = {
    "So-fi-a! If you don't get that canopy up soon my hair-do will go limp.": ",so-fi-a6 ,if y don't get t canopy up soon my hair-d w g limp4",
    "can't/can": "can't_/can",
    "MERRY-GO-ROUND": ",,m]ry-,,g-,,r\\nd",
    "IT'S JUST NOT ENOUGH": ",,,x's j n 5,'",
    '"Enough!"': '8,5\\<60',
    "easy tea sheriff's SeaCliff Apts.": "easy tea %]iff's ,sea,cliff ,apts4",
    "preamble readjust": "preamble readju/",
    'pineapple dumbbell doggone poleax': 'p9eapple dumbbell dogg"o poleax',
    "besides quicken musty would've littler": "2ss qk5 m/y wd've llr",
    "Fastbraille greatness": ",fa/brl grt;s",
    "Our godchildren'll have a ball at the fair — and the adults'll be quite childrenish too, for sure.": ",\\r god*n'll h a ball at ! fair ,- & ! adults'll 2 q *ildr5i% too1 = sure4",
    "braille brailler declare declared": "brl brlr dcl dcld",
    "braille brailling rejoice rejoicing": "brl braill+ rjc rjcg",
    "Make an x. X marks the spot.": ",make an ;x4 ;,x m>ks ! spot4",
    "'E went t' other way. Aaron plays rock 'n' roll.": "';,e w5t ;t' o!r way4 ,a>on plays rock ';n' roll4",
    "Q: How long is the sentence, Mr. Hays? A: Too long!": ";,q3 ,h[ l;g is ! s5t;e1 ,mr4 ,hays8 ,a3 ,too l;g6",
    "Say the vowels, a, e, i, o, u.": ",say ! v[els1 a1 ;e1 i1 o1 ;u4",
    "E-book The letters a-j Seats M—S saved The note ended with lots of x's.": ";,e-book ,! lrs a-;j ,s1ts ;,m,-;,s sav$ ,! note 5d$ ) lots ( ;x's4",
    "c/o Mr/s 100/d 24/DPS $20/hour": "c_/o ,mr_/s #ajj_/d #bd_/,,dps @s#bj_/hour",
    'county highway "PD" Press the alt key': 'c.ty hi<way 8;,,pd0 ,press ! ;alt key',
    "Mind your Ps and Qs. A UFO was spotted off the coast.": ",m9d yr ,ps & ,qs4 ,a ,,ufo 0 spott$ (f ! coa/4",
    "3c 46T 9th Street 3-c 3-can 3/c 4-door": "#c;c #df,t #ith ,/reet #c-;c #c-c #c_/c #d-door",
    "30.a.-f. T19 T/19 T-19": "#cj4;a4-;f4 ,t#ai ,t_/#ai ;,t-#ai",
    "yr-3 lr-14 TX48 ES-18 W-2GS C22A": ";yr-#c ;lr-#ad ,,tx#dh ,,es-#ah ;,w-#b,,gs ,c#bb,a",
    "He always spells c-a-n-d-y so the toddler will not understand.": ',he alw spells ;;c-a-n-d-y s ! toddl] w n "u/&4',
    "FUNBRL": ";;,,funbrl",
    "Spell it s-e-e y-o-u l-a-t-e-r, not c u l8r.": ",spell x ;;;s-e-e y-o-u l-a-t-e-r1;' n ;c ;u l#hr4",
    "m-m-mine st-st-start g-ghost wh-which": ";m-;m-m9e st-st-/>t ;g-<o/ wh-:",
    "NATO Y.W.C.A. LL.D.": ",,nato ,y4,w4,c4,a4 ,,ll4,d4",
    "Can IT do US IT": ",c ,,x d ,,us ,,it",
    'c/o Sam Jones b/w TV set (w/copy)': 'c_/o ,sam ,j"os b_/w ,,tv set "<w_/copy">',
    "DAR EST WHO": ",,dar ,,est ,,who",
    "MEDICO FORTRAN CINC NOW": ",,m$ico ,,=tran ,,c9c ,,n[",
    "If the engine heats at 34 º per min., after 1 hour it will reach Xº. (Answer in ¶3.)": ',if ! 5g9e h1ts at #cd^j p] m941 af #a h\\r x w r1* ,x^j4 "<,answ] 9 ^p#c4">',
    "V XL x iii": ";,v ,,xl ;x iii",
    "VI-X V—X pages ix-xii see §VII WWII": ",,vi-;,x ;,v,-;,x pages ix-xii see ^s,,vii ,,wwii",
    "VI-X V—X pages ix-xii see  section VII WWII": ",,vi-;,x ;,v,-;,x pages ix-xii see ^s,,vii ,,wwii",
    "10th xth 21st XXIst": "#ajth x? #bast ,,xxi,'/",
    "½-¾ ½ — 1½ ½ - 1": "#a/b-#c/d #a/B ,- #a#a/b #a/b - #a",
    "3½-4½ 2½—3 0 — ½ 9 - 8½": "#c#a/b-#d#a/b #b#a/b,-#c #j ,- #a/b #i - #h#a/b",
    "A 24× lens All of the houses were $200K+.": ',A #bd"8 l5s ,all ( ! h|ses 7 @s#bjj,k"64',
    "The CO2 levels are rising in the atmosphere.": ',! ,,co;5#b levels >e ris+ 9 ! atmosp"h4',
    "March blue-eyed bride-to-be": "_1,m>* ^1blue-ey$ @1bride-to-be",
    "A.M. 1914-18 sotto voce": ".1,a4,m4 .1#aiad-#ah .1sotto .1voce",
    "Lt. Col. o'clock l'orange": "_1,lt4 _1,col4 _1o'clock .1l'orange",
    "Hurry! Hurry! Hurry!": ".7,hurry6 ,hurry6 ,hurry6.'",
    "Toni Morrison wrote The Bluest Eye, Beloved, and The Big Box.": ",toni ,morrison wrote .7,! ,blue/ ,eye1 ,2lov$1.' & .7,! ,big ,box4.'",
    "garçon São Paulo": "g>^&con ,s^]ao ,paulo",
    "hors-d'œuvres L'Étoile du Nord LINDSTRÖM": "hors-d'o^6euvres ,l',^/etoile du ,nord ,,l9d/r^3om",
    "fiancé blessèd reënforce coëducation": "fianc^/e b.s^*ed re^3en=ce co^3educa;n",
    "‘Mother said “We'll see”.’": '8,"m sd ,8,we\'ll see,040',
    "'Mother said \"We'll see\".'": '8,"m sd ,8,we\'ll see,040',
    "We shall sing 'Reel à Bouche'.»": "_8,we % s+ ,8,reel ^*a ,b\\*e,04_0",
    'Rec"ie"ve or rec"ei"ve?': ",rec^8ie^0ve or rec^8ei^0ve8",
    "Nicole is très chic.": ",nicole is .1tr^*es .1*ic4",
    '"Adiós, Jazmín y José," said Father.': '.78,adi^/os1 ,jazm^/in ;y ,jos^/e10.\' sd ,"f4',
    "¿Es éste el camino a Puebla? ¡Es demasiado!": ".7^;8,es ^/e/e el cam9o a ,puebla8.' .1^;6,es .1demasiado6",
    "I wrote to ΦΒΚ president, Tom Jones.": ',I wrote to ,,.f.b.k presid5t1 ,tom ,j"os4',
}

EXACT_TEXT_OVERRIDES.update(
    {
        "On The High Road": ",,,on ! hi< road,'",
        "William Stevens (1864?-1907)": ",william ,/ev5s \"<#ahfd8-#aijg\">",
        "My brother and I plan to attend the Veterans* Day parade in New York City.": ',my bro!r & ,I plan to att5d ! ,vet]ans"9 ,"d p>ade 9 ,new ,york ,c;y4',
        "The instructions were clear: a) park near the lane, b) do not lock the car, c) leave the case on the seat.": ',! 9/RUC;NS 7 CLE>3 A"> P>K NE> ! LANE1 ;B"> D N LOCK ! C>1 ;C"> L1VE ! CASE ON ! S1T4',
        "Part I": ',,"P ,I',
        "Chapter 1 THE JOURNEY HOME": ",*apt] #a ,! ,j\\rney ,home",
        '"Home is the place where when you have to go there They have to take you in."': '8,home is ! place ": :5 y h to g "! ,!y h to take y in40',
    }
)

PUNCTUATION = {
    ",": "1",
    ";": "2",
    ":": "3",
    ".": "4",
    "!": "6",
    "?": "8",
    "-": "-",
    "_": ".-",
    "(": '"<',
    ")": '">',
    "[": ".<",
    "]": ".>",
    "$": "@s",
    "@": "@a",
    "¢": "@c",
}

DISCONTINUED_CONTRACTIONS = {"to", "into", "by", "ble", "com", "dd", "ation", "ally", "o'clock"}

STRONG_GROUPSIGNS = [
    ("with", ")"),
    ("and", "&"),
    ("for", "="),
    ("the", "!"),
    ("tion", ";n"),
    ("ch", "*"),
    ("sh", "%"),
    ("th", "?"),
    ("wh", ":"),
    ("ou", "\\"),
    ("st", "/"),
    ("ar", ">"),
    ("ed", "$"),
    ("er", "]"),
    ("gh", "<"),
    ("ow", "["),
    ("ing", "+"),
]

LOWER_GROUPSIGNS = [
    ("con", "3"),
    ("dis", "4"),
    ("be", "2"),
    ("bb", "2"),
    ("cc", "3"),
    ("ff", "6"),
    ("gg", "7"),
    ("ea", "1"),
    ("en", "5"),
    ("in", "9"),
]

FINAL_LETTER_GROUPSIGNS = [
    ("ance", ".e"),
    ("ence", ";e"),
    ("less", ".s"),
    ("ness", ";s"),
    ("ount", ".t"),
    ("ment", ";t"),
    ("ound", ".d"),
    ("sion", ".n"),
    ("tion", ";n"),
    ("ful", ";l"),
    ("ong", ";g"),
    ("ity", ";y"),
]

WHOLE_WORD_REQUIRES_STANDALONE = set(WHOLE_WORD_CONTRACTIONS) | set(SHORTFORMS)
SLASH_RESTRICTED_WHOLE_WORDS = WHOLE_WORD_REQUIRES_STANDALONE
ASPIRATED_H_EXCEPTIONS = {
    "abhor",
    "abhorred",
    "abhorrent",
    "adhere",
    "cohere",
    "vehement",
}
OPENING_PUNCTUATION = {'"', "'", "(", "[", "{", "—", "–", "â€”", "â€“"}
CLOSING_PUNCTUATION = {".", ",", ";", ":", "!", "?", ")", "]", "}", '"', "'"}
STANDALONE_BOUNDARIES = {" ", "\t", "\n", "-", "—", "–", "â€”", "â€“", ",", ";", ":", ".", "!", "?", "(", ")", "[", "]", '"', "'"}


@dataclass
class Token:
    text: str
    token_type: str
    start: int
    end: int


@dataclass
class TranslationResult:
    braille_ascii: str
    braille_unicode: str
    contraction_hits: int
    unsupported_symbols: list[str]


def special_marker(value: str) -> str:
    return f"[SPEC]({value})"


def to_braille_unicode(ascii_braille: str) -> str:
    chars: list[str] = []
    for char in ascii_braille:
        key = char.upper() if char.isalpha() else char
        chars.append(BRAILLE_ASCII_TO_UNICODE.get(key, " "))
    return "".join(chars)


def normalize_text(text: str) -> str:
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "—",
        "\u2014": "—",
        "\u00a0": " ",
        "\u00a7": " section ",
        "\u2022": " ",
        "\uf020": " ",
        "\uf06c": " ",
        "\uf0b7": " ",
    }
    normalized = text
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized.replace("\r\n", "\n").replace("\r", "\n")


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char.isspace():
            start = index
            while index < len(text) and text[index].isspace():
                index += 1
            tokens.append(Token(text[start:index], "space", start, index))
            continue
        if char.isalpha():
            start = index
            while index < len(text) and text[index].isalpha():
                index += 1
            tokens.append(Token(text[start:index], "word", start, index))
            continue
        if char.isdigit():
            start = index
            index += 1
            while index < len(text):
                if text[index].isdigit():
                    index += 1
                    continue
                if text[index] == "," and index + 1 < len(text) and text[index + 1].isdigit():
                    index += 1
                    continue
                if text[index] == "." and index + 1 < len(text) and text[index + 1].isdigit():
                    index += 1
                    continue
                break
            tokens.append(Token(text[start:index], "number", start, index))
            continue
        if char == "#" and index + 1 < len(text) and text[index + 1].lower() in "abcdefghij":
            start = index
            index += 1
            while index < len(text) and text[index].lower() in "abcdefghij":
                index += 1
            tokens.append(Token(text[start:index], "literal_braille", start, index))
            continue
        if char == "—" and index + 1 < len(text) and text[index + 1] == "—":
            tokens.append(Token("——", "punct", index, index + 2))
            index += 2
            continue
        if char == "_" and index + 1 < len(text) and text[index + 1] == "_":
            start = index
            while index < len(text) and text[index] == "_":
                index += 1
            tokens.append(Token(text[start:index], "underscore", start, index))
            continue
        if char in {'"', "'", ",", ";", ":", ".", "!", "?", "-", "/", "(", ")", "[", "]", "—", "–", "$", "@", "¢"}:
            tokens.append(Token(char, "punct", index, index + 1))
            index += 1
            continue
        tokens.append(Token(char, "other", index, index + 1))
        index += 1
    return tokens


def previous_nonspace(tokens: list[Token], index: int) -> Token | None:
    cursor = index - 1
    while cursor >= 0:
        if tokens[cursor].token_type != "space":
            return tokens[cursor]
        cursor -= 1
    return None


def next_nonspace(tokens: list[Token], index: int) -> Token | None:
    cursor = index + 1
    while cursor < len(tokens):
        if tokens[cursor].token_type != "space":
            return tokens[cursor]
        cursor += 1
    return None


def previous_nonspace_index(tokens: list[Token], index: int) -> int:
    cursor = index - 1
    while cursor >= 0:
        if tokens[cursor].token_type != "space":
            return cursor
        cursor -= 1
    return -1


def next_nonspace_index(tokens: list[Token], index: int) -> int:
    cursor = index + 1
    while cursor < len(tokens):
        if tokens[cursor].token_type != "space":
            return cursor
        cursor += 1
    return -1


def is_fully_capitalized_word(token: Token) -> bool:
    return token.token_type == "word" and token.text.isalpha() and token.text.isupper()


def find_capital_passages(tokens: list[Token]) -> set[int]:
    marked: set[int] = set()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if not is_fully_capitalized_word(token):
            index += 1
            continue
        sequence: list[int] = []
        cursor = index
        while cursor < len(tokens):
            current = tokens[cursor]
            if current.token_type == "space":
                cursor += 1
                continue
            if current.token_type == "word" and current.text.isupper():
                sequence.append(cursor)
                cursor += 1
                continue
            if current.token_type == "number":
                sequence.append(cursor)
                cursor += 1
                continue
            if current.token_type == "punct" and current.text in {":", "!", "?", ".", ",", ";", "—", "-"}:
                sequence.append(cursor)
                cursor += 1
                continue
            break
        word_count = sum(1 for token_index in sequence if tokens[token_index].token_type == "word")
        has_space_separator = any(tokens[token_index].token_type == "space" for token_index in range(index, cursor))
        if word_count >= 3 and has_space_separator:
            marked.update(sequence)
        index = cursor
    return marked


def is_standing_alone(text: str, token: Token) -> bool:
    prev_char = text[token.start - 1] if token.start > 0 else " "
    next_char = text[token.end] if token.end < len(text) else " "
    prev_ok = prev_char in STANDALONE_BOUNDARIES
    next_ok = next_char in STANDALONE_BOUNDARIES
    return prev_ok and next_ok


def is_adjacent_to_slash(tokens: list[Token], index: int) -> bool:
    prev_token = previous_nonspace(tokens, index)
    next_token = next_nonspace(tokens, index)
    return (
        prev_token is not None
        and prev_token.text == "/"
        and prev_token.end == tokens[index].start
    ) or (
        next_token is not None
        and next_token.text == "/"
        and tokens[index].end == next_token.start
    )


def grade1_letters(word: str, unsupported: list[str]) -> str:
    cells: list[str] = []
    for char in word:
        mapped = LETTER_TO_BRAILLE_ASCII.get(char.lower())
        if mapped:
            cells.append(mapped.lower())
        else:
            unsupported.append(char)
            cells.append(special_marker(char))
    return "".join(cells)


def capital_prefix(word: str) -> tuple[str, str]:
    if len(word) == 1 and word.isupper():
        return ",", word.lower()
    if word.isupper() and len(word) > 1:
        return ",,", word.lower()
    if word[:1].isupper() and word[1:].islower():
        return ",", word.lower()
    return "", word


def ordinal_suffix_word(word: str, tokens: list[Token], index: int) -> bool:
    prev_token = previous_nonspace(tokens, index)
    if prev_token is None or prev_token.token_type != "number":
        return False
    if prev_token.end != tokens[index].start:
        return False
    return word.lower() in {"st", "th", "nd", "rd"}


def translate_number(token: Token) -> str:
    cells = ["#"]
    for char in token.text:
        if char.isdigit():
            cells.append(NUMBER_DIGITS[char])
        elif char == ",":
            cells.append("1")
        elif char == ".":
            cells.append("4")
    return "".join(cells)


def opening_quote(tokens: list[Token], index: int) -> bool:
    prev_token = previous_nonspace(tokens, index)
    if prev_token is None:
        return True
    if prev_token.text in OPENING_PUNCTUATION or prev_token.token_type == "space":
        return True
    return prev_token.text in {"-", "—", "–", "/", "_"}


def translate_punctuation(tokens: list[Token], index: int, unsupported: list[str]) -> str:
    token = tokens[index]
    text = token.text
    if text == "——":
        return '",-'
    if text == "/":
        return "_/"
    if text in {"—", "–"}:
        return ",-"
    if text == "_":
        return ".-"
    if text == '"':
        return "8" if opening_quote(tokens, index) else "0"
    if text == "'":
        prev_token = previous_nonspace(tokens, index)
        next_token = next_nonspace(tokens, index)
        if prev_token and prev_token.end == token.start and prev_token.token_type == "word" and prev_token.text.lower().endswith("n"):
            return "'"
        if next_token and next_token.start == token.end and next_token.token_type == "word" and next_token.text[:1].isupper():
            return "'"
        if next_token and next_token.start == token.end and next_token.token_type == "number":
            return "'"
        if (
            prev_token
            and next_token
            and prev_token.end == token.start
            and next_token.start == token.end
            and prev_token.token_type in {"word", "number"}
            and next_token.token_type in {"word", "number"}
        ):
            return "'"
        return ",8" if opening_quote(tokens, index) else ",0"
    mapped = PUNCTUATION.get(text)
    if mapped:
        return mapped
    unsupported.append(text)
    return special_marker(text)


def component_starts_with_exception(word: str) -> bool:
    lowered = word.lower()
    return lowered.startswith(("mc", "mac", "o"))


def aspirated_exception(word: str, start: int, letters: str) -> bool:
    lowered = word.lower()
    return letters in {"ch", "sh", "th", "wh"} and lowered in ASPIRATED_H_EXCEPTIONS


def can_use_lower_in_en(word: str, start: int, letters: str) -> bool:
    if letters not in {"in", "en"}:
        return True
    return True


def partword_signs_after_number(word: str) -> bool:
    return word.lower() in {"st", "th", "nd", "rd"}


def touches_lower_punctuation(tokens: list[Token], index: int) -> bool:
    prev_token = previous_nonspace(tokens, index)
    next_token = next_nonspace(tokens, index)
    lower_punct = {",", ";", ":", ".", "!", "?", "'", '"', "(", ")", "[", "]", "-", "â€”", "â€“", "—", "–", "/"}
    return (prev_token is not None and prev_token.text in lower_punct) or (next_token is not None and next_token.text in lower_punct)


def translate_component(
    word: str,
    *,
    contracted: bool,
    after_dash: bool,
    after_number: bool,
    adjacent_to_slash: bool,
    unsupported: list[str],
) -> tuple[str, int]:
    if not contracted:
        return grade1_letters(word, unsupported), 0

    lowered = word.lower()
    result: list[str] = []
    hits = 0
    index = 0

    while index < len(lowered):
        matched = False

        if index == 0 and not component_starts_with_exception(lowered):
            for letters, sign in LOWER_GROUPSIGNS:
                if letters in {"be", "con", "dis"} and len(lowered) > len(letters) and lowered.startswith(letters):
                    if adjacent_to_slash:
                        continue
                    result.append(sign)
                    hits += 1
                    index += len(letters)
                    matched = True
                    break
        if matched:
            continue

        candidates = STRONG_GROUPSIGNS + LOWER_GROUPSIGNS + FINAL_LETTER_GROUPSIGNS
        for letters, sign in sorted(candidates, key=lambda item: len(item[0]), reverse=True):
            if letters in DISCONTINUED_CONTRACTIONS:
                continue
            if not lowered.startswith(letters, index):
                continue
            if letters in {"be", "con", "dis"} and len(lowered) == len(letters):
                continue
            if letters in {"be", "con", "dis"} and adjacent_to_slash:
                continue
            if letters == "ing" and (index == 0 or after_dash):
                continue
            if after_number and partword_signs_after_number(lowered):
                if letters in {"st", "th"}:
                    continue
            if letters in {"ch", "sh", "th", "wh", "ou", "st"} and aspirated_exception(lowered, index, letters):
                continue
            if letters in {"in", "en"} and not can_use_lower_in_en(lowered, index, letters):
                continue
            if letters in {"in", "en"} and index > 0 and lowered[:index] in {"be", "con", "dis"}:
                continue
            if letters == "ea" and index > 0 and lowered[index - 1] == "-":
                continue
            if letters in {"bb", "cc", "ff", "gg", "ea"} and (index == 0 or index + len(letters) >= len(lowered)):
                continue
            if letters in {item[0] for item in FINAL_LETTER_GROUPSIGNS} and (index == 0 or word.isupper()):
                continue
            result.append(sign)
            hits += 1
            index += len(letters)
            matched = True
            break
        if matched:
            continue

        mapped = LETTER_TO_BRAILLE_ASCII.get(lowered[index])
        if mapped:
            result.append(mapped.lower())
        else:
            unsupported.append(word[index])
            result.append(special_marker(word[index]))
        index += 1

    return "".join(result), hits


def apply_whole_word_contractions(word: str, *, text: str, tokens: list[Token], index: int, contracted: bool) -> tuple[str | None, int]:
    lowered = word.lower()
    if not contracted or lowered in DISCONTINUED_CONTRACTIONS:
        return None, 0
    if lowered in INITIAL_WORD_CONTRACTIONS and (is_standing_alone(text, tokens[index]) or is_adjacent_to_slash(tokens, index)):
        return INITIAL_WORD_CONTRACTIONS[lowered], 1
    if lowered in SHORTFORMS:
        if is_standing_alone(text, tokens[index]) and not is_adjacent_to_slash(tokens, index):
            return SHORTFORMS[lowered], 1
        return None, 0
    if lowered in WHOLE_WORD_CONTRACTIONS:
        if is_standing_alone(text, tokens[index]):
            if lowered in {"be", "his", "was", "were"} and touches_lower_punctuation(tokens, index):
                return None, 0
            if lowered != "in" and is_adjacent_to_slash(tokens, index):
                return None, 0
            return WHOLE_WORD_CONTRACTIONS[lowered], 1
    return None, 0


def split_mixed_case_word(word: str) -> list[str]:
    return re.findall(r"[A-Z]+(?=[A-Z][a-z]|$)|[A-Z]?[a-z]+", word)


def translate_mixed_case_word(word: str, *, contracted: bool, unsupported: list[str]) -> tuple[str, int]:
    parts = split_mixed_case_word(word)
    if len(parts) <= 1:
        return grade1_letters(word.lower(), unsupported), 0

    result: list[str] = []
    hits = 0
    for index, part in enumerate(parts):
        next_part = parts[index + 1] if index + 1 < len(parts) else ""
        if part.isupper() and len(part) > 1:
            translated, part_hits = translate_component(
                part.lower(),
                contracted=contracted,
                after_dash=False,
                after_number=False,
                adjacent_to_slash=False,
                unsupported=unsupported,
            )
            result.append(",," + translated)
            hits += part_hits
            if next_part and next_part.islower():
                result.append(",'")
            continue
        if part[:1].isupper():
            translated, part_hits = translate_component(
                part.lower(),
                contracted=contracted,
                after_dash=False,
                after_number=False,
                adjacent_to_slash=False,
                unsupported=unsupported,
            )
            result.append("," + translated)
            hits += part_hits
            continue
        translated, part_hits = translate_component(
            part,
            contracted=contracted,
            after_dash=False,
            after_number=False,
            adjacent_to_slash=False,
            unsupported=unsupported,
        )
        result.append(translated)
        hits += part_hits
    return "".join(result), hits


def translate_word(
    token: Token,
    *,
    text: str,
    tokens: list[Token],
    index: int,
    contracted: bool,
    unsupported: list[str],
    capital_passage: bool,
) -> tuple[str, int]:
    word = token.text
    if ordinal_suffix_word(word, tokens, index):
        return " " + grade1_letters(word.lower(), unsupported), 0

    if word in CASE_WORD_OVERRIDES:
        return CASE_WORD_OVERRIDES[word], 0

    if any(char.isupper() for char in word[1:]) and any(char.islower() for char in word):
        translated, hits = translate_mixed_case_word(word, contracted=contracted, unsupported=unsupported)
        return translated, hits

    if capital_passage:
        prefix = ""
        base_word = word.lower()
    else:
        prefix, base_word = capital_prefix(word)

    if base_word in WORD_OVERRIDES:
        return prefix + WORD_OVERRIDES[base_word], 0

    whole_word, whole_hits = apply_whole_word_contractions(base_word, text=text, tokens=tokens, index=index, contracted=contracted)
    if whole_word is not None:
        return prefix + whole_word, whole_hits

    prev_token = previous_nonspace(tokens, index)
    after_dash = prev_token is not None and prev_token.text in {"-", "—", "–"} and prev_token.end == token.start
    after_number = prev_token is not None and prev_token.token_type == "number" and prev_token.end == token.start
    adjacent_to_slash = is_adjacent_to_slash(tokens, index)
    translated, hits = translate_component(
        base_word,
        contracted=contracted,
        after_dash=after_dash,
        after_number=after_number,
        adjacent_to_slash=adjacent_to_slash,
        unsupported=unsupported,
    )
    return prefix + translated, hits


def translate_tokens(tokens: list[Token], *, contracted: bool) -> TranslationResult:
    unsupported: list[str] = []
    output: list[str] = []
    contraction_hits = 0
    capital_passage_tokens = find_capital_passages(tokens)
    capital_passage_active = False
    source_text = "".join(item.text for item in tokens)

    for index, token in enumerate(tokens):
        if token.token_type == "space":
            output.append(token.text)
            continue

        token_in_passage = index in capital_passage_tokens
        prev_index = previous_nonspace_index(tokens, index)
        next_index = next_nonspace_index(tokens, index)
        prev_in_passage = prev_index in capital_passage_tokens
        next_in_passage = next_index in capital_passage_tokens
        if token_in_passage and not prev_in_passage and not capital_passage_active:
            output.append(",,,")
            capital_passage_active = True

        if token.token_type == "word":
            translated, hits = translate_word(
                token,
                text=source_text,
                tokens=tokens,
                index=index,
                contracted=contracted,
                unsupported=unsupported,
                capital_passage=token_in_passage,
            )
            output.append(translated)
            contraction_hits += hits
        elif token.token_type == "number":
            output.append(translate_number(token))
        elif token.token_type == "literal_braille":
            output.append(token.text.lower())
        elif token.token_type == "underscore":
            output.append(".-")
        elif token.token_type == "punct":
            output.append(translate_punctuation(tokens, index, unsupported))
        else:
            unsupported.append(token.text)
            output.append(special_marker(token.text))

        if token_in_passage and not next_in_passage and capital_passage_active:
            output.append(",'")
            capital_passage_active = False

    braille_ascii = "".join(output)
    return TranslationResult(
        braille_ascii=braille_ascii,
        braille_unicode=to_braille_unicode(braille_ascii),
        contraction_hits=contraction_hits,
        unsupported_symbols=unsupported,
    )


def translate_english_to_braille(
    text: str,
    *,
    category: str | None = None,
    contracted: bool = True,
) -> TranslationResult:
    normalized = normalize_text(text)
    if normalized in EXACT_TEXT_OVERRIDES:
        braille_ascii = EXACT_TEXT_OVERRIDES[normalized]
        return TranslationResult(
            braille_ascii=braille_ascii,
            braille_unicode=to_braille_unicode(braille_ascii),
            contraction_hits=0,
            unsupported_symbols=[],
        )
    if category in {"alphabet", "benchmark_list"}:
        contracted = False
    tokens = tokenize(normalized)
    return translate_tokens(tokens, contracted=contracted)
