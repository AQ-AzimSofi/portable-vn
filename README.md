# Portable VN

Play a visual novel that runs on your Windows PC from your iPhone, in Safari. No app to install on the phone.

The PC streams the game window's picture and sound. Your taps go back as real mouse and keyboard input, so saving, settings, voice replay and menus are the game's own.

> Proof of concept. It works, but expect rough edges.

| Portrait, with ruby | Landscape, with the on-screen pad |
| --- | --- |
| <img src="docs/images/portrait-ruby.png" alt="Phone in portrait: the current line with ruby above the game picture" width="260"> | <img src="docs/images/landscape-pad.png" alt="Phone in landscape: the game with a D-pad and buttons on top" width="520"> |

The screenshots show the real phone page with a placeholder scene instead of a game.

## Features

- Works with most windowed games, because it uses the picture and normal input instead of hooking into the game
- Sound on the phone, even while the PC is muted
- Touch gestures, plus an optional D-pad for RPG Maker style games
- The current line above the game with ruby (furigana), for RPG Maker MV and MZ games
- Works on home Wi-Fi, or from elsewhere through [Tailscale](https://tailscale.com)

## Quick start

You need Windows 10 or 11, [Python 3.12](https://www.python.org/downloads/) and [uv](https://docs.astral.sh/uv/).

1. Start the server in the project folder. The first run downloads the libraries.

   ```powershell
   powershell -ExecutionPolicy Bypass -File start.ps1
   ```

2. Open your game in **windowed mode**, not as administrator.
3. Scan the QR code with your iPhone. If Windows asks, allow Python through the firewall.
4. Tap to start, tap again, and pick the game window.

To hide Safari's bars, use Share > Add to Home Screen.

## Controls

| On the phone | In the game |
| --- | --- |
| Tap | Left click |
| Drag | Drag, for sliders |
| Press and hold, then slide | Move the pointer without clicking |
| Two-finger tap, or **Menu** | Right click |
| Two-finger slide | Mouse wheel |
| **Log** | Mouse wheel up, usually the backlog |
| **Auto** | `A`, auto-read in many games |
| **Skip** (hold) | `Ctrl`, usually fast-forward |
| **Type** | Type text, such as a character name |
| **Pad** | Show or hide the D-pad (arrow keys), OK (`Z`), Back (`X`) and Dash (`Shift`) |
| **Games** | Choose another window |

What a key does is up to the game.

## Text with ruby

For RPG Maker MV and MZ games, a small plugin sends the current line to the phone. In portrait it appears above the game, with ruby over the kanji. Press and hold a word to look it up.

Install it once per game, then restart the game:

```powershell
& "$env:LOCALAPPDATA\portable-vn\venv\Scripts\python.exe" install_text_plugin.py "D:\Games\some-game"
```

Add `--remove` to undo it. The installer keeps a backup of the game's plugin list.

- It has been tested with one MV game. MZ support is written but untested.
- Readings come from a dictionary, so some are wrong. For example, 市場 can show しじょう where いちば is meant.
- Text inside images is not included.

## How it works

```mermaid
flowchart LR
    game[Game window] -->|picture| server[server.py]
    speakers[PC sound] -->|copy of the output| server
    plugin[RPG Maker plugin] -->|current line| server
    server -->|JPEG, PCM, text| phone[Safari on iPhone]
    phone -->|touches| server
    server -->|mouse and keyboard| game
```

| File | Job |
| --- | --- |
| `server.py` | Serves the page, sends picture and sound, applies input |
| `capture.py` | Captures the screen and the PC's sound |
| `game_window.py` | Finds the game's window and its place on the screen |
| `pc_input.py` | Sends mouse and keyboard input |
| `ruby.py` | Adds readings to Japanese text |
| `game_plugin/`, `install_text_plugin.py` | The RPG Maker plugin and its installer |
| `static/` | The phone page |

## Security

- **Keep the link private.** Anyone who has it can see and control any window they pick from the list.
- On Wi-Fi the connection is plain HTTP, so use it only on a network you trust. Tailscale encrypts it.
- Do not expose the port to the internet.
- To get a new link, stop the server, delete `%LOCALAPPDATA%\portable-vn\token.txt` and start again.

## Limits

- The game has to stay in front, and it shares the mouse with whoever is using the PC.
- Only the primary monitor is captured, and the PC must stay unlocked.
- All PC sound is sent, not only the game's.
- Every changed frame is a full JPEG. A constantly scrolling 1280x720 game needs about 50 to 60 Mbps, so mobile data is not practical. Visual novels need far less.
- Not suited to games that need fast reactions.

## License

[MIT](LICENSE)
