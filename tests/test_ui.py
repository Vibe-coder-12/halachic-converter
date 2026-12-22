"""Tests the Android app's screens (main.py) on the computer, in a hidden window.

Run from the project folder:   python tests/test_ui.py

- Uses a temporary data folder and fake downloads: no internet, real settings untouched.
- Every tab, unit, opinion and switch in both languages shows exactly the text
  halachic_core makes, drawn so that the Hebrew reads correctly.
- Everything fits a small phone screen (360 x 680), and the drop-downs, switches,
  tapping numbers, copy and paste, the calculator and its history all work.
"""
import os, sys, json, re, tempfile, time, traceback
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
DATA = tempfile.mkdtemp(prefix="halachic_android_ui_")
os.environ.update(APPDATA=DATA, KIVY_LOG_MODE='MIXED', KIVY_NO_ARGS='1',
                  KIVY_METRICS_DENSITY='1', KIVY_DPI='96')   # a hidden window reports no screen size
sys.path.insert(0, PROJECT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from kivy.config import Config
Config.set('graphics', 'window_state', 'hidden')
Config.set('kivy', 'log_level', 'warning')

import halachic_core as core
NOW = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
def no_network(*a, **k):
    raise AssertionError("a test tried to use the network")
core._price_session.get = no_network
core.prefetch_prices = lambda: None
fake_price = {'USD': 40.0, 'EUR': 37.0, 'GBP': 32.0}
core.fetch_silver_price = lambda cur, max_age=None: (fake_price[cur], NOW, cur)
core.fetch_exchange_rates = lambda: ({'ILS': 3.25, 'GBP': 0.8, 'EUR': 0.92}, NOW, True)

# Saved settings and history from "last time", to check they are read at start-up
APP_DIR = os.path.join(DATA, 'halachicconverter')
os.makedirs(APP_DIR)
json.dump({'currency': 'EUR', 'hebrew': False}, open(os.path.join(APP_DIR, 'config.json'), 'w'))
json.dump([["6×7", "42"]], open(os.path.join(APP_DIR, 'calc_history.json'), 'w', encoding='utf-8'))

import main
from main import to_markup
from kivy.base import EventLoop
from kivy.core.window import Window
from kivy.core.clipboard import Clipboard
from kivy.core.text import Label as CoreLabel
from kivy.metrics import dp, sp

results = {}
def check(section, cond, what):
    r = results.setdefault(section, [0, []])
    if cond: r[0] += 1
    else: r[1].append(what)

errors = []
def pump(seconds=0.05):
    end = time.time() + seconds
    while True:
        try:
            EventLoop.idle()
        except Exception:
            errors.append(traceback.format_exc()[-800:])
        if time.time() >= end:
            break

def plain(markup):
    """What a label shows, as text in normal reading order."""
    text = re.sub(r'\[/?(?:ref|font|b|color)[^\]]*\]', '', markup)
    text = text.replace('&bl;', '[').replace('&br;', ']').replace('&amp;', '&')
    return core.logical_order(text)

def unmarked(text):
    return text.replace(core.NUM_START, '').replace(core.NUM_END, '')

def dialogs(kind):
    return [w for w in Window.children if isinstance(w, kind)]

def menu_labels():
    found = dialogs(main.MenuDialog)
    return [b.text for b in reversed(found[0].ids.menu_items.children)] if found else []   # newest first

def press_menu(label):
    dialog = dialogs(main.MenuDialog)[0]
    matches = [b for b in dialog.ids.menu_items.children if b.text == label]
    if matches:
        matches[0].dispatch('on_release')
    else:
        check("5 Numbers, copy and paste", False, f"no {label!r} in menu {menu_labels()}")
        close_dialogs()
    pump(0.3)

def close_dialogs():
    for d in Window.children[:]:
        if isinstance(d, main.ModalView):
            d.dismiss(animation=False)
    pump(0.1)

class Touch:
    """A finger (or mouse button) on a widget, for calling its touch handlers."""
    def __init__(self, widget, button='left'):
        self.pos = widget.center
        self.x, self.y = self.pos
        self.button = button
        self.ud = {}
        self.profile, self.is_mouse_scrolling, self.grab_current = ['button'], False, None
        self.is_double_tap = self.is_triple_tap = False
        self.time_start = time.time()
    def grab(self, widget): pass
    def ungrab(self, widget): pass

def width_of(text, font='Heebo', size='16sp', bold=False):
    return CoreLabel(font_name=font, font_size=sp(float(size.rstrip('sp'))), bold=bold).get_extents(text)[0]

app = main.HalachicConverterApp()
app._run_prepare()
pump(0.5)

# ─── 1. Start-up ───
S = "1 Start-up"
check(S, tuple(Window.size) == (360, 680), f"window is {Window.size}")
check(S, os.path.normcase(app.user_data_dir) == os.path.normcase(APP_DIR), f"data folder {app.user_data_dir}")
check(S, core.CONFIG_FILE == os.path.join(APP_DIR, 'config.json'), "settings file not in the app folder")
check(S, app.currency_choice.value == 'EUR' and app.hebrew is False, "saved settings not read")
check(S, app.calc.history == [("6×7", "42")], f"saved history not read: {app.calc.history}")
check(S, list(app.tab_buttons) == ["Coins", "Length", "Volume", "Area", "Weight", "Converter", "Calculator"],
      f"tabs {list(app.tab_buttons)}")
check(S, app.sm.current == "Coins" and app.tab_buttons["Coins"].selected, "Coins not open at start")
for title, tab in app.measure_tabs.items():
    check(S, tab.result.logical.startswith("1 "), f"{title} shows nothing at start: {tab.result.logical!r}")
check(S, "1 Etzba according to:" in app.converter_result.logical, "Converter shows nothing")

# ─── 2. Every tab, unit, opinion and switch, both languages ───
S = "2 Every screen combination"
def shows(label, expected, where):
    check(S, label.logical == expected, f"{where}: {label.logical!r} expected {expected!r}")
    check(S, label.text == to_markup(expected, [], bold=label.main), f"{where}: drawn text differs")
    check(S, plain(label.text) == unmarked(expected), f"{where}: reads back as {plain(label.text)!r}")
for title, tab in app.measure_tabs.items():
    spec = tab.spec
    app.select_tab(title)
    opinions = [None] if tab.opinion is None else spec['opinions']
    currencies = core.CURRENCIES if spec.get('priced') else [None]
    all_switch = tab.all_opinions.parent is not None
    for hebrew in (False, True):
        app.hebrew_toggle.active = hebrew
        for unit in spec['units']:
            tab.unit.value = unit
            for op in opinions:
                if op: tab.opinion.value = op
                for imp in (False, True):
                    tab.imperial.active = imp
                    for allop in ((False, True) if all_switch else (False,)):
                        tab.all_opinions.active = allop
                        for cur in currencies:
                            if cur: app.currency_choice.value = cur
                            for amount in ("1", "2.5"):
                                tab.amount.text = amount
                                tab.recalc(now=True)
                                where = f"{title}/{unit}/{op}/imp={imp}/all={allop}/heb={hebrew}/{cur}/{amount}"
                                a = float(amount)
                                if spec.get('priced'):
                                    query, weight, grams, _ = core.coin_parts(a, unit, op, imp, hebrew)
                                    price = core.fetch_silver_price_ils() if cur == 'ILS' else core.fetch_silver_price(cur)
                                    expected = core.coin_text(query, op, weight, *core.coin_value(grams, *price[:3], cur, *price[3:]), hebrew)
                                else:
                                    expected = core.measure_text(spec, a, unit, op, imp, allop, hebrew)[0]
                                shows(tab.result, expected, where)
                                shows(tab.equiv, core.equivalences_text(spec['units'], a, unit, hebrew), where + " list")
            tab.unit.value = spec['default_unit']
        for choice in [tab.unit] + ([tab.opinion] if tab.opinion else []):
            check(S, choice.display_text == core.visual_order(core.unit_name(choice.value, hebrew)),
                  f"{title} drop-down shows {choice.display_text!r}")
    tab.imperial.active = tab.all_opinions.active = False
    tab.amount.text = "1"
    tab.recalc(now=True)
app.hebrew_toggle.active = False
app.currency_choice.value = 'GBP'
app.select_tab("Converter")
for cat in core.CONVERTER_CATEGORIES:
    app.category_choice.value = cat
    units = core.converter_units(cat)
    check(S, app.from_choice.values == units and app.to_choice.values == units, f"{cat}: unit lists wrong")
    for hebrew in (False, True):
        app.hebrew_toggle.active = hebrew
        for fu in units:
            for tu in units:
                app.from_choice.value, app.to_choice.value = fu, tu
                app.calc_converter(now=True)
                shows(app.converter_result, core.converter_text(cat, 1.0, fu, tu, hebrew)[0], f"Converter {cat} {fu}->{tu} heb={hebrew}")
app.hebrew_toggle.active = False
app.category_choice.value = 'Length'
for title, tab in app.measure_tabs.items():   # empty or unfinished amounts clear the results
    for text in ("", "."):
        tab.amount.text = text
        tab.recalc(now=True)
        check(S, tab.result.logical == "" and tab.equiv.logical == "", f"{title} not cleared for {text!r}")
    tab.amount.text = "1"
    tab.recalc(now=True)
pump(0.6)

# ─── 3. Everything fits, from a tiny phone to a big one, and with a large font size ───
S = "3 Layout fits every phone"
from kivy.metrics import Metrics
from main import text_width

def fits(text, font_name, font_px, room, bold=False):
    return text_width(text, font_name, font_px, bold) <= room + 1

def check_layout(where, check_choices):
    """Everything on every page fits the current window size."""
    W, H = Window.size
    for name, button in app.tab_buttons.items():
        check(S, fits(name, button.font_name, button.font_size, button.width - dp(4)), f"{where}: tab {name} doesn't fit")
        check(S, button.x >= -1 and button.right <= W + 1 and button.height >= dp(30), f"{where}: tab {name} off screen or too small")
    lang = app.hebrew_toggle
    check(S, lang.ids.lang_label.right <= lang.right + 1 and lang.right <= W + 1, f"{where}: Hebrew switch doesn't fit")
    for title in list(app.measure_tabs) + ["Converter"]:
        app.select_tab(title)
        pump(0.12)
        t = app.measure_tabs.get(title)
        rows = t.amount.parent.parent.parent.children if t else app.converter_amt.parent.parent.parent.children
        for row in rows:
            check(S, row.x >= -1 and row.right <= W + 1, f"{where} {title}: a row runs off the screen")
            for child in row.children:
                if isinstance(child, main.FieldLabel):
                    check(S, fits(child.text, child.font_name, child.font_size, child.width), f"{where} {title}: label {child.text!r} doesn't fit")
        if t:
            switches = t.imperial.parent
            check(S, max(w.right for w in switches.children) <= switches.right + 1, f"{where} {title}: switches don't fit")
            choices = [c for c in (t.unit, t.opinion) if c] + ([app.currency_choice] if title == "Coins" else [])
        else:
            choices = [app.from_choice, app.to_choice, app.category_choice]
        if check_choices:
            for choice in choices:
                label = choice.ids.label
                values = choice.values if t or choice is app.category_choice else sum(
                    (core.converter_units(c) for c in core.CONVERTER_CATEGORIES), [])
                widest = max(values, key=lambda v: text_width(choice.shown_name(v), label.font_name, label.font_size))
                check(S, fits(choice.shown_name(widest), label.font_name, label.font_size, label.width),
                      f"{where} {title}: {widest!r} too wide for its drop-down")
        card = t.result_card if t else app.converter_card
        check(S, card.right <= W + 1, f"{where} {title}: result card off screen")
        label = t.result if t else app.converter_result
        check(S, label.texture_size[0] <= label.width + 1, f"{where} {title}: result wider than its card")
    app.select_tab("Calculator")
    pump(0.15)
    content = app.calc_keys.parent
    key_min = dp(32) if app.tiny else dp(36) if app.compact else dp(42)
    for char, key in app.calc_key_widgets.items():
        check(S, key.x >= content.x - 1 and key.right <= content.right + 1, f"{where}: key {char} off the page")
        check(S, key.height >= key_min - 0.5, f"{where}: key {char} too small ({key.height:.0f})")
        check(S, fits(key.text, key.font_name, key.font_size, key.width), f"{where}: key {char} label doesn't fit")
    check(S, app.history_card.height >= 2 * app.history_row_h, f"{where}: history shows fewer than 2 lines")
    if app.calc_scroll.height >= dp(400) and not app.compact and Metrics.fontscale == 1.0:
        check(S, content.height <= app.calc_scroll.height + 1, f"{where}: calculator needs scrolling")
    for seq in (list("999999999999999") + ["*"] + list("999999999999999"), list("1234567") + ["+", "(", "8", ")"]):
        app.calc.open()
        for ch in seq:
            app.calc_press(ch)
        pump(0.05)
        label = app.calc_input_label
        check(S, fits(label.text, 'Heebo', label.font_size, label.width, bold=True),
              f"{where}: calculator input {label.text!r} doesn't fit")
    app.calc.open()
    app.update_display()

for hebrew in (False, True):
    app.hebrew_toggle.active = hebrew
    check_layout(f"360x680 heb={hebrew}", check_choices=True)
app.hebrew_toggle.active = False
for size, scale in (((320, 403), 1.0), ((320, 427), 1.0), ((320, 480), 1.0), ((360, 592), 1.0), ((393, 780), 1.0), ((412, 870), 1.0),
                    ((320, 480), 1.3), ((360, 640), 1.3), ((360, 680), 1.15)):
    Metrics.fontscale = scale
    Window.size = size
    pump(0.3)
    app.update_metrics()
    pump(0.3)
    where = f"{size[0]}x{size[1]} font x{scale}"
    check(S, tuple(Window.size) == size, f"window didn't resize to {size}: {Window.size}")
    for hebrew in (False, True):
        app.hebrew_toggle.active = hebrew
        check_layout(f"{where} heb={hebrew}", check_choices=True)
    app.hebrew_toggle.active = False
    # Even on a small keypad phone (320 x 403 dp) the Coins inputs and result show without scrolling
    if size[1] >= 400 and scale == 1.0:
        app.select_tab("Coins")
        pump(0.15)
        C = app.measure_tabs['Coins']
        bottom = C.result_card.parent.height - C.result_card.y
        check(S, bottom <= C.result_card.parent.parent.height + 1, f"{where}: Coins result needs scrolling ({bottom:.0f})")
Metrics.fontscale = 1.0
Window.size = (360, 680)
pump(0.3)
app.update_metrics()
pump(0.3)
for title, tab in app.measure_tabs.items():   # long names and big numbers wrap instead of running off the card
    app.select_tab(title)
    for unit in tab.spec['units']:
        tab.unit.value = unit
        tab.amount.text = "99999999"
        tab.recalc(now=True)
        pump(0.05)
        check(S, tab.result.texture_size[0] <= tab.result.width + 1 and tab.equiv.texture_size[0] <= tab.equiv.width + 1,
              f"{title}/{unit}: text wider than its card")
    tab.unit.value = tab.spec['default_unit']
    tab.amount.text = "1"
    tab.recalc(now=True)
for title in list(app.measure_tabs) + ["Converter", "Calculator"]:   # the email line ends every page
    app.select_tab(title)
    page = app.sm.current_screen.children[0]
    content = page.children[0]
    check(S, isinstance(content.children[0], main.Footer), f"{title}: no email line at the end")

# ─── 4. Drop-downs, switches, Swap, Previous ───
S = "4 Drop-downs and switches"
app.select_tab("Length")
L = app.measure_tabs['Length']
L.unit.dispatch('on_release')
pump(0.3)
found = dialogs(main.ChoiceDialog)
check(S, len(found) == 1, "drop-down list didn't open")
if found:
    rows = list(reversed(found[0].ids.options.children))
    check(S, [r.text for r in rows] == list(core.unit_conversion), "list shows the wrong units")
    check(S, [r.text for r in rows if r.selected] == ['Etzba'], "chosen unit not highlighted")
    rows[1].dispatch('on_release')
    pump(0.4)
    check(S, L.unit.value == 'Tefach' and not dialogs(main.ChoiceDialog), "picking from the list didn't work")
    pump(0.3)
    check(S, L.result.logical.startswith("1 Tefach according to:"), f"result not updated: {L.result.logical[:40]!r}")
app.hebrew_toggle.active = True
L.unit.dispatch('on_release')
pump(0.3)
found = dialogs(main.ChoiceDialog)
if found:
    rows = list(reversed(found[0].ids.options.children))
    check(S, [r.text for r in rows] == [core.visual_order(core.HEBREW_NAMES[u]) for u in core.unit_conversion], "Hebrew list wrong")
close_dialogs()
app.hebrew_toggle.active = False
L.imperial.dispatch('on_release')
pump(0.3)
check(S, L.imperial.active and " in" in unmarked(L.result.logical), "Imperial switch didn't work")
L.imperial.dispatch('on_release')
L.all_opinions.dispatch('on_release')
pump(0.3)
check(S, L.result.logical.count("\n") == len(core.etzba_shittos), "All opinions didn't show all of them")
L.all_opinions.active = False
L.amount.text = "12"
pump(0.4)
check(S, L.result.logical.startswith("12 Tefach"), "typing an amount didn't recalculate")
L.unit.value = 'Etzba'
L.amount.text = "5"; L.recalc(now=True)
L.amount.text = "7"; L.recalc(now=True)
check(S, plain(L.previous_label.text) == "↩ Previous: 5 Etzba", f"previous = {plain(L.previous_label.text)!r}")
L.previous_label.dispatch('on_release')
pump(0.4)
check(S, L.amount.text == "5", "tapping Previous didn't bring back 5")
L.amount.text = "1"
app.select_tab("Converter")
app.category_choice.value = 'Length'
app.from_choice.value, app.to_choice.value = 'Amah', 'm'
app.swap_button.dispatch('on_release')
check(S, (app.from_choice.value, app.to_choice.value) == ('m', 'Amah'), "Swap didn't swap")
app.category_choice.value = 'Weight'
pump(0.3)
units = core.converter_units('Weight')
check(S, app.from_choice.value in units and app.to_choice.value in units, "units not reset after changing category")
check(S, app.converter_result.logical.startswith("1 Dinnar/Zuz"), f"converter after category: {app.converter_result.logical[:30]!r}")
app.category_choice.value = 'Length'
app.converter_amt.text = '3'; app.from_choice.value, app.to_choice.value = 'Etzba', 'cm'
app.calc_converter(now=True)
check(S, "Chazon Ish: 7.2 cm" in unmarked(app.converter_result.logical), "3 Etzba Chazon Ish isn't 7.2 cm")
app.converter_amt.text = '1'
pump(0.3)

# ─── 5. Tapping numbers, copy and paste ───
S = "5 Numbers, copy and paste"
app.select_tab("Length")
L.recalc(now=True)
L.result.dispatch('on_ref_press', str(L.result.numbers.index('2')))   # R' Chaim Noeh: 2 cm
pump(0.3)
check(S, menu_labels() == ["Copy 2", "Send to calculator"], f"number menu: {menu_labels()}")
if menu_labels():
    press_menu("Copy 2")
check(S, Clipboard.paste() == "2" and app.offer_paste, "Copy didn't copy")
check(S, app.offer_paste, f"offer_paste not set after Copy; clipboard {Clipboard.paste()!r}")
L.amount.on_touch_down(Touch(L.amount))           # the next tap on an Amount box offers to paste
pump(0.3)
check(S, menu_labels() == ["Paste 2"], f"paste offer: {menu_labels()}")
if menu_labels():
    press_menu("Paste 2")
check(S, L.amount.text == "2", f"paste gave {L.amount.text!r}")
for clip, want in (("2.4", "2.4"), ("1,234", "1234"), ("0.123456789", "0.12345679"), ("-5", "1"),
                   ("123456789", "1"), ("hello", "1")):
    L.amount.text = "1"
    Clipboard.copy(clip)
    L.amount.paste()
    check(S, L.amount.text == want, f"pasting {clip!r} gave {L.amount.text!r}")
L.amount.on_touch_down(Touch(L.amount, button='right'))
pump(0.3)
check(S, menu_labels() == ["Paste Paste", "Copy"] or menu_labels() == ["Paste", "Copy"], f"right-click menu: {menu_labels()}")
close_dialogs()
L.amount.text = ""
for ch in "12.5":
    L.amount.insert_text(ch)
for bad in (".", "x", "-", "123456789"):
    L.amount.insert_text(bad)
check(S, L.amount.text == "12.5", f"Amount box accepted something it shouldn't: {L.amount.text!r}")
L.amount.text = "1"
L.recalc(now=True)
L.result.dispatch('on_ref_press', str(L.result.numbers.index('2.4')))
pump(0.3)
if menu_labels():
    press_menu("Send to calculator")
check(S, app.sm.current == "Calculator" and app.calc.current_input == "2.4", f"send to calculator: {app.sm.current}, {app.calc.current_input!r}")
display = app.calc_input_label.parent
Clipboard.copy("7"); app.offer_paste = True
display.on_touch_down(Touch(display))
pump(0.3)
check(S, menu_labels() == ["Paste 7"], f"calculator paste offer: {menu_labels()}")
close_dialogs()
touch = Touch(display)
display.on_touch_down(touch)
pump(0.7)                                       # a long press
check(S, menu_labels() == ["Paste 7", "Copy"], f"long press menu: {menu_labels()}")
if menu_labels():
    press_menu("Copy")
check(S, Clipboard.paste() == "2.4", "calculator Copy didn't copy")
display.on_touch_up(touch)

# ─── 6. Calculator ───
S = "6 Calculator"
def keys(*labels):
    for label in labels:
        app.calc_key_widgets[label].dispatch('on_release')
def shown():
    return app.calc_input_label.text, app.calc_result_label.text
app.select_tab("Calculator")
for seq, want in ((["C", "1", "+", "2", "×", "3", "="], "7"), (["C", "1", "0", "÷", "4", "="], "2.5"),
                  (["C", "1", "6", "√"], "4"), (["C", "5", "0", "+", "1", "0", "%"], "55"),
                  (["C", "5", "+", "3", "=", "="], "11"), (["C", "8", "=", "3"], "3"), (["C", "3", "x²"], "9"),
                  (["C", "4", "+/-"], "-4"), (["C", "1", "2", "3", "⌫"], "12"), (["C", "1", "2", "+", "3", "CE"], "12+")):
    keys(*seq)
    check(S, shown()[0] == want.replace("*", "×"), f"{' '.join(seq)} -> {shown()}")
keys("C", "8", "÷", "0", "=")
check(S, shown()[1] != "", "dividing by 0 shows no message")
keys("C", *list("1234567890123456"))
check(S, "Max 15 digits" in shown()[1], f"16th digit: {shown()}")
keys("C")
for ch in "(2+3)*4":
    Window.dispatch('on_textinput', ch)
Window.dispatch('on_key_down', 13, 0, None, [])
check(S, shown()[0] == "20", f"typing (2+3)*4 Enter -> {shown()}")
Window.dispatch('on_key_down', 8, 0, None, [])
check(S, shown()[0] == "2", f"Backspace -> {shown()}")
Clipboard.copy("1,234.5")
keys("C", "3", "+")
Window.dispatch('on_key_down', 118, 0, 'v', ['ctrl'])
check(S, app.calc.current_input == "3+1234.5", f"Ctrl+V -> {app.calc.current_input!r}")
app.calc.clear_history()
check(S, not app.history_list.children, "Clear didn't empty the history")
keys("C", "6", "×", "7", "=")
check(S, app.calc.history[0] == ("6×7", "42") and len(app.history_list.children) == 1, f"history {app.calc.history[:1]}")
check(S, json.load(open(core.HISTORY_FILE, encoding='utf-8'))[0] == ["6×7", "42"], "history not saved")
keys("C")
app.history_list.children[-1].dispatch('on_release')
check(S, shown()[0] == "42", f"tapping history gives {shown()}")
app.select_tab("Length")
before = app.calc.current_input
Window.dispatch('on_textinput', '5')
check(S, app.calc.current_input == before, "typing on the Length tab changed the calculator")

# ─── 7. Hebrew switch, currency and prices ───
S = "7 Settings and prices"
app.hebrew_toggle.dispatch('on_release')
pump(0.2)
check(S, app.hebrew and json.load(open(core.CONFIG_FILE)).get('hebrew') is True, "Hebrew on not saved")
check(S, L.unit.display_text == core.visual_order('אצבע'), f"drop-down shows {L.unit.display_text!r}")
check(S, 'אצבע' in L.result.logical, "result not in Hebrew")
app.hebrew_toggle.dispatch('on_release')
pump(0.2)
check(S, json.load(open(core.CONFIG_FILE)).get('hebrew') is False and L.unit.display_text == 'Etzba', "Hebrew off")
app.currency_choice.value = 'ILS'
check(S, json.load(open(core.CONFIG_FILE)).get('currency') == 'ILS', "currency not saved")
C = app.measure_tabs['Coins']
app.select_tab("Coins")
C.unit.value, C.opinion.value, C.amount.text = 'Dinnar/Zuz', 'Accepted Shiur', '10'
C.recalc(now=True)
want = core.format_money(10 * 192 * 0.025 * 40.0 * 3.25 / core.TROY_OUNCE_IN_GRAMS, '₪')
check(S, f"Current Value: {want}" in unmarked(C.result.logical), f"ILS value: {C.result.logical!r}")
def slow_then_fast(cur, max_age=None):
    if cur == 'USD':
        time.sleep(0.6)
        return (40.0, NOW, 'USD')
    return (32.0, NOW, 'GBP')
core.fetch_silver_price = slow_then_fast
app.currency_choice.value = 'USD'
C.recalc(now=True)
check(S, "Fetching…" in C.result.logical, f"no 'Fetching…' while waiting: {C.result.logical!r}")
app.currency_choice.value = 'GBP'
C.recalc(now=True)
pump(1.2)
check(S, "£" in C.result.logical and "$" not in C.result.logical, f"an old reply won: {C.result.logical!r}")
core.fetch_silver_price = lambda cur, max_age=None: (None, None, None)
C.recalc(now=True)
check(S, "No price found" in C.result.logical, f"no price: {C.result.logical!r}")
core.fetch_silver_price = lambda cur, max_age=None: (fake_price[cur], NOW - timedelta(hours=2), cur)
C.recalc(now=True)
check(S, C.result.logical.endswith("Offline: last saved price"), f"offline note: {C.result.logical!r}")
pump(0.3)

S = "8 Price refresh"
calls = []
def recording(cur, max_age=None):
    calls.append(max_age)
    return (fake_price[cur], NOW, cur)
core.fetch_silver_price = recording
app.currency_choice.value = 'GBP'
app.select_tab("Coins")
C.amount.text = "1"
C.recalc(now=True)
pump(0.2)
button = app.refresh_button
check(S, button.parent is app.currency_choice.parent and button.right <= Window.width + 1,
      "the ↻ button isn't at the end of the Currency row")
calls.clear()
button.dispatch('on_release')
check(S, calls == [timedelta(0)], f"↻ didn't ask for a new price: {calls}")
check(S, "Checked:" in C.result.logical and "Fetching" not in C.result.logical, f"after ↻: {C.result.logical!r}")
app.currency_choice.value = 'ILS'
calls.clear()
button.dispatch('on_release')
check(S, calls == [timedelta(0)] and "₪" in C.result.logical, f"↻ in shekels: {calls} {C.result.logical!r}")
app.currency_choice.value = 'GBP'
pump(0.6)
# Automatically: a price 10 minutes old is replaced while Coins is showing, but not twice in a row,
# not while it's still recent, and not while another tab is showing
app.price_ts, app.last_refresh_try = NOW - timedelta(minutes=11), -1e9
calls.clear()
app.auto_refresh_price()
check(S, len(calls) == 1, f"an 11-minute-old price wasn't refreshed: {calls}")
app.price_ts = NOW - timedelta(minutes=11)
calls.clear()
app.auto_refresh_price()
check(S, not calls, "refreshed again straight away")
app.price_ts, app.last_refresh_try = NOW - timedelta(minutes=2), -1e9
calls.clear()
app.auto_refresh_price()
check(S, not calls, "a 2-minute-old price was refreshed")
app.price_ts, app.last_refresh_try = NOW - timedelta(minutes=11), -1e9
app.select_tab("Length")
calls.clear()
app.auto_refresh_price()
check(S, not calls, "refreshed while another tab was showing")
app.select_tab("Coins")
check(S, len(calls) == 1, f"opening Coins with an old price didn't refresh it: {calls}")
core.fetch_silver_price = lambda cur, max_age=None: (fake_price[cur], NOW, cur)
pump(0.3)

S = "9 Tweaks: offline note, tip and Previous, Back, Swap"
# ↻ while offline: the saved price is shown, and it says so
core.fetch_silver_price = lambda cur, max_age=None: (fake_price[cur], NOW - timedelta(minutes=3), cur)
app.select_tab("Coins")
app.refresh_button.dispatch('on_release')
check(S, C.result.logical.endswith("Offline: last saved price"), f"offline after refresh: {C.result.logical!r}")
core.fetch_silver_price = lambda cur, max_age=None: (None, None, None)
C.recalc(now=True)
check(S, "No price found" in C.result.logical and "No connection" in C.result.logical, f"no price: {C.result.logical!r}")
core.fetch_silver_price = lambda cur, max_age=None: (fake_price[cur], NOW, cur)
C.recalc(now=True)
check(S, "Offline" not in C.result.logical and "No connection" not in C.result.logical, "an offline note on a fresh price")
# The tip sits above the result and "Previous" at the bottom, on every tab
for title in list(app.measure_tabs) + ["Converter"]:
    t = app.measure_tabs.get(title) or app.converter_state
    card = app.measure_tabs[title].result_card if title in app.measure_tabs else app.converter_card
    items = list(reversed(card.parent.children))
    i = items.index(card)
    check(S, getattr(items[i - 1], 'text', '') == main.TIP, f"{title}: the tip isn't just above the result")
    check(S, items[-2] is t.previous_label, f"{title}: Previous isn't at the bottom")
# Back closes an open list first; on a computer it otherwise leaves the app alone
L.unit.dispatch('on_release')
pump(0.3)
check(S, Window.dispatch('on_key_down', 27, 0, None, []) is True, "Back didn't close the open list")
pump(0.4)
check(S, not dialogs(main.ChoiceDialog), "the list is still open after Back")
# Swap is in the middle of its row
box = app.from_choice
check(S, abs(app.swap_button.center_x - box.center_x) < dp(2), f"Swap not over the boxes ({app.swap_button.center_x} vs {box.center_x})")
# Category above Amount; no title above a drop-down's list
content = app.category_choice.parent.parent
check(S, content.children.index(app.category_choice.parent) > content.children.index(app.converter_amt.parent.parent),
      "Category isn't above Amount")
app.select_tab("Length")
L.unit.dispatch('on_release')
pump(0.3)
lists = dialogs(main.ChoiceDialog)
labels = [w for w in lists[0].walk() if isinstance(w, main.Label) and not isinstance(w, main.OptionRow)] if lists else [None]
check(S, lists and not labels, f"the list has a title: {[getattr(w, 'text', None) for w in labels]}")
for d in lists:
    d.dismiss()
pump(0.4)
check(S, 'ton' in core.converter_units('Weight') and not any('US' in u for u in sum((core.converter_units(c) for c in core.CONVERTER_CATEGORIES), [])),
      "Converter units: no ton, or '(US)' still there")

S = "10 Email line, centred rows"
# The new address on every page; tapping it opens the email app, or offers to copy the address
check(S, main.EMAIL == "Kaplin.Halachic.Converter@outlook.com", main.EMAIL)
footers = []
for title in list(app.measure_tabs) + ["Converter", "Calculator"]:
    content = app.sm.get_screen(title).children[0].children[0]
    footers.append(content.children[0])
    check(S, content.children[0].text == "© " + main.EMAIL, f"{title}: email line says {content.children[0].text!r}")
opened = []
real_browser_open = main.webbrowser.open
main.webbrowser.open = lambda url: opened.append(url) or True
check(S, main.open_email() is True and opened == ["mailto:" + main.EMAIL], f"open_email opened {opened}")
footers[0].dispatch('on_release')
pump(0.3)
check(S, not dialogs(main.MenuDialog), "a 'no email app' message although the email app opened")
main.webbrowser.open = lambda url: False      # a phone without an email app
footers[0].dispatch('on_release')
pump(0.3)
menus = dialogs(main.MenuDialog)
buttons = {b.text: b for b in menus[0].ids.menu_items.children} if menus else {}
check(S, "No email app on this phone" in buttons and "Copy email address" in buttons, f"no-email-app menu: {list(buttons)}")
if "Copy email address" in buttons:
    Clipboard.copy("")
    buttons["Copy email address"].dispatch('on_release')
    pump(0.3)
    check(S, Clipboard.paste() == main.EMAIL, f"copied {Clipboard.paste()!r}")
main.webbrowser.open = real_browser_open
# Label and box sit together in the middle of each row, the boxes no wider than the longest name needs
for size in ((320, 403), (360, 680), (412, 870)):
    Window.size = size
    pump(0.3)
    app.update_metrics()
    pump(0.3)
    for title in list(app.measure_tabs) + ["Converter"]:
        app.select_tab(title)
        pump(0.1)
        content = app.sm.current_screen.children[0].children[0]
        for row in content.children:
            if isinstance(row, main.FieldRow):
                left, right = row.children[-1].x - row.x, row.right - row.children[0].right
                check(S, abs(left - right) <= 1.5 and left > dp(15), f"{size} {title}: row not centred ({left:.0f} | {right:.0f})")
                box = row.children[-2] if len(row.children) == 2 else None
                if box is not None:
                    check(S, box.width <= app.field_w + 1 and box.width < row.width - app.label_w - dp(30),
                          f"{size} {title}: box still stretched ({box.width:.0f} of {row.width:.0f})")
        if title in app.measure_tabs:
            t = app.measure_tabs[title]
            row = t.imperial.parent
            last = t.all_opinions if t.all_opinions.parent is row else t.imperial
            left, right = t.imperial.x - row.x, row.right - last.right
            check(S, abs(left - right) <= 1.5 and left > 0, f"{size} {title}: switches not centred ({left:.0f} | {right:.0f})")
Window.size = (360, 680)
pump(0.3)
app.update_metrics()
pump(0.3)

S = "11 No errors"
log = open(os.path.join(APP_DIR, 'app.log'), encoding='utf-8').read() if os.path.exists(os.path.join(APP_DIR, 'app.log')) else ""
check(S, not errors, f"{len(errors)} errors, first: {errors[:1]}")
check(S, "ERROR" not in log, f"errors in app.log: {log[-600:]}")
app.stop()

total_pass = sum(r[0] for r in results.values()); total_fail = sum(len(r[1]) for r in results.values())
for sec in sorted(results, key=lambda s: int(s.split()[0])):
    p, f = results[sec]
    print(f"{'PASS' if not f else 'FAIL'}  {sec}: {p} passed, {len(f)} failed")
    for what in f[:8]:
        print("      -", what[:400])
    if len(f) > 8: print(f"      ... and {len(f) - 8} more")
print(f"\nTOTAL: {total_pass} passed, {total_fail} failed")
sys.exit(1 if total_fail else 0)
