# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

The **Android version of the Halachic Converter** (Python 3, Kivy 2.3). It is a separate project from the Windows app in `../Halachic converter/`, with its own Git history. Never edit the Windows app from here.

- `halachic_core.py`: everything except the screens. The data tables, calculations, formatting, Hebrew names, silver price and exchange-rate downloads, saved settings and the calculator are **copied from the Windows app's `halachic_core.py`** (the Windows app keeps everything except its window there). Copied parts are kept word for word, so the two apps give identical answers. It has no Kivy in it.
- `main.py`: the Kivy screens. Buildozer needs this name for the APK.
- `fonts/`: Heebo Regular, Medium and Bold, plus its licence (SIL OFL). These are fixed weights made from Google's variable font. Heebo is Roboto with Hebrew added. Kivy's own font has no Hebrew.
- `icon.png`: the 256 px image from the Windows app's `app.ico`.

## Commands

```powershell
python main.py                 # try the app on a PC in a phone-sized window (360x680)
python tests/test_core.py      # ~14,000 checks, ~2 min: same answers as the Windows app
python tests/test_ui.py        # ~17,700 checks, ~30 s: the screens, in a hidden window
```

Run both tests after every change.
- **`test_core.py`** loads the Windows app from `../Halachic converter/halachic_converter.py`, or from the path in the `DESKTOP_APP` environment variable. Its calculations are in its own `halachic_core.py` (`hcore` in the test), which has the same name as this project's: the test loads it from the Windows folder, then drops it from `sys.modules` before importing this one. It opens it hidden and compares everything: what every tab, the Converter and the calculator show, the downloads (with fake replies), formatting and the Amount box rules.
- **`test_ui.py`** checks that every screen combination shows halachic_core's text with the Hebrew drawn correctly. It also checks that everything fits a 360×680 screen, and that the drop-downs, switches, number taps, copy/paste, the calculator, the keyboard and the saved settings work.

Both tests use a temporary APPDATA and fake every download.

Kivy test notes:
- A hidden window reports a screen density of 0, so the tests set `KIVY_METRICS_DENSITY=1` and `KIVY_DPI=96`.
- Set `KIVY_LOG_MODE=MIXED` before importing Kivy, or Kivy swallows error messages.
- To drive the app without its endless loop, use `app._run_prepare()` and then `EventLoop.idle()`.

## Silver price on the phone (Android only)

- **Refresh rules**:
  - The ↻ button at the end of the Coins tab's Currency row downloads a new price straight away.
  - While the Coins tab is showing, a price that is 10 minutes old is replaced automatically (`auto_refresh_price`, checked every 30 s). This also happens on opening the Coins tab and on returning to the app (`on_resume`).
  - A failed try is repeated 10 minutes later.
- **The one deliberate difference from the Windows app's download code:** `fetch_silver_price` and `fetch_silver_price_ils` take an optional `max_age`, default 10 minutes, which gives identical behaviour. The ↻ button passes `timedelta(0)`.

## Keeping the two apps in step

If a calculation, table, Hebrew name or download changes in the Windows app, copy the change into `halachic_core.py`. Then run `tests/test_core.py`, which fails until the two agree.

The functions that build screen text (`measure_text`, `equivalences_text`, `coin_parts`/`coin_text`/`coin_value`, `converter_text`) and the `Calculator` class reproduce the Windows app's `calc_measure`, `calc_coin`, `_show_equivalences`, `calc_converter` and `create_calculator_tab` without the Tk parts.

The Windows app's rules also apply here, and its CLAUDE.md describes them:
- don't change the opinion values;
- the silver price fetch is fragile;
- the formatting rules are deliberate.

## Screens (main.py)

- **Layout:**
  - There is no title bar, to save room on small phones.
  - Two rows of four buttons: the seven tabs plus `LangToggle`, the Hebrew switch "עברית" (one setting for all tabs).
  - Below them is a `ScreenManager`. Every page scrolls as one, and the email `Footer` ends each page.
  - The `Footer` shows `EMAIL` (the contact address). Tapping it opens a new email in the email app (`open_email`: `ACTION_SENDTO`, then `ACTION_VIEW`). With no email app, a small menu says so and offers "Copy email address".
  - Each field row (label + box) sits in the middle of the page. The boxes are `app.field_w` wide: the longest drop-down name (`widest_choice`, all names in both languages) plus room for the arrow, never wider than the screen allows. The Imperial / All opinions switches sit together in the middle of the page (`CentredRow`). The Converter's rows are Category, Amount, From Unit, Swap, To Unit; Swap sits over the middle of the boxes (`SwapRow`). A drop-down's list has no title.
