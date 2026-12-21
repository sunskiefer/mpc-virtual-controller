"""Force Virtual Controller: one program that does what START-FORCE-CONTROLLER.bat does, with no console windows.

1. Stops an add-in started earlier this way on the Force.
2. Copies the remote add-in and the Force button profile to /tmp/fvc on the Force (emptied at restart).
3. Starts that add-in beside MPC on port 6721 (hidden; it stops when the panel closes).
   But if mpc-addin-remote is already running inside MPC (port 6720) and has hooked MPC's own button input
   (a stock Force with jacob-sabella's remote installed), that one is used instead: from inside MPC it is
   the only way to press buttons on a Force without MockbaMod. The Force button profile is put beside it
   while the panel is open, and the Force's own buttons.conf is put back when the panel closes.
4. Opens the Force panel.

Nothing installed on the Force is changed. The address is read from config.json next to the program,
or asked once and saved there.
"""
import os
import subprocess
import sys
import threading
import time

os.environ["MPC_REMOTE_PORT"] = "6721"          # before the app reads it at import

import tkinter as tk
from tkinter import messagebox

import mpc_virtual_controller as m
m.USBMON_REMOTE_PATH = "/tmp/fvc/usbmon_reader"   # beside our add-in, not in another add-in's folder

TITLE = "Force Virtual Controller"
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
OURS_INSIDE = ("P=$(pidof MPC | cut -d' ' -f1); [ -n \"$P\" ] && tr '\\0' '\\n' < /proc/$P/environ | "
               "grep -q '^LD_PRELOAD=.*%s'" % OURS)
# Load our add-in inside MPC until the Force restarts: a drop-in in /run (tmpfs) that keeps every library MPC
# already preloads (docs/ADDINS.md in mpc-vst-plugins: Environment= replaces LD_PRELOAD, it doesn't append).
INSIDE_ON = (
    "S=; for s in acvs inmusic-mpc; do systemctl cat $s >/dev/null 2>&1 && S=$s && break; done; "
    "[ -n \"$S\" ] || { echo 'MPC service not found (acvs / inmusic-mpc)'; exit 3; }; "
    "P=$(pidof MPC | cut -d' ' -f1); "
    "B=$([ -n \"$P\" ] && tr '\\0' '\\n' < /proc/$P/environ | sed -n 's/^LD_PRELOAD=//p'); "
    "B=$(echo \"$B\" | tr ' :' '\\n\\n' | grep -v '^$' | grep -v '/tmp/fvc/' | tr '\\n' ' '); "
    "D=/run/systemd/system/$S.service.d; mkdir -p $D && "
    "printf '[Service]\\nEnvironment=\"LD_PRELOAD=%s" + OURS + "\"\\nEnvironment=MPC_REMOTE_ADDIN_CONF=" + REMOTE_DIR +
    "/mpc_remote_addin.conf\\n' \"$B\" > $D/" + DROPIN + " && systemctl daemon-reload && systemctl restart $S")
INSIDE_OFF = ("for s in acvs inmusic-mpc; do rm -f /run/systemd/system/$s.service.d/" + DROPIN + "; done; "
              "systemctl daemon-reload")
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


def load_ours_inside(target, host, user, say):
    """Restart MPC with our add-in preloaded (until the Force restarts) and wait until it has hooked MPC's input."""
    say("Restarting MPC with the controller inside it...")
    r = subprocess.run(["ssh", *SSH, target, INSIDE_ON], capture_output=True, text=True, timeout=60,
                       creationflags=m._no_window())
    if r.returncode != 0:
        raise RuntimeError((r.stdout + r.stderr).strip() or "could not load the add-in into MPC")
    say("Waiting for MPC to start again...")
    st = ours_status(host, user, wait=120.0)
    if HOOKED in st:
        return True
    subprocess.run(["ssh", *SSH, target, INSIDE_OFF], capture_output=True, timeout=30, creationflags=m._no_window())
    return False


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


def main():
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
    target = "%s@%s" % (user, host)

    # small "starting" window while the add-in is copied and started
    root.deiconify()
    root.resizable(False, False)
    msg = tk.Label(root, text="Connecting to the Force...", font=("Segoe UI", 13), padx=40, pady=30)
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
        say = lambda t: root.after(0, msg.config, {"text": t})
        try:
            say("Looking for the remote add-in inside MPC...")
            # 1. our add-in already inside MPC (loaded earlier since the Force started): use it as it is
            r = subprocess.run(["ssh", *SSH, target, OURS_INSIDE], capture_output=True, timeout=20,
                               creationflags=m._no_window())
            if r.returncode == 0 and HOOKED in ours_status(host, user, wait=6.0):
                m.REMOTE_PORT = 6721
                result["mode"] = "ours-inside"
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
            else:
                copy_addin(target, say)
            # 4. a stock Force: nothing beside MPC takes presses, so load ours inside MPC until the Force restarts
            if not ask("To press buttons on this Force, the controller has to run inside MPC.\n\n"
                       "MPC will restart once now (save your project first). Nothing is installed: "
                       "it is gone when the Force restarts.\n\nRestart MPC now?"):
                if not beside_ok:
                    raise RuntimeError("Without restarting MPC the controller can't run on this Force.")
                result["proc"] = start_addin(target, say, copy=False)
                result["mode"] = "beside"
                return
            if load_ours_inside(target, host, user, say):
                result["mode"] = "ours-inside"
            elif beside_ok:
                result["proc"] = start_addin(target, say, copy=False)
                result["mode"] = "beside"
                result["warn"] = ("MPC didn't load the controller inside it, so buttons may not reach MPC. "
                                  "Screen, lights and sound still work.")
            else:
                raise RuntimeError("MPC didn't load the controller inside it after the restart.")
        except Exception as e:
            result["error"] = e
        finally:
            root.after(0, root.quit)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
    root.destroy()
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
    if result.get("warn"):
        r3 = tk.Tk()
        r3.withdraw()
        messagebox.showwarning(TITLE, result["warn"])
        r3.destroy()
    try:
        return m.main(["--model", "force", "--host", host, "--user", user]) or 0
    finally:
        if mode == "jacob-inside":
            stop_addin(target, None, True)
        elif mode == "ours-inside":
            # take the /run entry out (MPC keeps the add-in until it restarts); never restart MPC on close
            try:
                subprocess.run(["ssh", *SSH, target, INSIDE_OFF], capture_output=True, timeout=20,
                               creationflags=m._no_window())
            except Exception:
                pass
        else:
            stop_addin(target, proc)


if __name__ == "__main__":
    sys.exit(main())
