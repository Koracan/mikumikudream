"""决定性那一组（用池子，不用单号）：退役时**攥着句柄** vs **不攥**，同一批大小，看猎几次撞上。"""
import ctypes, ctypes.wintypes as wintypes, os, shutil, socket, subprocess, sys, time

EXE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "build/mmdm.exe")
TMP = os.path.abspath("build/test-tmp/pidfix/data/pin3")
shutil.rmtree(TMP, ignore_errors=True); os.makedirs(TMP)
COUNT = 150
CAP = 30

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_k32.CloseHandle.argtypes = (wintypes.HANDLE,)
QUERY = 0x1000


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def env_for(label, i):
    d = os.path.join(TMP, "%s-%d" % (label, i)); os.makedirs(d, exist_ok=True)
    e = dict(os.environ); e.pop("MMDM_SESSION_HOST_PUBLISH", None); e["MMDM_DATA_DIR"] = d; return e


def host(label, i):
    return subprocess.Popen([EXE, "--session", "host", "--port", str(free_port())],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=env_for(label, i))


def retire(label, hold):
    nums = set()
    handles = []
    for i in range(COUNT):
        c = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if hold:
            handles.append(_k32.OpenProcess(QUERY, False, c.pid))
        nums.add(c.pid); c.wait()
    return nums, handles


def hunt(nums, label):
    for i in range(CAP):
        h = host(label, i)
        if h.pid in nums:
            return i + 1, h
        h.kill(); h.wait()
    return None, None


for hold in (False, True, False, True):
    nums, handles = retire("hold-%s" % hold, hold)
    got, victim = hunt(nums, "hunt-%s-%d" % (hold, len(nums)))
    print("hold_handles=%-5s: %d retired / %d distinct -> hit after %r spawns"
          % (hold, COUNT, len(nums), got), flush=True)
    if victim:
        victim.kill(); victim.wait()
    for handle in handles:
        _k32.CloseHandle(handle)
