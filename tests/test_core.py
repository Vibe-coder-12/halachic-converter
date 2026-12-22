"""Checks that the Android app's calculations (halachic_core.py) still give exactly the
same answers as the Windows app (halachic_converter.py).

Run from the project folder:   python tests/test_core.py

- Reads the Windows app from ../Halachic converter/halachic_converter.py
  (or the file named by the DESKTOP_APP environment variable).
- Opens the Windows app hidden and compares what its screens show with the text
  halachic_core makes, for every tab, unit, opinion and switch, the Converter and the
  calculator. Uses a temporary data folder and fake downloads: no internet needed.
"""
import importlib.util, os, sys, json, re, random, tempfile, threading, time, traceback
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
DESKTOP = os.environ.get('DESKTOP_APP', os.path.join(os.path.dirname(PROJECT), "Halachic converter",
                                                     "halachic_converter.py"))
DATA = tempfile.mkdtemp(prefix="halachic_android_test_")
os.environ['APPDATA'] = DATA   # the Windows app makes its data folder here, not in the real one
sys.path.insert(0, PROJECT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

# The Windows app imports its own halachic_core.py, which has the same name as this project's:
# load it from the Windows folder, then forget it, so "import halachic_core" below gets this one
sys.path.insert(0, os.path.dirname(DESKTOP))
hc = load(DESKTOP, "desktop_app")
hcore = hc.core   # the Windows app's calculations, prices and saved files
sys.path.remove(os.path.dirname(DESKTOP))
del sys.modules['halachic_core']
import halachic_core as core
core.set_data_dir(os.path.join(DATA, "android"))
hcore.set_data_dir(os.path.join(DATA, "desktop"))

def no_network(*a, **k):
    raise AssertionError("a test tried to use the network")
hcore._price_session.get = core._price_session.get = no_network
hcore.prefetch_prices = core.prefetch_prices = lambda: None

results = {}   # section -> [passed, failures list]
def check(section, cond, what):
    r = results.setdefault(section, [0, []])
    if cond: r[0] += 1
    else: r[1].append(what)

NOW = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
AMOUNTS = [0, 1e-8, 0.001, 0.25, 0.5, 1, 2, 3, 7.25, 10, 99.99, 100, 1234.5678, 99999.999, 12345678, 99999999]

# ─── 1. The same data ───
S = "1 Same data tables"
for name in ("etzba_shittos", "MAIN_OPINIONS", "hierarchy", "unit_conversion", "volume_shittos",
             "volume_unit_factors", "weight_unit_factors", "modern_units", "coin_units", "perutah_weights",
             "weight_shittos", "area_unit_factors", "HEBREW_NAMES", "ENGLISH_NAMES", "CONVERTER_CATEGORIES",
             "CURRENCIES", "CURRENCY_SYMBOLS", "TROY_OUNCE_IN_GRAMS", "XML_API_URL", "FX_SOURCES", "FX_MAX_AGE",
             "THREE_DECIMAL_UNITS", "MAX_DECIMALS", "TINY_TEXT", "ROUNDING_THRESHOLD", "HISTORY_MAX",
             "NUM_START", "NUM_END"):
    check(S, getattr(core, name) == getattr(hcore, name), f"{name} differs from the Windows app")
check(S, list(core.MEASURE_TABS) == list(hcore.MEASURE_TABS), "the tabs differ")
for key, spec in hcore.MEASURE_TABS.items():
    mine = core.MEASURE_TABS[key]
    for field, value in spec.items():
        if field == 'convert':
            check(S, mine[field].__name__ == value.__name__, f"tab {key}: convert function differs")
        else:
            check(S, mine.get(field) == value, f"tab {key}: {field} differs")
    check(S, set(mine) == set(spec), f"tab {key}: different settings")

# ─── 2. Every conversion ───
S = "2 Same conversions"
for fname, units, opinions in (("convert_length", hcore.unit_conversion, hcore.etzba_shittos),
                               ("convert_area", hcore.area_unit_factors, hcore.etzba_shittos),
                               ("convert_volume", hcore.volume_unit_factors, hcore.volume_shittos),
                               ("convert_weight", hcore.weight_unit_factors, hcore.weight_shittos),
                               ("convert_perutah", hcore.coin_units, hcore.perutah_weights)):
    for unit in units:
        for op in opinions:
            for imp in (False, True):
                for a in AMOUNTS:
                    mine, theirs = getattr(core, fname)(a, unit, op, imp), getattr(hcore, fname)(a, unit, op, imp)
                    check(S, mine == theirs, f"{fname}({a}, {unit}, {op}, {imp}): {mine!r} vs {theirs!r}")

# ─── 3. Number formatting ───
S = "3 Same number formatting"
values = AMOUNTS + [-1, -0.5, 1e-12, 4e-10, 0.004, 0.0049999, 2.675, 2.345, 1000.00001, 1e6, 1e12, 123456.789]
for v in values:
    for unit in ('cm', 'kg', 'L', 'ml', 'g'):
        check(S, core.format_measure(v, unit) == hcore.format_measure(v, unit), f"format_measure({v}, {unit})")
    check(S, core.format_measure(v, 'g', decimals=3) == hcore.format_measure(v, 'g', decimals=3), f"format_measure 3dp {v}")
    for sym in ('£', '$', '€', '₪'):
        check(S, core.format_money(v, sym) == hcore.format_money(v, sym), f"format_money({v}, {sym})")
    for q in (False, True):
        check(S, core.format_number(v, q) == hcore.format_number(v, q), f"format_number({v}, {q})")
for text in ("12.5 cm", "1,234.56 kg", "less than 0.000000001 cm", "£3.10", "1 Etzba = 0.25 Tefach", ""):
    check(S, core.mark_numbers(text) == hcore.mark_numbers(text), f"mark_numbers({text!r})")
for ts in (None, NOW, datetime(2026, 7, 1, 12, 0, 0), datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)):
    check(S, core.format_price_time(ts) == hcore.format_price_time(ts), f"format_price_time({ts})")

