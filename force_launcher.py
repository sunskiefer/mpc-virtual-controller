"""Force Virtual Controller: one program that does what START-FORCE-CONTROLLER.bat does, with no console windows.

1. Stops an add-in started earlier this way on the Force.
2. Copies the remote add-in and the Force button profile to /tmp/fvc on the Force (emptied at restart).
3. Starts that add-in beside MPC on port 6721 (hidden; it stops when the panel closes).
   But if mpc-addin-remote is already running inside MPC (port 6720) and has hooked MPC's own button input
   (a stock Force with jacob-sabella's remote installed), that one is used instead: from inside MPC it is
   the only way to press buttons on a Force without MockbaMod. The Force button profile is put beside it
   while the panel is open, and the Force's own buttons.conf is put back when the panel closes.
   On a stock Force with neither, our own add-in is installed once in /data/mpc-addins/force-virtual-controller
   and starts with MPC from then on (Settings has a button that removes it).
4. Opens the Force panel.
 The address is read from config.json next to the program,
or asked once and saved there.
"""
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import threading
import time

os.environ["MPC_REMOTE_PORT"] = "6721"          # before the app reads it at import

import tkinter as tk
from tkinter import messagebox

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mac"))      # run from source on a Mac
import mpc_virtual_controller as m
m.USBMON_REMOTE_PATH = "/tmp/fvc/usbmon_reader"   # beside our add-in, not in another add-in's folder

TITLE = "Force Virtual Controller"
AGAIN = 75                                           # Mac: start over (Try again / Change address)
REMOTE_DIR = "/tmp/fvc"
STOP_OLD = ("for p in $(pidof ld-linux-armhf.so.3); do grep -aq standalone /proc/$p/cmdline && kill $p; done; "
            "sleep 1")
PREPARE = ("mkdir -p /tmp/fvc; { grep -v port /data/mpc-addins/remote/mpc_remote_addin.conf 2>/dev/null; "
           "echo port=6721; } > /tmp/fvc/mpc_remote_addin.conf")
STANDALONE = "/data/mpc-addins/remote/standalone"      # from an mpc-addin-remote install; a stock Force has none
START = ("MPC_REMOTE_ADDIN_CONF=/tmp/fvc/mpc_remote_addin.conf /lib/ld-linux-armhf.so.3 "
         + STANDALONE + " /tmp/fvc/mpc_remote_addin.so")
SSH = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=6"]
INSIDE_PORT = 6720                                  # mpc-addin-remote installed inside MPC
INSIDE_DIR = "/data/mpc-addins/remote"
HOOKED = "straight into MPC's input"                # its button status once it has hooked MPC's own input
PROFILE_IN = ("cd %s && if [ -f buttons.conf.fvc-backup ] || [ -f buttons.conf.fvc-none ]; then :; "
              "elif [ -f buttons.conf ]; then cp buttons.conf buttons.conf.fvc-backup; "
              "else : > buttons.conf.fvc-none; fi" % INSIDE_DIR)
OURS = REMOTE_DIR + "/mpc_remote_addin.so"
DROPIN = "99-force-virtual-controller.conf"
# On a stock Force our add-in is installed once (addin-inside/, with the catalog's shared add-in installer), so it
# starts with MPC every time and the app never has to restart MPC again.
INSTALL_DIR = "/data/mpc-addins/force-virtual-controller"
PKG = REMOTE_DIR + "/pkg"
PKG_TEXT = ("install.sh", "uninstall.sh", "addin-lib.sh", "addin.manifest", "mpc-plugin.json", "mpc_remote_addin.conf")
INSTALLED = "[ -f %s/uninstall.sh ] && cat %s/mpc_remote_addin.so | md5sum" % (INSTALL_DIR, INSTALL_DIR)
# a process (not our stand-alone runner) that has our add-in loaded, from the installed folder or 1.0.1 / 1.0.2's /tmp
LOADED = ("for f in /proc/[0-9]*/maps; do "
          "grep -q -e '/tmp/fvc/mpc_remote_addin.so' -e '%s/mpc_remote_addin.so' $f 2>/dev/null || continue; "
          "case \"$(readlink ${f%%maps}exe)\" in *ld-*) ;; *) exit 0 ;; esac; done; exit 1" % INSTALL_DIR)
