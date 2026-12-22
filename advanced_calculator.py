#!/usr/bin/env python3
"""
Advanced Calculator  -  Python + Tkinter
========================================
Modes   : 123 (basic) | fx (scientific) | Convert (units) | Programmer
          Statistics | Finance | Date | Graph
Extras  : history (saved to disk), memory keys, 2nd-function keys, Deg/Rad,
          smart brackets, dark / light theme, rounded buttons, keyboard support.

Run it with:   python advanced_calculator.py

The file is organised in sections:
  1. Settings and colour themes
  2. Maths engine   (safe expression evaluator - no raw eval())
  3. Unit data      (categories, units, conversion)
  4. Helpers        (finance, dates, statistics)
  5. Custom widgets (rounded buttons, mode pill)
  6. The application and its panels
"""
import ast
import calendar
import datetime as dt
import json
import math
import operator
import os
import random
import re
import statistics
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk

# ============================================================================
# 1. SETTINGS AND COLOUR THEMES
# ============================================================================
APP_TITLE = "Advanced Calculator"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calculator_data.json")
FONT = "Segoe UI"
WIDTH, HEIGHT = 440, 760          # fixed window size, same for every mode

# Only black, grey and white - change a colour here and the whole app follows.
THEMES = {
    "dark": dict(bg="#0d0d0d", panel="#1a1a1a", text="#ffffff", muted="#8f8f8f",
                 num="#2b2b2b", func="#1f1f1f", op="#3d3d3d", accent="#f2f2f2",
                 accent_text="#000000", pill="#262626", pill_on="#5a5a5a", line="#333333"),
    "light": dict(bg="#f3f3f3", panel="#ffffff", text="#111111", muted="#6f6f6f",
                  num="#ffffff", func="#e4e4e4", op="#d0d0d0", accent="#111111",
                  accent_text="#ffffff", pill="#e0e0e0", pill_on="#9a9a9a", line="#cccccc"),
}


def shade(hex_color, amount):
    """Lighten (amount > 0) or darken (amount < 0) a '#rrggbb' colour."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))

    def adjust(c):
        c = c + (255 - c) * amount if amount > 0 else c * (1 + amount)
        return max(0, min(255, int(c)))

    return "#%02x%02x%02x" % (adjust(r), adjust(g), adjust(b))


# ============================================================================
# 2. MATHS ENGINE
# ============================================================================
class CalcError(Exception):
    """An error with a friendly message that is shown to the user."""


def _cbrt(x):
    return math.copysign(abs(x) ** (1 / 3), x)


def _fact(x):
    if x < 0:
        raise CalcError("Factorial needs a number of 0 or more")
    if x > 170:
        raise CalcError("Number too large")
    return math.factorial(int(x)) if float(x).is_integer() else math.gamma(x + 1)


def _whole(*values):
    for v in values:
        if not float(v).is_integer():
            raise CalcError("This function needs whole numbers")
    return [int(v) for v in values]


def _perm(n, r):
    n, r = _whole(n, r)
    if not 0 <= r <= n <= 1000:
        raise CalcError("Need 0 ≤ r ≤ n ≤ 1000")
    return math.perm(n, r)


def _comb(n, r):
    n, r = _whole(n, r)
    if not 0 <= r <= n <= 1000:
        raise CalcError("Need 0 ≤ r ≤ n ≤ 1000")
    return math.comb(n, r)


def _gcd(a, b):
    a, b = _whole(a, b)
    return math.gcd(a, b)


def _lcm(a, b):
    a, b = _whole(a, b)
    return math.lcm(a, b)


BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}
BIT_OPS = {ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor,
           ast.LShift: operator.lshift, ast.RShift: operator.rshift}
VALUE_NAMES = {"pi", "e", "tau", "phi", "ans", "x"}


class Engine:
    """Turns text such as '2π×sin(30)+5%' into a number - safely.

    The text is parsed into a tree with Python's `ast` module and we walk the
    tree ourselves, so only the operators and functions listed here can run.
    """

    def __init__(self):
        self.angle = "deg"      # "deg" or "rad"
        self.ans = 0            # last answer (the Ans key)
        self.memory = 0         # the M+ / M- / MR memory
        self.funcs = {
            "sin": lambda x: math.sin(self._rad(x)),
            "cos": lambda x: math.cos(self._rad(x)),
            "tan": self._tan,
            "asin": lambda x: self._deg(math.asin(x)),
            "acos": lambda x: self._deg(math.acos(x)),
            "atan": lambda x: self._deg(math.atan(x)),
            "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
            "asinh": math.asinh, "acosh": math.acosh, "atanh": math.atanh,
            "log": math.log10, "ln": math.log, "log2": math.log2, "exp": math.exp,
            "sqrt": math.sqrt, "cbrt": _cbrt, "abs": abs, "fact": _fact,
            "floor": math.floor, "ceil": math.ceil, "round": round,
            "nPr": _perm, "nCr": _comb, "gcd": _gcd, "lcm": _lcm,
            "rand": random.random,
        }

    # ---- angle helpers -----------------------------------------------------
    def _rad(self, x):
        return math.radians(x) if self.angle == "deg" else x

    def _deg(self, x):
        return math.degrees(x) if self.angle == "deg" else x

    def _tan(self, x):
        if self.angle == "deg" and (x - 90) % 180 == 0:
            raise CalcError("tan is undefined here")
        return math.tan(self._rad(x))

    def constants(self):
        return {"pi": math.pi, "e": math.e, "tau": math.tau,
                "phi": (1 + 5 ** 0.5) / 2, "ans": self.ans}

    # ---- step 1: tidy the text ---------------------------------------------
    def prepare(self, text):
        s = text.strip().rstrip("=").strip()
        if not s:
            raise CalcError("Nothing to calculate")
        for old, new in (("×", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("√", "sqrt"),
                         ("∛", "cbrt"), ("π", "pi"), ("τ", "tau"), ("φ", "phi"),
                         ("²", "**2"), ("³", "**3"), (" mod ", "\x01")):
            s = s.replace(old, new)
        m = re.fullmatch(r"([\d.]+)([+-])([\d.]+)%", s.replace(" ", ""))
        if m:                                   # 200+10%  ->  200 plus 10% of 200
            s = f"{m.group(1)}*(1{m.group(2)}{m.group(3)}/100)"
        s = s.replace("%", "/100").replace("\x01", "%").replace("^", "**")
        names = "|".join(sorted(self.funcs, key=len, reverse=True))
        s = re.sub(rf"\b({names})\s*(\d+(?:\.\d+)?|pi|e|ans)\b(?!\()", r"\1(\2)", s)   # sin30
        s = re.sub(r"(\d+(?:\.\d+)?)!", r"fact(\1)", s)                           # 5!
        depth = s.count("(") - s.count(")")
        if depth < 0:
            raise CalcError("Too many closing brackets")
        s += ")" * depth                                                          # auto-close
        return self._implicit_multiplication(s)

    @staticmethod
    def _implicit_multiplication(s):
        """2π -> 2*π,  3(4+1) -> 3*(4+1),  (2)(3) -> (2)*(3)."""
        tokens = re.findall(r"\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+|[A-Za-z_]\w*|\*\*|//|<<|>>|\S", s)
        out = []
        for tok in tokens:
            if out:
                prev = out[-1]
                prev_is_value = prev[0].isdigit() or prev[0] == "." or prev == ")" or prev in VALUE_NAMES
                starts_name_or_bracket = tok[0].isalpha() or tok[0] == "_" or tok == "("
                starts_number = tok[0].isdigit() or tok[0] == "."
                if (prev_is_value and starts_name_or_bracket) or (prev == ")" and starts_number):
                    out.append("*")
            out.append(tok)
        return "".join(out)

    # ---- step 2: parse and calculate ---------------------------------------
    def compile(self, text):
        try:
            return ast.parse(self.prepare(text), mode="eval").body
        except SyntaxError:
            raise CalcError("Invalid expression")

    def evaluate(self, text, variables=None):
        return self.run(self.compile(text), variables)

    def run(self, node, variables=None, prog=False):
        try:
            return self._eval(node, variables or {}, prog)
        except RecursionError:
            raise CalcError("Expression too complex")
        except ZeroDivisionError:
            raise CalcError("Cannot divide by zero")
        except OverflowError:
            raise CalcError("Number too large")
        except (ValueError, TypeError):
            raise CalcError("Math error")

    def _eval(self, n, v, prog):
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                return n.value
            raise CalcError("Invalid input")
        if isinstance(n, ast.UnaryOp):
            a = self._eval(n.operand, v, prog)
            if isinstance(n.op, ast.USub):
                return -a
            if isinstance(n.op, ast.UAdd):
                return +a
            if isinstance(n.op, ast.Invert) and prog:
                return ~int(a)
            raise CalcError("Invalid input")
        if isinstance(n, ast.BinOp):
            a, b = self._eval(n.left, v, prog), self._eval(n.right, v, prog)
            op = type(n.op)
            if op is ast.Pow:
                if abs(b) > 10000 or (abs(a) > 1e6 and abs(b) > 1000):
                    raise CalcError("Number too large")
                r = a ** b
                if isinstance(r, complex):
                    raise CalcError("Result is not a real number")
                return r
            if op in BIT_OPS:
                if not prog:
                    raise CalcError("Bitwise operators are for Programmer mode")
                a, b = int(a), int(b)
                if op in (ast.LShift, ast.RShift) and not 0 <= b <= 128:
                    raise CalcError("Shift must be between 0 and 128")
                return BIT_OPS[op](a, b)
            if op in BIN_OPS:
                if op in (ast.Div, ast.Mod, ast.FloorDiv) and b == 0:
                    raise CalcError("Cannot divide by zero")
                return BIN_OPS[op](a, b)
            raise CalcError("Invalid input")
        if isinstance(n, ast.Name):
            if n.id in v:
                return v[n.id]
            consts = self.constants()
            if n.id in consts:
                return consts[n.id]
            raise CalcError(f"Unknown name '{n.id}'")
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name) or n.func.id not in self.funcs or n.keywords:
                raise CalcError("Unknown function")
            args = [self._eval(a, v, prog) for a in n.args]
            try:
                return self.funcs[n.func.id](*args)
            except TypeError:
                raise CalcError("Wrong number of values")
        raise CalcError("Invalid input")

    # ---- programmer mode ---------------------------------------------------
    def evaluate_prog(self, text, base, bits):
        """Calculate with whole numbers typed in `base`; result wraps to `bits`."""
        out = []
        for tok in re.findall(r"[0-9A-Fa-f]+|<<|>>|\S", text):
            if re.fullmatch(r"[0-9A-Fa-f]+", tok):
                try:
                    out.append(str(int(tok, base)))
                except ValueError:
                    raise CalcError(f"'{tok}' is not a base-{base} number")
            else:
                out.append({"×": "*", "÷": "//", "/": "//", "−": "-"}.get(tok, tok))
        s = " ".join(out)
        if not s:
            raise CalcError("Nothing to calculate")
        s += ")" * (s.count("(") - s.count(")"))
        try:
            node = ast.parse(s, mode="eval").body
        except SyntaxError:
            raise CalcError("Invalid expression")
        return self.wrap(int(self.run(node, {}, True)), bits)

    @staticmethod
    def wrap(value, bits):
        """Two's-complement wrap-around, like a real CPU register."""
        value &= (1 << bits) - 1
        return value - (1 << bits) if value >> (bits - 1) else value


