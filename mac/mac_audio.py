"""Force Virtual Controller on the Mac: sound output through Core Audio (AudioQueue), used by force_audio.py.

Same job as the Windows waveOut stream there: 16-bit PCM in 40 ms chunks, at most 4 waiting. The parts that
cut the Remote Screen's sound into chunks are shared with it.
"""
import collections
import ctypes
import ctypes.util
import time

from force_audio import _WinWaveStream

c_u32, c_i32, c_ptr = ctypes.c_uint32, ctypes.c_int32, ctypes.c_void_p


def _cc(s):
    return int.from_bytes(s.encode("ascii"), "big")


class _ASBD(ctypes.Structure):
    _fields_ = [("mSampleRate", ctypes.c_double), ("mFormatID", c_u32), ("mFormatFlags", c_u32),
                ("mBytesPerPacket", c_u32), ("mFramesPerPacket", c_u32), ("mBytesPerFrame", c_u32),
                ("mChannelsPerFrame", c_u32), ("mBitsPerChannel", c_u32), ("mReserved", c_u32)]


class _AQBuffer(ctypes.Structure):
    _fields_ = [("mAudioDataBytesCapacity", c_u32), ("mAudioData", c_ptr), ("mAudioDataByteSize", c_u32),
                ("mUserData", c_ptr), ("mPacketDescriptionCapacity", c_u32), ("mPacketDescriptions", c_ptr),
                ("mPacketDescriptionCount", c_u32)]


class _Address(ctypes.Structure):
    _fields_ = [("mSelector", c_u32), ("mScope", c_u32), ("mElement", c_u32)]


_CALLBACK = ctypes.CFUNCTYPE(None, c_ptr, c_ptr, c_ptr)
_libs = None


def _load():
    global _libs
    if _libs is None:
        at = ctypes.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")
        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        at.AudioQueueNewOutput.argtypes = [ctypes.POINTER(_ASBD), _CALLBACK, c_ptr, c_ptr, c_ptr, c_u32,
                                           ctypes.POINTER(c_ptr)]
        at.AudioQueueAllocateBuffer.argtypes = [c_ptr, c_u32, ctypes.POINTER(c_ptr)]
        at.AudioQueueEnqueueBuffer.argtypes = [c_ptr, c_ptr, c_u32, c_ptr]
        at.AudioQueueStart.argtypes = [c_ptr, c_ptr]
        at.AudioQueueStop.argtypes = [c_ptr, ctypes.c_ubyte]
        at.AudioQueueDispose.argtypes = [c_ptr, ctypes.c_ubyte]
        at.AudioQueueSetProperty.argtypes = [c_ptr, c_u32, c_ptr, c_u32]
        for f in (at.AudioQueueNewOutput, at.AudioQueueAllocateBuffer, at.AudioQueueEnqueueBuffer,
                  at.AudioQueueStart, at.AudioQueueStop, at.AudioQueueDispose, at.AudioQueueSetProperty):
            f.restype = c_i32
        ca.AudioObjectGetPropertyDataSize.argtypes = [c_u32, ctypes.POINTER(_Address), c_u32, c_ptr,
                                                      ctypes.POINTER(c_u32)]
        ca.AudioObjectGetPropertyData.argtypes = [c_u32, ctypes.POINTER(_Address), c_u32, c_ptr,
                                                  ctypes.POINTER(c_u32), c_ptr]
        ca.AudioObjectGetPropertyDataSize.restype = ca.AudioObjectGetPropertyData.restype = c_i32
        cf.CFStringGetCString.argtypes = [c_ptr, ctypes.c_char_p, ctypes.c_long, c_u32]
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFStringCreateWithCString.argtypes = [c_ptr, ctypes.c_char_p, c_u32]
        cf.CFStringCreateWithCString.restype = c_ptr
        cf.CFRelease.argtypes = [c_ptr]
        cf.CFRelease.restype = None
        _libs = (at, ca, cf)
    return _libs


UTF8 = 0x08000100


def _size(obj, selector, scope):
    _at, ca, _cf = _load()
    n = c_u32(0)
    rc = ca.AudioObjectGetPropertyDataSize(obj, ctypes.byref(_Address(_cc(selector), _cc(scope), 0)), 0, None,
                                           ctypes.byref(n))
    return n.value if rc == 0 else 0


def _string(obj, selector):
    _at, ca, cf = _load()
    ref, n = c_ptr(), c_u32(ctypes.sizeof(c_ptr))
    rc = ca.AudioObjectGetPropertyData(obj, ctypes.byref(_Address(_cc(selector), _cc("glob"), 0)), 0, None,
                                       ctypes.byref(n), ctypes.byref(ref))
    if rc != 0 or not ref.value:
        return ""
    buf = ctypes.create_string_buffer(1024)
    ok = cf.CFStringGetCString(ref, buf, len(buf), UTF8)
    cf.CFRelease(ref)
    return buf.value.decode("utf-8", "replace") if ok else ""


