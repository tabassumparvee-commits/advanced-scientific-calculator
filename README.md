# Advanced Calculator (Python + Tkinter)

A phone-style calculator for the desktop with eight modes, built with only the
Python standard library (no `pip install` needed).

## Run
```
python advanced_calculator.py
```
Needs Python 3.10 or newer with Tkinter (included with the normal Python / Anaconda installers).

## Modes
| Mode | What it does |
|---|---|
| **123** | Basic keypad, smart brackets, % that works like a phone (`200+10%` = 220) |
| **fx** | Scientific: sin/cos/tan and inverses, hyperbolic, log, ln, powers, roots, n!, nPr, nCr, gcd, lcm, π, e, memory keys, 2nd functions, Deg/Rad, Ans, EXP |
| **Convert** | 14 categories (Length, Weight, Temperature, Volume, Speed, Time, Area, Data, Fuel, Power, Energy, Pressure, Angle, Force), searchable unit picker, swap, live result |
| **Programmer** | HEX / DEC / OCT / BIN, AND OR XOR NOT, shifts, QWORD to BYTE word sizes |
| **Statistics** | Mean, median, mode, quartiles, standard deviation, linear regression, normal and binomial distributions |
| **Finance** | EMI, SIP, compound and simple interest, GST (add / remove), discount, profit and loss, percentages (Indian ₹ grouping) |
| **Date** | Difference between dates, add / subtract, age, day of week, working days |
| **Graph** | Plot two functions of x, drag to pan, scroll to zoom, hover to read values |

## Extras
Live answer preview while typing, history (saved between runs), dark and light themes
(black / grey / white), rounded buttons, full keyboard support
(Enter or `=` to calculate, Esc or Delete to clear).

## How the code is organised
1. Settings and colour themes
2. Maths engine: a safe expression evaluator (no raw `eval`)
3. Unit data for the converter
4. Helpers for finance, dates and statistics
5. Custom widgets: rounded buttons, mode pill, list picker
6. The application and its panels
