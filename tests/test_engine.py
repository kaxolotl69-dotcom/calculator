import math
import unittest

import numpy as np

from calculator.engine import CalcError, compile_function, evaluate, format_number, uses_trig
from calculator.sampling import sample


class Evaluate(unittest.TestCase):
    def check(self, text, expected, **kwargs):
        with self.subTest(text):
            self.assertAlmostEqual(evaluate(text, **kwargs), expected, places=9)

    def test_arithmetic(self):
        for text, expected in {
            "1+2*3": 7, "(1+2)*3": 9, "10-4-3": 3, "8/4/2": 1, "7÷2×2−1": 6,
            "2^3^2": 512, "-2^2": -4, "2^-1": 0.5, "(-2)^2": 4, "--3": 3,
            "10 % 3": 1, "50%": 0.5, "200*10%": 20, "50%+1": 1.5, "10%(3)": 1,
            "2,5+.5": 3, "1.5E+3": 1500, "5!": 120, "3!!": 720, "2^3!": 64,
        }.items():
            self.check(text, expected)

    def test_functions_and_constants(self):
        for text, expected in {
            "sin(0)": 0, "cos(π)": -1, "sin(pi)": 0, "ln(e)": 1, "log(1000)": 3,
            "sqrt(16)": 4, "√(2)": math.sqrt(2), "abs(-3)": 3, "|-3|": 3,
            "||-3|-5|": 2, "2|3|": 6, "exp(1)": math.e, "0.5!": math.gamma(1.5),
        }.items():
            self.check(text, expected)

    def test_implicit_multiplication_and_open_parens(self):
        for text, expected in {
            "2pi": 2 * math.pi, "2(3)(4)": 24, "(1+1)sqrt(9)": 6, "3e": 3 * math.e,
            "sqrt(9": 3, "2*(3+(1": 8,
        }.items():
            self.check(text, expected)

    def test_degrees(self):
        for text, expected in {
            "sin(30)": 0.5, "cos(90)": 0, "sin(180)": 0, "tan(45)": 1, "sin(3600)": 0,
            "asin(1)": 90, "atan(1)": 45,
        }.items():
            self.check(text, expected, degrees=True)

    def test_ans(self):
        self.check("Ans^2", 25, ans=-5)

    def test_errors_are_always_calc_errors(self):
        bad = [
            "", "1+", "*2", "(", ")", "()", "1)", "sin", "sin 3", "sin(", "foo(1)", "2..3",
            "1/0", "5%0", "0^-1", "ln(0)", "log(-1)", "sqrt(-1)", "(-8)^(1/3)", "asin(2)",
            "tan(pi/2)", "(-1)!", "171!", "9^9^9^9", "10^400", "2E", "2e3", "x2", "x", "|3",
            "3 4", "1E999", "9" * 390, "9" * 5000, "(" * 200, "-" * 300 + "1", "2^" * 150 + "2",
            "__import__('os')", "[1]", "x.real", "²", "٣", "3" + "!" * 300,
        ]
        for text in bad:
            with self.subTest(text[:30]), self.assertRaises(CalcError):
                evaluate(text)

    def test_long_chains_do_not_hit_recursion_limit(self):
        self.assertEqual(evaluate("+".join(["1"] * 200)), 200)
        self.assertAlmostEqual(evaluate("5" + "%" * 300), 0)

    def test_uses_trig(self):
        self.assertTrue(uses_trig("1+2*cos(3)"))
        self.assertFalse(uses_trig("ln(3)"))

    def test_format(self):
        for value, text in [
            (0.1 + 0.2, "0.3"), (4.0, "4"), (-0.0, "0"), (10**20, "1E+20"), (1 / 3, "0.333333333333"),
        ]:
            self.assertEqual(format_number(value), text)


class Graphing(unittest.TestCase):
    view = (-10, 10), (-10, 10)

    def breaks(self, text, points=1500):
        _, y = sample(compile_function(text), *self.view, points)
        inner = np.flatnonzero(np.isfinite(y))
        return int(np.isnan(y[inner[0]:inner[-1]]).sum())

    def test_undefined_points_are_nan(self):
        y = compile_function("1/x")(np.array([0.0, 2.0]))
        self.assertTrue(np.isnan(y[0]))
        self.assertEqual(y[1], 0.5)
        self.assertTrue(np.isnan(compile_function("ln(x)")(np.array([-1.0]))).all())
        self.assertTrue(np.isnan(compile_function("1/0")(np.zeros(3))).all())

    def test_factorial_matches_gamma(self):
        n = np.array([0, 0.5, 5, 20.25, 170, -0.5, -0.75, -1.5, -7.3])
        np.testing.assert_allclose(
            compile_function("x!")(n), [math.gamma(v + 1) for v in n], rtol=1e-10)
        self.assertTrue(np.isnan(compile_function("x!")(np.array([-1.0, -4, 200]))).all())

    def test_constant_and_prefix(self):
        self.assertEqual(compile_function("y = 5")(np.zeros(4)).tolist(), [5] * 4)
        self.assertEqual(compile_function("f(x) = x^2")(np.array([3.0]))[0], 9)

    def test_ans_and_syntax_rejected(self):
        for text in ("ans+x", "x+", "y", "z^2"):
            with self.subTest(text), self.assertRaises(CalcError):
                compile_function(text)

    def test_breaks_only_at_real_discontinuities(self):
        self.assertEqual(self.breaks("1/x"), 1)
        self.assertEqual(self.breaks("tan(x)"), 6)
        self.assertEqual(self.breaks("abs(x)/x"), 1)
        self.assertEqual(self.breaks("1000x^3"), 0)
        self.assertEqual(self.breaks("50sin(9x)"), 0)

    def test_domain_edges_are_reached(self):
        x, y = sample(compile_function("sqrt(4-x^2)"), *self.view)
        ends = x[np.isfinite(y)][[0, -1]]
        np.testing.assert_allclose(ends, [-2, 2], atol=1e-9)


if __name__ == "__main__":
    unittest.main()
