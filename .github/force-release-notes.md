**Force Virtual Controller 1.0.0** (pre-release): the Akai Force version of [MPC Virtual Controller](https://github.com/leirrhea/mpc-virtual-controller) by Leirrhea. It puts the Force's whole top panel on your Windows PC, with the Force's own screen live in the middle. Now with the Force's sound on your PC and Record.

**Pre-release:** Sound and Record are new in 1.0.0 and not yet tested on the Force. The controls are the ones from 0.1.24, which is tested on Force 2 (MPC OS 3.11 Gen2); 0.1.4 was fully tested on a real Akai Force (MPC OS 3.9.1 with MockbaMod).

### New in 1.0.0
- **Sound**: plays the Force's main output on your PC. Pick the output (Windows default or any sound card / interface); the choice is remembered. The sound comes through Akai's Remote Screen, so on the Force turn on **Remote Screen** and its **Share Audio**.
- **Record**: saves an MP4 of the whole window (panel, screen, lights) with the Force's sound to `Videos\Force Virtual Controller`. Needs **ffmpeg** on the PC (for example `winget install ffmpeg`).

### Download
- **Force-Virtual-Controller-1.0.0-windows.zip**: the program with its README, licence and credits. Unzip it and double-click `Force Virtual Controller.exe`.
- **Force-Virtual-Controller-1.0.0.exe**: the program on its own.

### What it does
- Every control: all buttons, 64 pads, 8 Q-Links, the data dial and the crossfader, with multitouch; pads play on touch-down and hold until the finger lifts.
- Button lights, pad and track colours and the 8 Q-Link displays all come from the Force.
- Views: Full machine, Expander, Big screen and All buttons.
- Copies the remote add-in to `/tmp` on the Force, starts it beside MPC on its own port (6721), and opens the panel. When you close the panel, it stops the add-in again. Nothing installed on the Force is changed.
- The first time it runs, it asks for the Force's address and saves it in `config.json` next to the program.

### Needs
- An Akai Force (or Force 2) on your network with SSH access as `root` using a key.
- Windows 10/11 (with its built-in `ssh`/`scp`).

See `README-FORCE.md` for how to use it and for troubleshooting.

### Credits
- **Leirrhea**: [MPC Virtual Controller](https://github.com/leirrhea/mpc-virtual-controller), the app this is built on. Sound playback, Record, the window capture and the Remote Screen audio decoder come from it (MIT).
- **jacob-sabella**: [mpc-addin-remote](https://github.com/jacob-sabella/mpc-addin-remote), the add-in that runs on the Force; the Force changes were offered back as [PR #13](https://github.com/jacob-sabella/mpc-addin-remote/pull/13).
- **PotentialBreakfast**: MPC TOOLS, the add-in loader and network scan approach.
- **inmusic-software/mpc-sdk**: controller-mode MIDI maps and screen-sharing docs.

Unofficial; not affiliated with or endorsed by Akai Professional / inMusic. MIT licence, the same as the original app; bundled third-party parts are listed in `THIRD_PARTY.txt`.
