"""Checks the finished Mac app without a Force: the panel with a stand-in connection, real mouse events, the window
picture, the sound output, Record and the report. Run by the build: "Force Virtual Controller --self-test FOLDER"."""
import json
import math
import os
import re
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback

import akai_screen                                        # noqa: F401  (its decoders must be in the app)
import force_audio
import force_panel
import mac_report
import mpc_virtual_controller as m
import recorder
from PIL import Image, ImageDraw

MAC = sys.platform == "darwin"


class FakeForce:
    """Takes what the panel sends instead of a Force."""
    host, user = "192.0.2.10", "root"

    def __init__(self):
        self.calls = []

    def alive(self):
        return True

    def close(self):
        pass

    def ssh_run(self, cmd, timeout=0):
        return ""

    def mcp_call(self, *a, **kw):
        return "Sent to nowhere: self-test"

    def __getattr__(self, name):
        def call(*a, **kw):
            self.calls.append((name, a, kw))
            return "ok"
        return call


class Panel(force_panel.ForceApp):
    def _screen_loop(self):
        pass

    def _led_monitor_loop(self):
        pass


def tone(source, stop):
    """A quiet 440 Hz tone, sent the way the Remote Screen sends sound."""
    n, t0 = 0, time.monotonic()
    while not stop.is_set():
        block = b"".join(struct.pack("<hh", v, v) for v in
                         (int(1500 * math.sin(2 * math.pi * 440 * (n + i) / 44100)) for i in range(441)))
        source.feed(44100, 2, block)
        n += 441
        time.sleep(max(0, t0 + n / 44100 - time.monotonic()))


def quit_after(seconds):
    """Quit the way Cmd-Q does, while the app runs as usual."""
    import AppKit

    def run():
        time.sleep(seconds)
        mac_report.log("Self-test: quit")
        AppKit.NSApplication.sharedApplication().performSelectorOnMainThread_withObject_waitUntilDone_(
            "terminate:", None, False)
    threading.Thread(target=run, daemon=True).start()