# the temporary entry that 1.0.1 and 1.0.2 made; the installed add-in takes its place
OLD_DROPIN_OFF = ("for s in acvs inmusic-mpc; do rm -f /run/systemd/system/$s.service.d/" + DROPIN + "; done")
UNPACK = "rm -rf %s && mkdir -p %s && tar -xf - -C %s" % (PKG, PKG, PKG)
INSTALL = OLD_DROPIN_OFF + "; sh " + PKG + "/install.sh -y -t " + INSTALL_DIR
UNINSTALL = OLD_DROPIN_OFF + "; sh " + INSTALL_DIR + "/uninstall.sh -y -t " + INSTALL_DIR
CANT_PRESS = "wasn't found"                          # our add-in's status when nothing beside MPC takes presses
PROFILE_OUT = ("cd %s && if [ -f buttons.conf.fvc-backup ]; then mv -f buttons.conf.fvc-backup buttons.conf; "
               "elif [ -f buttons.conf.fvc-none ]; then rm -f buttons.conf buttons.conf.fvc-none; fi" % INSIDE_DIR)


def _addin_path():
    for p in (m._res(os.path.join("addin-crossfader", "mpc_remote_addin.so")), m._res("mpc_remote_addin.so")):
        if os.path.exists(p):
            return p
    raise RuntimeError("mpc_remote_addin.so is missing next to the program (addin-crossfader folder).")


def _run(argv, timeout=30):
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, creationflags=m._no_window())
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "exit %d" % r.returncode).strip())
    return r