# ---- number formatting -------------------------------------------------------
def format_number(x, sig=12):
    """Pretty text for a result: 5.0 -> '5', 0.1+0.2 -> '0.3', huge -> '1.5e+20'."""
    if isinstance(x, bool):
        x = int(x)
    if isinstance(x, int):
        s = str(abs(x))
        if len(s) <= 16:
            return str(x)
        mantissa = s[0] + "." + s[1:11].rstrip("0")
        return ("-" if x < 0 else "") + mantissa.rstrip(".") + f"e+{len(s) - 1}"
    if math.isnan(x) or math.isinf(x):
        raise CalcError("Undefined")
    if abs(x) < 1e-14:
        return "0"
    if x == int(x) and abs(x) < 1e15:
        return str(int(x))
    return f"{x:.{sig}g}"


def format_base(value, base, bits, group=True):
    """Show a signed integer in HEX / DEC / OCT / BIN (negatives as two's complement)."""
    if base == 10:
        return str(value)
    digits = format(value & ((1 << bits) - 1), {16: "X", 8: "o", 2: "b"}[base])
    if base == 2 and group:
        digits = digits.zfill((len(digits) + 3) // 4 * 4)
        digits = " ".join(digits[i:i + 4] for i in range(0, len(digits), 4))
    return digits


# ============================================================================
# 3. UNIT DATA  (the Convert mode)
# ============================================================================
class Unit:
    def __init__(self, name, symbol, to_base, from_base):
        self.name, self.symbol = name, symbol
        self.to_base, self.from_base = to_base, from_base


def _linear(factor):
    return (lambda v: v * factor), (lambda b: b / factor)


CATEGORIES = {}      # category name -> {"units": [Unit, ...], "default": (symbol, symbol)}


def _category(name, default, rows):
    units = []
    for row in rows:
        if len(row) == 3:
            units.append(Unit(row[0], row[1], *_linear(row[2])))
        else:
            units.append(Unit(*row))
    CATEGORIES[name] = {"units": units, "default": default}


_category("Length", ("m", "ft"), [
    ("Metre", "m", 1), ("Foot", "ft", 0.3048), ("Decimetre", "dm", 0.1), ("Kilometre", "km", 1000),
    ("Light-year", "ly", 9.4607304725808e15), ("Nautical mile", "nmi", 1852),
    ("Millimetre", "mm", 0.001), ("Centimetre", "cm", 0.01), ("Yard", "yd", 0.9144),
    ("Parsec", "pc", 3.0856775814913673e16), ("Astronomical unit", "AU", 1.495978707e11),
    ("Inch", "in", 0.0254), ("Mile", "mi", 1609.344), ("Micrometre", "µm", 1e-6), ("Nanometre", "nm", 1e-9)])
_category("Weight", ("kg", "lb"), [
    ("Kilogram", "kg", 1), ("Pound", "lb", 0.45359237), ("Gram", "g", 0.001),
    ("US ton", "ton", 907.18474), ("Tonne", "t", 1000), ("Milligram", "mg", 1e-6),
    ("Stone", "st", 6.35029318), ("Ounce", "oz", 0.028349523125), ("Troy ounce", "ozt", 0.0311034768),
    ("Quintal", "q", 100), ("Tola", "tola", 0.0116638038)])
_category("Temperature", ("°C", "°F"), [
    ("Celsius", "°C", lambda v: v, lambda b: b),
    ("Fahrenheit", "°F", lambda v: (v - 32) * 5 / 9, lambda b: b * 9 / 5 + 32),
    ("Kelvin", "K", lambda v: v - 273.15, lambda b: b + 273.15)])
_category("Volume", ("L", "gal"), [
    ("US gallon", "gal", 3.785411784), ("Litre", "L", 1), ("US quart", "qt", 0.946352946),
    ("US pint", "pt", 0.473176473), ("US cup", "c", 0.2365882365),
    ("US fluid ounce", "fl oz", 0.0295735295625), ("Teaspoon", "tsp", 0.00492892159375),
    ("Tablespoon", "tbsp", 0.01478676478125), ("Millilitre", "mL", 0.001), ("Centilitre", "cL", 0.01),
    ("Cubic centimetre", "cm³", 0.001), ("Cubic metre", "m³", 1000), ("Cubic foot", "ft³", 28.316846592),
    ("Cubic inch", "in³", 0.016387064), ("UK gallon", "gal UK", 4.54609)])
_category("Speed", ("km/h", "mi/hr"), [
    ("Kilometre per hour", "km/h", 1 / 3.6), ("Mile per hour", "mi/hr", 0.44704),
    ("Knot", "kt", 1852 / 3600), ("Metre per second", "m/s", 1), ("Foot per second", "ft/s", 0.3048),
    ("Speed of light", "c", 299792458)])
_category("Time", ("hr", "min"), [
    ("Hour", "hr", 3600), ("Minute", "min", 60), ("Millisecond", "msec", 0.001), ("Second", "sec", 1),
    ("Nanosecond", "nsec", 1e-9), ("Day", "day", 86400), ("Microsecond", "µsec", 1e-6),
    ("Week", "week", 604800), ("Year (365.25 days)", "yr", 31557600)])
_category("Area", ("m²", "ft²"), [
    ("Square metre", "m²", 1), ("Square foot", "ft²", 0.09290304), ("Hectare", "ha", 10000),
    ("Square kilometre", "km²", 1e6), ("Square millimetre", "mm²", 1e-6),
    ("Square centimetre", "cm²", 1e-4), ("Square yard", "yd²", 0.83612736),
    ("Square inch", "in²", 0.00064516), ("Square mile", "mi²", 2589988.110336), ("Acre", "ac", 4046.8564224)])
_category("Data", ("MB", "GB"), [
    ("Megabyte", "MB", 1e6), ("Gigabyte", "GB", 1e9), ("Bit", "bit", 0.125), ("Byte", "B", 1),
    ("Gibibyte", "GiB", 2 ** 30), ("Petabyte", "PB", 1e15), ("Pebibyte", "PiB", 2 ** 50),
    ("Kilobyte", "KB", 1000), ("Kibibyte", "KiB", 1024), ("Terabyte", "TB", 1e12),
    ("Tebibyte", "TiB", 2 ** 40), ("Mebibyte", "MiB", 2 ** 20)])
_MPG = 1.609344 / 3.785411784            # km per litre for 1 US mile-per-gallon
_category("Fuel", ("km/L", "mi/gal"), [
    ("Kilometre per litre", "km/L", 1),
    ("Litre per 100 km", "L/100km", lambda v: 100 / v, lambda b: 100 / b),
    ("Mile per gallon (US)", "mi/gal", _MPG),
    ("Gallon per 100 miles (US)", "gal/100mi", lambda v: 100 / v * _MPG, lambda b: 100 / (b / _MPG)),
    ("Mile per gallon (UK)", "mi/gal UK", 1.609344 / 4.54609)])
_category("Power", ("kW", "HP"), [
    ("Kilowatt", "kW", 1000), ("Horsepower", "HP", 745.6998715822702),
    ("BTU per minute", "BTU/min", 17.58426666), ("Watt", "W", 1), ("Megawatt", "MW", 1e6)])
_category("Energy", ("kJ", "kcal"), [
    ("Joule", "J", 1), ("Calorie", "cal", 4.184), ("Kilojoule", "kJ", 1000), ("Kilocalorie", "kcal", 4184),
    ("Kilowatt-hour", "kWh", 3.6e6), ("Watt-hour", "Wh", 3600),
    ("British thermal unit", "BTU", 1055.05585262), ("Therm", "thm", 1.054804e8)])
_category("Pressure", ("bar", "PSI"), [
    ("Bar", "bar", 1e5), ("Pound per square inch", "PSI", 6894.757293168), ("Pascal", "Pa", 1),
    ("Atmosphere", "atm", 101325), ("Kilopascal", "kPa", 1000), ("Inch of mercury", "inHg", 3386.389),
    ("Millimetre of mercury", "mmHg", 133.322387415)])
_category("Angle", ("deg", "rad"), [
    ("Degree", "deg", 1), ("Radian", "rad", 180 / math.pi), ("Milliradian", "mrad", 180 / math.pi / 1000),
    ("Milliarcsecond", "masec", 1 / 3.6e6), ("Arcminute", "amin", 1 / 60), ("Arcsecond", "asec", 1 / 3600),
    ("Microradian", "µrad", 180 / math.pi * 1e-6), ("Microarcsecond", "µasec", 1 / 3.6e9),
    ("Gradian", "grad", 0.9)])
_category("Force", ("N", "lbf"), [
    ("Newton", "N", 1), ("Kilonewton", "kN", 1000), ("Pound-force", "lbf", 4.4482216152605),
    ("Kilogram-force", "kgf", 9.80665), ("Dyne", "dyn", 1e-5), ("Ounce-force", "ozf", 0.27801385)])


def find_unit(category, symbol):
    for u in CATEGORIES[category]["units"]:
        if u.symbol == symbol:
            return u
    raise KeyError(symbol)


def convert(value, unit_from, unit_to):
    try:
        return unit_to.from_base(unit_from.to_base(value))
    except ZeroDivisionError:
        raise CalcError("Cannot convert 0 for this unit")


# ============================================================================
# 4. HELPERS  (finance, dates, statistics) - plain functions, easy to test
# ============================================================================
def inr(x):
    """12345678.9 -> ₹1,23,45,678.90  (Indian digit grouping)."""
    whole, frac = f"{abs(x):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        whole = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head) + "," + tail
    return f"{'-' if x < 0 else ''}₹{whole}.{frac}"


def emi(principal, annual_rate, years):
    n, r = round(years * 12), annual_rate / 12 / 100
    if n <= 0:
        raise CalcError("Tenure must be more than 0")
    e = principal / n if r == 0 else principal * r * (1 + r) ** n / ((1 + r) ** n - 1)
    return e, e * n, e * n - principal


def sip(monthly, annual_rate, years):
    n, r = round(years * 12), annual_rate / 12 / 100
    value = monthly * n if r == 0 else monthly * (((1 + r) ** n - 1) / r) * (1 + r)
    return value, monthly * n, value - monthly * n


def parse_date(text):
    text = text.strip()
    if text.lower() in ("", "today"):
        return dt.date.today()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise CalcError(f"'{text}' is not a date - use DD-MM-YYYY")


def show_date(d):
    return d.strftime("%d %b %Y, %A")


def date_difference(a, b):
    """(years, months, days) between two dates, whichever order they come in."""
    if a > b:
        a, b = b, a
    months = (b.year - a.year) * 12 + b.month - a.month
    if add_months(a, months) > b:
        months -= 1
    return months // 12, months % 12, (b - add_months(a, months)).days


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def ymd(y, m, d):
    return f"{plural(y, 'year')}, {plural(m, 'month')}, {plural(d, 'day')}"


def add_months(d, n):
    year, month = divmod(d.month - 1 + n, 12)
    year, month = d.year + year, month + 1
    return d.replace(year=year, month=month, day=min(d.day, calendar.monthrange(year, month)[1]))


def parse_numbers(text):
    parts = [p for p in re.split(r"[,\s;]+", text.strip()) if p]
    try:
        values = [float(p) for p in parts]
    except ValueError:
        raise CalcError("Use numbers separated by commas or spaces")
    if not values:
        raise CalcError("Enter some numbers first")
    return values


def num(values, key, minimum=None, label=None):
    """Read a number field from a form, with a friendly error."""
    label = label or key
    try:
        x = float(str(values[key]).replace(",", "").strip())
    except ValueError:
        raise CalcError(f"{label}: enter a number")
    if minimum is not None and x < minimum:
        raise CalcError(f"{label} must be at least {minimum:g}")
    return x


def fnum(x):
    return format_number(float(x), 10)


# ---- form definitions -------------------------------------------------------
# field = (key, label, default, kind)   kind: "num" | "text" | "date" | "multi" | "a|b|c" (choice)
def _stats_describe(v):
    d = parse_numbers(v["data"])
    n, rows = len(d), []
    rows += [("Count", str(n)), ("Sum", fnum(sum(d))), ("Mean", fnum(statistics.mean(d))),
             ("Median", fnum(statistics.median(d)))]
    modes = statistics.multimode(d)
    rows.append(("Mode", "none" if len(modes) == n and n > 1 else ", ".join(fnum(m) for m in modes[:4])))
    rows += [("Minimum", fnum(min(d))), ("Maximum", fnum(max(d))), ("Range", fnum(max(d) - min(d)))]
    if n >= 2:
        q1, _, q3 = statistics.quantiles(d, n=4, method="inclusive")
        rows += [("Q1 / Q3", f"{fnum(q1)}  /  {fnum(q3)}"), ("IQR", fnum(q3 - q1)),
                 ("Std deviation (sample)", fnum(statistics.stdev(d))),
                 ("Variance (sample)", fnum(statistics.variance(d)))]
    rows += [("Std deviation (population)", fnum(statistics.pstdev(d))),
             ("Variance (population)", fnum(statistics.pvariance(d)))]
    return rows


def _stats_regression(v):
    x, y = parse_numbers(v["x"]), parse_numbers(v["y"])
    if len(x) != len(y) or len(x) < 2:
        raise CalcError("Give the same number of X and Y values (at least 2)")
    try:
        slope, intercept = statistics.linear_regression(x, y)
        r = statistics.correlation(x, y)
    except statistics.StatisticsError:
        raise CalcError("X values must not all be the same")
    rows = [("Equation", f"y = {fnum(slope)}x + {fnum(intercept)}".replace("+ -", "- ")),
            ("Slope", fnum(slope)), ("Intercept", fnum(intercept)),
            ("Correlation r", fnum(r)), ("R²", fnum(r * r))]
    if str(v["predict"]).strip():
        px = num(v, "predict", label="Predict at x")
        rows.append((f"Predicted y at x = {fnum(px)}", fnum(slope * px + intercept)))
    return rows


def _stats_normal(v):
    mu, sd, x = num(v, "mu", label="Mean"), num(v, "sd", label="Std deviation"), num(v, "x", label="x")
    if sd <= 0:
        raise CalcError("Std deviation must be more than 0")
    nd = statistics.NormalDist(mu, sd)
    return [("P(X ≤ x)", fnum(nd.cdf(x))), ("P(X > x)", fnum(1 - nd.cdf(x))),
            ("Density f(x)", fnum(nd.pdf(x))), ("z-score", fnum((x - mu) / sd))]


def _stats_binomial(v):
    n, k = int(num(v, "n", 0, "Trials n")), int(num(v, "k", 0, "Successes k"))
    p = num(v, "p", 0, "Probability p")
    if p > 1 or k > n or n > 1000:
        raise CalcError("Need 0 ≤ p ≤ 1, k ≤ n and n ≤ 1000")
    pmf = lambda i: math.comb(n, i) * p ** i * (1 - p) ** (n - i)
    le = sum(pmf(i) for i in range(k + 1))
    return [("P(X = k)", fnum(pmf(k))), ("P(X ≤ k)", fnum(le)), ("P(X ≥ k)", fnum(1 - le + pmf(k))),
            ("Mean", fnum(n * p)), ("Std deviation", fnum(math.sqrt(n * p * (1 - p))))]


def _fin_emi(v):
    p, rate, yrs = num(v, "p", 0, "Loan amount"), num(v, "r", 0, "Interest rate"), num(v, "y", 0, "Tenure")
    e, total, interest = emi(p, rate, yrs)
    return [("Monthly EMI", inr(e)), ("Total interest", inr(interest)), ("Total payment", inr(total)),
            ("Interest share", f"{interest / total * 100:.1f}%" if total else "0%")]


def _fin_sip(v):
    value, invested, gain = sip(num(v, "m", 0, "Monthly amount"), num(v, "r", 0, "Return"), num(v, "y", 0, "Years"))
    return [("Future value", inr(value)), ("Amount invested", inr(invested)), ("Estimated gain", inr(gain))]


def _fin_compound(v):
    p, r, y = num(v, "p", 0, "Principal"), num(v, "r", 0, "Rate"), num(v, "y", 0, "Years")
    per = {"Yearly": 1, "Half-yearly": 2, "Quarterly": 4, "Monthly": 12, "Daily": 365}[v["c"]]
    final = p * (1 + r / 100 / per) ** (per * y)
    return [("Final amount", inr(final)), ("Interest earned", inr(final - p)),
            ("Effective annual rate", f"{((1 + r / 100 / per) ** per - 1) * 100:.3f}%")]


def _fin_simple(v):
    p, r, y = num(v, "p", 0, "Principal"), num(v, "r", 0, "Rate"), num(v, "y", 0, "Years")
    return [("Interest", inr(p * r * y / 100)), ("Total amount", inr(p + p * r * y / 100))]


def _fin_gst(v):
    amount, rate = num(v, "a", 0, "Amount"), num(v, "r", 0, "GST rate")
    if v["m"] == "Add GST":
        net = amount
        gst = amount * rate / 100
    else:
        net = amount / (1 + rate / 100)
        gst = amount - net
    return [("Price without GST", inr(net)), ("GST amount", inr(gst)), ("CGST + SGST (each)", inr(gst / 2)),
            ("Price with GST", inr(net + gst))]


def _fin_discount(v):
    price, d1, d2 = num(v, "p", 0, "Price"), num(v, "d", 0, "Discount"), num(v, "d2", 0, "Extra discount")
    final = price * (1 - d1 / 100) * (1 - d2 / 100)
    return [("Final price", inr(final)), ("You save", inr(price - final)),
            ("Total discount", f"{(1 - final / price) * 100:.2f}%" if price else "0%")]


def _fin_profit(v):
    cost, sell = num(v, "c", 0, "Cost price"), num(v, "s", 0, "Selling price")
    diff = sell - cost
    word = "Profit" if diff >= 0 else "Loss"
    if cost == 0 or sell == 0:
        raise CalcError("Prices must be more than 0")
    return [(word, inr(abs(diff))), (f"{word} % (on cost)", f"{abs(diff) / cost * 100:.2f}%"),
            ("Margin (on selling price)", f"{abs(diff) / sell * 100:.2f}%")]


def _fin_percent(v):
    a, b = num(v, "a", label="First number"), num(v, "b", label="Second number")
    mode = v["m"]
    if mode == "X% of Y":
        return [(f"{fnum(a)}% of {fnum(b)}", fnum(a * b / 100))]
    if b == 0 and mode.startswith("X is"):
        raise CalcError("Y cannot be 0")
    if mode.startswith("X is"):
        return [(f"{fnum(a)} is what % of {fnum(b)}", fnum(a / b * 100) + "%")]
    if a == 0:
        raise CalcError("X cannot be 0")
    return [("% change", fnum((b - a) / abs(a) * 100) + "%"), ("Difference", fnum(b - a))]


def _date_diff(v):
    a, b = parse_date(v["a"]), parse_date(v["b"])
    y, m, d = date_difference(a, b)
    days = abs((b - a).days)
    return [("Difference", ymd(y, m, d)), ("Total days", f"{days:,}"),
            ("Weeks", f"{plural(days // 7, 'week')}, {plural(days % 7, 'day')}"), ("Total hours", f"{days * 24:,}")]


def _date_add(v):
    d = parse_date(v["d"])
    sign = 1 if v["op"] == "Add" else -1
    years, months, days = (int(num(v, k, 0, k)) for k in ("y", "m", "n"))
    result = add_months(d, sign * (years * 12 + months)) + dt.timedelta(days=sign * days)
    return [("Result", show_date(result)), ("Days from start", f"{abs((result - d).days):,}")]


def _date_age(v):
    born, today = parse_date(v["d"]), parse_date(v["t"])
    if born > today:
        raise CalcError("Date of birth is after the 'as on' date")
    y, m, d = date_difference(born, today)
    nxt = born.replace(year=today.year) if not (born.month == 2 and born.day == 29) else dt.date(today.year, 3, 1)
    if nxt < today:
        nxt = add_months(born, (today.year + 1 - born.year) * 12)
    return [("Age", ymd(y, m, d)), ("Total days lived", f"{(today - born).days:,}"),
            ("Next birthday", f"{show_date(nxt)}  (in {plural((nxt - today).days, 'day')})"),
            ("Born on", born.strftime("%A"))]


def _date_weekday(v):
    d = parse_date(v["d"])
    last = dt.date(d.year, 12, 31)
    return [("Day of week", d.strftime("%A")), ("Day of year", f"{d.timetuple().tm_yday} of {last.timetuple().tm_yday}"),
            ("ISO week number", str(d.isocalendar()[1])), ("Leap year", "Yes" if calendar.isleap(d.year) else "No"),
            ("Days left in year", str((last - d).days))]


def _date_workdays(v):
    a, b = sorted((parse_date(v["a"]), parse_date(v["b"])))
    if (b - a).days > 36600:
        raise CalcError("Please keep the range under 100 years")
    days = [a + dt.timedelta(days=i) for i in range((b - a).days + 1)]
    work = sum(1 for d in days if d.weekday() < 5)
    return [("Working days (Mon–Fri)", f"{work:,}"), ("Weekend days", f"{len(days) - work:,}"),
            ("Total days (inclusive)", f"{len(days):,}")]


TODAY = "today"
FORMS = {
    "Statistics": [
        dict(name="Descriptive statistics", run=_stats_describe,
             fields=[("data", "Numbers (separate with commas or spaces)", "12, 15, 15, 18, 22, 25, 30", "multi")]),
        dict(name="Linear regression", run=_stats_regression,
             fields=[("x", "X values", "1, 2, 3, 4, 5", "text"), ("y", "Y values", "2.1, 4.2, 5.9, 8.1, 10.2", "text"),
                     ("predict", "Predict y at x (optional)", "6", "num")]),
        dict(name="Normal distribution", run=_stats_normal,
             fields=[("mu", "Mean (μ)", "100", "num"), ("sd", "Standard deviation (σ)", "15", "num"), ("x", "Value x", "120", "num")]),
        dict(name="Binomial distribution", run=_stats_binomial,
             fields=[("n", "Number of trials (n)", "10", "num"), ("p", "Probability of success (p)", "0.5", "num"),
                     ("k", "Successes (k)", "3", "num")]),
    ],
    "Finance": [
        dict(name="EMI (loan)", run=_fin_emi,
             fields=[("p", "Loan amount (₹)", "500000", "num"), ("r", "Interest rate (% per year)", "9", "num"),
                     ("y", "Tenure (years)", "5", "num")]),
        dict(name="SIP (monthly investment)", run=_fin_sip,
             fields=[("m", "Monthly investment (₹)", "5000", "num"), ("r", "Expected return (% per year)", "12", "num"),
                     ("y", "Period (years)", "10", "num")]),
        dict(name="Compound interest", run=_fin_compound,
             fields=[("p", "Principal (₹)", "100000", "num"), ("r", "Rate (% per year)", "8", "num"),
                     ("y", "Time (years)", "5", "num"), ("c", "Compounded", "Yearly|Half-yearly|Quarterly|Monthly|Daily", "choice")]),
        dict(name="Simple interest", run=_fin_simple,
             fields=[("p", "Principal (₹)", "100000", "num"), ("r", "Rate (% per year)", "8", "num"), ("y", "Time (years)", "3", "num")]),
        dict(name="GST", run=_fin_gst,
             fields=[("a", "Amount (₹)", "1000", "num"), ("r", "GST rate (%)", "18", "num"), ("m", "Mode", "Add GST|Remove GST", "choice")]),
        dict(name="Discount", run=_fin_discount,
             fields=[("p", "Original price (₹)", "2000", "num"), ("d", "Discount (%)", "20", "num"), ("d2", "Extra discount (%)", "0", "num")]),
        dict(name="Profit and loss", run=_fin_profit,
             fields=[("c", "Cost price (₹)", "800", "num"), ("s", "Selling price (₹)", "1000", "num")]),
        dict(name="Percentage", run=_fin_percent,
             fields=[("m", "Calculate", "X% of Y|X is what % of Y|% change from X to Y", "choice"),
                     ("a", "X", "15", "num"), ("b", "Y", "200", "num")]),
    ],
    "Date": [
        dict(name="Difference between dates", run=_date_diff,
             fields=[("a", "From (DD-MM-YYYY)", "01-01-2026", "date"), ("b", "To (or 'today')", TODAY, "date")]),
        dict(name="Add or subtract", run=_date_add,
             fields=[("d", "Start date", TODAY, "date"), ("op", "Operation", "Add|Subtract", "choice"),
                     ("y", "Years", "0", "num"), ("m", "Months", "0", "num"), ("n", "Days", "30", "num")]),
        dict(name="Age calculator", run=_date_age,
             fields=[("d", "Date of birth (DD-MM-YYYY)", "15-08-2000", "date"), ("t", "Age as on", TODAY, "date")]),
        dict(name="Day of the week", run=_date_weekday, fields=[("d", "Date", TODAY, "date")]),
        dict(name="Working days", run=_date_workdays,
             fields=[("a", "From (DD-MM-YYYY)", "01-12-2026", "date"), ("b", "To (DD-MM-YYYY)", "31-12-2026", "date")]),
    ],
}


# ============================================================================
# 5. CUSTOM WIDGETS
# ============================================================================
def luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.3 * r + 0.6 * g + 0.1 * b


class RoundButton(tk.Canvas):
    """A rounded (pill-shaped) button.  Tk's own Button cannot have round corners,
    so we draw one on a Canvas and handle hover / press / click ourselves."""

    def __init__(self, parent, text, command, colors, font=None, height=54, width=10,
                 radius=None, bg=None):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0,
                         bd=0, cursor="hand2")
        self.text, self.command = text, command
        self.fill, self.fg, self.hover = colors
        self.font = font or (FONT, 15)
        self.radius = radius                     # None = fully round ends
        self.enabled, self.hovering, self.pressed = True, False, False
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Enter>", lambda e: self._set(hovering=True))
        self.bind("<Leave>", lambda e: self._set(hovering=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)

    def _set(self, **state):
        self.__dict__.update(state)
        self.redraw()

    def _release(self, e):
        was_pressed = self.pressed
        self._set(pressed=False)
        inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        if was_pressed and inside and self.enabled:
            self.command()

    def set_text(self, text):
        self.text = text
        self.redraw()

    def set_colors(self, colors):
        self.fill, self.fg, self.hover = colors
        self.redraw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 6 or h < 6:
            return
        fill, fg = self.fill, self.fg
        if not self.enabled:
            fg = shade(self.fill, 0.35) if luminance(self.fill) < 128 else shade(self.fill, -0.3)
        elif self.pressed:
            fill = shade(self.hover, 0.12) if luminance(self.fill) < 128 else shade(self.hover, -0.08)
        elif self.hovering:
            fill = self.hover
        r = h / 2 if self.radius is None else min(self.radius, h / 2)
        x1, y1, x2, y2 = 2, 2, w - 2, h - 2
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
               x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.create_polygon(pts, smooth=True, fill=fill, outline=fill)
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.font)