- **Sizes fit the screen:**
  - `update_metrics` runs at start-up and whenever the window size changes. It sets the app's size properties (`row_h`, `tab_h`, `label_w`, `gap`, `fs_*`...), which the KV rules use as `app.<name>`.
  - On small screens (under 640 dp tall or 340 dp wide), `compact` is True and gives tighter rows and slightly smaller text.
  - Box heights also grow with the phone's font-size setting, so text never spills out of them.
  - `FitLabel` (tab and field names) and `LangToggle` shrink their text a little when it doesn't fit.
  - The calculator's keys grow with the screen (42–60 dp, or 36–52 dp when compact) and always leave room for 2 history lines. If even the smallest keys don't fit, its page scrolls.
  - `tests/test_ui.py` checks every page at 320×427 up to 412×870, and with the font size at 1.15× and 1.3×.
- **Colours:** every colour is in `THEME`, the same as the Windows app. The KV rules get them as `c_<name>` through `#:set` lines.
- **Hebrew:** Kivy draws text left to right, letter by letter.
  - `core.visual_order` reverses each Hebrew name. It also turns the spaces inside the name into no-break spaces, because Kivy never breaks a line at one, so a name is never split.
  - `to_markup` applies this. It also puts the few symbols Heebo lacks (`√⌫⇅↩→▾`) into Kivy's DejaVu Sans, and turns the numbers marked by `mark_numbers` into `[ref]`s.
  - `ResultLabel.logical` keeps the plain text.
- **Touch and the keyboard:**
  - Tapping a number offers Copy or Send to calculator.
  - After Copy, the next tap on an Amount box or the calculator display offers "Paste N".
  - A long press or right-click on the calculator display offers Paste/Copy.
  - `AmountInput` accepts only what the Windows app's Amount box does.
  - A keyboard works the calculator while its tab is open.
  - **The Back button.** Some keypad phones report their keypad as a game controller (it has a D-pad), so SDL turns Back into a controller button and Kivy never sees it. `java/org/halachicconverter/HalachicActivity.java` (set as `android.entrypoint` and `android.activity_class_name`, with `android.add_src = java`) catches Back first and sends it to SDL as Escape. `on_back` then closes an open pop-up, or calls `moveTaskToBack` to go to the home screen.
- **Results (as in the Windows app):** numbers in the main result cards are bold, and a currency sign is bold with its amount (`to_markup(..., bold=True)`). The lists stay plain. The Coins result shows the value first, then the weight, then "Checked" in grey.
- **Opens where it was left:** `config.json` keeps the open tab and each tab's choices (unit, opinion, switches, the Converter's category and units), like the Windows app; amounts start at 1. `save_config` writes only when something changed, and only once `build` has finished (`_ready`).
- **Saved files:** they live in `App.user_data_dir`. That is the app's private storage on Android, and `%APPDATA%\halachicconverter` on a PC (not the Windows app's folder). Errors are logged to `app.log` there.

## Building the APK (GitHub Actions)

The repo is `Vibe-coder-12/halachic-converter` (remote `origin`). Every push to `main` runs `.github/workflows/build-apk.yml`:
- It runs Buildozer 1.5 on ubuntu-22.04, which uses python-for-android's latest release (Python 3.14 in the app).
- A run takes about 13 minutes with the cache, and about 30 without.
- From `main`, the APK goes on the `apk-latest` release (HalachicConverter.apk). The APK is signed with the repository secret `SIGNING_KEY` ("password:base64 of the .jks"; never in git), so each one installs over the last. Without it, a debug APK is built and not released. Changes to `.md` files and `tests/` don't start a build.

When a build fails, the workflow pushes the log to the `build-log` branch; read it with `git fetch origin build-log`.

python-for-android quirks already worked around in `buildozer.spec`:
- **One architecture only (`arm64-v8a`).** With two, the second architecture's `python -m venv venv` reinstalls the bundled pip over the upgraded one, and pip breaks with an ImportError.
- **`charset_normalizer` written with an underscore.** p4a compares `charset-normalizer` with `charset_normalizer`, misses the match, and adds the Android-only wheel, which its host pip refuses. The x86_64 wheel it installs instead can't load on the phone; `requests` then falls back to `chardet`.
