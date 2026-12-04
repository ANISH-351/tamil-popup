# Tamil Popup

A Windows tray app: press **Alt+T** anywhere, type Thanglish (`vanakkam`) or simple English
(`thank you`), pick a suggestion, and the Tamil text (வணக்கம், நன்றி) is pasted into the app
you were using.

## Using it

| Key | Action |
|---|---|
| **Alt+T** (configurable) | Open the popup near the mouse cursor |
| typing | Live Tamil suggestions (up to 5) |
| **Enter** | Pick the highlighted suggestion and paste |
| **↑ / ↓** (or Tab) | Move the highlight |
| **1 – 5** | Pick that suggestion directly and paste |
| **Space** | Convert the current word with the highlighted suggestion and keep typing the next word — `naan veetuku poren` → நான் வீட்டுக்கு போறேன் |
| **Backspace** in an empty box | Re-open the previous word for editing |
| **Esc** / click outside | Close without doing anything |

Suggestions marked **dict** come from the built-in word list; **★** marks words you picked before.
The footer shows whether online suggestions are available.

Tray menu: *Show popup*, *Settings…*, *Start with Windows*, *Quit*.

## Setup (from source)

Requires Windows 10/11 and Python 3.11+.

```powershell
cd tamil_popup
python -m pip install -r requirements.txt
python -m pytest -q          # rule-engine + engine tests
python main.py               # starts in the tray; add --debug for verbose logging
```

## Build a single .exe

```powershell
.\build.bat
```

This installs the requirements, runs the tests and writes `dist\TamilPopup.exe`
(one file, no console window, icon and data files bundled). Copy the exe anywhere and run it;
enable *Start with Windows* from the tray menu if you like.

## Where things are stored

`%APPDATA%\TamilPopup\`

* `settings.json` — hotkey, auto-paste, engine, theme, font size
* `learned.json` — the word you picked for each input (cleared via *Settings → Clear learned words*)
* `app.log` — log file (useful if something goes wrong)

## How suggestions are ranked

1. Words you picked before for the same input (most picked first)
2. Built-in dictionary (`data/en_ta_dictionary.json`): ~240 English words/phrases plus ~90 very common Thanglish spellings
3. The selected engine:
   * **Hybrid** (default): Google Input Tools when online, the offline rule engine otherwise.
     After a network failure Google is skipped for 20 s so typing stays instant offline.
   * **Google only**
   * **Offline only**: the rule engine

Network calls run on a worker thread pool, so the popup never freezes. A word you commit with
Space before Google answers gets an instant offline conversion that is upgraded in place
when the answer arrives (shown dimmed until then).

## Offline rule engine — spelling conventions

`engines/rule_engine.py` is a longest-match tokenizer with vowel signs, pulli and doubled consonants.

| Type | Tamil | Notes |
|---|---|---|
| a aa/A i ii/ee/I u uu/oo/U e E ai o O au | அ ஆ இ ஈ உ ஊ எ ஏ ஐ ஒ ஓ ஔ | `ee`→ஈ, `oo`→ஊ (veedu → வீடு). Use capital `E`/`O` for ஏ/ஓ |
| k g c q | க | `ng`+vowel → ங்க (singam → சிங்கம்), `nk` → ங்க |
| ch s | ச | `nj` → ஞ்ச mid-word (manjal → மஞ்சல்), ஞ at word start; `gn` → ஞ |
| t d | ட (த at word start) | `T`/`D` always ட |
| th dh | த | `nth`/`ndh` → ந்த (intha → இந்த) |
| n | ந at word start, ன elsewhere | `N` → ண, `nd`/`nt` → ண்ட, `ndr`/`nr` → ன்ற, `nn` → ண்ண after `a` (thanni), else ன்ன (ennai) |
| p b f, m, y, r, l, v w | ப ம ய ர ல வ | `R` → ற, `L` → ள, `rr` and mid-word `tr` → ற்ற (kaatru → காற்று) |
| zh z | ழ | tamizh → தமிழ் |
| sh, S, j, h, ksh | ஷ ஸ ஜ ஹ க்ஷ | |
| kk tt pp chch … | க்க ட்ட ப்ப ச்ச | any doubled consonant gets a pulli |

Alternates (up to 5 suggestions in total) swap ன/ண, ல/ள/ழ, ர/ற, lengthen the first vowel and
lengthen a final `a` (amma → அம்மா).

## Known limitations

* **Admin apps:** Windows blocks a normal app from sending keystrokes to an app running as
  Administrator. The text is still copied and a toast says *“press Ctrl+V”*. Run Tamil Popup
  as admin too if you need auto-paste there.
* **Google endpoint is unofficial** (`inputtools.google.com`), may change or be rate-limited.
  The app keeps working fully offline with the rule engine + dictionary.
* **Thanglish is ambiguous.** The rules cannot know that `sapadu` means சாப்பாடு (doubled ப்ப and
  two long vowels never written), that `poren` is போறேன், or whether `n` is ன or ண
  (`vanakkam` → வணக்கம்). These are documented as `xfail` cases in `tests/test_rule_engine.py`;
  Google, the built-in word list and the learning store cover the common ones, and capital
  letters let you force a spelling offline (`pOREn` → போறேன்).
* The one-file exe unpacks itself to a temp folder on every launch, so Alt+T starts working
  a few seconds (≈5–8 s) after you start it. Launching it again while it runs just shows
  "already running".
* A capital first letter is meaningful (`Amma` → ஆம்ம…); type lower-case unless you mean it.
* Words starting with a vowel after another vowel insert a glide (ய/வ): `theriala` → தெரியல.
* Some apps (games, remote desktops, a few Electron apps) ignore synthesized Ctrl+V; the text
  is on the clipboard regardless.
* The hotkey uses Win32 `RegisterHotKey`. If another program already owns the combination the
  app falls back to a keyboard hook (`keyboard` package); if that fails too, pick another hotkey
  in Settings.

## Project layout

```
main.py                    entry point (logging, single instance, Qt app)
app/  tray.py              tray icon + controller (hotkey → popup → paste)
      popup.py             the floating popup and word/sentence logic
      settings_window.py   settings dialog
      hotkey.py            RegisterHotKey thread (+ keyboard fallback)
      paster.py            clipboard, focus restore, Ctrl+V, admin detection
      winutil.py           ctypes Win32 helpers
      suggester.py         learned > dictionary > engine ranking
      learning.py          learned.json store
      config.py            settings.json, paths
      theme.py, toast.py, autostart.py
engines/ base.py  rule_engine.py  google_engine.py  hybrid_engine.py  dictionary.py
data/en_ta_dictionary.json
assets/icon.ico            (regenerate with tools/make_icon.py)
tests/                     pytest suite
```
