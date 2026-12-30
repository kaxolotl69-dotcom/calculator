"""Safe expression parsing and evaluation. No UI code and no ``eval()``.

Text is tokenised and parsed into a small tree that only contains whitelisted
operations. The same tree can be evaluated two ways:

* ``evaluate(text)``      -> one number, raising ``CalcError`` on any problem
* ``compile_function(t)`` -> a function over NumPy arrays, NaN where undefined

Grammar, loosest binding first::

    sum     := product (("+" | "-") product)*
    product := unary (("*" | "/" | "%" | implicit) unary)*
    unary   := ("+" | "-") unary | power
    power   := postfix ("^" unary)?
    postfix := atom ("!" | "%")*
    atom    := number | constant | variable | func "(" sum ")"
             | "(" sum ")" | "|" sum "|"

``%`` is modulo when an operand follows it (``10 % 3``), else percent (``50%``).
"""

from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass
from typing import Callable

import numpy as np

MAX_LENGTH = 400
MAX_DEPTH = 60
MAX_INT_BITS = 1024


class CalcError(Exception):
    """A problem with an expression, worded for the person who typed it."""


# --------------------------------------------------------------------------
# Tokeniser
# --------------------------------------------------------------------------

FUNCTIONS = (
    "sin", "cos", "tan", "asin", "acos", "atan", "ln", "log", "sqrt", "abs", "exp",
)
TRIG_FUNCTIONS = frozenset({"sin", "cos", "tan", "asin", "acos", "atan"})
CONSTANTS = {"pi": math.pi, "e": math.e}
VARIABLES = ("x", "ans")
_NAMES = sorted((*FUNCTIONS, *CONSTANTS, *VARIABLES), key=len, reverse=True)

_ALIASES = str.maketrans({
    "×": "*", "·": "*", "÷": "/", "−": "-", "–": "-", ",": ".",
    "π": " pi ", "√": " sqrt ", "²": "^2", "³": "^3",
})
_NUMBER = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d+)?", re.ASCII)
_WORD = re.compile(r"[A-Za-z]+")


@dataclass(frozen=True)
class Token:
    kind: str  # "num", "func", "name", "op" or "end"
    value: object


END = Token("end", "")


def _split_word(word: str) -> list[Token]:
    """Split a run of letters into known names, so ``xsin`` is x·sin."""
    tokens, rest = [], word
    while rest:
        name = next((n for n in _NAMES if rest.lower().startswith(n)), None)
        if name is None:
            raise CalcError(f"Unknown name “{word}”")
        if rest[0] == "E" and name == "e":
            raise CalcError("E needs an exponent, like 2E5")
        tokens.append(Token("func" if name in FUNCTIONS else "name", name))
        rest = rest[len(name):]
    return tokens


def tokenize(text: str) -> list[Token]:
    if len(text) > MAX_LENGTH:
        raise CalcError("Expression is too long")
    text = text.translate(_ALIASES).replace("**", "^")
    tokens: list[Token] = []
    pos = 0
    while pos < len(text):
        char = text[pos]
        if char.isspace():
            pos += 1
        elif match := _NUMBER.match(text, pos):
            raw = match.group()
            tokens.append(Token("num", int(raw) if raw.isdigit() else float(raw)))
            pos = match.end()
        elif match := _WORD.match(text, pos):
            tokens.extend(_split_word(match.group()))
            pos = match.end()
        elif char in "+-*/%^!()|":
            tokens.append(Token("op", char))
            pos += 1
        else:
            raise CalcError(f"Unexpected “{char}”")
    tokens.append(END)
    return tokens


# --------------------------------------------------------------------------
# Parser: builds tuples such as ("+", left, right) or ("sin", argument)
# --------------------------------------------------------------------------

