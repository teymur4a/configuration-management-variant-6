import unittest

from src.translator import TranslationError, translate


class TranslatorTests(unittest.TestCase):
    def test_integer(self):
        self.assertEqual(translate("42"), 42)

    def test_signed_integer(self):
        self.assertEqual(translate("-17"), -17)
        self.assertEqual(translate("+8"), 8)

    def test_string(self):
        self.assertEqual(translate("[[hello world]]"), "hello world")

    def test_empty_and_nested_arrays(self):
        self.assertEqual(
            translate("(list 1 (list 2 3) [[x]])"),
            [1, [2, 3], "x"],
        )

    def test_multiline_comment(self):
        self.assertEqual(translate("{ comment\\nmore } 5"), 5)

    def test_constant_and_postfix_addition(self):
        self.assertEqual(
            translate("def BASE := 10; $BASE 5 +$"),
            15,
        )

    def test_subtraction_and_multiplication(self):
        self.assertEqual(translate("$20 3 - 2 *$"), 34)

    def test_sqrt_and_print(self):
        self.assertEqual(translate("$81 sqrt() print()$"), 9.0)

    def test_constant_inside_array(self):
        self.assertEqual(
            translate("def COUNT := 3; (list $COUNT 2 *$ [[items]])"),
            [6, "items"],
        )

    def test_multiple_root_values(self):
        self.assertEqual(translate("1 [[two]]"), [1, "two"])

    def test_unknown_constant(self):
        with self.assertRaises(TranslationError):
            translate("$MISSING 1 +$")

    def test_bad_expression(self):
        with self.assertRaises(TranslationError):
            translate("$1 +$")

    def test_negative_sqrt(self):
        with self.assertRaises(TranslationError):
            translate("$-4 sqrt()$")

    def test_missing_value(self):
        with self.assertRaises(TranslationError):
            translate("def A := 1;")


if __name__ == "__main__":
    unittest.main()
