# Force Virtual Controller: how to use it

The Akai Force version of MPC Virtual Controller: the Force's whole top panel on your
Windows PC, with the Force's own screen live in the middle. Everything you click goes to
the Force as if you had pressed it on the hardware, and the Force's lights, pad colours
and knob displays come back to the panel.

**Version 1.0.4.** Works on the Akai Force and on Force 2 (MPC OS 3.11 Gen2), with the Force's sound on your PC and
**Record** (an MP4 of the window with the sound). On a stock Force it is set up once: the app installs its add-in on
the Force and MPC restarts one time. After that it opens without questions.

**Status:** 0.1.24 is tested on Force 2 (MPC OS 3.11 Gen2), December 2026: every control, finger touch on
touch-down (pads hold their note until the finger lifts) and multitouch. Version 0.1.4 was fully tested on a
real Akai Force (MPC OS 3.9.1 with MockbaMod): every button, pad, Q-Link, the data dial, the crossfader,
NAVIGATE and the arrows, the lights and the screen. The Force code path is unchanged since 0.1.4.
**1.0.4 is fully tested on a stock Akai Force** (MPC OS 3.11, no MockbaMod, no other add-in) by Jeremy Bludau,
December 2026: the one-time setup, no restart after reopening or switching the Force off and on, the buttons, the knob
displays, the crossfader both ways, Sound and Record.

**Full machine view**

![Full machine view](screenshots/force-full-machine.png)

**Expander view**

![Expander view](screenshots/force-expander.png)

**Big screen** (the Force screen on its own, resizable)

![Big screen](screenshots/force-big-screen.png)

**All buttons** (every Force button as a list; right-click to hold)

![All buttons](screenshots/force-all-buttons.png)

