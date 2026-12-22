"""Halachic Converter for Android: the screens (Kivy).

All calculations come from halachic_core.py, which is copied from the Windows app.
On a computer, `python main.py` opens a phone-sized window for trying it out
(drag its edges to see how it fits smaller or bigger phones).
"""
import os
import re
import time
import logging
import threading
import traceback
import webbrowser
from datetime import datetime, timezone, timedelta
from logging.handlers import RotatingFileHandler
from types import SimpleNamespace

os.environ.setdefault('KIVY_LOG_MODE', 'MIXED')  # Kivy logs to its own logger; app.log gets the app's messages
os.environ.setdefault('KIVY_NO_ARGS', '1')

from kivy.config import Config
from kivy.utils import platform
if platform not in ('android', 'ios'):
    # On a computer: a phone-sized window (PREVIEW_SIZE=WIDTHxHEIGHT for another phone),
    # and no red dots on right-click
    preview_width, preview_height = os.environ.get('PREVIEW_SIZE', '360x680').split('x')
    Config.set('graphics', 'width', preview_width)
    Config.set('graphics', 'height', preview_height)
    Config.set('input', 'mouse', 'mouse,multitouch_on_demand')
else:
    Config.set('kivy', 'exit_on_escape', '0')   # Back is handled by the app (on_back)

import kivy
from kivy.app import App
from kivy.base import ExceptionHandler, ExceptionManager
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.text import LabelBase, Label as CoreLabel
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, ColorProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, get_color_from_hex

import halachic_core as core
from halachic_core import CONVERTER_CATEGORIES, CURRENCIES, MAIN_OPINIONS, MEASURE_TABS

HERE = os.path.dirname(os.path.abspath(__file__))

# ── Look of the app: the same colours as the Windows app ──────────────────────
THEME = dict(
    bg='#F0F2F5',           # window and page background
    card='#FFFFFF',         # input fields, drop-downs, number keys and lists
    result='#EAF1FE',       # the main result card
    result_border='#D3E1FB',
    border='#DDE1E7',
    key_fn='#E4E7EC',       # calculator function keys (C, CE, √ ...)
    text='#1F2328',
    muted='#6B7280',        # field labels, notes
    accent='#2F6FEB',
    accent_dark='#2459C4',  # accent while pressed
    accent_soft='#E1EAFD',  # selected tab, operator keys, selections
    hover='#ECEEF2',        # a button while pressed
)
T = {name: tuple(get_color_from_hex(value)) for name, value in THEME.items()}

# Fonts: Heebo (Android's Roboto with Hebrew letters added, SIL Open Font License).
# The few symbols Heebo lacks come from DejaVu Sans, which comes with Kivy.
LabelBase.register('Heebo', fn_regular=os.path.join(HERE, 'fonts', 'Heebo-Regular.ttf'),
                   fn_bold=os.path.join(HERE, 'fonts', 'Heebo-Bold.ttf'))
LabelBase.register('HeeboMedium', fn_regular=os.path.join(HERE, 'fonts', 'Heebo-Medium.ttf'))
LabelBase.register('Symbols', fn_regular=os.path.join(kivy.kivy_data_dir, 'fonts', 'DejaVuSans.ttf'))
SYMBOL_CHARS = '√⌫⇅↩→▾↻'

TIP = "Tip: tap a number to copy it"
EMAIL = "Kaplin.Halachic.Converter@outlook.com"


MONEY_SIGNS = set(core.CURRENCY_SYMBOLS.values())   # £ $ € ₪: bold with the amount after them
MUTED_HEX = THEME['muted'].lstrip('#')


def to_markup(text, refs=None, bold=False):
    """Kivy markup for text from halachic_core: Hebrew names in display order, symbols
    Heebo lacks in the symbol font, and (when refs is a list) the numbers marked by
    mark_numbers made tappable; their values are added to refs.
    bold=True (the main result cards): numbers in bold, a currency sign bold with its
    amount, and the "Checked:" line in grey, like the Windows app."""
    out = []
    for i, part in enumerate(re.split(f'[{core.NUM_START}{core.NUM_END}]', text)):
        if i % 2 and refs is not None:   # parts alternate: plain text, number, plain text...
            refs.append(part.replace(',', ''))
            number = f"[ref={len(refs) - 1}]{escape_markup(part)}[/ref]"
            out.append(f"[b]{number}[/b]" if bold else number)
        else:
            plain = re.sub(f'[{SYMBOL_CHARS}]', lambda m: f"[font=Symbols]{m.group()}[/font]",
                           escape_markup(core.visual_order(part)))
            if bold and plain and plain[-1] in MONEY_SIGNS:
                plain = f"{plain[:-1]}[b]{plain[-1]}[/b]"
            out.append(plain)
    markup = "".join(out)
    if bold:
        # When the price was checked matters less: grey (an Offline note after it stays black)
        markup = re.sub(r'(?m)^Checked: .*$', lambda m: f"[color={MUTED_HEX}]{m.group()}[/color]", markup)
    return markup


def text_width(text, font_name, font_size, bold=False):
    return CoreLabel(font_name=font_name, font_size=font_size, bold=bold).get_extents(text)[0]


def choice_texts():
    """Every name a drop-down can show, in English and in Hebrew."""
    names = set(CURRENCIES) | set(CONVERTER_CATEGORIES)
    for spec in MEASURE_TABS.values():
        names |= set(spec['units']) | set(spec.get('opinions', []))
    for category in CONVERTER_CATEGORIES:
        names |= set(core.converter_units(category))
    return {core.visual_order(core.unit_name(name, hebrew)) for name in names for hebrew in (False, True)}


_widest = {}

def widest_choice(font_size):
    """Width of the longest drop-down name at this font size."""
    if font_size not in _widest:
        _widest[font_size] = max(text_width(t, 'Heebo', font_size) for t in choice_texts())
    return _widest[font_size]