# ─── 4. Amount box rules ───
S = "4 Same Amount box rules"
app = hc.HalachicConverterApp(); app.withdraw()
errors = []
app.report_callback_exception = lambda t, e, tb: errors.append("".join(traceback.format_exception(t, e, tb))[-600:])
import tkinter as tk
for text in ("", "0", "12345678", "123456789", ".5", "1.12345678", "1.123456789", "1.2.3", "-1", "1e5",
             "abc", " 1", ".", "00012", "1.", "nan"):
    check(S, core.valid_amount(text) == app._validate_amount(text), f"valid_amount({text!r})")
    check(S, repr(core.read_amount(text)) == repr(app._read_amount(tk.StringVar(value=text))), f"read_amount({text!r})")
for clip in ("2.4", "1,234", " 7 ", "-5", "1e5", "1.5e-3", "hello", "", "12,345,678.9", "--1"):
    app._set_clipboard(clip)
    check(S, core.clipboard_number(clip) == app._clipboard_number(), f"clipboard_number({clip!r})")
for number, want in (("2.4", "2.4"), ("1234", "1234"), ("0.123456789", "0.12345679"), ("-5", None),
                     ("123456789", None), ("1e5", "100000"), ("12345678.123456789", "12345678.12345679")):
    check(S, core.amount_from_paste(number) == want, f"amount_from_paste({number!r}) = {core.amount_from_paste(number)!r}")

# ─── 5. What every screen shows ───
S = "5 Same screens"
fake_price = {'USD': 40.0, 'EUR': 37.0, 'GBP': 32.0}
hcore.fetch_silver_price = lambda cur, *a: (fake_price[cur], NOW, cur)
hcore.fetch_exchange_rates = lambda: ({'ILS': 3.25, 'GBP': 0.8, 'EUR': 0.92}, NOW, True)
core.fetch_silver_price, core.fetch_exchange_rates = hcore.fetch_silver_price, hcore.fetch_exchange_rates

def desktop_text(w):
    return w.get("1.0", "end-1c")

def as_desktop_shows(text):
    """What the Windows app's text boxes hold for this text: markers removed,
    Hebrew names reversed (that is how it gets Windows to draw them right)."""
    text = text.replace(core.NUM_START, '').replace(core.NUM_END, '')
    # Spaces inside a name are no-break spaces there, so a name is never split over two lines
    return core.HEBREW_RE.sub(lambda m: m.group()[::-1].replace(' ', ' '), text)

def price_now(currency):
    if currency == 'ILS':
        return core.fetch_silver_price_ils()
    return core.fetch_silver_price(currency)