class Pill(tk.Canvas):
    """The mode switcher at the top:  123 | fx | Convert | More."""

    def __init__(self, parent, labels, command, theme, selected=None, bg=None):
        super().__init__(parent, height=38, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.labels, self.command, self.t, self.selected = list(labels), command, theme, selected
        self.font = (FONT, 12)
        self.bind("<Button-1>", self._click)
        self._layout()

    def _layout(self):
        measure = tkfont.Font(font=self.font).measure
        self.widths = [measure(text) + 30 for text in self.labels]
        self.configure(width=sum(self.widths) + 6)
        self.redraw()

    def set_label(self, index, text):
        self.labels[index] = text
        self._layout()

    def redraw(self):
        self.delete("all")
        total, h = sum(self.widths) + 6, 38
        self._round(1, 1, total - 1, h - 1, self.t["pill"])
        x = 3
        for i, (text, width) in enumerate(zip(self.labels, self.widths)):
            if i == self.selected:
                self._round(x, 4, x + width, h - 4, self.t["pill_on"])
            self.create_text(x + width / 2, h / 2, text=text, font=self.font,
                             fill=self.t["text"] if i == self.selected else self.t["muted"])
            x += width

    def _round(self, x1, y1, x2, y2, fill):
        r = (y2 - y1) / 2
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
               x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.create_polygon(pts, smooth=True, fill=fill, outline=fill)

    def _click(self, e):
        x = 3
        for i, width in enumerate(self.widths):
            if e.x < x + width:
                self.command(i)
                return
            x += width


class ListPicker(tk.Toplevel):
    """A scrolling two-line list with optional search - used for the
    'Choose a category' and 'Choose a unit' screens."""

    def __init__(self, app, title, items, on_pick, current=None, searchable=False,
                 close_on_pick=True, footer=None):
        super().__init__(app.root)
        t = self.t = app.t
        self.items, self.on_pick, self.current = items, on_pick, current   # items: (title, subtitle, value)
        self.close_on_pick = close_on_pick
        self.title(title)
        self.configure(bg=t["bg"])
        self.transient(app.root)
        self.resizable(False, False)
        self.geometry(f"380x560+{app.root.winfo_rootx() + 30}+{app.root.winfo_rooty() + 30}")
        self.bind("<Escape>", lambda e: self.destroy())

        tk.Label(self, text=title, font=(FONT, 17), bg=t["bg"], fg=t["text"], anchor="w").pack(
            fill="x", padx=18, pady=(16, 8))
        self.query = tk.StringVar()
        if searchable:
            entry = tk.Entry(self, textvariable=self.query, font=(FONT, 12), bd=0, bg=t["pill"], fg=t["text"],
                             insertbackground=t["text"], highlightthickness=0)
            entry.pack(fill="x", padx=18, pady=(0, 8), ipady=9)
            entry.focus_set()
            self.query.trace_add("write", lambda *a: self._fill())

        if footer:                                   # (button text, command)
            RoundButton(self, footer[0], footer[1], app.colors("fn"), font=(FONT, 11), height=38,
                        bg=t["bg"]).pack(side="bottom", fill="x", padx=18, pady=12)
        holder = tk.Frame(self, bg=t["bg"])
        holder.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(holder, bg=t["bg"], highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=t["bg"])
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw", width=380)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        for seq, step in (("<MouseWheel>", None), ("<Button-4>", -1), ("<Button-5>", 1)):
            self.bind(seq, lambda e, s=step: self._scroll(e, s))
        self._fill()

    def _scroll(self, event, step):
        if step is None:
            step = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(step * 2, "units")

    def _fill(self):
        for child in self.inner.winfo_children():
            child.destroy()
        t, q = self.t, self.query.get().strip().lower()
        for title, subtitle, value in self.items:
            if q and q not in title.lower() and q not in subtitle.lower():
                continue
            selected = value == self.current
            row = tk.Frame(self.inner, bg=t["pill"] if selected else t["bg"], cursor="hand2")
            row.pack(fill="x")
            head = tk.Label(row, text=title + ("   ✓" if selected else ""), font=(FONT, 13), anchor="w",
                            bg=row["bg"], fg=t["text"])
            head.pack(fill="x", padx=18, pady=(10, 0))
            sub = tk.Label(row, text=subtitle, font=(FONT, 10), anchor="w", bg=row["bg"], fg=t["muted"])
            sub.pack(fill="x", padx=18, pady=(0, 10))
            for w in (row, head, sub):
                w.bind("<Button-1>", lambda e, v=value: self._choose(v))
                w.bind("<Enter>", lambda e, r=row, h=head, s=sub: [x.configure(bg=t["panel"]) for x in (r, h, s)])
                w.bind("<Leave>", lambda e, r=row, h=head, s=sub, c=row["bg"]: [x.configure(bg=c) for x in (r, h, s)])

    def set_items(self, items):
        self.items = items
        self._fill()

    def _choose(self, value):
        if self.close_on_pick:
            self.destroy()
        self.on_pick(value)


# ============================================================================
# 6. THE APPLICATION
# ============================================================================
def load_data():
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class DisplayPad:
    """The two-line display: small expression on top, big number underneath."""

    def __init__(self, app, parent):
        t = self.t = app.t
        self.frame = tk.Frame(parent, bg=t["bg"])
        self.entry = tk.Entry(self.frame, font=(FONT, 44), justify="right", bd=0, width=1, bg=t["bg"],
                              fg=t["text"], insertbackground=t["text"], highlightthickness=0)
        self.entry.pack(side="bottom", fill="x", padx=(14, 18), pady=(0, 10))
        self.expr = tk.Label(self.frame, text="", font=(FONT, 16), anchor="e", width=1, bg=t["bg"], fg=t["muted"])
        self.expr.pack(side="bottom", fill="x", padx=(14, 18))
        self.mem = tk.Label(self.frame, text="", font=(FONT, 10, "bold"), bg=t["bg"], fg=t["muted"])
        self.mem.place(x=16, y=6)
        self.just_done = False       # a result is showing (typing a digit starts fresh)
        self.error = False

    def get(self):
        return self.entry.get()

    def set(self, text):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, text)
        self.fit()

    def insert(self, text):
        self.entry.insert(tk.END, text)
        self.fit()

    def backspace(self):
        self.set(self.get()[:-1])

    def clear(self):
        self.set("")
        self.expr.config(text="")
        self.just_done = self.error = False

    def show_error(self, message):
        self.expr.config(text=message)
        self.set("Error")
        self.error, self.just_done = True, False

    def fit(self):
        """Shrink the font as the number gets longer."""
        n = len(self.get())
        size = 44 if n <= 10 else 36 if n <= 13 else 30 if n <= 16 else 24 if n <= 21 else 18
        self.entry.configure(font=(FONT, size))


