"""Force Virtual Controller: play the Force's own audio (Akai Remote Screen, "Share Audio") on the PC.

The Windows waveOut output, the device list and DesktopAudioPlayer are taken from MPC Virtual Controller by
Leirrhea (Diogo Leiria), MIT licence: https://github.com/leirrhea/mpc-virtual-controller (mpc_virtual_controller.py).
ScreenAudio follows that project's rscreen.RemoteScreenAudio, adapted to this app's akai_screen.RemoteScreen.
"""
import ctypes
import os
import queue
import struct
import sys
import threading
import time

try:
    from PIL import Image
except ImportError:
    Image = None

WAVE_MAPPER = 0xFFFFFFFF


class _WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", ctypes.c_uint16),
        ("nChannels", ctypes.c_uint16),
        ("nSamplesPerSec", ctypes.c_uint32),
        ("nAvgBytesPerSec", ctypes.c_uint32),
        ("nBlockAlign", ctypes.c_uint16),
        ("wBitsPerSample", ctypes.c_uint16),
        ("cbSize", ctypes.c_uint16),
    ]


class _WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_void_p),
        ("dwBufferLength", ctypes.c_uint32),
        ("dwBytesRecorded", ctypes.c_uint32),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", ctypes.c_uint32),
        ("dwLoops", ctypes.c_uint32),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
    ]


class _WAVEOUTCAPSW(ctypes.Structure):
    _fields_ = [
        ("wMid", ctypes.c_uint16),
        ("wPid", ctypes.c_uint16),
        ("vDriverVersion", ctypes.c_uint32),
        ("szPname", ctypes.c_wchar * 32),
        ("dwFormats", ctypes.c_uint32),
        ("wChannels", ctypes.c_uint16),
        ("wReserved1", ctypes.c_uint16),
        ("dwSupport", ctypes.c_uint32),
    ]


_WINMM = None
_WINMM_ERROR = None


def _load_winmm():
    global _WINMM, _WINMM_ERROR
    if _WINMM is not None or _WINMM_ERROR:
        return _WINMM
    try:
        w = ctypes.WinDLL("winmm")
        u32 = ctypes.c_uint32
        w.waveOutOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint,
                                  ctypes.POINTER(_WAVEFORMATEX), ctypes.c_void_p,
                                  ctypes.c_void_p, ctypes.c_uint]
        w.waveOutOpen.restype = ctypes.c_uint
        w.waveOutPrepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint]
        w.waveOutPrepareHeader.restype = ctypes.c_uint
        w.waveOutWrite.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint]
        w.waveOutWrite.restype = ctypes.c_uint
        w.waveOutUnprepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint]
        w.waveOutUnprepareHeader.restype = ctypes.c_uint
        w.waveOutReset.argtypes = [ctypes.c_void_p]
        w.waveOutReset.restype = ctypes.c_uint
        w.waveOutClose.argtypes = [ctypes.c_void_p]
        w.waveOutClose.restype = ctypes.c_uint
        w.waveOutSetVolume.argtypes = [ctypes.c_void_p, u32]
        w.waveOutSetVolume.restype = ctypes.c_uint
        w.waveOutGetNumDevs.argtypes = []
        w.waveOutGetNumDevs.restype = ctypes.c_uint
        w.waveOutGetDevCapsW.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        w.waveOutGetDevCapsW.restype = ctypes.c_uint
        _WINMM = w
    except Exception as e:
        _WINMM_ERROR = str(e)
    return _WINMM


def list_waveout_devices():
    """Names of the Windows waveOut output devices, in device-index order (on the Mac: its outputs)."""
    if sys.platform == "darwin":
        import mac_audio
        return mac_audio.list_outputs()
    w = _load_winmm()
    if w is None:
        return []
    try:
        count = int(w.waveOutGetNumDevs())
    except Exception:
        return []
    names = []
    for i in range(max(0, count)):
        caps = _WAVEOUTCAPSW()
        try:
            rc = w.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps))
        except Exception:
            continue
        if rc == 0:
            name = caps.szPname.strip()
            if name:
                names.append(name)
    return names


def resolve_waveout_device(name):
    """waveOut device index for a saved device name; WAVE_MAPPER when default/absent."""
    if not name:
        return WAVE_MAPPER
    names = list_waveout_devices()
    try:
        return names.index(name)
    except ValueError:
        return WAVE_MAPPER


