<p align="center"><img src="shuttershuttle/assets/logo-256.png" width="120" alt="ShutterShuttle logo"></p>

<h1 align="center">ShutterShuttle</h1>
<p align="center"><b>Phone photos, straight to your PC. No more emailing yourself.</b></p>

<p align="center">
  <a href="https://github.com/JonathanEDressel/ShutterShuttle/releases/latest"><img src="https://img.shields.io/badge/Download-Windows%20.exe-F59E0B?logo=windows&logoColor=white" alt="Download for Windows"></a>
  <a href="https://github.com/sponsors/JonathanEDressel"><img src="https://img.shields.io/badge/Sponsor-JonathanEDressel-ea4aaa?logo=githubsponsors&logoColor=white" alt="Sponsor JonathanEDressel"></a>
  <img src="https://img.shields.io/badge/license-MIT-16A34A" alt="MIT license">
</p>

<p align="center"><img src="docs/screenshot.png" width="640" alt="ShutterShuttle: scan the QR code and photos fly into your folder"></p>

ShutterShuttle is a small, free, open-source desktop app. Open it, scan the QR code with your iPhone camera, pick photos, and they fly into whichever folder you chose on your computer.

- **No phone app to install.** The iPhone uses Safari.
- **No cloud, no account.** Photos go straight from phone to PC over your own Wi-Fi and never touch the internet.
- **Full quality.** No email compression or attachment limits, and videos work too.
- **Built for big batches.** Send thousands of photos or multi-GB videos at once. Uploads stream straight to disk, retry on their own if the Wi-Fi drops, and the phone stays awake until they finish.
- **Skips duplicates instantly.** Before uploading, the phone asks the PC which photos it already has and skips them, so re-selecting your whole camera roll only sends what's new.

## How to use it

1. Download `ShutterShuttle.exe` from the [latest release](https://github.com/JonathanEDressel/ShutterShuttle/releases/latest) and run it. It needs no install. Because the app isn't code-signed, Windows SmartScreen may warn you the first time: click **More info → Run anyway**.
2. Click **Change** to choose where photos should land. The default is `Pictures\ShutterShuttle`, and your choice is remembered.
3. Point your iPhone camera at the QR code and tap the link.
4. Tap **Choose photos & videos**, select some, and tap **Add**. Keep the page open until everything shows ✓.

The phone and PC must be on the **same Wi-Fi network**. The first time you run it, Windows may ask whether to allow network access. Choose **Private networks** so the phone can reach it.

## Why Wi-Fi and not Bluetooth?

iPhones can't send files to Windows or Linux PCs over Bluetooth. iOS has no Bluetooth file-transfer profile, and AirDrop only works between Apple devices. A custom iPhone app could push data over Bluetooth Low Energy, but it would be very slow (tens of seconds per photo) and you'd have to install it from the App Store. Local Wi-Fi is the same "nearby, no internet" idea, roughly 100 times faster, and needs nothing on the phone.

## Security

- The app only listens on your local network.
- Every launch creates a new random key that's built into the QR code. Uploads without that key are rejected, so another device on the network can't send you files unless it has scanned your current code.
- Filenames are cleaned up so an upload can't write outside the folder you chose.
- Traffic is plain HTTP on your LAN. That's fine at home, but avoid using it on untrusted public Wi-Fi.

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
| `shuttershuttle/server.py` | Small built-in HTTP server. Streams each upload to disk, checks for duplicates by SHA-256, and avoids overwriting files that share a name |
| `shuttershuttle/phone_page.py` | The mobile web page: photo picker, skipping files already on the PC, 3 uploads at a time with automatic retry, a short list of recent files so huge batches stay fast, keeping the screen awake, and confetti |
| `shuttershuttle/gui.py` | The animated Tkinter window. The QR code and every animation are drawn on one canvas |
| `shuttershuttle/support.py` | Donation links shown in the app's Support panel |
| `shuttershuttle/config.py` | Remembers your chosen folder (`%APPDATA%\ShutterShuttle\config.json`) |

## Support ShutterShuttle

ShutterShuttle is free and open source. If it saves you a few emails to yourself, chipping in keeps it going. You can also do this from the **♥ Support** button in the app.

**[Sponsor on GitHub](https://github.com/sponsors/JonathanEDressel)**, or give through Stripe:

| | One time | Monthly | Annual |
| --- | --- | --- | --- |
| **Spark** | [Any amount](https://buy.stripe.com/4gMdR8awWdSng4bfMQeAg06) | | |
| **Helper** | | [$10 / month](https://donate.stripe.com/fZuaEW8oO4hN8BJ0RWeAg00) | [$120 / year](https://donate.stripe.com/bJe7sK0Wm15B5pxcAEeAg02) |
| **Hero** | | [$25 / month](https://donate.stripe.com/aFa8wObB001x4lt6cgeAg01) | [$300 / year](https://donate.stripe.com/6oUcN40Wm4hN6tB0RWeAg03) |
| **Conqueror** | | [$50 / month](https://donate.stripe.com/5kQ4gy34ug0vbNV448eAg05) | [$600 / year](https://donate.stripe.com/eVqcN4cF48y39FNeIMeAg04) |

Card payments are handled securely by Stripe.

<details>
<summary><b>Or send crypto</b></summary>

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