# Sizes come from the app (app.row_h, app.fs_label ...), which works them out from the
# screen size, so everything fits small phones and follows the phone's font-size setting.
KV = "\n".join(f"#:set c_{name} {colour}" for name, colour in T.items()) + """
#:import Window kivy.core.window.Window

<Card>:
    canvas.before:
        Color:
            rgba: self.bg_color
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [self.radius]
        Color:
            rgba: self.border_color
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, self.radius)
            width: dp(1)

<LeftLabel>:
    font_name: 'Heebo'
    color: c_text
    text_size: self.size
    halign: 'left'
    valign: 'middle'

<FieldLabel>:
    base_font: app.fs_label
    color: c_muted
    size_hint_x: None
    width: app.label_w

<PageContent>:
    orientation: 'vertical'
    size_hint_y: None
    height: self.minimum_height
    padding: app.pad_x, dp(4), app.pad_x, dp(6)
    spacing: app.gap

<FieldRow>:
    size_hint_y: None
    height: app.row_h
    spacing: dp(6)
    padding: max(0, (self.width - app.label_w - dp(6) - app.field_w) / 2), 0

<SwitchRow>:
    size_hint_y: None
    height: app.toggle_h
    spacing: dp(18)
    padding: max(dp(2), (self.width - app.label_w - dp(6) - app.field_w) / 2), 0

<SwapRow>:
    size_hint_y: None
    height: app.toggle_h
    spacing: dp(6)
    padding: max(0, (self.width - app.label_w - dp(6) - app.field_w) / 2), dp(1)

<CentredRow>:
    size_hint_y: None
    height: app.toggle_h

<TabBar>:
    orientation: 'vertical'
    size_hint_y: None
    height: 2 * app.tab_h + dp(4) + (dp(7) if app.compact else dp(12))
    padding: app.pad_x, (dp(5) if app.compact else dp(8)), app.pad_x, (dp(2) if app.compact else dp(4))
    spacing: dp(4)

<TabButton>:
    font_name: 'HeeboMedium'
    base_font: app.fs_tab
    color: c_accent if self.selected else c_text
    canvas.before:
        Color:
            rgba: c_accent_soft if self.selected else (c_hover if self.state == 'down' else c_card)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(8)]
        Color:
            rgba: c_accent if self.selected else c_border
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(8))
            width: dp(1)

<LangToggle>:
    spacing: dp(5)
    padding: max(dp(3), (self.width - dp(26) - dp(5) - lang_label.width) / 2), 0
    canvas.before:
        Color:
            rgba: c_hover if self.state == 'down' else c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(8)]
        Color:
            rgba: c_border
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(8))
            width: dp(1)
    Widget:
        size_hint: None, None
        size: dp(26), dp(16)
        pos_hint: {'center_y': 0.5}
        canvas:
            Color:
                rgba: c_accent if root.active else c_border
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [self.height / 2]
            Color:
                rgba: 1, 1, 1, 1
            Ellipse:
                pos: (self.right - self.height + dp(2) if root.active else self.x + dp(2)), self.y + dp(2)
                size: self.height - dp(4), self.height - dp(4)
    Label:
        id: lang_label
        text: root.text
        font_name: 'HeeboMedium'
        color: c_text
        size_hint_x: None
        width: self.texture_size[0]

<Choice>:
    padding: dp(10), 0, dp(30), 0
    canvas.before:
        Color:
            rgba: c_hover if self.state == 'down' else c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(8)]
        Color:
            rgba: c_border
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(8))
            width: dp(1)
    canvas.after:
        Color:
            rgba: c_muted
        Triangle:
            points: [self.right - dp(22), self.center_y + dp(3), self.right - dp(10), self.center_y + dp(3), self.right - dp(16), self.center_y - dp(4)]
    Label:
        id: label
        text: root.display_text
        font_name: 'Heebo'
        font_size: app.fs_choice
        color: c_text
        text_size: self.size
        halign: 'left'
        valign: 'middle'
        shorten: True

<ChoiceDialog>:
    size_hint: None, None
    width: min(Window.width - dp(32), dp(380))
    height: min(dp(20) + options.height, Window.height - dp(48))
    background: ''
    background_color: 0, 0, 0, 0
    overlay_color: 0, 0, 0, 0.35
    Card:
        orientation: 'vertical'
        padding: dp(6), dp(8)
        radius: dp(14)
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(4)
            bar_color: c_muted
            bar_inactive_color: c_border
            GridLayout:
                id: options
                cols: 1
                size_hint_y: None
                height: self.minimum_height

<OptionRow>:
    size_hint_y: None
    height: max(dp(44), app.fs_choice * 2.6)
    font_name: 'Heebo'
    font_size: app.fs_choice
    color: c_accent if self.selected else c_text
    text_size: self.width - dp(32), None
    halign: 'left'
    valign: 'middle'
    shorten: True
    canvas.before:
        Color:
            rgba: c_accent_soft if self.selected else (c_hover if self.state == 'down' else (0, 0, 0, 0))
        RoundedRectangle:
            pos: self.x + dp(4), self.y + dp(1)
            size: self.width - dp(8), self.height - dp(2)
            radius: [dp(8)]

<MenuDialog>:
    size_hint: None, None
    width: min(Window.width - dp(48), dp(320))
    height: menu_items.height + dp(16)
    background: ''
    background_color: 0, 0, 0, 0
    overlay_color: 0, 0, 0, 0.3
    Card:
        padding: dp(6), dp(8)
        radius: dp(14)
        GridLayout:
            id: menu_items
            cols: 1
            spacing: dp(2)
            size_hint_y: None
            height: self.minimum_height

<MenuButton>:
    size_hint_y: None
    height: max(dp(46), app.fs_choice * 2.8)
    font_name: 'Heebo'
    font_size: app.fs_choice
    color: c_text if self.enabled else c_muted
    text_size: self.width - dp(32), None
    halign: 'left'
    valign: 'middle'
    canvas.before:
        Color:
            rgba: c_hover if self.state == 'down' and self.enabled else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.x + dp(2), self.y
            size: self.width - dp(4), self.height
            radius: [dp(8)]

<AmountInput>:
    font_name: 'Heebo'
    font_size: app.fs_choice
    multiline: False
    write_tab: False
    input_type: 'number'
    background_normal: ''
    background_active: ''
    background_color: 0, 0, 0, 0
    foreground_color: c_text
    cursor_color: c_accent
    cursor_width: dp(1.5)
    selection_color: c_accent[:3] + (0.3,)
    padding: dp(10), (self.height - self.line_height) / 2, dp(10), 0

<Toggle>:
    size_hint: None, None
    height: app.toggle_h
    width: self.minimum_width
    spacing: dp(7)
    Widget:
        size_hint: None, None
        size: dp(32), dp(19)
        pos_hint: {'center_y': 0.5}
        canvas:
            Color:
                rgba: c_accent if root.active else c_border
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [self.height / 2]
            Color:
                rgba: 1, 1, 1, 1
            Ellipse:
                pos: (self.right - self.height + dp(3) if root.active else self.x + dp(3)), self.y + dp(3)
                size: self.height - dp(6), self.height - dp(6)
    Label:
        text: root.text
        font_name: 'Heebo'
        font_size: app.fs_label
        color: c_text
        size_hint_x: None
        width: self.texture_size[0]

<ResultLabel>:
    markup: True
    font_name: 'Heebo'
    font_size: app.fs_result if self.main else app.fs_list
    color: c_text
    size_hint_y: None
    text_size: self.width, None
    height: self.texture_size[1]
    halign: 'left'
    valign: 'top'

<LinkLabel>:
    markup: True
    font_name: 'Heebo'
    font_size: app.fs_small
    color: c_muted
    size_hint_y: None
    height: max(dp(24), self.texture_size[1])
    text_size: self.width, None
    halign: 'left'
    valign: 'middle'

<Footer>:
    text: "© " + root.address
    halign: 'right'
    font_size: app.fs_small * 0.92

<SwapButton>:
    markup: True
    font_name: 'Heebo'
    font_size: app.fs_small
    color: c_accent
    size_hint_x: None
    width: max(dp(88), self.texture_size[0] + dp(20))
    canvas.before:
        Color:
            rgba: c_hover if self.state == 'down' else c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(8)]
        Color:
            rgba: c_border
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(8))
            width: dp(1)

<IconButton>:
    font_name: 'Symbols'
    font_size: app.fs_choice * 1.2
    color: c_accent
    size_hint_x: None
    width: self.height
    canvas.before:
        Color:
            rgba: c_hover if self.state == 'down' else c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(8)]
        Color:
            rgba: c_border
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(8))
            width: dp(1)

<CalcKey>:
    font_name: 'Heebo'
    font_size: app.fs_key
    color: self.fg_color
    canvas.before:
        Color:
            rgba: self.press_color if self.state == 'down' else self.bg_color
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]

<HistoryRow>:
    markup: True
    size_hint_y: None
    height: app.history_row_h
    font_name: 'Heebo'
    font_size: app.fs_result
    color: c_text
    text_size: self.width - dp(24), None
    halign: 'left'
    valign: 'middle'
    shorten: True
    canvas.before:
        Color:
            rgba: c_accent_soft if self.state == 'down' else (0, 0, 0, 0)
        Rectangle:
            pos: self.pos
            size: self.size
"""