class App:
    MORE = ["Programmer", "Statistics", "Finance", "Date", "Graph"]
    PANELS = {}                      # filled in at the bottom of the file

    def __init__(self, root):
        self.root = root
        self.engine = Engine()
        data = load_data()
        self.theme_name = data.get("theme") if data.get("theme") in THEMES else "dark"
        self.mode = data.get("mode") if data.get("mode") in ["123", "fx", "Convert"] + self.MORE else "fx"
        self.history = data.get("history", [])[-300:]
        self.engine.angle = data.get("angle", "deg")
        self.convert = data.get("convert", {"category": "Length", "from": "m", "to": "ft", "text": "1"})
        self.form_index = data.get("form_index", {})
        self.prog = data.get("prog", {"base": 10, "size": 0})
        self.graph = data.get("graph", {"f1": "sin(x)", "f2": "", "xmin": "-10", "xmax": "10"})
        self.history_win = None
        self.panel = None
        root.title(APP_TITLE)
        root.geometry(f"{WIDTH}x{HEIGHT}")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.build()

    # ---- theme -------------------------------------------------------------
    @property
    def t(self):
        return THEMES[self.theme_name]

    def colors(self, kind):
        """(background, text colour, hover colour) for a kind of button."""
        t = self.t
        table = {"num": (t["num"], t["text"]), "fn": (t["func"], t["text"]), "op": (t["op"], t["text"]),
                 "clear": (t["op"], t["text"]), "eq": (t["accent"], t["accent_text"]),
                 "on": (t["accent"], t["accent_text"]), "chip": (t["pill"], t["text"])}
        bg, fg = table[kind]
        if luminance(bg) > 200:
            hover = shade(bg, -0.12)
        else:
            hover = shade(bg, 0.14 if self.theme_name == "dark" else -0.07)
        return bg, fg, hover

    def configure_styles(self):
        t, s = self.t, self.style
        s.configure("Calc.TCombobox", fieldbackground=t["pill"], background=t["pill"], foreground=t["text"],
                    arrowcolor=t["text"], bordercolor=t["pill"], lightcolor=t["pill"], darkcolor=t["pill"],
                    selectbackground=t["pill"], selectforeground=t["text"], padding=6)
        s.map("Calc.TCombobox", fieldbackground=[("readonly", t["pill"])], foreground=[("readonly", t["text"])],
              selectbackground=[("readonly", t["pill"])], selectforeground=[("readonly", t["text"])])
        for option, value in (("background", t["panel"]), ("foreground", t["text"]),
                              ("selectBackground", t["pill_on"]), ("selectForeground", t["text"])):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 11))

    # ---- building the window ---------------------------------------------
    def build(self):
        keep = None                      # carry the typed text over when the mode changes
        if isinstance(self.panel, KeypadPanel):
            pad = self.panel.pad
            keep = (pad.get(), pad.expr.cget("text"), pad.just_done, pad.error)
        for w in self.root.winfo_children():
            if not isinstance(w, tk.Toplevel):
                w.destroy()
        t = self.t
        self.root.configure(bg=t["bg"])
        self.configure_styles()
        self.build_topbar()
        self.body = tk.Frame(self.root, bg=t["bg"])
        self.body.pack(fill="both", expand=True)
        self.panel = self.PANELS[self.mode](self, self.body, self.mode)
        self.panel.frame.pack(fill="both", expand=True)
        if keep and keep[0] and isinstance(self.panel, KeypadPanel):
            pad = self.panel.pad
            pad.set(keep[0])
            pad.expr.config(text=keep[1])
            pad.just_done, pad.error = keep[2], keep[3]
        self.panel.focus()

    def build_topbar(self):
        t = self.t
        bar = tk.Frame(self.root, bg=t["bg"])
        bar.pack(fill="x", padx=10, pady=(10, 4))
        history = tk.Label(bar, text="↺", font=(FONT, 20), bg=t["bg"], fg=t["text"], cursor="hand2", width=2)
        history.pack(side="left")
        history.bind("<Button-1>", lambda e: self.toggle_history())
        menu = tk.Label(bar, text="⋮", font=(FONT, 20, "bold"), bg=t["bg"], fg=t["text"], cursor="hand2", width=2)
        menu.pack(side="right")
        menu.bind("<Button-1>", self.show_menu)
        convert_label = self.convert["category"] if self.mode == "Convert" else "Convert"
        more_label = (self.mode if self.mode in self.MORE else "More") + " ▾"
        selected = {"123": 0, "fx": 1, "Convert": 2}.get(self.mode, 3)
        self.pill = Pill(bar, ["123", "fx", convert_label, more_label], self.on_pill, t, selected, bg=t["bg"])
        self.pill.pack(side="left", expand=True)

    def on_pill(self, index):
        if index == 0:
            self.set_mode("123")
        elif index == 1:
            self.set_mode("fx")
        elif index == 2:
            if self.mode == "Convert":
                self.panel.choose_category()
            else:
                self.set_mode("Convert")
        else:
            menu = self.make_menu()
            for name in self.MORE:
                menu.add_command(label=("✓  " if name == self.mode else "     ") + name,
                                 command=lambda n=name: self.set_mode(n))
            menu.tk_popup(self.pill.winfo_rootx() + sum(self.pill.widths[:3]),
                          self.pill.winfo_rooty() + self.pill.winfo_height())

    def make_menu(self):
        t = self.t
        return tk.Menu(self.root, tearoff=0, bg=t["panel"], fg=t["text"], bd=0, font=(FONT, 11),
                       activebackground=t["pill_on"], activeforeground=t["text"])

    def set_mode(self, mode):
        self.mode = mode
        self.build()

    def show_menu(self, event):
        menu = self.make_menu()
        dark = self.theme_name == "dark"
        menu.add_command(label="Switch to light theme" if dark else "Switch to dark theme", command=self.toggle_theme)
        menu.add_command(label="Use radians" if self.engine.angle == "deg" else "Use degrees",
                         command=lambda: self.set_angle("rad" if self.engine.angle == "deg" else "deg"))
        menu.add_command(label="History", command=self.toggle_history)
        menu.add_command(label="Clear history", command=self.clear_history)
        menu.add_separator()
        menu.add_command(label="About", command=self.about)
        menu.tk_popup(event.x_root, event.y_root)

    def toggle_theme(self):
        reopen = self.history_win is not None and self.history_win.winfo_exists()
        if reopen:
            self.history_win.destroy()
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.build()
        if reopen:
            self.open_history()

    def set_angle(self, angle):
        self.engine.angle = angle
        if hasattr(self.panel, "on_angle_change"):
            self.panel.on_angle_change()

    def about(self):
        messagebox.showinfo(APP_TITLE, "Advanced Calculator\n\nBuilt with Python and Tkinter.\n"
                            "Modes: 123, fx, Convert, Programmer, Statistics, Finance, Date, Graph.")

    # ---- history -------------------------------------------------------------
    def add_history(self, mode, expr, result):
        self.history.append({"mode": mode, "expr": expr, "result": result})
        del self.history[:-300]
        if self.history_win is not None and self.history_win.winfo_exists():
            self.history_win.set_items(self.history_items())

    def history_items(self):
        return [(e["result"], f'{e["expr"]}   ·   {e["mode"]}', i) for i, e in reversed(list(enumerate(self.history)))]

    def toggle_history(self):
        if self.history_win is not None and self.history_win.winfo_exists():
            self.history_win.destroy()
        else:
            self.open_history()

    def open_history(self):
        self.history_win = ListPicker(self, "History", self.history_items(), self.use_history,
                                      close_on_pick=False, footer=("Clear history", self.clear_history))
        x = self.root.winfo_rootx() + self.root.winfo_width() + 8
        if x + 380 > self.root.winfo_screenwidth():
            x = max(0, self.root.winfo_screenwidth() - 390)
        self.history_win.geometry(f"380x560+{x}+{self.root.winfo_rooty()}")

    def use_history(self, index):
        if hasattr(self.panel, "use_value"):
            self.panel.use_value(self.history[index]["result"])

    def clear_history(self):
        self.history.clear()
        if self.history_win is not None and self.history_win.winfo_exists():
            self.history_win.set_items([])

    # ---- saving ----------------------------------------------------------------
    def close(self):
        data = dict(theme=self.theme_name, mode=self.mode, history=self.history, angle=self.engine.angle,
                    convert=self.convert, form_index=self.form_index, prog=self.prog, graph=self.graph)
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
        self.root.destroy()