def outputs():
    """[(name, uid)] of the Mac's sound outputs. Two with one name get a number, so each can be picked."""
    _at, ca, _cf = _load()
    size = _size(1, "dev#", "glob")                       # 1 = the system object
    if not size:
        return []
    ids, n = (c_u32 * (size // 4))(), c_u32(size)
    if ca.AudioObjectGetPropertyData(1, ctypes.byref(_Address(_cc("dev#"), _cc("glob"), 0)), 0, None,
                                     ctypes.byref(n), ids) != 0:
        return []
    out, seen = [], {}
    for dev in ids[:n.value // 4]:
        if not _size(dev, "stm#", "outp"):                # no output streams: a microphone
            continue
        name, uid = _string(dev, "lnam").strip(), _string(dev, "uid ")
        if not name or not uid:
            continue
        seen[name] = seen.get(name, 0) + 1
        out.append((name if seen[name] == 1 else "%s (%d)" % (name, seen[name]), uid))
    return out


def list_outputs():
    return [name for name, _uid in outputs()]


class MacStream(_WinWaveStream):
    """The Mac's version of force_audio's output stream (feed_record and queued_ms come from there)."""

    def __init__(self, device=""):
        super().__init__(device)
        self._done = collections.deque()                  # buffers Core Audio has finished with
        self._free = []
        self._started = False
        self._cb = _CALLBACK(lambda user, q, buf: self._done.append(buf))

    def _open(self, nch, rate):
        try:
            at, _ca, cf = _load()
        except OSError as e:
            self.error = "Core Audio is not available: %s" % e
            return
        block = nch * 2
        fmt = _ASBD(float(rate), _cc("lpcm"), 4 | 8, block, 1, block, nch, 16, 0)     # signed, packed
        q = c_ptr()
        rc = at.AudioQueueNewOutput(ctypes.byref(fmt), self._cb, None, None, None, 0, ctypes.byref(q))
        if rc != 0:
            self.error = "Mac sound output could not open (code %d)" % rc
            return
        problem = None
        if self.device:
            uid = dict(outputs()).get(self.device)
            if uid:                                       # an output that is gone: the Mac's default plays
                ref = c_ptr(cf.CFStringCreateWithCString(None, uid.encode("utf-8"), UTF8))
                rc = at.AudioQueueSetProperty(q, _cc("aqcd"), ctypes.byref(ref), ctypes.sizeof(ref))
                cf.CFRelease(ref)
                if rc != 0:
                    problem = "Could not use %s (code %d); playing on the Mac's default output" % (self.device, rc)
        self.target = max(block * 32, int(rate * block * 0.04))
        self.target -= self.target % block
        self._free = []
        for _ in range(6):
            b = c_ptr()
            rc = at.AudioQueueAllocateBuffer(q, self.target, ctypes.byref(b))
            if rc != 0:
                at.AudioQueueDispose(q, 1)
                self.error = "Mac sound output has no buffers (code %d)" % rc
                return
            self._free.append(b.value)
        self._done.clear()
        self._started = False
        self.handle, self.nch, self.rate = q, nch, rate
        self.chunk_ms = self.target * 1000.0 / float(rate * block)
        self.play_end = 0.0
        self.buffer.clear()
        self.error = problem

    def _reap(self):
        while self._done:
            b = self._done.popleft()
            if b in self.pending:
                self.pending.remove(b)
                self._free.append(b)

    def _write_chunk(self, chunk, stop):
        self._reap()
        waited = time.monotonic()
        while len(self.pending) >= 4 or not self._free:
            if stop.is_set():
                return
            if time.monotonic() - waited > 2.0:           # the output went away (unplugged): open it again
                self.error = "The sound output stopped answering; opening it again"
                self.close()
                return
            time.sleep(0.004)
            self._reap()
        if stop.is_set() or self.handle is None:
            return
        at = _load()[0]
        addr = self._free.pop()
        b = _AQBuffer.from_address(addr)
        ctypes.memmove(b.mAudioData, chunk, len(chunk))
        b.mAudioDataByteSize = len(chunk)
        rc = at.AudioQueueEnqueueBuffer(self.handle, addr, 0, None)
        if rc != 0:
            self._free.append(addr)
            self.error = "Mac sound output refused the sound (code %d)" % rc
            return
        self.pending.append(addr)
        if not self._started and len(self.pending) >= 2:  # a little ahead, so it doesn't start with a gap
            rc = at.AudioQueueStart(self.handle, None)
            if rc != 0:
                self.error = "Mac sound output did not start (code %d)" % rc
                return
            self._started = True
        now = time.monotonic()
        self.play_end = max(now, self.play_end) + self.chunk_ms / 1000.0
        self.chunks += 1
        self.last_write = now

    def close(self):
        h, self.handle = self.handle, None
        if h is not None:
            try:
                at = _load()[0]
                at.AudioQueueStop(h, 1)
                at.AudioQueueDispose(h, 1)                # frees its buffers too
            except Exception:
                pass
        self.pending, self._free = [], []
        self._done.clear()
        self.buffer.clear()
        self._started = False