# ── Building blocks ──────────────────────────────────────────────────────────
class Card(BoxLayout):
    """A rounded box with a thin border."""
    bg_color = ColorProperty(T['card'])
    border_color = ColorProperty(T['border'])
    radius = NumericProperty(dp(12))


class LeftLabel(Label):
    pass


class FitLabel(LeftLabel):
    """A label whose text gets a little smaller (down to 75%) when it doesn't fit its width,
    e.g. on a narrow phone or with a large font size chosen in the phone's settings."""
    base_font = NumericProperty(sp(15))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(width=self._refit, text=self._refit, base_font=self._refit)
        Clock.schedule_once(self._refit, 0)

    def _refit(self, *args):
        size, room = self.base_font, self.width - dp(6)
        if room > 0:
            while size > self.base_font * 0.75 and text_width(self.text, self.font_name, size) > room:
                size -= sp(0.5)
        self.font_size = size


class FieldLabel(FitLabel):
    pass


class PageContent(BoxLayout):
    pass


class FieldRow(BoxLayout):
    pass


class SwitchRow(BoxLayout):
    pass


class SwapRow(BoxLayout):
    """The Converter's Swap row: the button in the middle of the box column, between From and To."""


class CentredRow(BoxLayout):
    """A row whose widgets sit together in the middle (a stretching Widget at each end)."""


class TabBar(BoxLayout):
    pass


class TabButton(ButtonBehavior, FitLabel):
    selected = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.halign = 'center'


class Toggle(ButtonBehavior, BoxLayout):
    """A switch with its name beside it; tapping either one flips it."""
    active = BooleanProperty(False)
    text = StringProperty('')

    def on_release(self):
        self.active = not self.active


class LangToggle(ButtonBehavior, BoxLayout):
    """The Hebrew switch, as the last button of the tab rows. Its label gets a little
    smaller if the button is too narrow for it."""
    active = BooleanProperty(False)
    text = StringProperty('')

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(width=self._refit, text=self._refit)
        App.get_running_app().bind(fs_tab=self._refit)
        Clock.schedule_once(self._refit, 0)

    def _refit(self, *args):
        label = self.ids.lang_label
        size = App.get_running_app().fs_tab
        room = self.width - dp(26) - dp(5) - dp(8)     # minus the switch, the gap and the edges
        while size > dp(9) and room > 0 and text_width(self.text, label.font_name, size) > room:
            size -= sp(0.5)
        label.font_size = size

    def on_release(self):
        self.active = not self.active


