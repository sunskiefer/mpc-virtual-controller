**Force Virtual Controller 1.0.2**: the Akai Force version of [MPC Virtual Controller](https://github.com/leirrhea/mpc-virtual-controller) by Leirrhea. It puts the Force's whole top panel on your Windows PC, with the Force's own screen live in the middle, the Force's sound on your PC, and Record.

### New since 1.0.0
- **Works on a stock Force with nothing else installed** (no MockbaMod, no other add-in). This fixes the "HTTP 409" error on button presses. The first time after the Force starts, the app asks to restart MPC once: **save your project first**. Nothing is installed, and it is gone when the Force restarts.
- **Q-Link displays** no longer come out scrambled on a Force without another add-in.
- **jacob-sabella's MPC Remote is no longer needed on the Force.** This app brings and loads its own add-in. If you have MPC Remote 1.5 or newer installed you can keep it: both run side by side, the app sends its presses through it, and no MPC restart is needed.
- Force with MockbaMod and Force 2: these work as before.

### Sound and Record (new in 1.0.0)
- **Sound**: plays the Force's main output on your PC. On the Force, turn on **Remote Screen** and its **Share Audio**.
- **Record**: saves an MP4 of the whole window with the Force's sound to `Videos\Force Virtual Controller`. Needs **ffmpeg** on the PC (for example `winget install ffmpeg`).

### Tested
- Stock Force: a tester confirmed the buttons work.
- Controls: Force 2 (MPC OS 3.11 Gen2) with 0.1.24, and Akai Force (MPC OS 3.9.1 with MockbaMod) with 0.1.4.
- Sound and Record have not been fully tested on the Force yet.

### Download
- **Force-Virtual-Controller-1.0.2-win64.zip**: the program with its README, licence and credits. Unzip it and double-click `Force Virtual Controller.exe`.
- **Force-Virtual-Controller-1.0.2.exe**: the program on its own.

### What it does
- Every control: all buttons, 64 pads, 8 Q-Links, the data dial and the crossfader, with multitouch; pads play on touch-down and hold until the finger lifts.
- Button lights, pad and track colours and the 8 Q-Link displays all come from the Force.
- Views: Full machine, Expander, Big screen and All buttons.
- Copies the remote add-in to `/tmp` on the Force, starts it beside MPC on its own port (6721), or inside MPC on a stock Force, and opens the panel. Nothing is installed on the Force.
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