class KeypadPanel:
    """The '123' basic keypad and the 'fx' scientific keypad: same logic, different layout."""

    # what each key types into the display
    INSERT = {"x²": "²", "x³": "³", "xʸ": "^", "√": "√(", "∛": "∛(", "n!": "fact(", "sin": "sin(",
              "cos": "cos(", "tan": "tan(", "asin": "asin(", "acos": "acos(", "atan": "atan(",
              "sinh": "sinh(", "cosh": "cosh(", "tanh": "tanh(", "asinh": "asinh(", "acosh": "acosh(",
              "atanh": "atanh(", "log": "log(", "ln": "ln(", "1/x": "1/(", "10ˣ": "10^(", "eˣ": "e^(",
              "|x|": "abs(", "nPr": "nPr(", "nCr": "nCr(", "gcd": "gcd(", "lcm": "lcm(", "Rand": "rand()",
              "⌊x⌋": "floor(", "mod": " mod ", "EXP": "×10^(", "Ans": "ans"}
    CONTINUE = {"÷", "×", "−", "+", "x²", "x³", "xʸ", "mod", "%", "EXP"}     # keep working on a result
    TWO_ARG = {"nPr", "nCr", "gcd", "lcm"}
    BASIC = [["AC", "( )", "%", "÷"], ["7", "8", "9", "×"], ["4", "5", "6", "−"],
             ["1", "2", "3", "+"], ["0", ".", "⌫", "="]]
    # "sin|asin" = key with a 2nd-function label;  "=*2" = key that is 2 columns wide
    SCI = [["MC", "MR", "M+", "M−", "MS", "Ans"],
           ["2nd", "Deg", "π", "e", "AC", "⌫"],
           ["x²", "x³", "xʸ", "√", "∛", "n!"],
           ["sin|asin", "cos|acos", "tan|atan", "log|10ˣ", "ln|eˣ", "1/x||x|"],
           ["sinh|asinh", "cosh|acosh", "tanh|atanh", "nPr|gcd", "nCr|lcm", "Rand|⌊x⌋"],
           ["7", "8", "9", "(", ")", "÷"], ["4", "5", "6", "mod", "%", "×"],
           ["1", "2", "3", "EXP", "±", "−"], ["0", ".", ",", "=*2", "+"]]

    def __init__(self, app, parent, mode):
        self.app, self.engine, self.mode = app, app.engine, mode
        self.frame = tk.Frame(parent, bg=app.t["bg"])
        self.second = False
        self.keys = {}                           # label -> (button, second label)
        self.build_keys()
        self.pad = DisplayPad(app, self.frame)
        self.pad.frame.pack(fill="both", expand=True)
        self.bind_keyboard()
        self.refresh_memory_flag()

    @staticmethod
    def kind_of(label):
        if label.isdigit() or label == ".":
            return "num"
        if label in ("÷", "×", "−", "+"):
            return "op"
        if label in ("AC", "⌫"):
            return "clear"
        return "eq" if label == "=" else "fn"

    def build_keys(self):
        app, t, sci = self.app, self.app.t, self.mode == "fx"
        grid = tk.Frame(self.frame, bg=t["bg"])
        grid.pack(side="bottom", fill="x", padx=10, pady=(0, 12))
        for c in range(6 if sci else 4):
            grid.columnconfigure(c, weight=1, uniform="k")
        for r, row in enumerate(self.SCI if sci else self.BASIC):
            c = 0
            for cell in row:
                main, _, span = cell.partition("*")
                label, _, second = main.partition("|")
                button = RoundButton(grid, label, lambda k=label: self.click(k), app.colors(self.kind_of(label)),
                                     font=(FONT, 12) if sci else (FONT, 20), height=42 if sci else 64,
                                     radius=14 if sci else None, bg=t["bg"])
                button.grid(row=r, column=c, columnspan=int(span or 1), sticky="nsew", pady=2, padx=1)
                self.keys[label] = (button, second)
                c += int(span or 1)
        if sci:
            self.keys["Deg"][0].set_text("Deg" if self.engine.angle == "deg" else "Rad")

    # ---- reacting to keys --------------------------------------------------------
    def click(self, key):
        button, second = self.keys[key]
        label = second if (self.second and second) else key
        self.press(label)
        self.pad.entry.focus_set()

    def press(self, label):
        pad, eng = self.pad, self.engine
        if label == "2nd":
            self.second = not self.second
            for key, (button, second) in self.keys.items():
                if second:
                    button.set_text(second if self.second else key)
            self.keys["2nd"][0].set_colors(self.app.colors("on" if self.second else "fn"))
            return
        if label == "Deg":
            self.app.set_angle("rad" if eng.angle == "deg" else "deg")
            return
        if label in ("MC", "MR", "M+", "M−", "MS"):
            self.memory_key(label)
            return
        if pad.error and label != "⌫":
            pad.clear()
        if label == "AC":
            pad.clear()
        elif label == "⌫":
            pad.error = pad.just_done = False
            pad.backspace()
        elif label == "=":
            self.equals()
        elif label == "±":
            self.negate()
        else:
            self.type_key(label)
        self.after_edit()

    def type_key(self, label):
        pad = self.pad
        text = "(" if label == "( )" else self.INSERT.get(label, label)
        if label == "( )":
            current = pad.get()
            closing = current.count("(") > current.count(")") and current[-1:] not in ("", "(", "+", "−", "×", "÷", "^", ",", " ")
            text = ")" if closing else "("
        if pad.just_done:
            if label in self.CONTINUE:
                pad.just_done = False
                pad.expr.config(text="")
            elif text.endswith("(") and label not in ("(", "( )", "EXP"):
                current = pad.get()
                pad.set(text + current + ("," if label in self.TWO_ARG else ")"))
                pad.just_done = False
                pad.expr.config(text="")
                return
            else:
                pad.clear()
        pad.insert(text)

    def negate(self):
        pad, text = self.pad, self.pad.get()
        if not text:
            pad.insert("−")
        elif text.startswith("−(") and text.endswith(")"):
            pad.set(text[2:-1])
        elif re.fullmatch(r"[−-]?[\d.]+(e[+-]?\d+)?", text):
            pad.set(text[1:] if text[0] in "−-" else "−" + text)
        else:
            pad.set(f"−({text})")

    def equals(self):
        pad, text = self.pad, self.pad.get()
        if not text.strip() or pad.error:
            return
        try:
            value = self.engine.evaluate(text)
            shown = format_number(value)
        except CalcError as error:
            pad.show_error(str(error))
            return
        self.engine.ans = value
        pad.expr.config(text=text + " =")
        pad.set(shown)
        pad.just_done = True
        if shown != text.strip():
            self.app.add_history(self.mode, text, shown)

    def memory_key(self, label):
        eng, pad = self.engine, self.pad
        if label == "MC":
            eng.memory = 0
        elif label == "MR":
            if pad.just_done or pad.error:
                pad.clear()
            pad.insert(format_number(eng.memory))
            self.after_edit()
        else:
            try:
                value = eng.evaluate(pad.get())
            except CalcError:
                return
            eng.memory = value if label == "MS" else eng.memory + (value if label == "M+" else -value)
        self.refresh_memory_flag()

    def refresh_memory_flag(self):
        self.pad.mem.config(text="M" if self.engine.memory else "")

    def on_angle_change(self):
        if "Deg" in self.keys:
            self.keys["Deg"][0].set_text("Deg" if self.engine.angle == "deg" else "Rad")
        self.after_edit()

    def preview(self):
        """Grey live answer above the number while you type."""
        pad = self.pad
        if pad.just_done or pad.error:
            return
        text = pad.get()
        shown = ""
        if text.strip():
            try:
                shown = format_number(self.engine.evaluate(text))
            except CalcError:
                shown = ""
        pad.expr.config(text="" if shown in ("", text.strip()) else "= " + shown)

    def after_edit(self):
        self.pad.fit()
        self.preview()

    def use_value(self, text):
        self.pad.clear()
        self.pad.set(text)
        self.pad.just_done = True

    def focus(self):
        self.pad.entry.focus_set()

    # ---- physical keyboard -------------------------------------------------------
    def bind_keyboard(self):
        entry = self.pad.entry
        enter = lambda e: (self.press("="), "break")[1]
        clear = lambda e: (self.press("AC"), "break")[1]
        for sequence in ("<Return>", "<KP_Enter>", "="):
            entry.bind(sequence, enter)
        for sequence in ("<Escape>", "<Delete>"):
            entry.bind(sequence, clear)
        entry.bind("<KeyPress>", self.on_key)
        entry.bind("<KeyRelease>", lambda e: self.after_edit())

    def on_key(self, event):
        pad = self.pad
        if not event.char or not event.char.isprintable():
            return
        if pad.error:
            pad.clear()
        elif pad.just_done:
            if event.char in "+-*/^%×÷−)":
                pad.just_done = False
                pad.expr.config(text="")
            else:
                pad.clear()