for title, tab in app.measure_tabs.items():
    spec = tab.spec
    opinions = [None] if tab.opinion is None else spec['opinions']
    currencies = hcore.CURRENCIES if spec.get('priced') else [None]
    has_all_switch = spec.get('multi') and len(spec.get('main', hcore.MAIN_OPINIONS)) < len(spec['opinions'])
    for hebrew in (False, True):
        app.hebrew.set(hebrew)
        for unit in spec['units']:
            tab.unit.set(unit)
            for op in opinions:
                if op: tab.opinion.set(op)
                for imp in (False, True):
                    tab.imperial.set(imp)
                    for allop in ((False, True) if has_all_switch else (False,)):
                        tab.all_opinions.set(allop)
                        for cur in currencies:
                            if cur: app.currency_var.set(cur)
                            for amount in ("2.5", "1234"):
                                tab.amount.set(amount)
                                tab.recalc(now=True)
                                where = f"{title}/{unit}/{op}/imp={imp}/all={allop}/heb={hebrew}/{cur}/{amount}"
                                a = float(amount)
                                if spec.get('priced'):
                                    query, weight, grams, _ = core.coin_parts(a, unit, op, imp, hebrew)
                                    price = price_now(cur)
                                    value = core.coin_value(grams, *price[:3], cur, *price[3:])
                                    mine = core.coin_text(query, op, weight, *value, hebrew)
                                else:
                                    mine, _ = core.measure_text(spec, a, unit, op, imp, allop, hebrew)
                                theirs = desktop_text(tab.result_text).replace(hc.LRM, '')
                                check(S, as_desktop_shows(mine) == theirs, f"result at {where}:\n{as_desktop_shows(mine)!r}\nvs\n{theirs!r}")
                                eq = core.equivalences_text(spec['units'], a, unit, hebrew)
                                check(S, as_desktop_shows(eq) == desktop_text(tab.equiv_text), f"list at {where}")
app.hebrew.set(False)

# Converter: every category, every pair of units, both languages
app.nb.select(5)
for cat, data in hcore.CONVERTER_CATEGORIES.items():
    app.category_var.set(cat)
    units = core.converter_units(cat)
    check(S, list(app.from_unit_menu.english_values) == units, f"{cat}: unit lists differ")
    for hebrew in (False, True):
        app.hebrew.set(hebrew)
        for fu in units:
            for tu in units:
                for amount in ("3.5",):
                    app.converter_amt.set(amount); app.from_unit_var.set(fu); app.to_unit_var.set(tu)
                    app.calc_converter(now=True)
                    mine, _ = core.converter_text(cat, float(amount), fu, tu, hebrew)
                    theirs = desktop_text(app.converter_result_text)
                    check(S, as_desktop_shows(mine) == theirs, f"Converter {cat} {amount} {fu}->{tu} heb={hebrew}:\n{as_desktop_shows(mine)!r}\nvs\n{theirs!r}")
app.hebrew.set(False)
app.category_var.set('Length')

# Coin notes: offline, other currency, no rate, no price
old = NOW - timedelta(hours=2)
for fetch, rates, cur in ((lambda c, *a: (32.0, old, c), lambda: ({'ILS': 3.25, 'GBP': .8, 'EUR': .92}, NOW, True), 'GBP'),
                          (lambda c, *a: (32.0, NOW, 'GBP'), lambda: ({}, NOW, True), 'EUR'),
                          (lambda c, *a: (40.0, NOW, 'USD'), lambda: ({'ILS': 3.25, 'GBP': .8, 'EUR': .92}, old, False), 'ILS'),
                          (lambda c, *a: (40.0, old, 'USD'), lambda: ({'ILS': 3.25, 'GBP': .8, 'EUR': .92}, old, False), 'ILS'),
                          (lambda c, *a: (40.0, NOW, 'USD'), lambda: (None, None, False), 'ILS'),
                          (lambda c, *a: (None, None, None), lambda: (None, None, False), 'GBP')):
    hcore.fetch_silver_price = core.fetch_silver_price = fetch
    hcore.fetch_exchange_rates = core.fetch_exchange_rates = rates
    C = app.measure_tabs['Coins']
    app.currency_var.set(cur); C.amount.set('3'); C.recalc(now=True)
    query, weight, grams, _ = core.coin_parts(3.0, C.unit.get(), C.opinion.get(), C.imperial.get(), False)
    mine = core.coin_text(query, C.opinion.get(), weight, *core.coin_value(grams, *price_now(cur)[:3], cur, *price_now(cur)[3:]), False)
    check(S, as_desktop_shows(mine) == desktop_text(C.result_text), f"coin note {cur}: {mine!r} vs {desktop_text(C.result_text)!r}")
