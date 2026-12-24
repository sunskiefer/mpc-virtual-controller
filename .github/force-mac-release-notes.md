**Force Virtual Controller 1.0.5 for Mac**: the Akai Force's whole top panel on your Mac, with its live screen, its sound, and Record. **This is a test version.** The finished app was checked on an Apple Silicon and an Intel Mac (macOS 26), without a Force; it needs testing by people with a Mac and a Force. On Windows, use [1.0.4](https://github.com/sunskiefer/mpc-virtual-controller/releases/tag/force-v1.0.4).

### Download
- **AppleSilicon**: M1 and later
- **Intel**: older Macs

Not sure? Apple menu > About This Mac: "Chip Apple M..." is AppleSilicon.

### First start
1. Unzip, move **Force Virtual Controller** to Applications and open it.
2. macOS stops it the first time. Click Done, then **System Settings > Privacy & Security > Open Anyway**.
3. If macOS asks about devices on your local network, click **Allow**.
4. Type your Force's address. On a stock Force the app then sets itself up once and MPC restarts: **save your project first**.

### Needs
- macOS 12 or later (only macOS 26 has been checked).
- An Akai Force (or Force 2) on the same network, with SSH access as `root` using a key on this Mac.
- For the quick picture and Sound: **Remote Screen** on the Force, with **Share Audio** on.

### If something doesn't work
The app writes a log at every start and works out what went wrong. Click **Copy report** in the window that appears, or **Report** at the top right of the panel, and paste it into your message. Your Force's address, your name and your password are not in it.

### Please test
Buttons, pads, Q-Links and their displays, data dial, crossfader both ways, touching the screen, Sound, Record, and opening the app a second time.

### Credits
- **Leirrhea**: [MPC Virtual Controller](https://github.com/leirrhea/mpc-virtual-controller), the app this is built on (MIT).
- **jacob-sabella**: [mpc-addin-remote](https://github.com/jacob-sabella/mpc-addin-remote), the add-in that runs on the Force (MIT).
- **Jeremy Bludau**: tested 1.0.4, which this is made from, on his Force.
- **PotentialBreakfast** (MPC TOOLS), **open-mpc/mpc-vst-plugins** (add-in installer), **inmusic-software/mpc-sdk** (control maps), **FFmpeg** (GPL v3).

Unofficial; not affiliated with or endorsed by Akai Professional / inMusic. MIT licence; bundled third-party parts are listed in `THIRD_PARTY.txt`.