class ConverterPanel(KeypadPanel):
    """Unit converter: pick a category and two units, type a value, see the answer live."""

    def __init__(self, app, parent, mode):
        self.app, self.engine, self.mode = app, app.engine, "123"       # "123" = use the basic keypad
        t, st = app.t, app.convert
        if st.get("category") not in CATEGORIES:
            st.update(category="Length", **{"from": "m", "to": "ft"})
        info = CATEGORIES[st["category"]]
        symbols = [u.symbol for u in info["units"]]
        if st.get("from") not in symbols or st.get("to") not in symbols:
            st["from"], st["to"] = info["default"]
        self.cat, self.u_from, self.u_to = st["category"], find_unit(st["category"], st["from"]), find_unit(st["category"], st["to"])

        self.frame = tk.Frame(parent, bg=t["bg"])
        self.second = False
        self.keys = {}
        self.build_keys()                                     # keypad goes to the bottom
        top = tk.Frame(self.frame, bg=t["bg"])
        top.pack(fill="both", expand=True)
        tk.Frame(top, bg=t["bg"]).pack(expand=True)           # spacer: pushes everything down

        self.from_chip = self.chip(top, self.u_from, lambda: self.pick_unit("from"))
        self.pad = DisplayPad(app, top)
        self.pad.frame.pack(fill="x")
        self.pad.set(st.get("text", "1"))
        self.pad.just_done = True

        divider = tk.Frame(top, bg=t["bg"])
        divider.pack(fill="x", padx=(14, 18), pady=4)
        RoundButton(divider, "⇅", self.swap, app.colors("chip"), font=(FONT, 15), height=36, width=48,
                    bg=t["bg"]).pack(side="left")
        tk.Frame(divider, height=1, bg=t["line"]).pack(side="left", fill="x", expand=True, padx=(12, 0))

        self.to_chip = self.chip(top, self.u_to, lambda: self.pick_unit("to"))
        self.out = tk.Label(top, text="", font=(FONT, 44), anchor="e", bg=t["bg"], fg=t["text"])
        self.out.pack(fill="x", padx=(14, 18), pady=(4, 0))
        self.rate = tk.Label(top, text="", font=(FONT, 11), anchor="e", bg=t["bg"], fg=t["muted"])
        self.rate.pack(fill="x", padx=(14, 18), pady=(0, 16))
        self.bind_keyboard()
        self.update_output()

    def chip(self, parent, unit, command):
        text = f"{unit.name} ({unit.symbol})"
        width = tkfont.Font(font=(FONT, 12)).measure(text) + 34
        button = RoundButton(parent, text, command, self.app.colors("chip"), font=(FONT, 12), height=36,
                             width=width, bg=self.app.t["bg"])
        button.pack(anchor="e", padx=(0, 18), pady=(8, 0))
        return button

    # ---- converting -------------------------------------------------------------
    def update_output(self):
        pad, state = self.pad, self.app.convert
        state["text"] = pad.get()
        pad.expr.config(text="")
        try:
            value = self.engine.evaluate(pad.get())
            result = convert(value, self.u_from, self.u_to)
            shown = format_number(result, 10)
            one = format_number(convert(1, self.u_from, self.u_to), 7)
        except CalcError as error:
            self.out.config(text="")
            self.rate.config(text=str(error) if pad.get().strip() else "")
            return
        size = 44 if len(shown) <= 10 else 34 if len(shown) <= 14 else 26 if len(shown) <= 19 else 18
        self.out.config(text=shown, font=(FONT, size))
        self.rate.config(text=f"1 {self.u_from.symbol} = {one} {self.u_to.symbol}")

    preview = update_output

    def equals(self):
        pad = self.pad
        try:
            pad.set(format_number(self.engine.evaluate(pad.get())))
            pad.just_done = True
        except CalcError:
            pass
        self.update_output()

    def use_value(self, text):
        self.pad.set(text)
        self.update_output()

    # ---- choosing units ----------------------------------------------------------
    def pick_unit(self, side):
        items = [(u.name, u.symbol, u.symbol) for u in CATEGORIES[self.cat]["units"]]
        current = self.u_from.symbol if side == "from" else self.u_to.symbol
        ListPicker(self.app, "Choose a unit", items, lambda s: self.set_unit(side, s), current, searchable=True)

    def set_unit(self, side, symbol):
        self.app.convert[side] = symbol
        self.app.build()

    def swap(self):
        st = self.app.convert
        st["from"], st["to"] = st["to"], st["from"]
        self.app.build()

    def choose_category(self):
        items = []
        for name, info in CATEGORIES.items():
            symbols = [u.symbol for u in info["units"]]
            items.append((name, ", ".join(symbols[:9]) + (" …" if len(symbols) > 9 else ""), name))
        ListPicker(self.app, "Choose a category", items, self.set_category, self.cat)

    def set_category(self, name):
        st = self.app.convert
        st["category"] = name
        st["from"], st["to"] = CATEGORIES[name]["default"]
        self.app.build()


