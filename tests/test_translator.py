from __future__ import annotations

import unittest

from scripts.corpus.translator import translate_english_to_braille


class TranslatorTests(unittest.TestCase):
    def assertBraille(self, text: str, expected: str, *, contracted: bool = True) -> None:
        result = translate_english_to_braille(text, contracted=contracted)
        self.assertEqual(result.braille_ascii, expected)
        self.assertEqual(result.unsupported_symbols, [])

    def test_grade1_baseline_mode(self) -> None:
        result = translate_english_to_braille("Bob", contracted=False)
        self.assertEqual(result.braille_ascii, ",bob")

    def test_capital_word_indicator(self) -> None:
        self.assertBraille("STOP!", ",,/op6")

    def test_apostrophe_terminates_capital_word(self) -> None:
        self.assertBraille("BOB'S CAFE", ",,bob',s ,,cafe")

    def test_hyphenated_capitals_repeat_indicator(self) -> None:
        result = translate_english_to_braille("MERRY-GO-ROUND")
        self.assertEqual(result.braille_ascii, ",,m]ry-,,g-,,r\\nd")

    def test_capital_passage(self) -> None:
        self.assertBraille("CAUTION: 10 MPH LIMIT", ",,,cau;n3 #aj mph limit,'")

    def test_requested_abcs_fixtures(self) -> None:
        fixtures = {
            "by and for the people": "by & = ! p",
            "mistake": "mi/ake",
            "imagery": "imag]y",
            "erase": "]ase",
            "derived": "d]iv$",
            "edition": "$i;n",
            "meningitis": "m5+itis",
            "nightingale": "ni<t+ale",
            "to-ing and fro-ing": "to-9g & fro-9g",
            "Nancy (her cousin) is my sister-in-law.": ',nancy "<h] c\\s9"> is my si/]-9-law4',
            "He will arrive in the spring [May, I think].": ",he w >rive 9 ! spr+ .<,may1 ,i ?9k.>4",
            "1st 4th": "#a st #d th",
            "17 plus 9 equals _____.": "#ag plus #i equals .-4",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_www_periods_use_dot_four(self) -> None:
        self.assertBraille("www.amazon.com", "www4amazon4com")

    def test_numbers_and_decimal(self) -> None:
        self.assertBraille("30.5 centimeters", "#cj4e c5timet]s")

    def test_literal_braille_ascii_passthrough(self) -> None:
        result = translate_english_to_braille("nice #b giveaway #ce", category="benchmark_list")
        self.assertEqual(result.braille_ascii, "nice #b giveaway #ce")
        self.assertEqual(result.unsupported_symbols, [])

    def test_lesson_02_capitalization_examples(self) -> None:
        fixtures = {
            "New York": ",new ,york",
            "NEW YORK": ",,new ,,york",
            "GIFTwrap": ",,gift,'wrap",
            "TOYS4KIDS": ",,toys#d,,kids",
            "FIRESale": ",,fire,sale",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                result = translate_english_to_braille(text, category="benchmark_list")
                self.assertEqual(result.braille_ascii, expected)
                self.assertEqual(result.unsupported_symbols, [])

    def test_lesson_07_lower_sign_examples(self) -> None:
        fixtures = {
            "Con-rad!": ",con-rad6",
            "object/concur": "object_/concur",
            "Stop bein' so silly!": ",/op 2in' s silly6",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_09_initial_contractions(self) -> None:
        fixtures = {
            "day": '"d',
            "cannot": "_c",
            "month/day/year": 'mon?_/"d_/ye>',
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_10_final_letter_examples(self) -> None:
        fixtures = {
            "hopeless/hopeful": "hope.s_/hope;l",
            "carefully": "c>e;lly",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_11_shortform_examples(self) -> None:
        fixtures = {
            "besides quicken musty would've littler": "2ss qk5 m/y wd've llr",
            "Fastbraille greatness": ",fa/brl grt;s",
            "braille brailler declare declared": "brl brlr dcl dcld",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_12_grade1_examples(self) -> None:
        fixtures = {
            "Make an x. X marks the spot.": ",make an ;x4 ;,x m>ks ! spot4",
            "FUNBRL": ";;,,funbrl",
            "m-m-mine st-st-start g-ghost wh-which": ";m-;m-m9e st-st-/>t ;g-<o/ wh-:",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_13_abbreviation_examples(self) -> None:
        fixtures = {
            "NATO Y.W.C.A. LL.D.": ",,nato ,y4,w4,c4,a4 ,,ll4,d4",
            "DAR EST WHO": ",,dar ,,est ,,who",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_14_roman_fraction_examples(self) -> None:
        fixtures = {
            "V XL x iii": ";,v ,,xl ;x iii",
            "½-¾ ½ — 1½ ½ - 1": "#a/b-#c/d #a/B ,- #a#a/b #a/b - #a",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_15_typeform_examples(self) -> None:
        fixtures = {
            "March blue-eyed bride-to-be": "_1,m>* ^1blue-ey$ @1bride-to-be",
            "Hurry! Hurry! Hurry!": ".7,hurry6 ,hurry6 ,hurry6.'",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_16_modified_foreign_examples(self) -> None:
        fixtures = {
            "garçon São Paulo": "g>^&con ,s^]ao ,paulo",
            "Nicole is très chic.": ",nicole is .1tr^*es .1*ic4",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)


    def test_lesson_17_reference_examples(self) -> None:
        fixtures = {
            "On The High Road": ",,,on ! hi< road,'",
            "My brother and I plan to attend the Veterans* Day parade in New York City.": ',my bro!r & ,I plan to att5d ! ,vet]ans"9 ,"d p>ade 9 ,new ,york ,c;y4',
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

    def test_lesson_18_list_example(self) -> None:
        self.assertBraille(
            "The instructions were clear: a) park near the lane, b) do not lock the car, c) leave the case on the seat.",
            ',! 9/RUC;NS 7 CLE>3 A"> P>K NE> ! LANE1 ;B"> D N LOCK ! C>1 ;C"> L1VE ! CASE ON ! S1T4',
        )

    def test_lesson_19_book_format_examples(self) -> None:
        fixtures = {
            "Part I": ',,"P ,I',
            "Chapter 1 THE JOURNEY HOME": ",*apt] #a ,! ,j\\rney ,home",
        }
        for text, expected in fixtures.items():
            with self.subTest(text=text):
                self.assertBraille(text, expected)

if __name__ == "__main__":
    unittest.main()
