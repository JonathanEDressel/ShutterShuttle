<p align="center"><img src="shuttershuttle/assets/logo-256.png" width="120" alt="ShutterShuttle logo"></p>

<h1 align="center">ShutterShuttle</h1>
<p align="center"><b>Phone photos, straight to your PC (and back). No more emailing yourself.</b></p>

<p align="center">
  <a href="https://github.com/JonathanEDressel/ShutterShuttle/releases/latest"><img src="https://img.shields.io/badge/Download-Windows%20.exe-F59E0B?logo=windows&logoColor=white" alt="Download for Windows"></a>
  <a href="https://github.com/sponsors/JonathanEDressel"><img src="https://img.shields.io/badge/Sponsor-JonathanEDressel-ea4aaa?logo=githubsponsors&logoColor=white" alt="Sponsor JonathanEDressel"></a>
  <img src="https://img.shields.io/badge/license-MIT-16A34A" alt="MIT license">
</p>

<p align="center"><img src="docs/screenshot.png" width="640" alt="ShutterShuttle: scan the QR code and photos fly into your folder"></p>

ShutterShuttle is a small, free, open-source desktop app. Open it, scan the QR code with your iPhone camera, pick photos, and they fly into whichever folder you chose on your computer. It works the other way too: click **Send to phone** and the files show up on your iPhone.

- **No phone app to install.** The iPhone uses Safari.
- **No cloud, no account.** Photos go straight from phone to PC over your own Wi-Fi and never touch the internet.
- **Full quality.** No email compression or attachment limits, and videos work too.
- **Built for big batches.** Send thousands of photos or multi-GB videos at once. Uploads stream straight to disk and retry on their own if the Wi-Fi drops.
- **Skips duplicates instantly.** Before uploading, the phone asks the PC which photos it already has and skips them, so re-selecting your whole camera roll only sends what's new.
- **PC to phone, too.** Pick files on the PC and they appear in a **From your PC** grid on the phone page, ready to save.
- **Keeps itself up to date.** When a new version is released, the app asks whether you want it, then updates and restarts in a few seconds.

## How to use it

1. Download `ShutterShuttle.exe` from the [latest release](https://github.com/JonathanEDressel/ShutterShuttle/releases/latest) and run it. It needs no install. Because the app isn't code-signed, Windows SmartScreen may warn you the first time: click **More info → Run anyway**.
2. Click **Change** to choose where photos should land. The default is `Pictures\ShutterShuttle`, and your choice is remembered.
3. Point your iPhone camera at the QR code and tap the link.
4. Tap **Choose photos & videos**, select some, and tap **Add**. Keep the page open, with the screen on, until everything shows ✓.

**To send files to your phone:** click **Send to phone** on the PC and pick the files. With the page open on the phone, they appear under **From your PC** within a few seconds.
- **One-tap Save to Photos:** tap **Turn on** on the phone page once (see below). After that, tap a photo → **Save to Photos**, or **Save all**, then choose **Save Image** / **Save Video** in the share sheet. Save all goes in batches of up to 20.
- **Without turning it on:** tap a photo, then tap and hold it and choose **Save to Photos**. **⬇ Download** and **Save all** save to the Files app instead.
- **To stop sharing:** click the pink count badge on **Send to phone**. Nothing is deleted.

### The secure page (one-time setup)

iPhone Safari only allows "Save to Photos" (and keeping the screen awake) on secure **https** pages. ShutterShuttle makes its own certificate for your PC, so the same address also works as `https://`. Because that certificate comes from your PC and not a public authority, the iPhone warns the first time:

1. On the phone page, tap **Turn on** (or **Switch to the secure page** at the bottom), then **Continue**.
2. Safari says **This Connection Is Not Private**. Tap **Show Details → visit this website → Visit Website**.

That's it. Next time you scan the QR code, the page switches to the secure version by itself. If Safari shows the warning again, repeat step 2. **Use the basic page** at the bottom switches back.

The phone and PC must be on the **same Wi-Fi network**. The first time you run it, Windows may ask whether to allow network access. Choose **Private networks** so the phone can reach it.

## Why Wi-Fi and not Bluetooth?

iPhones can't send files to Windows or Linux PCs over Bluetooth. iOS has no Bluetooth file-transfer profile, and AirDrop only works between Apple devices. A custom iPhone app could push data over Bluetooth Low Energy, but it would be very slow (tens of seconds per photo) and you'd have to install it from the App Store. Local Wi-Fi is the same "nearby, no internet" idea, roughly 100 times faster, and needs nothing on the phone.

## Security

- The app only listens on your local network.
- Every launch creates a new random key that's built into the QR code. Requests without that key are rejected, so another device on the network can't send you files, or see what you're sharing, unless it has scanned your current code.
- **Send to phone** only shares the exact files you pick, and only until you clear them or close the app.
- The only internet request the app makes is a check, on launch, of this repo's latest release on GitHub. Nothing about you or your photos is sent.
- Filenames are cleaned up so an upload can't write outside the folder you chose.
- The page works over plain HTTP or HTTPS on the same port. HTTPS uses a certificate made on your PC and kept in `%APPDATA%\ShutterShuttle\tls`. It names only this PC's addresses, can't be used to sign other certificates, and is replaced automatically if your PC's address changes or it nears expiry. Nothing is installed on the phone.
- Plain HTTP traffic isn't encrypted. That's fine at home, but on untrusted public Wi-Fi use the secure page or don't use it at all.

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m shuttershuttle
```

It needs Python 3.10 or newer. Tkinter is included with Python on Windows and macOS. It also runs on macOS and Linux, but the packaged build script is for Windows only.

## Build the .exe

```powershell
.\build_exe.ps1      # → dist\ShutterShuttle.exe
```

To redraw the logo after changing its design: `pip install pillow` and then `python tools/make_logo.py`.

## How it works

| File | What it does |
| --- | --- |
| `shuttershuttle/server.py` | Small built-in HTTP server. Streams each upload to disk, checks for duplicates by SHA-256, avoids overwriting files that share a name, and serves the files you share with the phone (with Range support for videos) |
| `shuttershuttle/phone_page.py` | The mobile web page: photo picker, skipping files already on the PC, 3 uploads at a time with automatic retry, a short list of recent files so huge batches stay fast, the **From your PC** grid, and confetti |
| `shuttershuttle/gui.py` | The animated Tkinter window. The QR code and every animation are drawn on one canvas |
| `shuttershuttle/tls.py` | Makes and renews the PC's own HTTPS certificate, so iPhone Safari can offer Save to Photos |
| `shuttershuttle/updater.py` | Asks GitHub for the latest release and, if you agree, downloads the new `.exe`, swaps it in and restarts |
| `shuttershuttle/support.py` | Donation links shown in the app's Support panel |
| `shuttershuttle/config.py` | Remembers your chosen folder (`%APPDATA%\ShutterShuttle\config.json`). Errors and crashes are logged next to it in `shuttershuttle.log` |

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