def main(out):
    os.makedirs(out, exist_ok=True)
    results, root = [], None

    def result(name, ok, detail=""):
        results.append((name, bool(ok), str(detail)))
        print("%-5s %s  %s" % ("ok" if ok else "FAIL", name, detail), flush=True)

    def step(name, fn):
        try:
            r = fn()
            ok, detail = r if isinstance(r, tuple) else (r, "")
            result(name, ok, detail)
        except Exception as e:
            traceback.print_exc()
            result(name, False, "%s: %s" % (type(e).__name__, e))

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            root.update()
            time.sleep(0.005)

    root = tk.Tk()
    names = [ln.split("=")[0].strip() for ln in open(m.FORCE_PROFILE_PATH, encoding="ascii")
             if "=" in ln and not ln.startswith("#")]
    conn = FakeForce()
    app = Panel(root, conn, {"version": "self-test"}, names, ["QLINK%d" % i for i in range(1, 9)], m._load_meta())
    pump(2.0)
    screen = Image.new("RGB", (1280, 800), (24, 40, 60))
    d = ImageDraw.Draw(screen)
    for i in range(8):
        d.rectangle((40 + i * 150, 300, 160 + i * 150, 700 - i * 40), fill=(60 + i * 20, 180, 240 - i * 20))
    d.text((40, 60), "SELF TEST 1.0", fill="white", font=m._panel_font(90))
    app._rs_on_frame(screen)
    pump(1.0)

    def at(x, y):
        return int(app._px(x, y)[0]), int(app._px(x, y)[1])

    def click(seq, x, y):
        X, Y = at(x, y)
        app.canvas.event_generate("<ButtonPress-%s>" % seq, x=X, y=Y)
        pump(0.15)
        app.canvas.event_generate("<ButtonRelease-%s>" % seq, x=X, y=Y)
        pump(0.4)

    def said(word):
        return any(word in repr(c) for c in conn.calls)

    def middle(rect):
        return rect[0] + rect[2] / 2.0, rect[1] + rect[3] / 2.0

    def press():
        conn.calls.clear()
        click(1, *middle(app.button_rects["PLAY"]))
        return said("PLAY"), conn.calls[:2]

    def pad():
        conn.calls.clear()
        click(1, *middle(app.pads[0]["rect"]))
        return said("PAD-1") or said(app.pads[0]["name"]), conn.calls[:2]

    def touch():
        conn.calls.clear()
        x, y, w, h = app.screen_rect
        click(1, x + w / 2, y + h / 2)
        return said("touch_down") and said("touch_up"), conn.calls[:3]

    def hold():
        click(2 if MAC else 3, *middle(app.button_rects["PLAY"]))
        held = "PLAY" in app.latched
        app.release_all_held()
        pump(0.3)
        return held and not app.latched

    def wheel():
        conn.calls.clear()
        X, Y = at(*app.dial_center)
        for _ in range(3):
            if MAC:
                app.canvas.event_generate("<MouseWheel>", x=X, y=Y, delta=1)
            else:
                app.canvas.event_generate("<Button-4>", x=X, y=Y)
            pump(0.1)
        return sum(1 for c in conn.calls if c[0] == "dial") >= 1, conn.calls[:3]

    def buttons(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Button):
                yield c
            yield from buttons(c)

    def toolbar():
        b = next(b for b in buttons(root) if b.cget("text") == "Expander")
        b.event_generate("<Enter>")
        b.event_generate("<ButtonPress-1>", x=5, y=5)
        b.event_generate("<ButtonRelease-1>", x=5, y=5)
        pump(1.5)
        wide = app.layout_mode == "wide"
        picture("panel-expander.png")
        app.toggle_expander()
        pump(1.5)
        return wide and app.layout_mode == "square"

    def picture(name):
        if not MAC:
            return True
        app._top_hwnd = None
        im = app._grab_window()
        if im is None:
            return False, "no picture"
        im.save(os.path.join(out, name))
        colours = im.resize((160, 160)).getcolors(30000) or []
        want = root.winfo_width(), root.winfo_height()
        return len(colours) > 200 and abs(im.width - want[0]) <= 2 and abs(im.height - want[1]) <= 2, \
            "%d x %d, %d colours, window %d x %d" % (im.width, im.height, len(colours), *want)

    step("A button press reaches the Force", press)
    step("A pad reaches the Force", pad)
    step("A touch on the screen reaches the Force", touch)
    step("Right-click holds a button", hold)
    step("The wheel turns the data dial", wheel)
    step("Window picture", lambda: picture("panel-full.png"))
    step("Toolbar button (Expander)", toolbar)

    def popups():
        app.open_sound()
        app.open_settings()
        app.open_all_buttons()
        app.open_diagnostics()
        pump(1.5)
        if MAC:
            subprocess.run(["/usr/sbin/screencapture", "-x", os.path.join(out, "popups.png")], timeout=20)
        for w in list(root.winfo_children()):
            if isinstance(w, tk.Toplevel):
                w.destroy()
        app._popups.clear()
        pump(0.3)
        return True
    step("Sound, Settings, All buttons, Diagnostics open", popups)

    stop = threading.Event()
    threading.Thread(target=tone, args=(app.screen_audio, stop), daemon=True).start()

    def sound():
        devices = force_audio.list_waveout_devices()
        app.sound_player.enable()
        pump(3.0)
        s = app.sound_player.status()
        ok = s["playing"] and not s["error"] and s["rate"] == 44100
        if devices and ok:                               # and a picked output
            app.sound_player.set_device(devices[-1])
            pump(2.0)
            s = app.sound_player.status()
            ok = s["playing"] and not s["error"]
        return ok, "outputs: %s; %s" % (devices, s)

    def record():
        app.toggle_record()
        if app.recorder is None:
            return False, app.status_var.get()
        rec = app.recorder
        pump(4.0)
        app.toggle_record()
        for _ in range(100):
            pump(0.1)
            if app.status_var.get().startswith(("Saved ", "Recording failed")):
                break
        text = app.status_var.get()
        info = subprocess.run([recorder.find_ffmpeg(), "-hide_banner", "-i", rec.path], capture_output=True,
                              text=True).stderr
        os.replace(rec.path, os.path.join(out, "record.mp4"))
        lines = [ln.strip() for ln in info.splitlines() if "Duration" in ln or "Stream" in ln]
        return text.startswith("Saved") and "Video: h264" in info and "Audio: aac" in info, lines

    if MAC:
        step("Sound output", sound)
        step("Record (MP4 with sound)", record)
    stop.set()

    def report():
        mac_report.know({"host": conn.host, "force_screen_password": "hunter22"})
        app.set_status("ssh: connect to host 192.0.2.10 port 22: No route to host, hunter22", error=True)
        mac_report.error("Self-test", "ssh: connect to host 192.0.2.10 port 22: No route to host, hunter22, "
                                      "fe80::1c2b:3aff:fe4d:5e6f, %s/x" % os.path.expanduser("~"))
        with open(mac_report.build(), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        left = [s for s in ("192.0.2.10", "hunter22", "fe80::", os.path.expanduser("~")) if s in text]
        return not left and "Local Network" in text, "left in: %s" % left
    step("Report explains the error and leaves private things out", report)

    def every_file():
        from force_launcher import _addin_path, _inside_so
        missing = [p for p in (_addin_path(), _inside_so(), m.USBMON_BIN_PATH, m.FORCE_PROFILE_PATH,
                               m._res("force_icon.png")) if not os.path.exists(p)]
        return not missing, missing
    step("Files for the Force are in the app", every_file)

    def quit_():
        app.on_close()
        return app._closing
    step("Closes", quit_)
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    mac_report.end()
    return 0 if all(r[1] for r in results) else 1
