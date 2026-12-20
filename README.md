<p align="center"><img src="shuttershuttle/assets/logo-256.png" width="120" alt="ShutterShuttle logo"></p>

<h1 align="center">ShutterShuttle</h1>
<p align="center"><b>Phone photos, straight to your PC (and back). No more emailing yourself.</b></p>

<p align="center">
  <a href="https://github.com/JonathanEDressel/ShutterShuttle/releases/latest"><img src="https://img.shields.io/badge/Download-Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-F59E0B?logo=github&logoColor=white" alt="Download for Windows, macOS or Linux"></a>
  <a href="https://github.com/sponsors/JonathanEDressel"><img src="https://img.shields.io/badge/Sponsor-JonathanEDressel-ea4aaa?logo=githubsponsors&logoColor=white" alt="Sponsor JonathanEDressel"></a>
  <img src="https://img.shields.io/badge/license-MIT-16A34A" alt="MIT license">
</p>

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <img src="docs/screenshot.png" width="640" alt="ShutterShuttle: scan the QR code and photos fly into your folder">
</picture></p>

ShutterShuttle is a small, free, open-source desktop app. Open it, scan the QR code with your phone's camera (iPhone or Android), pick photos, and they fly into whichever folder you chose on your computer. It works the other way too: click **Send to phone** and the files show up on your phone.

- **No phone app to install.** iPhones use Safari, Android phones use Chrome.
- **No cloud, no account.** Photos go straight from phone to PC over your own Wi-Fi and never touch the internet.
- **Full quality.** No email compression or attachment limits, and videos work too.
- **Built for big batches.** Send thousands of photos or multi-GB videos at once. Up to 6 files go at a time over reused connections, uploads stream straight to disk, and they retry on their own if the Wi-Fi drops.
- **Thousands of photos, no selecting.** Plug the phone in with a USB cable and click **Import everything**: every photo and video in the camera roll is copied, and re-runs copy only what's new. Or, on an iPhone, set up the **Send to PC** Shortcut once and it sends your whole library over Wi-Fi, up to 5,000 per run.
- **Only sends what's new.** The phone page shows when you last synced. Select everything since then (or your whole camera roll): the phone asks the PC which photos it already has and sends only the new ones, saying "Sending the 37 new ones".
- **PC to phone, too.** Pick files, or just drag them onto the window, and they appear in a **From your PC** grid on the phone page, ready to save.
- **Text and links, both ways.** Send a link or note from the phone and it lands on your PC's clipboard; press **Ctrl+V** in the app to send your PC's clipboard to the phone.
- **Remembers your phone.** The link stays the same between launches, so add the page to your Home Screen once and never rescan. Several phones can connect, and each one is named.
- **Tidy folders, if you like.** Optional: sort into `Year\Month` folders by the date each photo was taken, convert iPhone HEIC photos to JPG, and give each phone its own subfolder.
- **See what landed, and who sent it.** A strip of thumbnails shows recent arrivals, each with a coloured badge for the phone that sent it; hover for the phone's name, click to find the file. The feed names the phone on every line.
- **History.** A searchable log of everything that came and went: photos, files and notes, grouped by day, filterable by direction and phone. Double-click to find a file.
- **Dark mode and 14 languages.** English, Español, Français, Deutsch, Português, Italiano, Nederlands, Polski, Türkçe, Русский, 日本語, 中文, 한국어 and Bahasa Indonesia. The app follows Windows (or pick one in Settings); the phone page follows each phone's own language and dark mode.
- **Share the link without scanning.** On the phone page, **💬 Text it** sends the link by Messages (or any app), so someone else on the same Wi-Fi can open it without being near the PC.
- **Stays out of the way.** Closing the window keeps it running in the tray, with a notification when photos arrive. It can start with Windows, too.
- **Keeps itself up to date.** It checks for a new version every 15 minutes and asks before updating; the update downloads and restarts in a few seconds. Right-click the window → **Check for updates** to look right away.

## How to use it