hcore.fetch_silver_price = core.fetch_silver_price = lambda cur, *a: (fake_price[cur], NOW, cur)
hcore.fetch_exchange_rates = core.fetch_exchange_rates = lambda: ({'ILS': 3.25, 'GBP': 0.8, 'EUR': 0.92}, NOW, True)
app.currency_var.set('GBP')

# ─── 6. Calculator: the same keys give the same display ───
S = "6 Same calculator"
app.nb.select(6)
keys = {b.cget("text"): b for b in app.calc_tab.winfo_children()[0].winfo_children()[1].winfo_children()}
check(S, set(keys) == {k for row in core.CALC_KEYS for k in row}, "the keys differ")
for label, button in keys.items():
    info = button.grid_info()
    check(S, core.CALC_KEYS[int(info['row'])][int(info['column'])] == label, f"key {label} is in a different place")
app.calc_history.clear(); app.save_history()
calc = core.Calculator(history=[])

def desktop_state():
    return (app.current_input, app.last_result, app.calc_repeat, app.calc_answer_shown,
            app.calc_display.get("1.0", "end-1c"), list(app.calc_history))

def my_state():
    return (calc.current_input, calc.last_result, calc.repeat, calc.answer_shown,
            calc.display_input() + "\n" + calc.result_text(), list(calc.history))

def press_both(label):
    keys[label].invoke()
    calc.press(core.CALC_SYMBOLS.get(label, label))

def typed_both(ch):
    app.event_generate("<Key>", keysym={"(": "parenleft", ")": "parenright"}[ch], when="now")
    calc.press(ch)

def paste_both(number):
    app._set_clipboard(number)
    app.event_generate("<Control-v>", when="now")
    calc.paste(number)

fixed = [["C", "1", "+", "2", "×", "3", "="], ["C", "1", "0", "÷", "4", "="], ["C", "1", "6", "√"],
         ["C", "5", "0", "%"], ["C", "3", "x²"], ["C", "2", "x³"], ["C", "4", "+/-"], ["C", "×", "5", "="],
         ["C", "÷", "%", "2", "="], ["C", "-", "5", "="], ["C", "0", ".", *["0"] * 10, "1", "="],
         ["C", "5", "+", "×", "2", "="], ["C", "1", "2", "3", "⌫"], ["C", "1", "2", "+", "3", "4", "CE"],
         ["C", "5", "+", "3", "=", "="], ["C", "2", "×", "3", "=", "=", "="], ["C", "1", ".", ".", "5", "="],
         ["C", "8", "=", "3"], ["C", "8", "=", "+", "2", "="], ["C", "5", "0", "+", "1", "0", "%"],
         ["C", "5", "0", "÷", "1", "0", "%"], ["C", "5", "%", "%"], ["C", "8", "÷", "0", "="],
         ["C", "4", "+/-", "√"], ["C", *list("999999999999999"), "×", *list("999999999999999"), "="],
         ["C", *list("1234567890123456")], ["C", *(["9"] * 15), "x²", "x²", "x²", "x²"]]
for seq in fixed:
    for label in seq:
        press_both(label)
        check(S, my_state() == desktop_state(), f"{' '.join(seq)} at {label}: {my_state()} vs {desktop_state()}")
press_both("C")
for label in ("(", "2", "+", "3", ")", "×", "4", "="):
    typed_both(label) if label in "()" else press_both(label)
check(S, my_state() == desktop_state(), f"brackets: {my_state()} vs {desktop_state()}")
for setup, number in ((["C", "3", "+"], "1234.5"), (["C", "7"], "2.5"), (["C", *["9"] * 15, "+"], "123456789012345678")):
    for label in setup:
        press_both(label)
    paste_both(number)
    check(S, my_state() == desktop_state(), f"paste {number} after {setup}: {my_state()} vs {desktop_state()}")

rng = random.Random(1)
labels = [k for row in core.CALC_KEYS for k in row]
weights = [1 if k in ('C', 'CE', '√', 'x²', 'x³', '+/-', '%', '⌫') else 4 for k in labels]
for n in range(400):
    seq = rng.choices(labels, weights, k=rng.randint(3, 22))
    for i, label in enumerate(seq):
        press_both(label)
        if rng.random() < 0.03:
            paste_both(rng.choice(["5", "0.25", "1234", "1e+30"]))
        if my_state() != desktop_state():
            check(S, False, f"random keys {' '.join(seq[:i + 1])}: {my_state()} vs {desktop_state()}")
            press_both("C"); calc.repeat = app.calc_repeat = None
            calc.answer_shown = app.calc_answer_shown = False
            break
    else:
        check(S, True, "")
