**Force Virtual Controller 1.0.4**: the Akai Force version of [MPC Virtual Controller](https://github.com/leirrhea/mpc-virtual-controller) by Leirrhea. The Force's whole top panel on your Windows PC, with its live screen, its sound, and Record.

### New since 1.0.2
- **No more restart every time.** On a stock Force the app is set up once: it asks first, installs its add-in on the Force, and MPC restarts one time. **Save your project first.** After that it just opens. To take it off again: Settings > Remove the controller from the Force.
- **Crossfader:** follows the Force's own fader, doesn't jump when you grab it, and doesn't fall behind.
- **Q-Link displays** show from the start, not only after you touch a knob.
- **Record** works without installing anything: ffmpeg comes with the download.

### Tested
- **Fully tested on a stock Akai Force** (MPC OS 3.11, no MockbaMod, no other add-in) by **Jeremy Bludau**: setup, restarts, buttons, Q-Link displays, crossfader, Sound and Record.
- Some systems don't keep add-ins when the Force is switched off. MPC then has to restart once after each power-on, and the app says so.
- With MockbaMod, or on Force 2, the crossfader doesn't follow the real fader yet. The other controls work as before.

### Download
**Force-Virtual-Controller-1.0.4-win64.zip**: unzip the whole folder, keep the `ffmpeg` folder next to the program, and double-click `Force Virtual Controller.exe`. The first time, it asks for the Force's address and saves it next to the program.

### Needs
- An Akai Force (or Force 2) on your network with SSH access as `root` using a key.
- Windows 10/11 (with its built-in `ssh`/`scp`).
- For Sound: Akai's **Remote Screen** on the Force with **Share Audio** on.

### Credits
- **Thanks to Jeremy Bludau** for testing it on his Force, version after version, until everything worked.
- **Leirrhea**: [MPC Virtual Controller](https://github.com/leirrhea/mpc-virtual-controller), the app this is built on. Sound playback, Record, the window capture and the Remote Screen audio decoder come from it (MIT).
- **jacob-sabella**: [mpc-addin-remote](https://github.com/jacob-sabella/mpc-addin-remote), the add-in that runs on the Force; the Force changes were offered back as [PR #13](https://github.com/jacob-sabella/mpc-addin-remote/pull/13).
- **PotentialBreakfast**: MPC TOOLS, the add-in loader and network scan approach.
- **open-mpc/mpc-vst-plugins** (sd88me): the add-in installer (MIT).
- **FFmpeg** (build by Gyan Doshi, GPL v3): makes the MP4 for Record; licence and source details are in the `ffmpeg` folder.
- **inmusic-software/mpc-sdk**: controller-mode MIDI maps and screen-sharing docs.

Unofficial; not affiliated with or endorsed by Akai Professional / inMusic. MIT licence, the same as the original app; bundled third-party parts are listed in `THIRD_PARTY.txt`.