class ResultLabel(Label):
    """Result text. Numbers in it can be tapped: Copy or Send to calculator."""
    main = BooleanProperty(True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.logical = ""      # the text as halachic_core made it (Hebrew in normal order)
        self.numbers = []      # the value of each tappable number, by its ref

    def on_ref_press(self, ref):
        App.get_running_app().number_tapped(self.numbers[int(ref)])


class LinkLabel(ButtonBehavior, Label):
    pass


class Footer(LinkLabel):
    """The email line at the end of each page (tap to write an email)."""
    address = StringProperty(EMAIL)

    def on_release(self):
        if not open_email():
            MenuDialog([("No email app on this phone", None),
                        ("Copy email address", lambda: Clipboard.copy(EMAIL))]).open()


class SwapButton(ButtonBehavior, Label):
    pass


class IconButton(ButtonBehavior, Label):
    """A square button with a symbol, e.g. ↻ (get a new silver price now)."""


class HistoryRow(ButtonBehavior, Label):
    pass


class CalcKey(ButtonBehavior, Label):
    bg_color = ColorProperty(T['card'])
    fg_color = ColorProperty(T['text'])
    press_color = ColorProperty(T['hover'])


class Choice(ButtonBehavior, BoxLayout):
    """A drop-down: shows the chosen value and opens a list to pick from.
    value always holds the English name; translate=True shows halachic names in
    Hebrew while the Hebrew switch is on."""
    value = StringProperty('')
    values = ListProperty()
    title = StringProperty('')
    display_text = StringProperty('')
    translate = BooleanProperty(False)

    def shown_name(self, english):
        app = App.get_running_app()
        if self.translate and app is not None:
            return core.visual_order(core.unit_name(english, app.hebrew))
        return english

    def refresh(self, *args):
        self.display_text = self.shown_name(self.value)

    def on_value(self, *args):
        self.refresh()

    def on_release(self):
        ChoiceDialog(choice=self).open()


class OptionRow(ButtonBehavior, Label):
    selected = BooleanProperty(False)


class ChoiceDialog(ModalView):
    """The list that opens from a Choice. Tapping a line picks it."""
    title = StringProperty('')

    def __init__(self, choice, **kwargs):
        super().__init__(**kwargs)
        self.choice = choice
        self.title = choice.title
        selected = None
        for value in choice.values:
            row = OptionRow(text=choice.shown_name(value), selected=(value == choice.value))
            row.bind(on_release=lambda row, v=value: self.pick(v))
            self.ids.options.add_widget(row)
            if row.selected:
                selected = row
        if selected is not None:   # show the chosen one, once the list has its size
            Clock.schedule_once(lambda dt: self.ids.scroll.scroll_to(selected, padding=dp(40), animate=False), 0)

    def pick(self, value):
        self.choice.value = value
        self.dismiss()


class MenuButton(ButtonBehavior, Label):
    enabled = BooleanProperty(True)


class MenuDialog(ModalView):
    """A small pop-up menu. items: (label, function) pairs; function None = greyed out."""
    def __init__(self, items, **kwargs):
        super().__init__(**kwargs)
        for label, action in items:
            button = MenuButton(text=label, enabled=action is not None)
            if action is not None:
                button.bind(on_release=lambda b, a=action: (self.dismiss(), a()))
            self.ids.menu_items.add_widget(button)


class AmountInput(TextInput):
    """The Amount box: only accepts what the Windows app's Amount box accepts
    (up to 8 digits, a point and 8 decimals)."""
    def insert_text(self, substring, from_undo=False):
        i = self.cursor_index()
        if not core.valid_amount(self.text[:i] + substring + self.text[i:]):
            return
        return super().insert_text(substring, from_undo=from_undo)

    def paste(self):
        number = core.clipboard_number(Clipboard.paste())
        if number is not None:
            App.get_running_app().paste_amount(self, number)

    def on_touch_down(self, touch):
        app = App.get_running_app()
        if self.collide_point(*touch.pos) and app is not None:
            if touch.button == 'right':        # on a computer: Paste / Copy menu
                app.show_paste_menu(lambda n: app.paste_amount(self, n), lambda: self.text)
                return True
            if app.offer_paste:                # just after Copy: offer to paste it here
                app.offer_paste = False
                if core.clipboard_number(Clipboard.paste()) is not None:
                    app.show_paste_menu(lambda n: app.paste_amount(self, n), lambda: self.text, offer_only=True)
                    return True
        return super().on_touch_down(touch)


class CalcDisplay(Card):
    """The calculator display: a long press (or right-click) offers Paste and Copy."""
    def on_touch_down(self, touch):
        app = App.get_running_app()
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        if touch.button == 'right':
            app.show_paste_menu(app.calc_paste, lambda: app.calc.current_input)
        elif app.offer_paste:
            app.offer_paste = False
            app.show_paste_menu(app.calc_paste, lambda: app.calc.current_input, offer_only=True)
        else:
            touch.ud['long_press'] = Clock.schedule_once(
                lambda dt: app.show_paste_menu(app.calc_paste, lambda: app.calc.current_input), 0.5)
        return True

    def on_touch_up(self, touch):
        event = touch.ud.pop('long_press', None)
        if event is not None:
            event.cancel()
        return super().on_touch_up(touch)


class _LogErrors(ExceptionHandler):
    """An error inside a button, timer or download: write it to app.log and carry on."""
    def handle_exception(self, exception):
        logging.error("Unexpected error:\n%s", traceback.format_exc())
        return ExceptionManager.PASS


_log_handler = None

def setup_logging(folder):
    """app.log in the app's folder (kept under ~1 MB, one old copy as app.log.1)."""
    global _log_handler
    root = logging.getLogger()
    if _log_handler is not None:
        root.removeHandler(_log_handler)
        _log_handler.close()
    _log_handler = RotatingFileHandler(os.path.join(folder, 'app.log'), maxBytes=1_000_000,
                                       backupCount=1, encoding='utf-8')
    _log_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s', '%d/%m/%Y %H:%M:%S'))
    root.addHandler(_log_handler)
    root.setLevel(logging.INFO)
    logging.getLogger('urllib3').setLevel(logging.WARNING)  # keep the network library quiet


def open_email():
    """Opens a new email to EMAIL in the phone's email app. False if there is no email app."""
    address = "mailto:" + EMAIL
    if platform != 'android':
        return webbrowser.open(address)
    try:
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        Uri = autoclass('android.net.Uri')
        activity = autoclass('org.kivy.android.PythonActivity').mActivity
    except Exception as e:
        logging.warning(f"Could not open the email app: {e}")
        return False
    for action in (Intent.ACTION_SENDTO, Intent.ACTION_VIEW):   # some email apps only answer VIEW
        try:
            activity.startActivity(Intent(action, Uri.parse(address)))
            return True
        except Exception as e:
            logging.warning(f"No email app for {action}: {e}")
    return False


Builder.load_string(KV)
Builder.load_string("""
<ResultCard>:
    orientation: 'vertical'
    size_hint_y: None
    height: self.minimum_height
    padding: (dp(10), dp(6)) if app.tiny else (dp(12), dp(8)) if app.compact else (dp(14), dp(10))
""")


class ResultCard(Card):
    pass


class HalachicConverterApp(App):
    title = 'Halachic Converter'
    icon = 'icon.png'

    PREVIOUS_DELAY = 1.5    # a result counts once it has been showing this long (or Done is pressed)
    PRICE_REFRESH = timedelta(minutes=10)   # the Coins tab gets a new price once the one shown is this old

    # Sizes that fit the screen: worked out by update_metrics from the screen size and
    # the phone's font-size setting. "compact" is for small phones.
    compact = BooleanProperty(False)
    tiny = BooleanProperty(False)
    row_h = NumericProperty(dp(44))
    gap = NumericProperty(dp(8))
    pad_x = NumericProperty(dp(12))
    label_w = NumericProperty(dp(84))
    field_w = NumericProperty(dp(200))   # width of the Amount boxes and drop-downs
    tab_h = NumericProperty(dp(36))
    toggle_h = NumericProperty(dp(36))
    history_row_h = NumericProperty(dp(36))
    calc_display_h = NumericProperty(dp(96))
    fs_tab = NumericProperty(sp(14))
    fs_label = NumericProperty(sp(15))
    fs_choice = NumericProperty(sp(16))
    fs_result = NumericProperty(sp(15))
    fs_list = NumericProperty(sp(14))
    fs_small = NumericProperty(sp(14))
    fs_key = NumericProperty(sp(22))

    def update_metrics(self, *args):
        """Three sizes: normal phones, small phones (compact), and 3.5-inch phones (tiny, about 320 x 400 dp)."""
        width, height = Window.width / dp(1), Window.height / dp(1)   # the screen in dp
        level = 2 if height < 480 else 1 if (height < 640 or width < 340) else 0
        self.compact, self.tiny = level >= 1, level == 2
        pick = lambda *sizes: sizes[level]   # (normal, compact, tiny)
        self.fs_tab = sp(pick(14, 13, 12.5))
        self.fs_label = sp(pick(15, 14, 13))
        self.fs_choice = sp(pick(16, 15, 14))
        self.fs_result = sp(pick(15, 14, 13.5))
        self.fs_list = sp(pick(14, 13, 12.5))
        self.fs_small = sp(pick(14, 12.5, 12))
        self.fs_key = sp(pick(22, 20, 18))
        self.gap = dp(pick(8, 6, 4))
        self.pad_x = dp(pick(12, 8, 6))
        self.label_w = dp(pick(84, 72, 66))
        # Boxes as wide as the longest name needs (not the whole screen), so each row's
        # label and box sit together in the middle
        room = Window.width - 2 * self.pad_x - self.label_w - dp(6)
        self.field_w = min(room, widest_choice(self.fs_choice) + dp(48))
        # Boxes grow with the phone's font size, so text never spills out of them
        self.row_h = max(dp(pick(44, 38, 34)), self.fs_choice * 2.3)
        self.tab_h = max(dp(pick(36, 32, 30)), self.fs_tab * 2.2)
        self.toggle_h = max(dp(pick(36, 30, 28)), self.fs_label * 2.0)
        self.history_row_h = max(dp(pick(36, 32, 30)), self.fs_result * 2.2)
        self.calc_display_h = max(dp(pick(96, 78, 70)), sp(self.calc_input_sizes()[0]) * 1.45 + self.fs_result * 2.4)

    def calc_input_sizes(self):
        """Font sizes for the typed sum: it gets smaller as it grows, to stay on one line."""
        if self.tiny:
            return (22, 19, 16, 14, 12)
        return (26, 22, 19, 16, 14) if self.compact else (30, 26, 22, 19, 16)

    def build(self):
        core.set_data_dir(self.user_data_dir)
        setup_logging(self.user_data_dir)
        ExceptionManager.add_handler(_LogErrors())
        Window.clearcolor = T['bg']
        Window.softinput_mode = 'below_target'   # the keyboard never covers the box being typed in
        self.update_metrics()
        Window.bind(size=self.update_metrics)

        # The saved settings, and where the app was left last time (see save_config)
        saved = core.load_config()
        self._saved_config = saved   # what config.json holds now
        self._ready = False          # save_config does nothing until everything is built
        self.currency = saved['currency']
        self.hebrew = saved['hebrew']
        self.pending = {}            # delayed recalculations, so fast typing only calculates once
        self.coin_request = 0        # used to ignore out-of-date price lookups
        self.calc_incoming = None    # a number sent to the calculator from another tab
        self.offer_paste = False     # True just after a result number was copied
        self.choices = []            # drop-downs that can show Hebrew
        self.amount_inputs = []
        self.measure_tabs = {}       # tab title -> its widgets
        self.tab_buttons = {}
        self.price_ts = None         # when the silver price now showing was downloaded (UTC)
        self.last_refresh_try = -1e9 # time.monotonic() of the last automatic refresh

        root = BoxLayout(orientation='vertical')
        # Tab buttons in two rows of four; the last one is the Hebrew switch
        # (one setting for all tabs, remembered in config.json)
        tab_bar = TabBar()
        rows = [BoxLayout(spacing=dp(4)), BoxLayout(spacing=dp(4))]
        for row in rows:
            tab_bar.add_widget(row)
        root.add_widget(tab_bar)
        self.sm = ScreenManager(transition=NoTransition())
        pages = [(spec['title'], self.create_measure_tab(spec, saved['measure'][spec['title']]))
                 for spec in MEASURE_TABS.values()]
        pages += [("Converter", self.create_converter_tab(saved['converter'])),
                  ("Calculator", self.create_calculator_tab())]
        for i, (title, page) in enumerate(pages):
            screen = Screen(name=title)
            screen.add_widget(page)
            self.sm.add_widget(screen)
            button = TabButton(text=title)
            button.bind(on_release=lambda b, t=title: self.select_tab(t))
            rows[0 if i < 4 else 1].add_widget(button)
            self.tab_buttons[title] = button
        self.hebrew_toggle = LangToggle(text=core.visual_order("עברית"), active=self.hebrew,
                                        size_hint=(1, 1))
        self.hebrew_toggle.bind(active=self.on_hebrew_changed)
        rows[1].add_widget(self.hebrew_toggle)
        root.add_widget(self.sm)

        Window.bind(on_key_down=self.on_key_down, on_textinput=self.on_textinput)
        # Show every tab's results straight away (amount starts at 1)
        for tab in self.measure_tabs.values():
            tab.recalc()
        self.calc_converter()
        # Every choice is remembered as soon as it is made, so the app opens where it was left
        remembered = [self.currency_choice, self.category_choice, self.from_choice, self.to_choice]
        for tab in self.measure_tabs.values():
            remembered.append(tab.unit)
            if tab.opinion is not None:
                remembered.append(tab.opinion)
            tab.imperial.bind(active=lambda *a: self.save_config())
            tab.all_opinions.bind(active=lambda *a: self.save_config())
        for choice in remembered:
            choice.bind(value=lambda *a: self.save_config())
        self._ready = True
        self.select_tab(saved['tab'])   # open on the tab that was open last time
        Clock.schedule_once(lambda dt: threading.Thread(target=core.prefetch_prices, daemon=True).start(), 0.1)
        Clock.schedule_interval(self.auto_refresh_price, 30)
        return root

    def on_resume(self):
        """Back in the app after using another one: a new price if the one showing is old."""
        self.auto_refresh_price()

    def on_stop(self):
        for event in self.pending.values():
            event.cancel()
        self.pending.clear()

    # ── Shared helpers ────────────────────────────────────────────────────────
    def save_config(self):
        """Remember the settings and where the app was left (the open tab and each tab's
        choices, not the amounts), like the Windows app. Writes only when something changed."""
        if not self._ready:
            return
        config = {
            'currency': self.currency_choice.value,
            'hebrew': self.hebrew,
            'tab': self.sm.current,
            'measure': {title: {'unit': tab.unit.value,
                                'opinion': tab.opinion.value if tab.opinion is not None else None,
                                'imperial': tab.imperial.active,
                                'all_opinions': tab.all_opinions.active}
                        for title, tab in self.measure_tabs.items()},
            'converter': {'category': self.category_choice.value, 'from': self.from_choice.value,
                          'to': self.to_choice.value},
        }
        if config != self._saved_config:
            core.save_config(config)
            self._saved_config = config

    def select_tab(self, title):
        for entry in self.amount_inputs:
            entry.focus = False      # closes the keyboard
        self.sm.current = title
        for name, button in self.tab_buttons.items():
            button.selected = (name == title)
        if title == "Calculator":
            # Start fresh each time the calculator is opened, or with the number sent from another tab
            self.calc.open(self.calc_incoming)
            self.calc_incoming = None
            self.update_display()
        elif title == "Coins":
            self.auto_refresh_price()
        self.save_config()

    def debounce(self, key, delay, func):
        """Run func after delay seconds, cancelling any earlier pending run with the same key.
        So while typing '120', only the final amount is calculated."""
        event = self.pending.pop(key, None)
        if event is not None:
            event.cancel()
        def run(dt):
            self.pending.pop(key, None)
            func()
        self.pending[key] = Clock.schedule_once(run, delay)

    def _scroll_page(self):
        """A page that scrolls as one, with its rows stacked in `content`."""
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4), bar_color=T['muted'],
                            bar_inactive_color=T['border'])
        content = PageContent()
        scroll.add_widget(content)
        return scroll, content

    def _field_row(self, content, label, widget):
        row = FieldRow()
        row.add_widget(FieldLabel(text=label.rstrip(':')))
        row.add_widget(widget)
        content.add_widget(row)

    def _amount_row(self, content, on_enter):
        box = Card(radius=dp(8))
        entry = AmountInput(text="1")
        entry.bind(focus=lambda w, focused: setattr(box, 'border_color', T['accent'] if focused else T['border']))
        entry.bind(on_text_validate=lambda *a: on_enter())
        box.add_widget(entry)
        self._field_row(content, "Amount", box)
        self.amount_inputs.append(entry)
        return entry

    def _choice_row(self, content, label, default, values, translate=False):
        choice = Choice(value=default, values=list(values), title=label.rstrip(':'), translate=translate)
        choice.refresh()
        if translate:
            self.choices.append(choice)
        self._field_row(content, label, choice)
        return choice

    def _result_card(self, content, main):
        card = ResultCard(bg_color=T['result'] if main else T['card'],
                          border_color=T['result_border'] if main else T['border'])
        label = ResultLabel(main=main)
        card.add_widget(label)
        content.add_widget(card)
        return card, label

    def set_result(self, label, text):
        label.logical = text
        label.numbers = []
        label.text = to_markup(text, label.numbers, bold=label.main)

    def clear_results(self, *labels):
        for label in labels:
            self.set_result(label, "")

    # ── Hebrew names ────────────────────────────────────────────────────────
    def on_hebrew_changed(self, toggle, active):
        """Switch every drop-down and result between English and Hebrew names."""
        self.hebrew = active
        for choice in self.choices:
            choice.refresh()
        for tab in self.measure_tabs.values():
            tab.recalc(now=True)
        self.calc_converter(now=True)
        self.save_config()

    # ── Tapping numbers, copy and paste ─────────────────────────────────────
    def number_tapped(self, number):
        MenuDialog([(f"Copy {number}", lambda: self.copy_number(number)),
                    ("Send to calculator", lambda: self.send_to_calc(number))]).open()

    def copy_number(self, number):
        Clipboard.copy(number)
        self.offer_paste = True   # the next tap on an Amount box or the calculator offers to paste it

    def send_to_calc(self, number):
        self.calc_incoming = number
        self.select_tab("Calculator")

    def show_paste_menu(self, paste, copy_text, offer_only=False):
        """Paste / Copy menu for an Amount box or the calculator display.
        offer_only=True (a tap just after Copy) shows it only if there is a number to paste."""
        number = core.clipboard_number(Clipboard.paste())
        if offer_only and number is None:
            return
        items = [(f"Paste {number}", lambda: paste(number))] if number is not None else [("Paste", None)]
        if not offer_only:
            items.append(("Copy", lambda: Clipboard.copy(copy_text())))
        MenuDialog(items).open()

    def paste_amount(self, entry, number):
        text = core.amount_from_paste(number)
        if text is not None:   # negative, or too big for the Amount box: ignored
            entry.text = text
            entry.cursor = (len(text), 0)

    # ── "Previous" line: the last result that stayed on screen ──────────────
    def _tip_label(self, content):
        """The tip above the result, the same on every tab."""
        content.add_widget(LinkLabel(text=TIP))

    def _previous_label(self, content, tab):
        """The "Previous" line at the bottom of the tab (empty until there is one)."""
        tab.committed = None   # (state, summary) of the result now showing, once it has settled
        tab.previous = None    # (state, summary) of the one before it
        tab.previous_label = LinkLabel(text="")
        tab.previous_label.bind(on_release=lambda *a: tab.previous and tab.restore(tab.previous[0]))
        content.add_widget(tab.previous_label)

    def note_result(self, tab, state, summary, now=False):
        """Called after each calculation. Once a result has settled, the one before it becomes 'Previous'."""
        def commit():
            if tab.committed and tab.committed[0] != state:
                tab.previous = tab.committed
                tab.previous_label.text = to_markup(f"↩ Previous: {tab.previous[1]}")
            tab.committed = (state, summary)
        key = ('previous', id(tab))
        if now:
            event = self.pending.pop(key, None)
            if event is not None:
                event.cancel()
            commit()
        else:
            self.debounce(key, self.PREVIOUS_DELAY, commit)

    # ── Measurement tabs (Coins, Length, Volume, Area, Weight) ───────────────
    def create_measure_tab(self, spec, saved):
        """One measure tab. saved: its choices from last time (see core.load_config)."""
        tab = SimpleNamespace(spec=spec)
        self.measure_tabs[spec['title']] = tab
        priced = spec.get('priced', False)
        multi = spec.get('multi', False)
        tab.recalc = ((lambda now=False: self.calc_coin(tab, now)) if priced
                      else (lambda now=False: self.calc_measure(tab, now)))
        page, content = self._scroll_page()

        tab.amount = self._amount_row(content, lambda: tab.recalc(now=True))
        tab.unit = self._choice_row(content, spec['unit_label'], saved['unit'], spec['units'], translate=True)
        watched = [tab.unit]
        if multi:
            tab.opinion = None
        else:
            tab.opinion = self._choice_row(content, "Opinion:", saved['opinion'], spec['opinions'],
                                           translate=True)
            watched.append(tab.opinion)
        if priced:
            self.currency_choice = self._choice_row(content, "Currency:", self.currency, CURRENCIES)
            watched.append(self.currency_choice)
            # ↻ downloads a new silver price straight away
            self.refresh_button = IconButton(text="↻")
            self.refresh_button.bind(on_release=lambda *a: self.calc_coin(tab, now=True, force=True))
            self.currency_choice.parent.add_widget(self.refresh_button)

        # Imperial (and All opinions) in the middle of the page
        switches = CentredRow()
        tab.imperial = Toggle(text="Imperial", active=saved['imperial'])
        tab.all_opinions = Toggle(text="All opinions", active=saved['all_opinions'])
        switches.add_widget(Widget())
        switches.add_widget(tab.imperial)
        if multi and len(spec.get('main', MAIN_OPINIONS)) < len(spec['opinions']):
            switches.add_widget(Widget(size_hint_x=None, width=dp(18)))
            switches.add_widget(tab.all_opinions)
        switches.add_widget(Widget())
        content.add_widget(switches)

        # Recalculate automatically; Coins waits a little longer, as it may need to download the price
        key, delay = ('measure', spec['title']), (0.4 if priced else 0.15)
        later = lambda *a: self.debounce(key, delay, tab.recalc)
        tab.amount.bind(text=later)
        for choice in watched:
            choice.bind(value=later)
        tab.imperial.bind(active=later)
        tab.all_opinions.bind(active=later)

        self._tip_label(content)
        tab.result_card, tab.result = self._result_card(content, main=True)
        tab.equiv_card, tab.equiv = self._result_card(content, main=False)
        self._previous_label(content, tab)
        content.add_widget(Footer())

        def restore(state):
            tab.amount.text = state['amount']
            tab.unit.value = state['unit']
            if tab.opinion is not None:
                tab.opinion.value = state['opinion']
            tab.imperial.active = state['imperial']
        tab.restore = restore
        return page

    @staticmethod
    def tab_state(tab):
        return dict(amount=tab.amount.text, unit=tab.unit.value,
                    opinion=tab.opinion.value if tab.opinion is not None else None,
                    imperial=tab.imperial.active)

    def calc_measure(self, tab, now=False):
        amount = core.read_amount(tab.amount.text)
        if amount is None:
            self.clear_results(tab.result, tab.equiv)
            return
        unit = tab.unit.value
        opinion = tab.opinion.value if tab.opinion is not None else None
        text, summary = core.measure_text(tab.spec, amount, unit, opinion, tab.imperial.active,
                                          tab.all_opinions.active, self.hebrew)
        self.set_result(tab.result, text)
        self.set_result(tab.equiv, core.equivalences_text(tab.spec['units'], amount, unit, self.hebrew))
        self.note_result(tab, self.tab_state(tab), summary, now)

    def calc_coin(self, tab, now=False, force=False):
        """force=True (the ↻ button): download a new price even if the saved one is recent."""
        amount = core.read_amount(tab.amount.text)
        if amount is None:
            self.coin_request += 1  # a price lookup still running mustn't fill the box afterwards
            self.clear_results(tab.result, tab.equiv)
            return
        coin, opinion = tab.unit.value, tab.opinion.value
        currency = self.currency_choice.value
        query, weight_result, grams, summary = core.coin_parts(amount, coin, opinion, tab.imperial.active,
                                                               self.hebrew)
        self.set_result(tab.equiv, core.equivalences_text(tab.spec['units'], amount, coin, self.hebrew))
        self.note_result(tab, self.tab_state(tab), summary, now)

        def show(value_str, timestamp_str, note=""):
            self.set_result(tab.result, core.coin_text(query, opinion, weight_result, value_str,
                                                       timestamp_str, note, self.hebrew))

        self.coin_request += 1
        request_id = self.coin_request

        asked = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

        def on_price(price_per_oz, ts, price_currency, rate_fresh=True):
            if request_id != self.coin_request:
                return  # a newer calculation has replaced this one
            self.price_ts = ts
            value_str, ts_str, note = core.coin_value(grams, price_per_oz, ts, price_currency, currency, rate_fresh)
            if price_per_oz is None:
                note = "No connection: check the internet"
            elif force and ts.replace(tzinfo=None) < asked - timedelta(seconds=2) and not note:
                # ↻ asked for a new price but the download failed: the saved one is shown
                note = "Offline: last saved price"
            show(value_str, ts_str, note)

        self.fetch_price_async(currency, on_price, on_waiting=lambda: show("Fetching…", "…"), force=force)

    def auto_refresh_price(self, *args):
        """While the Coins tab is showing, get a new price once the one shown is 10 minutes
        old. If the download fails (offline), the next try is 10 minutes later."""
        if self.sm.current != "Coins":
            return
        if time.monotonic() - self.last_refresh_try < self.PRICE_REFRESH.total_seconds():
            return
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if self.price_ts is not None and now - self.price_ts.replace(tzinfo=None) < self.PRICE_REFRESH:
            return
        self.last_refresh_try = time.monotonic()
        self.measure_tabs['Coins'].recalc(now=True)   # the saved price is old, so this downloads a new one

    def fetch_price_async(self, currency, on_done, on_waiting, force=False):
        """Fetch the silver price on a background thread so the screen never freezes.
        on_done(price, ts, price_currency[, rate_fresh]) is called back on the main thread.
        Shekels have no direct price, so they come from fetch_silver_price_ils.
        force=True downloads a new price even if the saved one is less than 10 minutes old."""
        result = []
        extra = {'max_age': timedelta(0)} if force else {}

        def worker():
            try:
                if currency == 'ILS':
                    result.append(core.fetch_silver_price_ils(**extra))
                else:
                    result.append(core.fetch_silver_price(currency, **extra))
            except Exception as e:
                logging.warning(f"Price lookup failed: {e}")

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        thread.join(timeout=0.05)  # a saved price comes back almost instantly
        if thread.is_alive():
            on_waiting()

        def check(dt=None):
            if thread.is_alive():
                Clock.schedule_once(check, 0.1)
            else:
                on_done(*(result[0] if result else (None, None, None)))
        check()

    # ── Converter tab ────────────────────────────────────────────────────────
    def create_converter_tab(self, saved):
        """The Converter. saved: its category and units from last time (see core.load_config)."""
        page, content = self._scroll_page()
        # Category first, then Amount 
        self.category_choice = self._choice_row(content, "Category:", saved['category'], list(CONVERTER_CATEGORIES))
        self.converter_amt = self._amount_row(content, lambda: self.calc_converter(now=True))
        self.from_choice = self._choice_row(content, "From Unit:", saved['from'], [], translate=True)

        # Swap button: Etzba -> mm becomes mm -> Etzba
        swap_row = SwapRow()
        spacer = Widget(size_hint_x=None, width=self.label_w)   # under the labels
        self.bind(label_w=spacer.setter('width'))
        swap_row.add_widget(spacer)
        swap_row.add_widget(Widget())
        self.swap_button = SwapButton(text=to_markup("⇅  Swap"))
        self.swap_button.bind(on_release=lambda *a: self.swap_units())
        swap_row.add_widget(self.swap_button)
        swap_row.add_widget(Widget())
        content.add_widget(swap_row)

        self.to_choice = self._choice_row(content, "To Unit:", saved['to'], [], translate=True)
        self._tip_label(content)
        self.converter_card, self.converter_result = self._result_card(content, main=True)

        conv = self.converter_state = SimpleNamespace()
        self._previous_label(content, conv)
        content.add_widget(Footer())
        def restore(state):
            self.converter_amt.text = state['amount']
            self.category_choice.value = state['category']  # refills the unit lists first
            self.from_choice.value = state['from']
            self.to_choice.value = state['to']
        conv.restore = restore

        self.last_category = None
        self.category_choice.bind(value=lambda *a: self.update_menus())
        self.update_menus()
        later = lambda *a: self.debounce('converter', 0.15, self.calc_converter)
        self.converter_amt.bind(text=later)
        for choice in (self.category_choice, self.from_choice, self.to_choice):
            choice.bind(value=later)
        return page

    def swap_units(self):
        from_unit, to_unit = self.from_choice.value, self.to_choice.value
        self.from_choice.value = to_unit
        self.to_choice.value = from_unit

    def update_menus(self):
        cat = self.category_choice.value
        if cat == self.last_category or cat not in CONVERTER_CATEGORIES:
            return
        self.last_category = cat
        units = core.converter_units(cat)
        for choice, default_index in ((self.from_choice, 0), (self.to_choice, 1)):
            choice.values = units
            if choice.value not in units:
                choice.value = units[min(default_index, len(units) - 1)]

    def calc_converter(self, now=False):
        amount = core.read_amount(self.converter_amt.text)
        if amount is None:
            self.clear_results(self.converter_result)
            return
        cat = self.category_choice.value
        from_unit, to_unit = self.from_choice.value, self.to_choice.value
        out = core.converter_text(cat, amount, from_unit, to_unit, self.hebrew)
        if out is None:
            return
        text, summary = out
        self.set_result(self.converter_result, text)
        state = dict(amount=self.converter_amt.text, category=cat, **{'from': from_unit, 'to': to_unit})
        self.note_result(self.converter_state, state, summary, now)

    # ── Calculator tab ───────────────────────────────────────────────────────
    def create_calculator_tab(self):
        self.calc = core.Calculator(core.load_history(), on_history_change=self.history_changed)
        # Normally everything fits; on a very small phone the page scrolls instead of cutting things off
        self.calc_scroll, page = self._scroll_page()

        display = CalcDisplay(orientation='vertical', size_hint_y=None, height=self.calc_display_h,
                              padding=[dp(12), dp(4), dp(12), dp(6)])
        self.bind(calc_display_h=display.setter('height'))
        self.calc_input_label = LeftLabel(font_size=sp(self.calc_input_sizes()[0]), bold=True)
        self.calc_result_label = LeftLabel(font_size=self.fs_choice, color=T['accent'], size_hint_y=None,
                                           height=self.fs_choice * 1.9)
        self.bind(fs_choice=lambda *a: setattr(self.calc_result_label, 'font_size', self.fs_choice))
        self.bind(fs_choice=lambda *a: setattr(self.calc_result_label, 'height', self.fs_choice * 1.9))
        display.add_widget(self.calc_input_label)
        display.add_widget(self.calc_result_label)
        page.add_widget(display)

        # Key colours: white digits, blue-tinted operators, solid blue "=", grey for the rest
        def key_colours(char):
            if char == '=':
                return T['accent'], (1, 1, 1, 1), T['accent_dark']
            if char in '÷×-+':
                return T['accent_soft'], T['accent'], get_color_from_hex('#CFDDFB')
            if char in '0123456789.':
                return T['card'], T['text'], T['hover']
            return T['key_fn'], T['text'], T['border']

        self.calc_keys = GridLayout(cols=4, spacing=dp(6), size_hint_y=None, row_force_default=True)
        self.calc_key_widgets = {}
        for row in core.CALC_KEYS:
            for char in row:
                bg, fg, pressed = key_colours(char)
                key = CalcKey(text=char, bg_color=bg, fg_color=fg, press_color=pressed)
                if char in SYMBOL_CHARS:
                    key.font_name = 'Symbols'
                key.bind(on_release=lambda k, ch=core.CALC_SYMBOLS.get(char, char): self.calc_press(ch))
                self.calc_keys.add_widget(key)
                self.calc_key_widgets[char] = key
        page.add_widget(self.calc_keys)

        # History: newest first; tap a line to use its answer
        head = BoxLayout(size_hint_y=None, height=dp(22), padding=[dp(4), 0])
        head.add_widget(LeftLabel(text="History  ·  tap to use the answer", font_size=self.fs_small,
                                  color=T['muted']))
        clear = LinkLabel(text="Clear", color=T['accent'], size_hint_x=None, width=dp(56), halign='right',
                          size_hint_y=1)
        clear.bind(on_release=lambda *a: self.calc.clear_history())
        head.add_widget(clear)
        page.add_widget(head)
        self.history_card = Card(padding=[dp(4), dp(6)], size_hint_y=None)
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4), bar_color=T['muted'],
                            bar_inactive_color=T['border'])
        self.history_list = GridLayout(cols=1, size_hint_y=None)
        self.history_list.bind(minimum_height=self.history_list.setter('height'))
        scroll.add_widget(self.history_list)
        self.history_card.add_widget(scroll)
        page.add_widget(self.history_card)
        page.add_widget(Footer())

        self.calc_scroll.bind(size=self.fit_calc_keys)
        self.bind(compact=self.fit_calc_keys, calc_display_h=self.fit_calc_keys,
                  history_row_h=self.fit_calc_keys, gap=self.fit_calc_keys)
        self.calc_input_label.bind(width=lambda *a: self.update_display())
        self.refresh_history()
        self.update_display()
        return self.calc_scroll

    def fit_calc_keys(self, *args):
        """Keys as tall as the screen allows, leaving room for at least 2 history lines.
        If even the smallest keys don't leave that room, the page scrolls."""
        height = self.calc_scroll.height
        spacing = dp(4 if self.tiny else 5 if self.compact else 6)
        fixed = dp(4) + dp(6) + self.calc_display_h + dp(22) + dp(24) + 4 * self.gap
        min_history = 2 * self.history_row_h + dp(12)
        key_min, key_max = ((dp(32), dp(46)) if self.tiny else (dp(36), dp(52)) if self.compact
                            else (dp(42), dp(60)))
        key_height = max(key_min, min(key_max, (height - fixed - min_history - 5 * spacing) / 6))
        keys = 6 * key_height + 5 * spacing
        self.calc_keys.spacing = spacing
        self.calc_keys.row_default_height = key_height
        self.calc_keys.height = keys
        self.history_card.height = max(min_history, height - fixed - keys)

    def update_display(self):
        text = self.calc.display_input()
        width = self.calc_input_label.width
        if width < 50:   # not laid out yet
            width = Window.width - 2 * self.pad_x - dp(24)
        room = width - dp(2)
        sizes = [sp(size) for size in self.calc_input_sizes()]
        size = sizes[-1]
        for candidate in sizes:
            if text_width(text, 'Heebo', candidate, bold=True) <= room:
                size = candidate
                break
        else:   # with a large font size set on the phone: smaller still, until it fits
            while size > dp(10) and text_width(text, 'Heebo', size, bold=True) > room:
                size -= sp(0.5)
        self.calc_input_label.font_size = size
        self.calc_input_label.text = text
        self.calc_result_label.text = self.calc.result_text()

    def calc_press(self, value):
        self.calc.press(value)
        self.update_display()

    def calc_paste(self, number):
        self.calc.paste(number)
        self.update_display()

    def history_changed(self):
        core.save_history(self.calc.history)
        self.refresh_history()

    def refresh_history(self):
        self.history_list.clear_widgets()
        for i, (sum_text, answer) in enumerate(self.calc.history):
            row = HistoryRow(text=to_markup(f"{sum_text} = {answer}"))
            row.bind(on_release=lambda r, i=i: self.use_history(i))
            self.history_list.add_widget(row)

    def use_history(self, index):
        self.calc.use_history(index)
        self.update_display()

    def _dialog_open(self):
        return any(isinstance(w, ModalView) for w in Window.children)

    def on_back(self):
        """The phone's Back button: closes a pop-up if one is open, otherwise goes to the
        home screen like other apps (the app stays open in the background).
        On a phone, Back reaches the app as Escape from HalachicActivity (java/), which
        catches it before SDL can turn it into a game-controller button."""
        dialogs = [w for w in Window.children if isinstance(w, ModalView)]
        if dialogs:
            dialogs[0].dismiss()
            return True
        if platform == 'android':
            try:
                from jnius import autoclass
                autoclass('org.kivy.android.PythonActivity').mActivity.moveTaskToBack(True)
            except Exception as e:
                logging.warning(f"Back button: {e}")
            return True
        return False   # on a computer, Escape does what Kivy normally does

    def on_key_down(self, window, key, scancode, codepoint, modifiers):
        """A keyboard (on a computer, or plugged into the phone) works the calculator
        while its tab is open: Enter is =, Backspace is ⌫, Ctrl+V pastes and Ctrl+C copies.
        Back (Escape) is handled by on_back."""
        if key in (27, 1073742094):   # Back / Escape (and SDL's "AC Back")
            return self.on_back()
        if self.sm.current != "Calculator" or self._dialog_open():
            return False
        if 'ctrl' in modifiers and codepoint in ('v', 'c'):
            if codepoint == 'v':
                number = core.clipboard_number(Clipboard.paste())
                if number is not None:
                    self.calc_paste(number)
            elif self.calc.current_input:
                Clipboard.copy(self.calc.current_input)
            return True
        if key in (13, 271):      # Enter, keypad Enter
            self.calc_press("=")
            return True
        if key == 8:              # Backspace
            self.calc_press("⌫")
            return True
        return False

    def on_textinput(self, window, text):
        if self.sm.current != "Calculator" or self._dialog_open():
            return False
        for char in text:
            if char in ('c', 'C'):
                self.calc_press("C")
            elif char in "0123456789.+-*/%()":
                self.calc_press(char)
        return True


if __name__ == '__main__':
    HalachicConverterApp().run()