saved = json.load(open(hcore.HISTORY_FILE, encoding='utf-8'))
core.save_history(calc.history)
check(S, json.load(open(core.HISTORY_FILE, encoding='utf-8')) == saved, "saved history files differ")
check(S, core.load_history() == hcore.load_history(), "history read back differently")

check("7 No errors in the Windows app", not errors, f"{len(errors)} errors, first: {errors[:1]}")
app.destroy()

# ─── 8. Silver price and exchange rate downloads (same fake replies) ───
S = "8 Same downloads"
desk = load(os.path.join(os.path.dirname(DESKTOP), "halachic_core.py"), "desktop_fetch")   # a fresh copy
desk.set_data_dir(os.path.join(DATA, "desktop_fetch"))
mine = load(os.path.join(PROJECT, "halachic_core.py"), "core_fetch")
mine.set_data_dir(os.path.join(DATA, "fetch"))
class R:
    def __init__(s, text=None, body=None): s.text, s.body = text, body
    def raise_for_status(s): pass
    def json(s): return s.body
xml = lambda kg: f'<x><pitch><sellPrices><price limit="{kg}"/></sellPrices></pitch></x>'
def bv_ok(url, params=None, **k):
    return R(text=xml({'USD': 1400, 'EUR': 1290, 'GBP': 1070}[params['considerationCurrency']]))
def bv_fail(url, **k):
    raise ConnectionError("offline")
def bv_only_gbp(url, params=None, **k):
    if params['considerationCurrency'] != 'GBP': raise ConnectionError("x")
    return R(text=xml(1070))
def fx(ok_sources):
    def get(url, **k):
        if not any(s in url for s in ok_sources): raise ConnectionError("blocked")
        return R(body={'rates': {'ILS': 3.3 if 'er-api' in url else 3.25, 'GBP': 0.8, 'EUR': 0.92, 'USD': 1}})
    return get
def both(action):
    out = []
    for mod in (desk, mine):
        try: out.append(action(mod))
        except Exception as e: out.append(f"ERROR {e!r}")
    return out
def same(a, b):
    """Equal, allowing timestamps taken a second or two apart."""
    if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
        return all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, datetime) and isinstance(b, datetime):
        return abs(a - b) < timedelta(seconds=5)
    return a == b
def age_cache(mod, attr, **delta):
    path = getattr(mod, attr)
    c = json.load(open(path)); c['timestamp'] = (NOW - timedelta(**delta)).isoformat(); json.dump(c, open(path, 'w'))
steps = [
    ("fresh download", lambda m: setattr(m._price_session, 'get', bv_ok) or m.fetch_silver_price('USD')),
    ("saved price reused", lambda m: setattr(m._price_session, 'get', bv_fail) or m.fetch_silver_price('EUR')),
    ("offline fallback", lambda m: age_cache(m, 'CACHE_FILE', hours=1) or m.fetch_silver_price('GBP')),
    ("no cache, offline", lambda m: os.remove(m.CACHE_FILE) or m.fetch_silver_price('USD')),
    ("only GBP downloads", lambda m: setattr(m._price_session, 'get', bv_only_gbp) or m.fetch_silver_price('EUR')),
    ("damaged cache", lambda m: open(m.CACHE_FILE, 'w').write("{x") and setattr(m._price_session, 'get', bv_ok) or m.fetch_silver_price('USD')),
    ("ILS price", lambda m: setattr(m._price_session, 'get', lambda url, params=None, **k: bv_ok(url, params) if params else fx(['frankfurter'])(url)) or m.fetch_silver_price_ils()),
    ("rates saved", lambda m: setattr(m._price_session, 'get', fx([])) or m.fetch_exchange_rates()),
    ("backup source", lambda m: os.remove(m.FX_CACHE_FILE) or setattr(m._price_session, 'get', fx(['er-api'])) or m.fetch_exchange_rates()),
    ("old rates offline", lambda m: age_cache(m, 'FX_CACHE_FILE', days=3) or setattr(m._price_session, 'get', fx([])) or m.fetch_exchange_rates()),
    ("no rates", lambda m: os.remove(m.FX_CACHE_FILE) or m.fetch_exchange_rates()),
    ("strange reply", lambda m: setattr(m._price_session, 'get', lambda url, **k: R(body={'error': 'x'})) or m.fetch_exchange_rates()),
    ("ILS without rates", lambda m: setattr(m._price_session, 'get', lambda url, params=None, **k: bv_ok(url, params) if params else R(body={})) or m.fetch_silver_price_ils()),
]
for what, action in steps:
    a, b = both(action)
    check(S, same(a, b), f"{what}: Windows {a!r} vs Android {b!r}")