class ProgrammerPanel:
    """Whole-number maths in HEX / DEC / OCT / BIN with bitwise operators."""
    BASES = [("HEX", 16), ("DEC", 10), ("OCT", 8), ("BIN", 2)]
    SIZES = [("QWORD", 64), ("DWORD", 32), ("WORD", 16), ("BYTE", 8)]
    DIGITS = "0123456789ABCDEF"
    TYPED = {"AND": "&", "OR": "|", "XOR": "^", "NOT": "~", "<<": "<<", ">>": ">>", "mod": "%"}
    ROWS = [["A", "B", "C", "D", "E", "F"], ["AND", "OR", "XOR", "NOT", "<<", ">>"],
            ["(", ")", "mod", "÷", "AC", "⌫"], ["7", "8", "9", "×", "−", "+"],
            ["4", "5", "6", "±"], ["1", "2", "3", "0"]]

    def __init__(self, app, parent, mode):
        self.app, self.engine = app, app.engine
        t = app.t
        self.base = app.prog.get("base", 10)
        self.size = app.prog.get("size", 0) % len(self.SIZES)
        self.frame = tk.Frame(parent, bg=t["bg"])
        self.keys, self.base_buttons = {}, {}
        self.build_keys()
        self.readout = tk.Frame(self.frame, bg=t["bg"])
        self.readout.pack(side="bottom", fill="x", padx=18, pady=(0, 8))
        self.read_labels = {}
        for name, base in self.BASES:
            row = tk.Frame(self.readout, bg=t["bg"])
            row.pack(fill="x")
            tag = tk.Label(row, text=name, font=(FONT, 10, "bold"), width=5, anchor="w", bg=t["bg"], fg=t["muted"])
            tag.pack(side="left")
            value = tk.Label(row, text="0", font=(FONT, 12), anchor="e", bg=t["bg"], fg=t["text"])
            value.pack(side="left", fill="x", expand=True)
            self.read_labels[base] = (tag, value)
        self.pad = DisplayPad(app, self.frame)
        self.pad.frame.pack(fill="both", expand=True)
        self.bind_keyboard()
        self.refresh_keys()
        self.after_edit()

    @property
    def bits(self):
        return self.SIZES[self.size][1]

    def build_keys(self):
        app, t = self.app, self.app.t
        grid = tk.Frame(self.frame, bg=t["bg"])
        grid.pack(side="bottom", fill="x", padx=10, pady=(0, 12))
        for c in range(6):
            grid.columnconfigure(c, weight=1, uniform="k")
        font = (FONT, 12)
        for c, (name, base) in enumerate(self.BASES):
            button = RoundButton(grid, name, lambda b=base: self.set_base(b), app.colors("fn"), font=font,
                                 height=38, radius=14, bg=t["bg"])
            button.grid(row=0, column=c, sticky="nsew", pady=2, padx=1)
            self.base_buttons[base] = button
        self.size_button = RoundButton(grid, self.SIZES[self.size][0], self.cycle_size, app.colors("fn"),
                                       font=font, height=38, radius=14, bg=t["bg"])
        self.size_button.grid(row=0, column=4, columnspan=2, sticky="nsew", pady=2, padx=1)
        for r, row in enumerate(self.ROWS, start=1):
            for c, label in enumerate(row):
                kind = "num" if label in self.DIGITS and label.isdigit() else "clear" if label in ("AC", "⌫") \
                    else "op" if label in ("÷", "×", "−", "+") else "fn"
                button = RoundButton(grid, label, lambda k=label: self.press(k), app.colors(kind), font=font,
                                     height=42, radius=14, bg=t["bg"])
                button.grid(row=r, column=c, sticky="nsew", pady=2, padx=1)
                self.keys[label] = button
        equals = RoundButton(grid, "=", lambda: self.press("="), app.colors("eq"), font=(FONT, 16), height=42,
                             radius=14, bg=t["bg"])
        equals.grid(row=5, column=4, columnspan=2, rowspan=2, sticky="nsew", pady=2, padx=1)

    # ---- helpers -------------------------------------------------------------------
    def current_value(self, base=None):
        text = self.pad.get()
        if not text.strip() or self.pad.error:
            return None
        try:
            return self.engine.evaluate_prog(text, base or self.base, self.bits)
        except CalcError:
            return None

    def show_value(self, value):
        self.pad.set(format_base(value, self.base, self.bits, group=False))

    def refresh_keys(self):
        for base, button in self.base_buttons.items():
            button.set_colors(self.app.colors("on" if base == self.base else "fn"))
        for label, button in self.keys.items():
            if len(label) == 1 and label in self.DIGITS:
                button.set_enabled(self.DIGITS.index(label) < self.base)
        for base, (tag, value) in self.read_labels.items():
            tag.config(fg=self.app.t["text"] if base == self.base else self.app.t["muted"])

    def after_edit(self):
        self.pad.fit()
        value = self.current_value()
        for base, (tag, label) in self.read_labels.items():
            if value is not None:
                label.config(text=format_base(value, base, self.bits))
            else:
                label.config(text="0" if not self.pad.get().strip() else "–")

    # ---- actions -------------------------------------------------------------------
    def set_base(self, base):
        value = self.current_value()
        self.base = self.app.prog["base"] = base
        if value is not None:
            self.show_value(value)
        self.refresh_keys()
        self.after_edit()

    def cycle_size(self):
        value = self.current_value()
        self.size = self.app.prog["size"] = (self.size + 1) % len(self.SIZES)
        self.size_button.set_text(self.SIZES[self.size][0])
        if value is not None:
            self.show_value(self.engine.wrap(value, self.bits))
        self.after_edit()

    def press(self, label):
        pad = self.pad
        if pad.error and label != "⌫":
            pad.clear()
        if label == "AC":
            pad.clear()
        elif label == "⌫":
            pad.error = pad.just_done = False
            pad.backspace()
        elif label == "=":
            self.equals()
        elif label == "±":
            value = self.current_value()
            if value is not None:
                self.show_value(self.engine.wrap(-value, self.bits))
                pad.just_done = True
        elif len(label) == 1 and label in self.DIGITS:
            if self.DIGITS.index(label) < self.base:
                self.type_text(label, continues=False)
        else:
            self.type_text(self.TYPED.get(label, label), continues=label not in ("NOT", "("))
        self.after_edit()

    def type_text(self, text, continues):
        pad = self.pad
        if pad.just_done:
            if continues:
                pad.expr.config(text="")
            else:
                pad.clear()
            pad.just_done = False
        pad.insert(text)

    def equals(self):
        pad, text = self.pad, self.pad.get()
        if not text.strip() or pad.error:
            return
        try:
            value = self.engine.evaluate_prog(text, self.base, self.bits)
        except CalcError as error:
            pad.show_error(str(error))
            return
        name = dict((b, n) for n, b in self.BASES)[self.base]
        pad.expr.config(text=f"{text} =")
        self.show_value(value)
        pad.just_done = True
        shown = format_base(value, self.base, self.bits, group=False)
        if shown != text.strip():
            self.app.add_history("Programmer", f"{text}  ({name})", f"{shown}  ({name})")

    # ---- physical keyboard ----------------------------------------------------------
    def bind_keyboard(self):
        entry = self.pad.entry
        enter = lambda e: (self.press("="), "break")[1]
        clear = lambda e: (self.press("AC"), "break")[1]
        for sequence in ("<Return>", "<KP_Enter>", "="):
            entry.bind(sequence, enter)
        for sequence in ("<Escape>", "<Delete>"):
            entry.bind(sequence, clear)
        entry.bind("<KeyPress>", self.on_key)
        entry.bind("<KeyRelease>", lambda e: self.after_edit())

    def on_key(self, event):
        char = event.char
        if not char or not char.isprintable():
            return None
        char = char.upper() if char.upper() in "ABCDEF" else char
        if char in self.DIGITS:
            if self.DIGITS.index(char) >= self.base:
                return "break"
            self.press(char)
            return "break"
        if char in "+-*/%&|^~<>() ":
            if self.pad.error:
                self.pad.clear()
            if self.pad.just_done:
                self.pad.just_done = False
                self.pad.expr.config(text="") if char != "~" else self.pad.clear()
            return None
        return "break"

    def focus(self):
        self.pad.entry.focus_set()


class FormPanel:
    """Statistics, Finance and Date modes: pick a calculator, fill the boxes, read the answers.
    Everything on this screen is generated from the FORMS tables in section 4."""

    def __init__(self, app, parent, mode):
        self.app, self.group, self.schemas = app, mode, FORMS[mode]
        t = app.t
        index = app.form_index.get(mode, 0)
        index = index if index < len(self.schemas) else 0
        self.schema = self.schemas[index]
        self.frame = tk.Frame(parent, bg=t["bg"])
        self.combo = ttk.Combobox(self.frame, values=[s["name"] for s in self.schemas], state="readonly",
                                  style="Calc.TCombobox", font=(FONT, 12))
        self.combo.current(index)
        self.combo.pack(fill="x", padx=18, pady=(8, 4))
        self.combo.bind("<<ComboboxSelected>>", self.on_schema)
        self.fields = tk.Frame(self.frame, bg=t["bg"])
        self.fields.pack(fill="x", padx=18)
        self.widgets = {}
        self.build_fields()
        buttons = tk.Frame(self.frame, bg=t["bg"])
        buttons.pack(fill="x", padx=18, pady=(10, 6))
        RoundButton(buttons, "Calculate", lambda: self.calculate(log=True), app.colors("eq"), font=(FONT, 13),
                    height=42, bg=t["bg"]).pack(side="left", fill="x", expand=True, padx=(0, 6))
        RoundButton(buttons, "Reset", self.reset, app.colors("chip"), font=(FONT, 13), height=42, width=90,
                    bg=t["bg"]).pack(side="left")
        self.results = tk.Frame(self.frame, bg=t["panel"])
        self.results.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        self.calculate(log=False)

    def build_fields(self):
        t = self.app.t
        for child in self.fields.winfo_children():
            child.destroy()
        self.widgets.clear()
        for key, label, default, kind in self.schema["fields"]:
            tk.Label(self.fields, text=label, font=(FONT, 10), anchor="w", bg=t["bg"], fg=t["muted"]).pack(
                fill="x", pady=(6, 1))
            if "|" in default:                                   # a choice box
                widget = ttk.Combobox(self.fields, values=default.split("|"), state="readonly",
                                      style="Calc.TCombobox", font=(FONT, 12))
                widget.current(0)
                widget.bind("<<ComboboxSelected>>", lambda e: self.calculate(log=False))
                widget.pack(fill="x")
            elif kind == "multi":
                widget = tk.Text(self.fields, height=3, font=(FONT, 12), bd=0, bg=t["pill"], fg=t["text"],
                                 insertbackground=t["text"], highlightthickness=0, wrap="word", padx=8, pady=6)
                widget.insert("1.0", default)
                widget.pack(fill="x")
                widget.bind("<KeyRelease>", lambda e: self.calculate(log=False))
            else:
                widget = tk.Entry(self.fields, font=(FONT, 13), bd=0, bg=t["pill"], fg=t["text"],
                                  insertbackground=t["text"], highlightthickness=0)
                widget.insert(0, default)
                widget.pack(fill="x", ipady=7)
                widget.bind("<KeyRelease>", lambda e: self.calculate(log=False))
                widget.bind("<Return>", lambda e: self.calculate(log=True))
            self.widgets[key] = widget

    def get_values(self):
        values = {}
        for key, widget in self.widgets.items():
            values[key] = widget.get("1.0", "end").strip() if isinstance(widget, tk.Text) else widget.get().strip()
        return values

    def on_schema(self, event=None):
        index = self.combo.current()
        self.schema = self.schemas[index]
        self.app.form_index[self.group] = index
        self.build_fields()
        self.calculate(log=False)

    def reset(self):
        self.build_fields()
        self.calculate(log=False)

    def calculate(self, log=False):
        values = self.get_values()
        try:
            rows = self.schema["run"](values)
        except CalcError as error:
            self.show_message(str(error))
            return
        except Exception:
            self.show_message("Please check the values you entered")
            return
        self.show_rows(rows)
        if log:
            summary = ", ".join(v for v in list(values.values())[:3])
            self.app.add_history(self.group, f'{self.schema["name"]}: {summary}', f"{rows[0][0]}: {rows[0][1]}")

    def show_message(self, text):
        for child in self.results.winfo_children():
            child.destroy()
        tk.Label(self.results, text=text, font=(FONT, 11), bg=self.app.t["panel"], fg=self.app.t["muted"],
                 wraplength=360, justify="left", anchor="w").pack(fill="x", padx=14, pady=14)

    def show_rows(self, rows):
        t = self.app.t
        for child in self.results.winfo_children():
            child.destroy()
        label, value = rows[0]
        tk.Label(self.results, text=label, font=(FONT, 10), anchor="w", bg=t["panel"], fg=t["muted"]).pack(
            fill="x", padx=14, pady=(12, 0))
        tk.Label(self.results, text=value, font=(FONT, 24 if len(value) < 16 else 16), anchor="w", bg=t["panel"],
                 fg=t["text"], wraplength=370, justify="left").pack(fill="x", padx=14, pady=(0, 8))
        for label, value in rows[1:]:
            row = tk.Frame(self.results, bg=t["panel"])
            row.pack(fill="x", padx=14, pady=2)
            tk.Label(row, text=label, font=(FONT, 11), anchor="w", bg=t["panel"], fg=t["muted"]).pack(side="left")
            tk.Label(row, text=value, font=(FONT, 11, "bold"), anchor="e", bg=t["panel"], fg=t["text"],
                     wraplength=240, justify="right").pack(side="right")

    def focus(self):
        pass