class _Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        self.depth = 0
        self.in_bars = False  # inside |...|, where the next "|" closes

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def advance(self) -> Token:
        token = self.current
        self.pos += 1
        return token

    def accept(self, *ops: str) -> str | None:
        if self.current.kind == "op" and self.current.value in ops:
            return self.advance().value
        return None

    def starts_operand(self, token: Token) -> bool:
        if token.kind in ("num", "func", "name"):
            return True
        return token.value == "(" or (token.value == "|" and not self.in_bars)

    def parse(self) -> tuple:
        if self.current is END:
            raise CalcError("Enter an expression")
        node = self.sum()
        if self.current is not END:
            if self.current.value == ")":
                raise CalcError("Unmatched “)”")
            raise CalcError(f"Unexpected “{self.current.value}”")
        return node

    def sum(self) -> tuple:
        node = self.product()
        while op := self.accept("+", "-"):
            node = (op, node, self.product())
        return node

    def product(self) -> tuple:
        node = self.unary()
        while True:
            if op := self.accept("*", "/", "%"):
                node = (op, node, self.unary())
            elif self.current.kind == "num":
                # "x2" or "2e3": a guess here would silently give a wrong answer.
                raise CalcError("Missing operator before a number")
            elif self.starts_operand(self.current):
                node = ("*", node, self.unary())
            else:
                return node

    def unary(self) -> tuple:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise CalcError("Expression is nested too deeply")
        try:
            if op := self.accept("+", "-"):
                operand = self.unary()
                return ("neg", operand) if op == "-" else operand
            node = self.postfix()
            if self.accept("^"):
                node = ("^", node, self.unary())
            return node
        finally:
            self.depth -= 1

    def postfix(self) -> tuple:
        node = self.atom()
        while True:
            if self.accept("!"):
                node = ("!", node)
            elif self.current.value == "%" and not self.starts_operand(
                self.tokens[self.pos + 1]
            ):
                self.advance()
                node = ("/", node, ("num", 100))
            else:
                return node

    def atom(self) -> tuple:
        token = self.advance()
        if token.kind == "num":
            return ("num", token.value)
        if token.kind == "name":
            if token.value in CONSTANTS:
                return ("num", CONSTANTS[token.value])
            return ("var", token.value)
        if token.kind == "func":
            if not self.accept("("):
                raise CalcError(f"{token.value} needs parentheses, like {token.value}(2)")
            return (token.value, self.group(")"))
        if token.value == "(":
            return self.group(")")
        if token.value == "|":  # in operand position it can only open
            return ("abs", self.group("|"))
        if token is END:
            raise CalcError("Expression is incomplete")
        raise CalcError(f"Unexpected “{token.value}”")

    def group(self, closer: str) -> tuple:
        outer, self.in_bars = self.in_bars, closer == "|"
        node = self.sum()
        if not self.accept(closer):
            # Like most calculators, forgive missing ")" at the very end.
            if closer == "|" or self.current is not END:
                raise CalcError(f"Missing “{closer}”")
        self.in_bars = outer
        return node


def parse(text: str) -> tuple:
    return _Parser(tokenize(text)).parse()


def _any_node(node: tuple, test: Callable[[tuple], bool]) -> bool:
    return test(node) or any(
        _any_node(child, test) for child in node[1:] if isinstance(child, tuple)
    )


def uses_trig(text: str) -> bool:
    return _any_node(parse(text), lambda node: node[0] in TRIG_FUNCTIONS)


# --------------------------------------------------------------------------
# Scalar evaluation
# --------------------------------------------------------------------------

def _factorial(n):
    if n < 0 and n == int(n):
        raise CalcError("Factorial of a negative integer is undefined")
    if n > 170:
        raise OverflowError
    if n == int(n):
        return math.factorial(int(n))
    return math.gamma(n + 1)


def _power(base, exponent):
    if isinstance(base, int) and isinstance(exponent, int) and exponent >= 0:
        if base.bit_length() * exponent <= MAX_INT_BITS:
            return base ** exponent
    result = float(base) ** float(exponent)
    if isinstance(result, complex):
        raise CalcError("Result is not a real number")
    return result


def _divide(a, b):
    if b == 0:
        raise CalcError("Cannot divide by zero")
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _modulo(a, b):
    if b == 0:
        raise CalcError("Cannot divide by zero")
    return a % b


def _clean(value: float, angle: float) -> float:
    """Turn rounding noise such as sin(π) = 1.2e-16 into an exact zero."""
    return 0.0 if abs(value) < 1e-15 and abs(angle) > 1 else value


def _tan(angle):
    cosine = _clean(math.cos(angle), angle)
    if cosine == 0:
        raise CalcError("tan is undefined at this angle")
    return _clean(math.sin(angle), angle) / cosine


def _inverse(func, name):
    def wrapped(value):
        if not -1 <= value <= 1:
            raise CalcError(f"{name} needs a value from -1 to 1")
        return func(value)
    return wrapped


def _logarithm(func, name):
    def wrapped(value):
        if value <= 0:
            raise CalcError(f"{name} needs a positive number")
        return func(value)
    return wrapped


def _sqrt(value):
    if value < 0:
        raise CalcError("Square root of a negative number is not real")
    root = math.sqrt(value)
    return int(root) if root == int(root) and int(root) ** 2 == value else root


