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
