# Halachic Converter for Android

An Android app that turns the measures and coins of the Torah and Chazal into modern ones, and
shows what each amount comes to according to the different opinions, side by side.

For example: how many centimetres is an amah according to R' Chaim Noeh and the Chazon Ish? How
much is a reviis in millilitres? What is a perutah worth in pounds today?

## Download

| | App | Download |
|---|---|---|
| <img src="icon.png" width="56" alt="The Halachic Converter icon"> | **Halachic Converter** for Android (7 or newer, 64-bit) | [HalachicConverter.apk](https://github.com/Vibe-coder-12/halachic-converter/releases/download/apk-latest/HalachicConverter.apk) |

To install, open the download link on the phone and open the file. Android may ask to allow
installing from the browser. A newer version installs over the old one.

There is also a [Windows version](https://github.com/Vibe-coder-12/halachic-converter-windows), which gives the same answers.

## What it does

| Tab | What it converts |
|---|---|
| **Length** | Etzba, tefach, zeres, amah, kaneh, ris, mil, parsa |
| **Volume** | Kurtuv, beitzoh, reviis, log, kav, omer, hin, seoh, eifoh, lesech, cur and more |
| **Area** | Amah squared, beis rova, beis kav, beis seoh, up to beis cur |
| **Weight** | Dinnar/zuz, tartimar, moneh, kikar, kanter |
| **Coins** | From a perutah to a kikar shel kodesh: the weight in silver, and what that silver is worth today in pounds, dollars, euros or shekels |
| **Converter** | Any unit into another of the same kind, halachic or modern, in either direction |
| **Calculator** | An ordinary calculator. Tap any number in a result to copy it or send it here |

## Opinions

- **Length, volume and area:** R' Chaim Noeh and the Chazon Ish are always shown. "All opinions"
  adds the Rambam (R' Beinish), Igros Moishe, Noda Beyehuda and Chasam Sofer.
- **Weight and coins:** Rashi, the Rif and the accepted shiur.

## Good to know

- Results are in metric, with an Imperial switch for inches, feet, pounds and so on (US measures
  for volume).
- One switch, עברית, changes the names of the units and opinions to Hebrew.
- It opens with the tab and choices you last used.
- Everything works without internet except downloading new silver prices and exchange rates. With
  no connection, the last saved price is used.
- It fits small phones, including ones with a keypad.
- The app is for learning and general information. For a halachic decision, ask a Rav.

## What is in this repository

| File or folder | What it is |
|---|---|
| `main.py` | The screens (Python, Kivy) |
| `halachic_core.py` | The measures, opinions, calculations, Hebrew names and silver prices |
| `icon.png` | The app's icon |
| `fonts/` | The Heebo font, for English and Hebrew |
| `java/` | A small Android part that makes the Back key work on keypad phones |
| `tests/` | The automatic checks: `test_ui.py` for the screens, and `test_core.py`, which compares the answers with the Windows version and needs its code too |
| `preview_small_phone.py` | Shows the app on a computer at the size of a small phone |
| `buildozer.spec`, `.github/workflows/` | How GitHub builds the APK |
| `CLAUDE.md` | Detailed technical notes for working on the code |
| `LICENSE`, `THIRD-PARTY.md`, `THIRD-PARTY-LICENCES.txt` | The licence, and those of the parts made by others |

## Copyright

Copyright (C) 2026 Vibe-coder-12. All rights reserved. You may download the finished app and run it for personal use. You may not copy,
change, share or sell the code or the app without written permission. The full terms are in
[LICENSE](LICENSE). Libraries and fonts keep their own licences: see [THIRD-PARTY.md](THIRD-PARTY.md).