class _WinWaveStream:
    """Stream 16-bit PCM to a Windows waveOut output device."""

    WHDR_DONE = 0x00000001
    CALLBACK_NULL = 0x00000000
    WAVE_MAPPER = WAVE_MAPPER

    def __init__(self, device=""):
        self.device = device or ""
        self.handle = None
        self.pending = []
        self.buffer = bytearray()
        self.nch = 0
        self.rate = 0
        self.error = None
        self.chunks = 0
        self.last_write = 0.0
        self.target = 0
        self.chunk_ms = 0.0
        self.play_end = 0.0

    def _open(self, nch, rate):
        w = _load_winmm()
        if w is None:
            self.error = _WINMM_ERROR or "winmm unavailable"
            return
        h = ctypes.c_void_p()
        fmt = _WAVEFORMATEX()
        fmt.wFormatTag = 1  # WAVE_FORMAT_PCM
        fmt.nChannels = nch
        fmt.nSamplesPerSec = rate
        fmt.wBitsPerSample = 16
        fmt.nBlockAlign = nch * 2
        fmt.nAvgBytesPerSec = rate * fmt.nBlockAlign
        fmt.cbSize = 0
        dev_id = resolve_waveout_device(self.device)
        rc = w.waveOutOpen(ctypes.byref(h), dev_id, ctypes.byref(fmt), None, None, self.CALLBACK_NULL)
        if rc != 0:
            self.error = "waveOutOpen failed (code %d)" % rc
            return
        self.handle = h
        self.nch, self.rate = nch, rate
        self.target = max(nch * 2 * 32, int(rate * nch * 2 * 0.04))
        self.target -= self.target % (nch * 2)
        if self.target < nch * 2:
            self.target = nch * 2
        self.chunk_ms = self.target * 1000.0 / float(rate * nch * 2)
        self.play_end = 0.0
        self.buffer.clear()
        self.error = None

    def _reap(self):
        if self.handle is None:
            return
        w = _WINMM
        keep = []
        for hdr, buf, end in self.pending:
            if hdr.dwFlags & self.WHDR_DONE:
                try:
                    w.waveOutUnprepareHeader(self.handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                except Exception:
                    pass
            else:
                keep.append((hdr, buf, end))
        self.pending = keep

    def _write_chunk(self, chunk, stop):
        w = _WINMM
        self._reap()
        while len(self.pending) >= 4:
            if stop.is_set():
                return
            time.sleep(0.004)
            self._reap()
        if stop.is_set() or self.handle is None or w is None:
            return
        try:
            buf = ctypes.create_string_buffer(chunk, len(chunk))
            hdr = _WAVEHDR()
            hdr.lpData = ctypes.cast(buf, ctypes.c_void_p)
            hdr.dwBufferLength = len(chunk)
            rc = w.waveOutPrepareHeader(self.handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            if rc != 0:
                self.error = "waveOutPrepareHeader failed (code %d)" % rc
                return
            rc = w.waveOutWrite(self.handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            if rc != 0:
                self.error = "waveOutWrite failed (code %d)" % rc
                try:
                    w.waveOutUnprepareHeader(self.handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                except Exception:
                    pass
                return
            now = time.monotonic()
            start = max(now, self.play_end)
            self.play_end = start + self.chunk_ms / 1000.0
            self.pending.append((hdr, buf, self.play_end))
            self.chunks += 1
            self.last_write = now
        except Exception as e:
            self.error = "waveOut error: %s" % e

    def queued_ms(self):
        """Estimated audio currently buffered between arriving records and the speaker."""
        now = time.monotonic()
        q = max(0.0, self.play_end - now) * 1000.0
        if self.rate and self.nch:
            q += len(self.buffer) * 1000.0 / float(self.rate * self.nch * 2)
        return q

    def feed_record(self, rec, stop):
        if len(rec) < 16 or rec[:2] != b"LA":
            return
        nch = rec[2]
        frames = struct.unpack_from("<H", rec, 4)[0]
        rate = struct.unpack_from("<I", rec, 8)[0]
        size = nch * frames * 2
        if nch < 1 or rate < 8000 or size <= 0 or len(rec) < 16 + size:
            return
        payload = rec[16:16 + size]
        if nch > 2:
            # Keep the first two channels (Link Audio Main is stereo).
            try:
                arr = struct.unpack("<%dh" % (nch * frames), payload)
                out = []
                for i in range(0, len(arr), nch):
                    out.append(arr[i])
                    out.append(arr[i + 1])
                payload = struct.pack("<%dh" % len(out), *out)
                nch = 2
            except Exception:
                return
        if self.handle is None or self.nch != nch or self.rate != rate:
            self.close()
            self._open(nch, rate)
            if self.handle is None:
                return
        self.buffer.extend(payload)
        block = nch * 2
        while len(self.buffer) >= self.target:
            cut = self.target - (self.target % block)
            if cut <= 0:
                cut = self.target
            chunk = bytes(self.buffer[:cut])
            del self.buffer[:cut]
            self._write_chunk(chunk, stop)
            if stop.is_set():
                return

    def close(self):
        w = _WINMM
        h = self.handle
        if h is None:
            self.pending = []
            self.buffer.clear()
            self.handle = None
            return
        if w is not None:
            try:
                w.waveOutReset(h)
            except Exception:
                pass
            self._reap()
            for hdr, buf, end in self.pending:
                try:
                    w.waveOutUnprepareHeader(h, ctypes.byref(hdr), ctypes.sizeof(hdr))
                except Exception:
                    pass
            self.pending = []
            try:
                w.waveOutClose(h)
            except Exception:
                pass
        self.handle = None
        self.buffer.clear()


class DesktopAudioPlayer:
    """Play the Link Audio receiver stream directly through a Windows output."""

    MAX_BACKLOG_MS = 60.0
    KEEP_BACKLOG_MS = 15.0

    def __init__(self, receiver, device=""):
        self.receiver = receiver
        self._device = device or ""
        self._lock = threading.Lock()
        self._enabled = False
        self._trimmed = 0
        self._q = None
        self._stop = None
        self._thread = None
        self._rate = 0
        self._nch = 0
        self._last_audio = 0.0
        self._last_error = None
        self._latency_ms = 0.0

    def enable(self):
        with self._lock:
            if self._enabled:
                return
            self._enabled = True
            stop = threading.Event()
            q = self.receiver.subscribe()
            self._q, self._stop = q, stop
            t = threading.Thread(target=self._run, args=(q, stop, self._device), daemon=True)
            self._thread = t
        t.start()

    def disable(self, wait=False):
        with self._lock:
            self._enabled = False
            stop, q, t = self._stop, self._q, self._thread
            self._stop = self._q = self._thread = None
        if stop is not None:
            stop.set()
        if q is not None:
            self.receiver.unsubscribe(q)
            try:
                q.put_nowait(None)
            except Exception:
                pass
        if wait and t is not None and t is not threading.current_thread():
            t.join(timeout=2.0)

    def set_enabled(self, enabled):
        if enabled:
            self.enable()
        else:
            self.disable(wait=False)

    def set_device(self, device):
        device = device or ""
        with self._lock:
            if device == self._device:
                return
            self._device = device
            was_enabled = self._enabled
        if was_enabled:
            self.disable(wait=False)
            self.enable()

    def close(self):
        self.disable(wait=True)

    def latency_ms(self):
        """Estimated output latency: buffer + waveOut device/audio-engine latency."""
        return max(0.0, float(self._latency_ms)) + 20.0

    def status(self):
        with self._lock:
            enabled = self._enabled
            t = self._thread
            running = bool(t is not None and t.is_alive())
        playing = bool(enabled and (time.monotonic() - self._last_audio) < 1.0)
        with self._lock:
            q = self._q
        try:
            qsize = q.qsize() if q is not None else 0
        except Exception:
            qsize = 0
        return {"enabled": enabled, "running": running, "playing": playing,
                "rate": self._rate, "nch": self._nch, "error": self._last_error,
                "last_audio": self._last_audio, "latency_ms": round(self.latency_ms(), 1),
                "device": self._device, "queue": qsize, "trimmed": self._trimmed}

    def _trim_backlog(self, q, rec_ms):
        """Drop stale queued records if a burst/reconnect built up audible delay."""
        if rec_ms <= 0:
            return
        try:
            qs = q.qsize()
        except Exception:
            return
        if qs * rec_ms <= self.MAX_BACKLOG_MS:
            return
        keep = max(1, int(self.KEEP_BACKLOG_MS / rec_ms))
        dropped = 0
        while qs > keep:
            try:
                q.get_nowait()
                dropped += 1
                qs -= 1
            except Exception:
                break
        if dropped:
            self._trimmed += 1

    def _run(self, q, stop, device=""):
        device = device or ""
        if sys.platform == "darwin":
            import mac_audio
            stream = mac_audio.MacStream(device)
        else:
            stream = _WinWaveStream(device)
        self._last_error = None
        try:
            while not stop.is_set():
                try:
                    rec = q.get(timeout=0.25)
                except queue.Empty:
                    stream._reap()
                    self._latency_ms = stream.queued_ms()
                    if stream.error:
                        self._last_error = stream.error
                    continue
                if rec is None or stop.is_set():
                    break
                if len(rec) >= 16 and rec[:2] == b"LA":
                    frames = struct.unpack_from("<H", rec, 4)[0]
                    rate = struct.unpack_from("<I", rec, 8)[0]
                    if rate > 0:
                        self._trim_backlog(q, frames * 1000.0 / rate)
                before = stream.chunks
                stream.feed_record(rec, stop)
                if stream.error:
                    self._last_error = stream.error
                if stream.chunks != before:
                    self._last_audio = time.monotonic()
                if stream.rate:
                    self._rate = stream.rate
                if stream.nch:
                    self._nch = stream.nch
                stream._reap()
                self._latency_ms = stream.queued_ms()
        finally:
            stream.close()
            with self._lock:
                if self._thread is threading.current_thread():
                    self._thread = None



class ScreenAudio:
    """The Force's Remote Screen audio as a source with subscribe()/unsubscribe(): each subscriber gets
    "LA" records (b"LA", channels, 0, frames u16, 0, 0, rate u32, count u32, then 16-bit samples)."""

    def __init__(self):
        self.client = None
        self._lock = threading.Lock()
        self._subs = set()
        self.rate = 0
        self.nch = 0
        self.last_audio = 0.0
        self._count = 0

    def attach(self, client):
        """A new Remote Screen connection: ask it for audio if anyone is listening."""
        with self._lock:
            self.client = client
            want = bool(self._subs)
        if want:
            self._ask(client, True)

    def detach(self, client):
        with self._lock:
            if self.client is client:
                self.client = None

    @staticmethod
    def _ask(client, on):
        try:
            client.set_audio(on)
        except Exception:
            pass

    def feed(self, rate, channels, pcm):
        frame_bytes = channels * 2
        with self._lock:
            self.rate, self.nch = rate, channels
            self.last_audio = time.monotonic()
            subs = list(self._subs)
        if not subs or not frame_bytes:
            return
        max_frames = 8192
        for off in range(0, len(pcm), max_frames * frame_bytes):
            chunk = pcm[off:off + max_frames * frame_bytes]
            frames = len(chunk) // frame_bytes
            self._count = (self._count + 1) & 0xFFFFFFFF
            rec = (b"LA" + bytes([channels, 0]) + struct.pack("<HxxII", frames, rate, self._count) +
                   bytes(chunk[:frames * frame_bytes]))
            for q in subs:
                try:
                    q.put_nowait(rec)
                except Exception:
                    try:
                        q.get_nowait()
                        q.put_nowait(rec)
                    except Exception:
                        pass

    def subscribe(self):
        q = queue.Queue(maxsize=256)
        with self._lock:
            self._subs.add(q)
            first = len(self._subs) == 1
            client = self.client
        if first and client is not None:
            self._ask(client, True)
        return q

    def unsubscribe(self, q):
        with self._lock:
            self._subs.discard(q)
            last = not self._subs
            client = self.client
        if last and client is not None:
            self._ask(client, False)

    def status(self):
        """Short text for the toolbar badge / Settings."""
        c = self.client
        if c is None:
            return "audio: no Remote Screen"
        if not getattr(c, "audio_caps", None):
            return "audio: turn on Share Audio (Force: Preferences > Remote Screen)"
        if time.monotonic() - self.last_audio < 1.0:
            return "audio: playing"
        return "audio: waiting for sound"



# Window capture for Record: capture_window_client is from MPC Virtual Controller by Leirrhea (MIT).
def capture_window_client(hwnd):
    """Capture a Windows window's client area to a PIL image (PrintWindow, works when covered)."""
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        user32.GetWindowDC.argtypes = [wintypes.HWND]
        user32.GetWindowDC.restype = wintypes.HDC
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetClientRect.restype = wintypes.BOOL
        user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        user32.ClientToScreen.restype = wintypes.BOOL
        user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        user32.PrintWindow.restype = wintypes.BOOL
        user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                    ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]

        wr = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(wr)):
            return None
        w, h = wr.right - wr.left, wr.bottom - wr.top
        if w <= 0 or h <= 0:
            return None
        cr = wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(cr))
        pt = wintypes.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        cx, cy = pt.x - wr.left, pt.y - wr.top
        cw, ch = cr.right - cr.left, cr.bottom - cr.top
        hdc_win = user32.GetWindowDC(hwnd)
        if not hdc_win:
            return None
        hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
        hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
        old = gdi32.SelectObject(hdc_mem, hbmp)
        try:
            user32.PrintWindow(hwnd, hdc_mem, 2)

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                            ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                            ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                            ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                            ("biClrImportant", wintypes.DWORD)]

            class BITMAPINFO(ctypes.Structure):
                _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0
            buf = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bmi), 0)
        finally:
            gdi32.SelectObject(hdc_mem, old)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(hwnd, hdc_win)
        im = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
        if cw > 0 and ch > 0 and 0 <= cx < w and 0 <= cy < h:
            im = im.crop((cx, cy, min(w, cx + cw), min(h, cy + ch)))
        return im
    except Exception:
        return None