class GraphPanel:
    """Plot up to two functions of x.  Drag to pan, scroll to zoom, hover to read values."""
    W, H = 404, 410

    def __init__(self, app, parent, mode):
        self.app, self.engine = app, app.engine
        t = app.t
        self.frame = tk.Frame(parent, bg=t["bg"])
        st = app.graph
        self.vars = {k: tk.StringVar(value=st.get(k, d)) for k, d in
                     (("f1", "sin(x)"), ("f2", ""), ("xmin", "-10"), ("xmax", "10"))}
        box = tk.Frame(self.frame, bg=t["bg"])
        box.pack(fill="x", padx=18, pady=(8, 0))
        for key, tag in (("f1", "y₁ ="), ("f2", "y₂ =")):
            row = tk.Frame(box, bg=t["bg"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=tag, font=(FONT, 12), width=4, anchor="w", bg=t["bg"], fg=t["muted"]).pack(side="left")
            entry = tk.Entry(row, textvariable=self.vars[key], font=(FONT, 13), bd=0, bg=t["pill"], fg=t["text"],
                             insertbackground=t["text"], highlightthickness=0)
            entry.pack(side="left", fill="x", expand=True, ipady=6)
            entry.bind("<Return>", self.plot)
            if key == "f1":
                self.first_entry = entry
        row = tk.Frame(box, bg=t["bg"])
        row.pack(fill="x", pady=3)
        for key, tag in (("xmin", "x from"), ("xmax", "to")):
            tk.Label(row, text=tag, font=(FONT, 11), anchor="w", bg=t["bg"], fg=t["muted"]).pack(side="left", padx=(0, 6))
            entry = tk.Entry(row, textvariable=self.vars[key], font=(FONT, 12), width=7, bd=0, bg=t["pill"],
                             fg=t["text"], insertbackground=t["text"], highlightthickness=0)
            entry.pack(side="left", ipady=5, padx=(0, 12))
            entry.bind("<Return>", self.plot)
        RoundButton(row, "Plot", self.plot, app.colors("eq"), font=(FONT, 12), height=34, width=74,
                    bg=t["bg"]).pack(side="right")
        self.canvas = tk.Canvas(self.frame, width=self.W, height=self.H, bg=t["panel"], highlightthickness=0)
        self.canvas.pack(padx=18, pady=(8, 4))
        self.info = tk.Label(self.frame, text="Drag to move · scroll to zoom", font=(FONT, 11), anchor="w",
                             bg=t["bg"], fg=t["muted"])
        self.info.pack(fill="x", padx=20)
        zoom = tk.Frame(self.frame, bg=t["bg"])
        zoom.pack(pady=(4, 8))
        for text, command in (("−", lambda: self.zoom(1.4)), ("+", lambda: self.zoom(1 / 1.4)), ("Reset", self.reset)):
            RoundButton(zoom, text, command, app.colors("chip"), font=(FONT, 13), height=36,
                        width=70, bg=t["bg"]).pack(side="left", padx=4)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<ButtonPress-1>", self.drag_start)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<MouseWheel>", lambda e: self.zoom(1.2 if e.delta < 0 else 1 / 1.2, e.x))
        self.canvas.bind("<Button-4>", lambda e: self.zoom(1 / 1.2, e.x))
        self.canvas.bind("<Button-5>", lambda e: self.zoom(1.2, e.x))
        self.view = None
        self.nodes = []
        self.frame.after(30, self.plot)

    # ---- maths -----------------------------------------------------------------
    def value_at(self, node, x):
        try:
            y = self.engine.run(node, {"x": x})
            return y if isinstance(y, (int, float)) and math.isfinite(y) else None
        except CalcError:
            return None

    @staticmethod
    def nice_step(raw):
        exp = math.floor(math.log10(raw))
        fraction = raw / 10 ** exp
        return (1 if fraction < 1.5 else 2 if fraction < 3.5 else 5 if fraction < 7.5 else 10) * 10 ** exp

    def plot(self, event=None):
        t, st = self.app.t, self.app.graph
        c = self.canvas
        try:
            xmin, xmax = (float(self.engine.evaluate(self.vars[k].get())) for k in ("xmin", "xmax"))
            if not xmin < xmax:
                raise CalcError("x 'from' must be smaller than 'to'")
            self.nodes = [self.engine.compile(self.vars[k].get()) for k in ("f1", "f2") if self.vars[k].get().strip()]
        except CalcError as error:
            self.info.config(text=str(error))
            return
        for key, var in self.vars.items():
            st[key] = var.get()
        old_angle, self.engine.angle = self.engine.angle, "rad"          # graphs use radians
        try:
            xs = [xmin + i * (xmax - xmin) / (self.W - 1) for i in range(self.W)]
            curves = [[self.value_at(node, x) for x in xs] for node in self.nodes]
        finally:
            self.engine.angle = old_angle
        values = sorted(v for curve in curves for v in curve if v is not None)
        if values:
            lo, hi = values[int(len(values) * 0.02)], values[int(len(values) * 0.98)]
        else:
            lo, hi = -1.0, 1.0
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1
        pad = (hi - lo) * 0.12
        ymin, ymax = lo - pad, hi + pad
        self.view = (xmin, xmax, ymin, ymax)
        px = lambda x: (x - xmin) / (xmax - xmin) * self.W
        py = lambda y: self.H - (y - ymin) / (ymax - ymin) * self.H
        c.delete("all")
        for axis, (a, b, size, to_px) in enumerate(((xmin, xmax, self.W, px), (ymin, ymax, self.H, py))):
            step = self.nice_step((b - a) / 6)
            k = math.ceil(a / step)
            while k * step <= b:
                v, p = k * step, to_px(k * step)
                line = (p, 0, p, self.H) if axis == 0 else (0, p, self.W, p)
                c.create_line(*line, fill=t["line"], width=2 if abs(v) < step / 2 else 1)
                if abs(v) > step / 2:
                    where = (p + 3, min(max(py(0), 14), self.H - 8) + 2) if axis == 0 else (
                        min(max(px(0), 20), self.W - 22) + 3, p - 7)
                    c.create_text(*where, text=f"{v:g}", fill=t["muted"], font=(FONT, 8), anchor="w" if axis == 0 else "w")
                k += 1
        if xmin < 0 < xmax:
            c.create_line(px(0), 0, px(0), self.H, fill=t["muted"], width=1)
        if ymin < 0 < ymax:
            c.create_line(0, py(0), self.W, py(0), fill=t["muted"], width=1)
        for number, curve in enumerate(curves):
            color = t["text"] if number == 0 else t["muted"]
            segment, previous = [], None
            for x, y in zip(xs, curve):
                if y is None or (previous is not None and abs(y - previous) > 2 * (ymax - ymin)):
                    if len(segment) >= 4:
                        c.create_line(*segment, fill=color, width=2, smooth=False)
                    segment = []
                if y is not None:
                    segment += [px(x), max(-5000, min(5000, py(y)))]
                previous = y
            if len(segment) >= 4:
                c.create_line(*segment, fill=color, width=2)
        self.info.config(text="Drag to move · scroll to zoom")

    # ---- mouse and zoom ----------------------------------------------------------
    def hover(self, event):
        if not self.view or not self.nodes:
            return
        xmin, xmax, ymin, ymax = self.view
        x = xmin + event.x / self.W * (xmax - xmin)
        old_angle, self.engine.angle = self.engine.angle, "rad"
        try:
            ys = [self.value_at(node, x) for node in self.nodes]
        finally:
            self.engine.angle = old_angle
        self.canvas.delete("marker")
        parts = [f"x = {x:.4g}"]
        for number, y in enumerate(ys):
            if y is None:
                continue
            parts.append(f"y{'₁₂'[number]} = {y:.4g}")
            py = self.H - (y - ymin) / (ymax - ymin) * self.H
            self.canvas.create_oval(event.x - 4, py - 4, event.x + 4, py + 4, outline=self.app.t["text"],
                                    fill=self.app.t["panel"], width=2, tags="marker")
        self.info.config(text="   ".join(parts))

    def drag_start(self, event):
        self.drag_x = event.x

    def drag(self, event):
        if not self.view:
            return
        xmin, xmax = self.view[:2]
        shift = (self.drag_x - event.x) / self.W * (xmax - xmin)
        self.drag_x = event.x
        self.set_range(xmin + shift, xmax + shift)

    def zoom(self, factor, at_pixel=None):
        if not self.view:
            return
        xmin, xmax = self.view[:2]
        centre = (xmin + xmax) / 2 if at_pixel is None else xmin + at_pixel / self.W * (xmax - xmin)
        self.set_range(centre - (centre - xmin) * factor, centre + (xmax - centre) * factor)

    def set_range(self, xmin, xmax):
        if xmax - xmin < 1e-6 or xmax - xmin > 1e6:
            return
        self.vars["xmin"].set(f"{xmin:.6g}")
        self.vars["xmax"].set(f"{xmax:.6g}")
        self.plot()

    def reset(self):
        self.set_range(-10, 10)

    def focus(self):
        self.first_entry.focus_set()


# ============================================================================
# START THE PROGRAM
# ============================================================================
App.PANELS = {"123": KeypadPanel, "fx": KeypadPanel, "Convert": ConverterPanel, "Programmer": ProgrammerPanel,
              "Statistics": FormPanel, "Finance": FormPanel, "Date": FormPanel, "Graph": GraphPanel}


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()