**Download:** [Force Virtual Controller 1.0.4](https://github.com/sunskiefer/mpc-virtual-controller/releases/tag/force-v1.0.4)

Unofficial; not affiliated with or endorsed by Akai Professional / inMusic.

## Do I need jacob-sabella's MPC Remote on the Force?

**No.** From 1.0.2 this app works on its own. It brings its own add-in and loads it by itself, so MPC Remote
(mpc-addin-remote) does not have to be installed on the Force.

- **Not installed:** nothing to do. On a stock Force the app sets itself up once and MPC restarts one time.
- **Already installed (1.5 or newer):** you can keep it. Both run side by side; the app sends its button presses
  through it, so MPC doesn't need a restart.
- **Removing it** no longer breaks this app. Up to 1.0.0 the app could rely on files from its folder on the Force.

The add-in inside this app is our modified copy of jacob-sabella's open-source code (MIT), credited below.

## What you need

- An Akai Force on your network with SSH access as `root` using a key (no password
  prompts). MockbaMod is not needed.
- Windows 10/11 with its built-in `ssh` / `scp` and Python 3.11+ (with Tkinter).
- The Python packages in `requirements.txt` (Pillow, zstandard, lz4). The start file
  installs zstandard and lz4 by itself if they are missing; without them the Force sends
  its screen uncompressed and the picture is slow.
- For the screen picture: Akai's Remote Screen running on the Force (port 7447) and its
  password. Without it the app falls back to the add-in's picture, which is slower.

## Start

### With the program (no windows besides the panel)

Double-click **`Force Virtual Controller.exe`**. It does everything the start file below does:
copies and starts the add-in on the Force, opens the panel, and stops the add-in again when you
close the panel. The first time, it asks for the Force address and saves it in `config.json` next
to the program.

To make the program from this folder: double-click **`build_force_exe.cmd`** (it installs
PyInstaller if missing). The program appears in `release\dist\`. It holds everything it needs,
so you can copy it anywhere.

### With the start file

1. Double-click **`START Force Virtual Controller.bat`**.
2. The first time, it asks for your **Force address** (its IP on your network). It is saved
   in `config.json` next to the app and not asked again.
3. Two windows open:
   - **"Force add-in - leave open"**: the add-in running on the Force. Leave it open while
     you use the panel; you can minimise it.
   - **the panel** (window title *MPC Virtual Controller - Force* and the version).
4. If the Force asks for the Remote Screen password, type it. Tick *Remember* to have it
   saved in `config.json` (plain text, on your PC only).

To stop: close the panel, then close the add-in window.

### What the start file does on the Force

With the start file, and on a Force with MockbaMod, nothing is installed:

- it copies the add-in (`addin-crossfader/mpc_remote_addin.so`), its settings and the Force
  button profile (`buttons_force.conf`) to **`/tmp/fvc`** on the Force. `/tmp` is emptied
  when the Force restarts;
- it runs that add-in beside MPC on its own port (**6721**), so it never clashes with an
  add-in already installed on the Force (which usually sits on 6720);
- the panel copies its small light reader (`usbmon_reader`) to `/tmp/fvc` too.

**On a stock Force** nothing beside MPC can take button presses, so the program (not the start file) installs the
add-in in `/data/mpc-addins/force-virtual-controller`, with the same installer the Open MPC catalog's add-ins use. It
asks first, and MPC restarts once: **save your project first**. From then on it starts with the Force. To take it off
again: **Settings > Remove the controller from the Force**. After a Force firmware update the app may ask to set it up
again. On systems that don't keep add-ins when switched off, MPC has to restart once each time the Force is switched
on; the app says so if that is the case.

The app only talks to your Force (over SSH) and to your own PC (127.0.0.1). It sends
nothing anywhere else.

## Layouts

Top bar: **Full screen** (or F11; Esc leaves it), **Expander**, **Big screen**,
**All buttons**, **Settings**, **Diagnostics**.

- **Full machine view** (the default): the Force's top panel as on the hardware.
- **Expander**: the Force screen at full size in the middle, the control blocks at its
  left and the pads at its right. The knob displays are larger here and show each name
  in a large, smooth font.

Click **Expander** again to go back. The app remembers the last layout.

## Using it

- **Buttons and pads**: click. Right-click a button to keep it held.
- **SHIFT, SELECT, EDIT, COPY, DELETE, ASSIGN A / B**: one click holds them, like keeping
  your finger on them. An orange bar at the top says what is held. The next button you
  click is pressed together with it, then the hold lets go by itself. Pads, track buttons
  and Q-Links do not let it go (so COPY + pad + pad works). **Esc** releases everything.
- **Q-Links**: drag up / down on a knob, or use the mouse wheel over it. The knob is
  touched while it turns, as on the hardware.
- **Data dial**: drag up / down, or the mouse wheel over it. **- / +** are buttons.
- **Crossfader**: drag the cap. On a stock Force it also follows the Force's own fader. The app can't move the real
  fader, so touching that one makes the sound jump to where it is.
- **Screen**: click and drag on it to touch the Force's screen.
- **Master volume**: an analogue knob on the Force; it is drawn but can't be turned from
  the PC.

## Sound and Record

- **Sound** (toolbar): plays the Force's main output on this PC. Pick the output (Windows default or any
  sound card / interface) and switch it on or off; the choice is remembered. The sound comes through Akai's
  Remote Screen, so on the Force turn on **Remote Screen** and its **Share Audio**. The Sound window says
  `audio: playing`, or what is missing.
- **Record** (toolbar): saves an MP4 of the whole window (panel, screen, lights) with the Force's sound to
  `Videos\Force Virtual Controller` on this PC. Click **Stop** to finish. ffmpeg comes with the
  download: keep the `ffmpeg` folder next to the program.

## What comes back from the Force

- Button lights (black caps, the legend lights in its own colour; dim when the Force has
  it dim).
- Pad and track button colours, at the brightness the Force shows them.
- The 8 knob displays above the Q-Links.

## If something goes wrong

- **"HTTP 404: not found"**: the panel reached an older add-in instead of this one. Start
  with `START Force Virtual Controller.bat` (not the Python file directly), and make sure you run
  the newest copy of the folder.
- **"can't listen on 127.0.0.1:6720 (Address already in use)"** in the add-in window: an old
  start file was used. Run the start file from the newest folder (it uses 6721).
- **"Could not reach the MPC addin through SSH"**: the add-in window was closed, or the
  Force restarted. Run the start file again.
- **"Force address:" asked again**: `config.json` is missing (for example after unpacking
  into a new folder). Type the address once more.
- **A red bar saying a button "is not in the MPC profile"**: start with the start file; it
  hands the Force profile to the add-in every time.
- **Something stays held**: press **Esc**.
- **Don't run the start file from inside the zip**: Windows can't run programs from a zip.
  Choose *Extract all* first.

## Files

| File | What it is |
|---|---|
| `Force Virtual Controller.exe` | the program: starts the add-in on the Force and the panel |
| `force_launcher.py`, `build_force_exe.cmd` | its source and the script that makes it |
| `START Force Virtual Controller.bat` | starts the add-in on the Force and the panel (without the program) |
| `force_panel.py`, `force_layout.py`, `force_font5x7.py` | the Force panel |
| `akai_screen.py` | reads Akai's Remote Screen picture and sound |
| `force_audio.py`, `recorder.py` | plays the sound on the PC; Record |
| `buttons_force.conf` | every Force button, pad and Q-Link with its MIDI number |
| `force/` | the panel art for both layouts |
| `force_icon.ico`, `force_icon.png` | the Force icon |
| `addin-crossfader/` | the add-in for the Force and the patch made to it |
| `addin-inside/` | the add-in that is installed on a stock Force, with its installer |
| `ffmpeg/` | in the download: makes the MP4 for Record |
| `config.json` | your settings (address, layout); made on first start, never shared |

## How the controls reach the Force

Every control is the MIDI message the Force's own panel sends (Akai's `force.json` from the
mpc-sdk, checked against the panel on a real Force). On a Force running MockbaMod, presses
are delivered to every listener of the panel's *Private* port, exactly as the panel does;
NAVIGATE and the arrows need that.

## Changes

### 1.0.4
- The crossfader follows the Force's own fader (with the add-in inside MPC; not yet with MockbaMod or on Force 2).
- The crossfader no longer jumps when it is grabbed, and no longer falls behind: only its newest position is sent, apart
  from the buttons and pads.

### 1.0.3 (test build, not released)
- A stock Force is set up once: the add-in is installed on the Force and starts with it, so MPC is not restarted every
  time. Settings has a button that removes it.
- Fixed: the app asked to restart MPC again when it was reopened. It checked before MPC had opened its buttons.
- Knob displays show from the start, not only after a knob is touched.
- Record works without installing anything: ffmpeg comes with the download.
- The add-in inside MPC is mpc-addin-remote 1.5.0 with one change (whole knob turns, `addin-inside/turn.patch`).
  Force with MockbaMod and Force 2: the add-in beside MPC is unchanged.

### 1.0.2
- Knob displays on a Force without another add-in installed: the usbmon reader now lives in /tmp/fvc beside the add-in
  (it was put in /data/mpc-addins/remote, which a stock Force doesn't have), a usbmon device node is made in /tmp/fvc
  where /dev has none, and display data the fallback reader cut short is skipped instead of drawn scrambled.

### 1.0.1 (test build, not released)
- A stock Force (no MockbaMod): the app asks once, restarts MPC with its add-in inside it (a drop-in in /run that keeps
  every library MPC already loads, gone when the Force restarts) and presses go straight into MPC's own button input.
  Closing the panel takes the /run entry out without restarting MPC.
- If mpc-addin-remote 1.5+ is already installed inside MPC, the app uses it instead and needs no restart. The Force
  button profile is put beside it while the panel is open and its own buttons.conf is put back when the panel closes.
- MockbaMod and Force 2 on the R1: nothing changes (the add-in runs beside MPC as before).
- The crossfader uses mpc-addin-remote's /set route where /cc is not there.
- The start file installs each package on its own from ready-made wheels, so lz4 on Python 3.15 no longer stops the
  others from installing.

### 1.0.0
- The Force's sound on the PC through Akai's Remote Screen (Share Audio), with an output picker.
- Record: an MP4 of the window with the sound (needs ffmpeg).
- The picture refresh used on Remote Screen keeps working while the sound streams.
- Sound playback, Record and the window capture come from Leirrhea's MPC Virtual Controller (MIT).

### 0.1.24
- Several fingers on the Force screen at once (multitouch through Akai's Remote Screen).
- Multitouch for every control: each finger keeps its own knob, dial, button, crossfader or pad.
- A finger acts the moment it lands (Windows normally waits for the lift): pads play at once and hold their
  note until the finger lifts.
- Force 2 (MPC OS 3.11 Gen2): screen touches go through Akai's Remote Screen when it accepts touch (the add-in's
  touch is the fallback); on a machine with no Force panel on USB, lights, pad colours and Q-Link displays are read
  from a helper that offers `/panel`.

### 0.1.4
- First release for the Force: full machine and Expander views, Big screen, All buttons, lights, pad colours,
  Q-Link displays, NAVIGATE and the arrows.

## Credits and licences

This Force version is MIT-licensed, like the projects it is built on. Every part keeps its own author's licence:

- **MPC Virtual Controller** by Leirrhea (Diogo Leiria), MIT: the app this Force version is built on.
  https://github.com/leirrhea/mpc-virtual-controller
- Sound playback (Windows output and picker), Record (`recorder.py`), the window capture and the Remote
  Screen audio decoder are taken from Leirrhea's MPC Virtual Controller (MIT).
- **mpc-addin-remote** by jacob-sabella, MIT: the add-in that runs on the Force. A modified copy is included in
  `addin-crossfader/` (patch in `surface-cc.patch`); the changes were offered back as
  [PR #13](https://github.com/jacob-sabella/mpc-addin-remote/pull/13).
- **MPC TOOLS** by PotentialBreakfast, MIT: the add-in loader and network scan approach Leirrhea adapted.
- **inmusic-software/mpc-sdk**, MIT: controller-mode MIDI maps and screen-sharing docs.
- **Thanks to Jeremy Bludau** for testing it on a stock Force (MPC OS 3.11), version after version, until everything worked.
- **Force version by L'Cronx** (sunskiefer): Force and Force 2 panel, panel art, knob and fader caps and their
  lighting, the Force button/pad/Q-Link mapping, NAVIGATE and arrows, touch-down and multitouch, the
  Force Virtual Controller program. MIT.

See `LICENSE` and `THIRD_PARTY.txt`.