1. Download `ShutterShuttle.exe` from the [latest release](https://github.com/JonathanEDressel/ShutterShuttle/releases/latest) and run it. It needs no install. Because the app isn't code-signed, Windows SmartScreen may warn you the first time: click **More info → Run anyway**. (macOS and Linux builds are on the same page; see [Mac and Linux](#mac-and-linux).)
2. Click **Change** to choose where photos should land. The default is `Pictures\ShutterShuttle`, and your choice is remembered.
3. Point your phone's camera at the QR code and tap the link.
4. Tap **Choose photos & videos**, select some, and tap **Add**. Keep the page open, with the screen on, until everything shows ✓.

**Big batch? Make it faster:** in the iPhone photo picker, tap **Options** and choose **Current**. The iPhone then hands over the original files instead of converting each photo first, which is often the slow "Preparing…" step. (Turn on **Convert HEIC to JPG** in Settings if you want JPGs on the PC.)

**To send files to your phone:** click **Send to phone → Photos & files…**, or drag files or folders onto the window. With the page open on the phone, they appear under **From your PC** within a few seconds.
- **Android:** tap a photo → **⬇ Download**, or **Save all**. Downloads show up in your gallery, in the **Download** folder.
- **iPhone, one-tap Save to Photos:** tap **Turn on** on the phone page once (see below). After that, tap a photo → **Save to Photos**, or **Save all**, then choose **Save Image** / **Save Video** in the share sheet. Save all goes in batches of up to 20.
- **iPhone, without turning it on:** tap a photo, then tap and hold it and choose **Save to Photos**. **⬇ Download** and **Save all** save to the Files app instead.
- **To stop sharing:** click the pink count badge on **Send to phone**. Nothing is deleted.

### The phone app (automatic backup)

**[ShutterShuttle for iPhone & Android](https://github.com/JonathanEDressel/ShutterShuttle-Mobile)** does everything the phone page does, plus **automatic backup**: once it's paired, new photos go to your PC by themselves whenever the phone is on the same Wi-Fi. Open the app, tap **Scan the QR code**, and point it at this window. It finds your PC again by itself if its address changes (the PC announces itself on the local network). Needs ShutterShuttle 0.9.0 or newer on the PC.

### Moving a whole camera roll (thousands of photos)

**Over a USB cable (iPhone or Android):** right-click the window → **Import from phone (USB)…** (or click **🔌 USB import** above the gallery). Plug in the phone and unlock it; on an iPhone tap **Trust**, on Android pick **File transfer** in the USB notification. Click **Import everything**. Every photo and video in the phone's camera roll (its `DCIM` folder) is copied to your photos folder, through the same duplicate check, date folders and HEIC to JPG as Wi-Fi transfers. Nothing on the phone changes. Run it again any time: only new photos are copied, and if the phone locks or the cable slips, it carries on where it left off. Cameras and memory cards with a `DCIM` folder work too. On an iPhone, **Settings → Photos → Transfer to Mac or PC → Keep Originals** makes it faster.

**Over Wi-Fi with an iPhone Shortcut:** on the phone page, open **⚡ Send your whole library (Shortcut)** and follow the 8 steps (about 3 minutes, once). The page gives you this phone's own Shortcut link. Each run sends up to 5,000 photos and videos it hasn't sent yet, oldest first, with no selecting; the PC remembers how far each phone has got. (Apple only lets signed Shortcuts be shared, so for now it's built by hand from the guide.)

**Text and links:** on the phone, open **Send text or a link to your PC**; it's copied to the PC's clipboard (links can be opened from the feed). To go the other way, copy something on the PC and press **Ctrl+V** in the app (or **Send to phone → Clipboard text**); the phone shows it with **Copy** and **Open** buttons.

**Right-click anywhere in the window** for everything in one place: send files or clipboard text, open or change the photos folder, copy the phone link, **history**, settings, **check for updates**, support, hide to tray and quit. The tray icon has the same shortcuts.

**Settings (⚙):**

| Setting | What it does |
| --- | --- |
| Sort into date folders | Photos land in `2026\12`-style folders by the date they were taken (read from the photo or video itself) |
| Convert HEIC to JPG | iPhone photos open in any Windows app. The date, location and colour profile are kept |
| A folder for each phone | Each phone gets its own subfolder, named after the phone |
| Start with Windows | Starts quietly in the tray when you sign in |
| Keep running in the tray | Closing the window keeps ShutterShuttle ready; quit from the tray icon or the right-click menu |
| Theme | Auto (follows Windows), Light or Dark |
| Language | Auto (follows Windows) or any of the 14 languages, from a drop-down. The phone page follows the phone's own language |
| Phone link → New link | Disconnects every phone (they'll need to scan the new code) |

### The secure page (one-time setup)

iPhone Safari only allows "Save to Photos" (and keeping the screen awake) on secure **https** pages. ShutterShuttle makes its own certificate for your PC, so the same address also works as `https://`. Because that certificate comes from your PC and not a public authority, the iPhone warns the first time:

1. On the phone page, tap **Turn on** (or **Switch to the secure page** at the bottom), then **Continue**.
2. Safari says **This Connection Is Not Private**. Tap **Show Details → visit this website → Visit Website**.

That's it. Next time you scan the QR code, the page switches to the secure version by itself. If Safari shows the warning again, repeat step 2. **Use the basic page** at the bottom switches back.

The phone and PC must be on the **same Wi-Fi network**. The first time you run it, Windows may ask whether to allow network access. Choose **Private networks** so the phone can reach it.

## Why Wi-Fi and not Bluetooth?

iPhones can't send files to Windows or Linux PCs over Bluetooth. iOS has no Bluetooth file-transfer profile, and AirDrop only works between Apple devices. A custom iPhone app could push data over Bluetooth Low Energy, but it would be very slow (tens of seconds per photo) and you'd have to install it from the App Store. Local Wi-Fi is the same "nearby, no internet" idea, roughly 100 times faster, and needs nothing on the phone.

## Security

- The app only listens on your local network. It also announces itself there (Bonjour/mDNS) with its id, name and version, never the key, so the phone app can find it.
- A random key is built into the QR code and kept between launches, so your phone's bookmark keeps working. Requests without that key are rejected, so another device on the network can't send you files, or see what you're sharing, unless it has scanned your code. **Settings → New link** makes a fresh key and disconnects every phone.
- The iPhone Shortcut link contains the same key (plus the phone's own id), so **New link** turns it off too.
- USB import only reads from the phone; it never changes or deletes anything on it.
- **Send to phone** only shares the exact files and text you choose, and only until you clear them or quit the app.
- The only internet request the app makes is a check of this repo's latest release on GitHub, at launch and then every 15 minutes. Nothing about you or your photos is sent.
- Filenames are cleaned up so an upload can't write outside the folder you chose.
- The page works over plain HTTP or HTTPS on the same port. HTTPS uses a certificate made on your PC and kept in `%APPDATA%\ShutterShuttle\tls`. It names only this PC's addresses, can't be used to sign other certificates, and is replaced automatically if your PC's address changes or it nears expiry. Nothing is installed on the phone.
- Plain HTTP traffic isn't encrypted. That's fine at home, but on untrusted public Wi-Fi use the secure page or don't use it at all.

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m shuttershuttle
```

It needs Python 3.10 or newer. Tkinter is included with Python on Windows and macOS.

## Mac and Linux

Each release also has `ShutterShuttle-macOS.zip` and `ShutterShuttle-Linux.tar.gz`, built automatically by GitHub Actions (`.github/workflows/build.yml`). They aren't signed, so:
- **macOS:** unzip, then right-click **ShutterShuttle.app → Open** the first time.
- **Linux:** extract, then run `./ShutterShuttle`.

Everything works the same except the Windows-only extras: drag-and-drop onto the window, start with Windows, and self-updating (the update prompt opens the download page instead). macOS has no tray icon, so closing the window quits.

## Build the .exe

```powershell
.\build_exe.ps1      # → dist\ShutterShuttle.exe
```

To redraw the logo after changing its design: `python tools/make_logo.py`.

## How it works

| File | What it does |
| --- | --- |
| `shuttershuttle/server.py` | Small built-in HTTP server. Streams each upload to disk, checks for duplicates by SHA-256, avoids overwriting files that share a name, and serves the files you share with the phone (with Range support for videos) |
| `shuttershuttle/discovery.py` | Announces the PC on the local network (Bonjour/mDNS `_shuttershuttle._tcp`, with only its id, name and version) so the phone app can find it. The app checks it's the right PC with `/hello`, a challenge answered with an HMAC of the access key, before it sends the key |
| `shuttershuttle/phone_page.py` | The mobile web page: photo picker, skipping files already on the PC, up to 6 uploads at a time (3 big videos at most) with automatic retry, a short list of recent files so huge batches stay fast, the **From your PC** grid, and confetti |
| `shuttershuttle/gui.py` | The animated Tkinter window. The QR code, gallery and every animation are drawn on one canvas |
| `shuttershuttle/update_dialog.py` | The animated "a fresh version is here" dialog with its progress bar and confetti |
| `shuttershuttle/settings_panel.py` | The settings window with its animated switches |
| `shuttershuttle/media.py` | Reads when a photo or video was taken, converts HEIC to JPG and makes gallery thumbnails |
| `shuttershuttle/tray.py` | The tray icon and its notifications |
| `shuttershuttle/winextras.py` | Windows-only bits: drag-and-drop, start with Windows, noticing a locked screen |
| `shuttershuttle/tls.py` | Makes and renews the PC's own HTTPS certificate, so iPhone Safari can offer Save to Photos |
| `shuttershuttle/updater.py` | Asks GitHub for the latest release and, if you agree, downloads the new `.exe`, swaps it in and restarts |
| `shuttershuttle/usb_import.py` | Import over a USB cable: finds phones, cameras and cards with a `DCIM` folder through the Windows Shell, copies each file and files it like an upload. `ShutterShuttle.exe --list-devices` writes what it can see to the log |
| `shuttershuttle/history.py` | The transfer log (`history.jsonl`) and the searchable History window |
| `shuttershuttle/theme.py` | Light and dark colour palettes, swapped live |
| `shuttershuttle/i18n.py`, `shuttershuttle/locales/` | Translations: one file per language for the app and the phone page. To add a language, copy `locales/es.py` and list it in `locales/__init__.py` |
| `shuttershuttle/support.py` | Donation links shown in the app's Support panel |
| `shuttershuttle/config.py` | Remembers your folder, settings and phone link (`%APPDATA%\ShutterShuttle\config.json`). `received.jsonl` next to it remembers what arrived, so re-sends are skipped even after sorting or converting. Errors and crashes are logged in `shuttershuttle.log` |

## Support ShutterShuttle

ShutterShuttle is free and open source. If it saves you a few emails to yourself, chipping in keeps it going. You can also do this from the **♥ Support** button in the app.

**[Sponsor on GitHub](https://github.com/sponsors/JonathanEDressel)**, or send crypto:

<details>
<summary><b>Crypto addresses</b></summary>

| Coin | Address |
| --- | --- |
| Bitcoin (BTC) | `32BJw5mpyQ6fuLeiR5yrAAR2H8gerB9GAD` |
| Ethereum (ETH) | `0xc0066CCD708376cF3fA34CF5a3a8eB88AF58c97A` |
| Solana (SOL) | `7vfBGpjZTEZEsKNi1ZdYYBPGq1uFzWvLuV6xRP13tSo9` |
| XRP | `rLHzPsX6oXkzU2qL12kHCH8G8cnZv1rBJh`, tag `204756592` |
| Shiba Inu (SHIB, ETH network) | `0xc0066CCD708376cF3fA34CF5a3a8eB88AF58c97A` |

</details>

## License

MIT
