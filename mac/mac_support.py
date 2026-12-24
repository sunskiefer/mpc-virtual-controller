"""Force Virtual Controller on the Mac: what has to differ from Windows, in one place.

install() is called by force_launcher.py before the first window and does nothing on other systems.
"""
import os
import subprocess
import sys
import time
import tkinter as tk

APP = "Force Virtual Controller"
MOVIES = os.path.join(os.path.expanduser("~"), "Movies", APP)
_TK, _BUTTON, _OPTIONS = tk.Tk, tk.Button, tk.OptionMenu


_base = None               # see install()
_open = []                 # the app's windows, newest last


def _quit():
    """Cmd-Q, Quit in the menu or the Dock, and logging out."""
    if _open:
        w = _open[-1]
        (w.quit_handler or w.destroy)()


class MacTk(_TK):
    """A window whose letters have the size they have on Windows (a Mac counts 72 points to the inch, Windows 96),
    that leaves room for the menu bar, and where Cmd-Q closes the app the proper way."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.quit_handler = None
        try:
            self.tk.call("tk", "scaling", 96.0 / 72.0)
            for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont"):
                self.tk.call("font", "configure", name, "-size", -13)
        except tk.TclError:
            pass
        _open.append(self)

    def destroy(self):
        if self in _open:
            _open.remove(self)
        super().destroy()

    def mainloop(self, n=0):
        super().mainloop(1 if _base is not None else 0)      # done when only the hidden base window is left

    def winfo_screenheight(self):
        return super().winfo_screenheight() - 70

    def report_callback_exception(self, exc, val, tb):
        import mac_report
        mac_report.exception("In the window", exc, val, tb)


class MacButton(tk.Label):
    """tk.Button with the app's own colours: the Mac's button ignores them."""

    def __init__(self, parent=None, cnf=None, **kw):
        kw = dict(cnf or {}, **kw)
        self._command = kw.pop("command", None)
        self._down = False
        kw.setdefault("bg", "#333333")
        kw.setdefault("fg", "#ededed")
        kw.setdefault("activebackground", "#4b4b4b")
        kw.setdefault("activeforeground", "#ffffff")
        kw.setdefault("font", ("Helvetica Neue", 11))
        kw.setdefault("padx", 9)
        kw.setdefault("pady", 4)
        kw["disabledforeground"] = "#777777"
        kw["relief"] = tk.FLAT
        super().__init__(parent, **kw)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Leave>", lambda e: self._look(False))
        self.bind("<Enter>", lambda e: self._look(self._down))

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw, cnf = dict(cnf, **kw), None
        if "command" in kw:
            self._command = kw.pop("command")
            if not kw:
                return None
        return super().configure(cnf, **kw)

    config = configure

    def _look(self, active):
        if str(self["state"]) != tk.DISABLED:
            super().configure(state=tk.ACTIVE if active else tk.NORMAL)

    def _press(self, event):
        if str(self["state"]) != tk.DISABLED:
            self._down = True
            self._look(True)

    def _release(self, event):
        was, self._down = self._down, False
        self._look(False)
        if was and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self):
        if self._command is not None and str(self["state"]) != tk.DISABLED:
            return self._command()


class MacOptionMenu(MacButton):
    """tk.OptionMenu drawn like MacButton."""

    def __init__(self, parent, variable, value, *values, **kw):
        command = kw.pop("command", None)
        super().__init__(parent, anchor="w", command=self._post)
        show = lambda *a: self.configure(text="\u25be  " + variable.get())
        variable.trace_add("write", show)
        show()
        self.menu = tk.Menu(self, tearoff=0)

        def pick(v):
            variable.set(v)
            if command is not None:
                command(v)
        for v in (value,) + values:
            self.menu.add_command(label=v, command=lambda v=v: pick(v))

    def __getitem__(self, key):
        return self.menu if key == "menu" else super().__getitem__(key)

    def _post(self):
        self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())


class WheelGate:
    """A trackpad sends a stream of wheel events, with run-on after the fingers lift. One step per 35 ms at most."""

    def __init__(self):
        self.last = 0.0

    def __call__(self, event):
        now = time.monotonic()
        if not event.delta or now - self.last < 0.035:
            return 0
        self.last = now
        return 1 if event.delta > 0 else -1


def right_click(widget, handler):
    """The Mac's right button is Button-2 for Tk; Ctrl-click and a two-finger click count too."""
    for seq in ("<Button-2>", "<Button-3>", "<Control-ButtonPress-1>"):
        widget.bind(seq, handler)


class WindowGrabber:
    """Pictures of the app's own window for Record. macOS lets an app read its own windows without permission."""

    def __init__(self, root):
        self.root, self.number, self.title_bar = root, 0, 0
        self.update()

    def update(self):
        """On the Tk thread: which window it is and how high its title bar is (none in full screen)."""
        import AppKit
        self.root.update_idletasks()
        title = self.root.title()
        for w in AppKit.NSApplication.sharedApplication().windows():
            if str(w.title()) == title and w.isVisible():
                self.number = int(w.windowNumber())
                self.title_bar = int(round(w.frame().size.height - w.contentRectForFrameRect_(w.frame()).size.height))
                return True
        return False

    def __call__(self):
        import Quartz
        from PIL import Image
        if not self.number:
            return None
        shot = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, self.number,
            Quartz.kCGWindowImageBoundsIgnoreFraming | Quartz.kCGWindowImageNominalResolution)
        if shot is None:
            return None
        w, h = Quartz.CGImageGetWidth(shot), Quartz.CGImageGetHeight(shot)
        if w < 2 or h <= self.title_bar + 2:
            return None
        data = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(shot))
        im = Image.frombuffer("RGB", (w, h), bytes(data), "raw", "BGRX", Quartz.CGImageGetBytesPerRow(shot), 1)
        return im.crop((0, self.title_bar, w, h))


def ffmpeg_path():
    p = os.path.join(getattr(sys, "_MEIPASS", ""), "ffmpeg", "ffmpeg")
    if os.path.exists(p):
        return p
    for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.exists(p):
            return p
    return None


def reveal(path):
    """Show a file in Finder."""
    subprocess.Popen(["/usr/bin/open", "-R", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install():
    """Tk hands the Mac's Quit only to the first window a program ever made, and this app opens several one after
    the other. So the first one is a hidden window that stays, and passes Quit on to the one that is open."""
    global _base
    if sys.platform != "darwin":
        return False
    _base = _TK()
    _base.withdraw()
    _base.createcommand("::tk::mac::Quit", _quit)
    tk._default_root = None                                  # pictures and dialogs belong to the real windows
    tk.Tk, tk.Button, tk.OptionMenu = MacTk, MacButton, MacOptionMenu
    return True