def _profile_with_crossfader():
    """The Force profile, plus the crossfader as an absolute controller (mpc-addin-remote's /set)."""
    with open(m.FORCE_PROFILE_PATH, encoding="ascii") as f:
        text = f.read()
    if "CROSSFADER=" not in text:
        text = text.rstrip("\n") + "\nCROSSFADER=cc32 1\n"
    out = os.path.join(m.HERE, "_fvc_buttons.conf")
    with open(out, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    return out


def inside_addin_hooked(host, user):
    """True if mpc-addin-remote runs inside MPC on 6720 and has hooked MPC's own button input."""
    # quick look first: is anything listening on 6720 (0x1A40)? Saves the tunnel's wait where nothing is.
    r = subprocess.run(["ssh", *SSH, "%s@%s" % (user, host), "grep -qi ':1A40 ' /proc/net/tcp /proc/net/tcp6"],
                       capture_output=True, timeout=15, creationflags=m._no_window())
    if r.returncode != 0:
        return False
    m.REMOTE_PORT = INSIDE_PORT
    c = m.MPCConnection(host, user)
    try:
        c.connect()
        return HOOKED in c.mcp_call("list_buttons", {}, timeout=8.0)
    except Exception:
        return False
    finally:
        c.close()


def ours_status(host, user, wait=12.0):
    """Our add-in's button status on 6721 (connect retries for `wait` seconds), or "" if it doesn't answer."""
    m.REMOTE_PORT = 6721
    deadline = time.monotonic() + wait
    while True:
        c = m.MPCConnection(host, user)
        try:
            c.connect()
            return c.mcp_call("list_buttons", {}, timeout=8.0)
        except Exception:
            if time.monotonic() > deadline:
                return ""
            time.sleep(3)
        finally:
            c.close()


def _inside_so():
    p = m._res(os.path.join("addin-inside", "mpc_remote_addin.so"))
    if not os.path.exists(p):
        raise RuntimeError("addin-inside/mpc_remote_addin.so is missing next to the program.")
    return p


def _package():
    """The add-in with its installer, as a tar (text files with Unix line ends)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
        def add(name, data):
            ti = tarfile.TarInfo(name)
            ti.size, ti.mode = len(data), 0o644
            t.addfile(ti, io.BytesIO(data))
        for name in PKG_TEXT:
            with open(m._res(os.path.join("addin-inside", name)), "rb") as f:
                add(name, f.read().replace(b"\r\n", b"\n"))
        with open(_inside_so(), "rb") as f:
            add("mpc_remote_addin.so", f.read())
        prof = _profile_with_crossfader()
        try:
            with open(prof, "rb") as f:
                add("buttons.conf", f.read())
        finally:
            os.remove(prof)
    return buf.getvalue()


def installed_state(target):
    """None: our add-in isn't installed on the Force; else True if it is this program's version."""
    r = subprocess.run(["ssh", *SSH, target, INSTALLED], capture_output=True, text=True, timeout=20,
                       creationflags=m._no_window())
    if r.returncode != 0 or not r.stdout.split():
        return None
    with open(_inside_so(), "rb") as f:
        return r.stdout.split()[0] == hashlib.md5(f.read()).hexdigest()


def addin_loaded(target):
    """True if a running MPC has our add-in loaded."""
    r = subprocess.run(["ssh", *SSH, target, LOADED], capture_output=True, timeout=20, creationflags=m._no_window())
    return r.returncode == 0


def hooked(host, user, wait):
    """Our add-in says itself that it is inside MPC with MPC's input hooked. Only one inside MPC can say that, so
    nothing else is checked. Asked again for `wait` seconds: MPC may still be starting."""
    deadline = time.monotonic() + wait
    while True:
        if HOOKED in ours_status(host, user, wait=0.0):
            return True
        if time.monotonic() > deadline:
            return False
        time.sleep(2)


def install_inside(target, say, restart=True):
    """Install our add-in on the Force; with restart, MPC restarts and loads it now, else at its next start."""
    say("Installing the controller on the Force...")
    subprocess.run(["ssh", *SSH, target, UNPACK], input=_package(), capture_output=True, timeout=90, check=True,
                   creationflags=m._no_window())
    if restart:
        say("Restarting MPC (only this once)...")
    r = subprocess.run(["ssh", *SSH, target, INSTALL + ("" if restart else " -n")], capture_output=True, text=True,
                       timeout=180, creationflags=m._no_window())
    if r.returncode != 0:
        raise RuntimeError("Could not install the controller on the Force.\n\n" + (r.stdout + r.stderr).strip()[-600:])
    return "not persistent" not in (r.stdout + r.stderr)


def uninstall_inside(host, user):
    """Take our add-in off the Force again (MPC restarts). Used by Settings."""
    target = "%s@%s" % (user, host)
    r = subprocess.run(["ssh", *SSH, target, UNINSTALL], capture_output=True, text=True, timeout=180,
                       creationflags=m._no_window())
    if r.returncode != 0:
        raise RuntimeError((r.stdout + r.stderr).strip()[-400:] or "exit %d" % r.returncode)


def use_inside_addin(target, say):
    say("Using the remote add-in inside MPC...")
    _run(["ssh", *SSH, target, PROFILE_IN], 20)
    prof = _profile_with_crossfader()
    try:
        _run(["scp", *SSH, prof, "%s:%s/buttons.conf" % (target, INSIDE_DIR)], 30)
    finally:
        try:
            os.remove(prof)
        except OSError:
            pass


def copy_addin(target, say):
    """Our add-in, its settings (port 6721) and the Force profile into /tmp/fvc. The .so goes in under a new name
    and is renamed over the old one, so an MPC that has the old one loaded keeps running on it."""
    say("Copying the add-in to the Force (/tmp/fvc)...")
    _run(["ssh", *SSH, target, PREPARE], 20)
    _run(["scp", *SSH, _addin_path(), "%s:%s/mpc_remote_addin.so.new" % (target, REMOTE_DIR)], 60)
    _run(["scp", *SSH, m.FORCE_PROFILE_PATH, "%s:%s/buttons.conf" % (target, REMOTE_DIR)], 30)
    _run(["ssh", *SSH, target, "mv -f %s/mpc_remote_addin.so.new %s" % (REMOTE_DIR, OURS)], 20)


def has_standalone(target):
    r = subprocess.run(["ssh", *SSH, target, "[ -f %s ]" % STANDALONE], capture_output=True, timeout=20,
                       creationflags=m._no_window())
    return r.returncode == 0


def start_addin(target, say, copy=True):
    say("Stopping an add-in started earlier...")
    try:
        _run(["ssh", *SSH, target, STOP_OLD], 20)
    except Exception as e:
        raise RuntimeError("Could not reach the Force over SSH.\n\n%s" % e)
    if copy:
        copy_addin(target, say)
    say("Starting the add-in...")
    proc = subprocess.Popen(["ssh", *SSH, "-o", "ServerAliveInterval=5", target, START],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=m._no_window())
    time.sleep(4)
    if proc.poll() is not None:
        err = proc.stderr.read().decode("utf-8", "replace").strip() if proc.stderr else ""
        raise RuntimeError("The add-in stopped right after starting.\n\n%s" % err)
    return proc


def stop_addin(target, proc, inside=False):
    try:
        subprocess.run(["ssh", *SSH, target, PROFILE_OUT if inside else STOP_OLD], capture_output=True,
                       timeout=15, creationflags=m._no_window())
    except Exception:
        pass
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass


def mac_failed(host, err):
    """Mac: the window that says what went wrong, with the report. Returns AGAIN to start over, else 1."""
    import mac_report
    if not isinstance(err, str):
        mac_report.error("Start", "%s" % err if isinstance(err, RuntimeError) else "%s: %s" % (type(err).__name__, err))
    do = mac_report.show(failed=err)
    if do == "address":
        root = tk.Tk()
        root.withdraw()
        new = m.ask_host(root, host)
        root.destroy()
        if not new:
            return 1
        cfg = m.load_config()
        cfg["host"] = new
        m.save_config(cfg)
        mac_report.know(cfg)
        mac_report.log("New address entered")
        return AGAIN
    return AGAIN if do == "retry" else 1


def main():
    if not m.MAC:
        return start()
    import mac_report
    import mac_support
    from force_panel import FORCE_VERSION
    mac_report.start(FORCE_VERSION, m.load_config())
    mac_support.install()
    if "--self-test" in sys.argv:                    # used when the app is built, to check it on a real Mac
        import mac_selftest
        return mac_selftest.main(sys.argv[sys.argv.index("--self-test") + 1])
    if "--self-test-quit" in sys.argv:
        import mac_selftest
        mac_selftest.quit_after(float(sys.argv[sys.argv.index("--self-test-quit") + 1]))
    m.CONNECT_FAILED = mac_failed
    m.REPORT_ERROR = lambda text: mac_report.error("Panel", text)
    try:
        while True:
            rc = start()
            if rc != AGAIN:
                return rc
    except Exception as e:
        mac_report.exception("The app", *sys.exc_info())
        mac_report.show(failed="%s: %s" % (type(e).__name__, e))
        return 1
    finally:
        mac_report.end()


def start():
    cfg = m.load_config()
    user = os.environ.get("MPC_SSH_USER", "root")
    root = tk.Tk()
    root.title(TITLE)
    try:
        root.iconbitmap(default=m._res("force_icon.ico"))
    except Exception:
        pass
    root.withdraw()
    host = cfg.get("host") or m.ask_host(root, "")
    if not host:
        root.destroy()
        return 1
    if host != cfg.get("host"):
        cfg["host"] = host
        m.save_config(cfg)
    if m.MAC:
        import mac_report
        mac_report.know(cfg)
    target = "%s@%s" % (user, host)

    # small "starting" window while the add-in is copied and started
    root.deiconify()
    root.resizable(False, False)
    msg = tk.Label(root, text="Connecting to the Force...", font=(m.UI_FONT, 13), padx=40, pady=30)
    msg.pack()
    result = {}

    def ask(question):
        """Yes/no on the Tk thread, from the worker."""
        ev, ans = threading.Event(), {}
        def show():
            ans["yes"] = messagebox.askyesno(TITLE, question, parent=root)
            ev.set()
        root.after(0, show)
        ev.wait()
        return ans.get("yes", False)

    def work():
        def say(t):
            if m.MAC:
                mac_report.log(t)
            root.after(0, msg.config, {"text": t})
        try:
            if m.MAC:
                say("Looking for the Force...")
                mac_report.check_force(host, user)
            say("Connecting to the Force...")
            # 1. our add-in is inside MPC already: use it, no questions about restarting
            here = installed_state(target)
            loaded = addin_loaded(target)
            if (loaded or here is not None) and hooked(host, user, wait=30.0):
                m.REMOTE_PORT = 6721
                result["mode"] = "ours-inside"
                if here is None:        # loaded by 1.0.1 / 1.0.2 until the Force restarts: make it stay
                    if ask("Keep the controller on this Force?\n\nIt will then start with the Force, and MPC never has "
                           "to be restarted for it again. MPC is not restarted now.\n\nIt can be removed in Settings."):
                        install_inside(target, say, restart=False)
                elif here is False:     # another version of it: the new one starts with the Force's next start
                    install_inside(target, say, restart=False)
                return
            # 2. jacob-sabella's mpc-addin-remote inside MPC with MPC's input hooked: use it
            try:
                inside = inside_addin_hooked(host, user)
            except Exception:
                inside = False
            if inside:
                use_inside_addin(target, say)
                result["mode"] = "jacob-inside"
                return
            # 3. beside MPC, as always (MockbaMod, Force 2 on the R1): fine if it can press buttons from there
            m.REMOTE_PORT = 6721
            beside_ok = has_standalone(target)
            if beside_ok:
                proc = start_addin(target, say)
                st = ours_status(host, user, wait=12.0)
                if CANT_PRESS not in st:
                    result["proc"] = proc
                    result["mode"] = "beside"
                    return
                stop_addin(target, proc)
            # 4. a stock Force: nothing beside MPC takes presses, so our add-in is installed inside MPC, once
            if not ask("First-time setup on this Force\n\nThe controller is installed on the Force once and then starts "
                       "with it. MPC restarts now, so save your project first.\n\nAfter this you won't be asked again. "
                       "It can be removed in Settings.\n\nInstall and restart MPC now?"
                       if here is None else
                       "The controller is installed on this Force, but MPC started without it.\n\nMPC has to restart "
                       "to load it (save your project first).\n\nRestart MPC now?"):
                if not beside_ok:
                    raise RuntimeError("The controller has to be installed on this Force before it can press buttons.")
                result["proc"] = start_addin(target, say, copy=False)
                result["mode"] = "beside"
                return
            stays = install_inside(target, say)
            say("Waiting for MPC to start again...")
            if not hooked(host, user, wait=120.0):
                raise RuntimeError("The controller is installed, but MPC did not load it after the restart.")
            result["mode"] = "ours-inside"
            if not stays:
                result["warn"] = ("This Force's system does not keep add-ins after it is switched off, so MPC has to "
                                  "restart once each time the Force is switched on.")
        except Exception as e:
            result["error"] = e
        finally:
            root.after(0, root.quit)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
    try:
        root.destroy()
    except tk.TclError:        # closed by hand while it was connecting
        pass
    if m.MAC and "error" in result:
        return mac_failed(host, result["error"])
    if "error" in result:
        r2 = tk.Tk()
        r2.withdraw()
        messagebox.showerror(TITLE, "%s\n\nIs the Force on and on the network? Its address is in config.json "
                                    "next to this program." % result["error"])
        r2.destroy()
        return 1

    proc = result.get("proc")
    mode = result.get("mode", "beside")
    m.REMOTE_PORT = INSIDE_PORT if mode == "jacob-inside" else 6721
    if m.MAC:
        if "mode" not in result:                     # the window was closed while it was connecting
            return 1
        mac_report.log("Connected: %s" % mode)
    if result.get("warn"):
        r3 = tk.Tk()
        r3.withdraw()
        messagebox.showwarning(TITLE, result["warn"])
        r3.destroy()
    m.FVC_UNINSTALL = uninstall_inside if mode == "ours-inside" else None      # Settings shows "Remove" then
    try:
        return m.main(["--model", "force", "--host", host, "--user", user]) or 0
    finally:
        if mode == "jacob-inside":
            stop_addin(target, None, True)
        elif mode != "ours-inside":       # ours inside MPC stays as it is: nothing to stop, nothing to restart
            stop_addin(target, proc)


if __name__ == "__main__":
    sys.exit(main())
