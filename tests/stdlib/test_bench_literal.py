"""Known-answer tests for sim/tools/bench_literal.py (issue #577). No simulator."""
import os
import tempfile
import unittest
from fractions import Fraction

from _loader import load_module

bl = load_module("bench_literal", "sim/tools/bench_literal.py")


def bench(tmp, text, name="BOUND", scale=1):
    """Write a bench file holding text; return bench_float's value of name in it."""
    path = os.path.join(tmp, "bench.sh")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return bl.bench_float(path, name, scale)


class ReadTests(unittest.TestCase):
    def test_quoted_literal_at_column_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(bench(tmp, 'OTHER="1"\nBOUND="4.5e9"\n'), 4.5e9)

    def test_quote_styles_and_trailing_comment(self):
        for line in ('BOUND="381e6"', "BOUND='381e6'", "BOUND=381e6",
                     'BOUND="381e6"   # Hz/V', "BOUND=381e6\t# comment"):
            with self.subTest(line=line), tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(bench(tmp, "# a header\n%s\n" % line), 381e6)

    def test_signed_decimal_and_exponent_forms(self):
        for raw, want in (("-105", -105.0), ("+1.15", 1.15), (".40", 0.40), ("0.40", 0.40),
                          ("4.5E9", 4.5e9), ("-1.25e2", -125.0), ("30", 30.0)):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(bench(tmp, 'BOUND="%s"\n' % raw), want)

    def test_only_a_column_0_assignment_of_the_exact_name_counts(self):
        # Indented, prefixed and longer-named assignments are not the constant; neither is a comment.
        text = ('  BOUND="1"\n    local BOUND="2"\nreadonly BOUND="3"\nexport BOUND="4"\n'
                 'XBOUND="5"\nBOUND_X="6"\n# BOUND="7"\nBOUND="0.40"\n')
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(bench(tmp, text), 0.40)

    def test_same_literal_twice_is_one_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(bench(tmp, 'BOUND="1.15"\nBOUND="1.15"\n'), 1.15)

    def test_scale_is_exact_before_the_one_float_conversion(self):
        # The converted bound is the double nearest the decimal the bench states -- the one a
        # literal in the caller holds -- never a rounded product of two doubles: for both of
        # these a float multiply by 1e-9 / 1000 lands one ulp away from the literal.
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bench.sh")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('F_MIN="4.47e9"\nK="381e6"\nP="4.9e-3"\nR="1.20"\n')
            self.assertEqual(bl.bench_float(path, "F_MIN", Fraction(1, 10**9)), 4.47)
            self.assertEqual(bl.bench_float(path, "K", Fraction(1, 10**6)), 381.0)
            self.assertEqual(bl.bench_float(path, "P", 1000), 4.9)
            self.assertEqual(bl.bench_float(path, "R"), 1.20)

    def test_float_scale_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                bench(tmp, 'BOUND="1"\n', scale=1e-9)

    def test_diagnostic_names_the_file_and_the_constant(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bench.sh")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('OTHER="1"\n')
            with self.assertRaises(bl.BenchLiteralError) as cm:
                bl.bench_float(path, "BOUND")
            self.assertIn("bench.sh", str(cm.exception))
            self.assertIn("BOUND", str(cm.exception))


class RefusalTests(unittest.TestCase):
    def refuses(self, text, pattern, name="BOUND"):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(bl.BenchLiteralError, pattern):
                bench(tmp, text, name)

    def test_no_assignment(self):
        self.refuses('OTHER="1"\n', "no top-level assignment of BOUND")

    def test_unreadable_file(self):
        with self.assertRaisesRegex(bl.BenchLiteralError, "cannot read"):
            bl.bench_float(os.path.join(tempfile.gettempdir(), "no-such-dir", "bench.sh"), "BOUND")

    def test_shell_expansion(self):
        self.refuses('BOUND="${F_MIN}"\n', "not a plain literal")
        self.refuses('BOUND="`echo 1`"\n', "not a plain literal")
        # Unquoted, the gate's reader stops it one rule earlier: the tail after the first
        # backtick-quoted word is trailing text. Either way it is refused.
        self.refuses('BOUND=`echo 1`\n', "trailing text")

    def test_trailing_text_after_the_value(self):
        self.refuses('BOUND="1"; echo hi\n', "trailing text")

    def test_unterminated_quote(self):
        self.refuses('BOUND="1\n', "unterminated quote")

    def test_conflicting_assignments(self):
        self.refuses('BOUND="1"\nBOUND="2"\n', "more than once")

    def test_not_one_plain_number(self):
        for raw in ("nan", "inf", "1_0", "not-a-time", "", "1 2", "1e", "0x10"):
            with self.subTest(raw=raw):
                self.refuses('BOUND="%s"\n' % raw, "not a plain number")


if __name__ == "__main__":
    unittest.main()
