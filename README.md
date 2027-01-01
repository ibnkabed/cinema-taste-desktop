# Cinema Taste Desktop

It learns your taste in films and series and tells you how well the next one fits you, for Windows and Mac.

[![Cinema Taste in a minute and a half (watch on YouTube)](docs/demo.gif)](https://youtu.be/7IJdq7r5HYw)

[![Download Cinema Taste for Windows](https://img.shields.io/badge/Download-Windows-1E5BD8?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/ibnkabed/cinema-taste-desktop/releases/latest/download/Cinema-Taste-Desktop.exe) [![Download Cinema Taste for Mac](https://img.shields.io/badge/Download-Mac-111111?style=for-the-badge&logo=apple&logoColor=white)](https://github.com/ibnkabed/cinema-taste-desktop/releases/latest/download/Cinema-Taste-Desktop-Mac.dmg)

[Website](https://cinema-taste-desktop.pages.dev) · [Watch the video on YouTube](https://youtu.be/7IJdq7r5HYw) · Free and open source

## What it does

- **Learns from what you have already seen.** Five hundred of the most watched films and series come with the app as questions: liked it, okay, below par, disliked it, or not seen. Answer a few now and more whenever you like; the more you answer, the closer it gets.
- **A fit for every title,** from 0 to 100, for films and series that are already out, with the reasons: the genres, the people and the kind of story behind it. Every new verdict changes it.
- **Anticipation for what is coming.** A title nobody has rated yet is judged by its story and genre alone.
- **Eight sections:** home with your taste fingerprint, add, fit, to watch, watchlist, new works, library and archive.
- **New works for you.** New and upcoming films and series, the ones near your taste first.
- **No AI and no guesswork.** The fit is fixed arithmetic that runs on your computer. The same answers always give the same numbers.
- **English and Arabic.**

![Cinema Taste's home with an invented viewer's taste](docs/window.png)

## OMDb and TMDb

The five hundred questions need no key. To add other titles, search, and see new works, the app asks two public databases with your own free keys. Settings has a field for each, a link that opens the right page to get it, and a green check once it works.

- [OMDb](https://www.omdbapi.com/apikey.aspx): ratings, story, cast. Its data is under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
- [TMDb](https://www.themoviedb.org/settings/api): posters, dates, seasons and where to watch. This product uses the TMDB API but is not endorsed or certified by TMDB.

## Private by design

No account, no ads, no tracking. Your library is one file on your computer, which Settings can export and bring back on another one. Your keys are kept in Windows Credential Manager or the Mac's Keychain, never in that file. The app talks to OMDb and TMDb alone, and only once you have linked them. Support opens in your browser and tells the page the app's name, version, system and language.

Where the file is: `%LOCALAPPDATA%\Cinema Taste Desktop` on Windows, `~/Library/Application Support/Cinema Taste Desktop` on a Mac.

## Install

**Windows 10 or 11.** Open `Cinema-Taste-Desktop.exe`; there is nothing to install. It carries no paid signing certificate, so if Windows shows a warning, press **More info**, then **Run anyway**.

**Mac with Apple silicon, macOS 12 or later.** Open `Cinema-Taste-Desktop-Mac.dmg` and drag Cinema Taste to Applications. The first time, open **System Settings › Privacy & Security** and press **Open Anyway**.

## Support

A question, a fault or an idea: [Support](https://ibnkabed-support.pages.dev/?app=cinema-taste-desktop&lang=en). No account needed.

## For developers

The window is the system's own web view (WebView2 on Windows, WebKit on a Mac) around one local page, in Python with [pywebview](https://pywebview.flowrl.com). The engine is `app/ct/engine.py` and `app/ct/anticipation.py`.

```
pip install -r app/requirements.txt -r app/requirements-dev.txt
python app/main.py                 # set CINEMA_TASTE_DATA to a folder of its own for a trial
cd tests && python -m unittest
python tools/build_windows.py      # Windows: dist/Cinema-Taste-Desktop.exe
python mac/build.py                # Mac: mac/dist/Cinema-Taste-Desktop-Mac.dmg
```

## License

[MIT](LICENSE). Copyright (c) 2026 IbnKabed. The facts in `app/ct/known.json` (titles, years, genres, people) come from the OMDb API under CC BY-NC 4.0. The Cairo font is under the SIL Open Font License (`app/static/fonts/OFL.txt`).
