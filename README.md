# Tamil Popup

Type Thanglish (`vanakkam`) or simple English (`thank you`) in a hotkey popup on Windows and get
Tamil script (வணக்கம், நன்றி) pasted into whatever app you were using.

This repository contains both the **Windows app** and its **download website**.

```
public/          the website Vercel serves (index.html, images, downloads/TamilPopup.exe)
site/            website template + version info (site.json)
tamil_popup/     the Python/PyQt6 app — see tamil_popup/README.md
vercel.json      static hosting config (download headers, /download shortcut)
```

## Download

Get `TamilPopup.exe` from the website (or `public/downloads/TamilPopup.exe` in this repo),
double-click it, then press **Alt+T** in any app.

## Deploying the website on Vercel

The site is plain static HTML — no build step.

1. In Vercel: **Add New… → Project → Import** this GitHub repository.
2. Leave **Framework Preset = Other**. Build/output settings come from `vercel.json`
   (output directory `public`).
3. Deploy. The download button points to `/downloads/TamilPopup.exe`; `/download` redirects there too.

The exe is ~36 MB, under Vercel's 100 MB per-file limit on the Hobby plan. Every download
counts toward Vercel's bandwidth allowance (100 GB/month on Hobby ≈ 2,800 downloads).

## Releasing a new version of the app

```powershell
cd tamil_popup
.\build.bat                      # tests + PyInstaller -> dist\TamilPopup.exe
python tools\publish_site.py     # copies the exe into public/ and updates size + SHA-256
```

Bump `version` in `site/site.json` first, then commit and push — Vercel redeploys automatically.