_BINARY = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": _divide,
    "%": _modulo,
    "^": _power,
}
_UNARY = {
    "neg": lambda v: -v,
    "!": _factorial,
    "abs": abs,
    "sqrt": _sqrt,
    "exp": math.exp,
    "ln": _logarithm(math.log, "ln"),
    "log": _logarithm(math.log10, "log"),
    "sin": lambda v: _clean(math.sin(v), v),
    "cos": lambda v: _clean(math.cos(v), v),
    "tan": _tan,
    "asin": _inverse(math.asin, "asin"),
    "acos": _inverse(math.acos, "acos"),
    "atan": math.atan,
}


def _run(node: tuple, variables: dict, degrees: bool):
    kind = node[0]
    if kind == "num":
        value = node[1]
    elif kind == "var":
        if node[1] not in variables:
            raise CalcError(f"“{node[1]}” cannot be used here")
        value = variables[node[1]]
    elif len(node) == 3:
        value = _BINARY[kind](
            _run(node[1], variables, degrees), _run(node[2], variables, degrees)
        )
    else:
        arg = _run(node[1], variables, degrees)
        if degrees and kind in ("sin", "cos", "tan"):
            arg = math.radians(math.fmod(arg, 360))
        value = _UNARY[kind](arg)
        if degrees and kind in ("asin", "acos", "atan"):
            value = math.degrees(value)
    if not abs(value) <= sys.float_info.max:  # also catches inf and nan
        raise OverflowError
    return value


def evaluate(text: str, *, degrees: bool = False, ans: float = 0) -> int | float:
    """Evaluate ``text`` to a real number, or raise ``CalcError``."""
    try:
        return _run(parse(text), {"ans": ans}, degrees)
    except OverflowError:
        raise CalcError("Result is too large") from None
    except (ZeroDivisionError, ValueError):
        raise CalcError("Undefined result") from None


def format_number(value: int | float, digits: int = 12) -> str:
    """Format a result so that it can be typed straight back in."""
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return format(float(value), f".{digits}g").replace("e", "E")


# --------------------------------------------------------------------------
# Array evaluation, for graphing
# --------------------------------------------------------------------------

_LANCZOS = (
    676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059,
    12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7,
)


def _factorial_array(n):
    """n! = gamma(n + 1) by the Lanczos approximation, NaN where undefined."""
    n = np.asarray(n, dtype=float)
    reflect = n < -0.5
    z = np.where(reflect, -n - 1, n)
    series = 0.99999999999980993
    for index, coefficient in enumerate(_LANCZOS, start=1):
        series = series + coefficient / (z + index)
    t = z + 7.5
    # Two half powers, because one full power would overflow too early.
    root = t ** ((z + 0.5) / 2)
    gamma = math.sqrt(2 * math.pi) * root * np.exp(-t) * root * series
    result = np.where(reflect, -np.pi / (np.sin(np.pi * n) * gamma), gamma)
    return np.where((n < 0) & (n == np.floor(n)), np.nan, result)


_ARRAY_BINARY = {
    "+": np.add, "-": np.subtract, "*": np.multiply,
    "/": np.divide, "%": np.mod, "^": np.power,
}
_ARRAY_UNARY = {
    "neg": np.negative, "abs": np.abs, "sqrt": np.sqrt, "exp": np.exp,
    "ln": np.log, "log": np.log10, "sin": np.sin, "cos": np.cos, "tan": np.tan,
    "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan,
    "!": _factorial_array,
}


def _run_array(node: tuple, x: np.ndarray):
    kind = node[0]
    if kind == "num":
        return np.float64(node[1])
    if kind == "var":
        return x
    if len(node) == 3:
        return _ARRAY_BINARY[kind](_run_array(node[1], x), _run_array(node[2], x))
    return _ARRAY_UNARY[kind](_run_array(node[1], x))


_FUNCTION_PREFIX = re.compile(r"^\s*(?:y|f\s*\(\s*x\s*\))\s*=", re.IGNORECASE)


def compile_function(text: str) -> Callable[[np.ndarray], np.ndarray]:
    """Compile an expression in ``x`` (radians) into an array function.

    Syntax errors raise ``CalcError`` here. Points where the function is
    undefined come back as NaN rather than raising.
    """
    tree = parse(_FUNCTION_PREFIX.sub("", text))
    if _any_node(tree, lambda node: node == ("var", "ans")):
        raise CalcError("“ans” cannot be used in a graph")

    def function(x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        with np.errstate(all="ignore"):
            y = np.array(np.broadcast_to(_run_array(tree, x), x.shape), dtype=float)
        y[~np.isfinite(y)] = np.nan
        return y

    return function