# Android only: max_age=timedelta(0) (the ↻ button) downloads even when the saved price is recent
calls = []
def counting(url, params=None, **k):
    calls.append(params['considerationCurrency'])
    return bv_ok(url, params)
mine._price_session.get = counting
mine.fetch_silver_price('USD')
calls.clear()
mine.fetch_silver_price('USD')
check(S, not calls, "a recent saved price wasn't reused")
calls.clear()
p_, ts_, cur_ = mine.fetch_silver_price('USD', max_age=timedelta(0))
check(S, len(calls) == 3 and cur_ == 'USD', f"max_age=0 didn't download a new price: {calls}")
for name in ("CACHE_FILE", "FX_CACHE_FILE"):
    da, db = (json.load(open(getattr(m, name))) if os.path.exists(getattr(m, name)) else None for m in (desk, mine))
    if da and db:
        da.pop('timestamp', None); db.pop('timestamp', None)
    check(S, da == db, f"{name} contents differ: {da} vs {db}")

# ─── 9. Saved settings ───
S = "9 Saved settings"
for text, want in (('{bad json', ('GBP', False)), ('{"currency": "XYZ"}', ('GBP', False)),
                   ('{"currency": "ILS", "hebrew": true}', ('ILS', True)), ('[]', ('GBP', False)),
                   ('{"currency": "USD", "hebrew": "yes"}', ('USD', False)), (None, ('GBP', False))):
    if text is None:
        os.remove(core.CONFIG_FILE)
    else:
        open(core.CONFIG_FILE, 'w').write(text)
    got = core.load_config()
    check(S, (got['currency'], got['hebrew']) == want, f"config {text!r} -> {got}")
saved = core.load_config(); saved.update(currency='EUR', hebrew=True, tab='Area')
saved['measure']['Length']['unit'] = 'Amah'; saved['converter'] = {'category': 'Volume', 'from': 'Log', 'to': 'ml'}
core.save_config(saved)
check(S, core.load_config() == saved, "settings not saved")
# The same settings rules as the Windows app (open tab and each tab's choices)
for text in ('{"currency": "ILS", "hebrew": true}', '{"tab": "Nonsense", "measure": {"Length": {"unit": "Mile"}, "Coins": ["x"]}}',
             '{"tab": "Weight", "converter": {"category": "Weight", "from": "Etzba", "to": "kg"}}', '[]', '{bad'):
    open(core.CONFIG_FILE, 'w').write(text); mine_cfg = core.load_config()
    open(hcore.CONFIG_FILE, 'w').write(text); theirs_cfg = hcore.load_config()
    check(S, mine_cfg == theirs_cfg, f"config {text!r}: {mine_cfg} vs Windows {theirs_cfg}")
for text in ('{bad', '[["1+1"], "x", 5]', '"text"', '[]'):
    open(core.HISTORY_FILE, 'w', encoding='utf-8').write(text)
    check(S, isinstance(core.load_history(), list), f"history {text!r} not read as a list")

# ─── 10. Hebrew drawn left to right ───
S = "10 Hebrew for the phone screen"
for english, hebrew in core.HEBREW_NAMES.items():
    shown = core.visual_order(hebrew)
    check(S, ' ' not in shown and shown.replace(core.NBSP, ' ') == hebrew[::-1], f"{english}: {shown!r}")
    check(S, core.logical_order(shown) == hebrew, f"{english}: read back as {core.logical_order(shown)!r}")
    line = f"1 {hebrew} = 0.25 {hebrew}: 3 cm"
    check(S, core.logical_order(core.visual_order(line)) == line, f"line with {english} doesn't read back")
check(S, core.visual_order("1 Etzba = 2 cm") == "1 Etzba = 2 cm", "English text changed")

# ─── Report ───
total_pass = sum(r[0] for r in results.values()); total_fail = sum(len(r[1]) for r in results.values())
for sec in sorted(results, key=lambda s: int(s.split()[0])):
    p, f = results[sec]
    print(f"{'PASS' if not f else 'FAIL'}  {sec}: {p} passed, {len(f)} failed")
    for what in f[:6]:
        print("      -", what[:400])
    if len(f) > 6: print(f"      ... and {len(f) - 6} more")
print(f"\nTOTAL: {total_pass} passed, {total_fail} failed")
sys.exit(1 if total_fail else 0)
