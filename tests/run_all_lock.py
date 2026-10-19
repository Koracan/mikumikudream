#!/usr/bin/env python3
import json
import os
import sys
import time

from run_all_collect import RUN_LOCK_ENV, RUN_LOCK_PATH
from run_all_report import utc_stamp




def process_alive(pid):
    """Windows 的 os.kill(pid, 0) 是 TerminateProcess（会杀掉进程）：判活走 OpenProcess + GetExitCodeProcess，退出码非 259"""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        process_query_limited_information = 0x1000
        still_active = 259
        kernel32 = ctypes.windll.kernel32
        # 句柄在 64 位上是 64 位宽：ctypes 默认 restype 是 c_int，不声明就截掉高 32 位
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel32.GetExitCodeProcess.restype = ctypes.c_int
        kernel32.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
        kernel32.CloseHandle.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class RunLock(object):

    def __init__(self, path=RUN_LOCK_PATH):
        self.path = path
        self.token = None
        self.owned = False


    def payload(self, token):
        return json.dumps({"pid": os.getpid(), "token": token, "started": utc_stamp(),
                           "argv": list(sys.argv)}, ensure_ascii=False)

    def holder(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except (OSError, ValueError):
            return None
        if not text.strip():
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def create_exclusive(self, token):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False
        except OSError:
            return False
        try:
            os.write(handle, self.payload(token).encode("utf-8"))
        finally:
            os.close(handle)
        return True

    def overwrite(self, token):
        staging = self.path + ".%d.tmp" % os.getpid()
        try:
            with open(staging, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(self.payload(token))
            os.replace(staging, self.path)
        except OSError:
            try:
                os.remove(staging)
            except OSError:
                pass


    def acquire(self):
        mine = "%d-%d" % (os.getpid(), int(time.time() * 1000))
        for _round in range(4):
            if self.create_exclusive(mine):
                self.claim(mine)
                return True
            holder = self.holder()
            if holder is not None:
                if process_alive(holder.get("pid")):
                    if holder.get("token") == os.environ.get(RUN_LOCK_ENV):
                        return True
                    self.refuse(holder)
                    return False
                self.overwrite(mine)
                if self.holder().get("token") == mine:
                    self.claim(mine)
                    return True
                continue
            if os.path.exists(self.path):
                time.sleep(0.05)
        holder = self.holder()
        if holder is not None and process_alive(holder.get("pid")):
            self.refuse(holder)
            return False
        self.overwrite(mine)
        self.claim(mine)
        return True

    def claim(self, token):
        self.token = token
        self.owned = True
        os.environ[RUN_LOCK_ENV] = token

    def refuse(self, holder):
        pid = holder.get("pid")
        print("[FAIL] another whole run already holds this checkout: pid %s holds %s (since %s)."
              % (pid, self.path, holder.get("started") or "an unknown time"), file=sys.stderr)
        print("[FAIL] this run is pid %d and it ran not one module: two whole runs in one checkout"
              " share build/test-tmp/<module>/, so the second one deletes the first one's products"
              % os.getpid(), file=sys.stderr)
        print("[INFO] wait for pid %s to finish. A lock whose pid is not running is taken over"
              " automatically; if that pid was recycled after its run died, delete %s by hand."
              % (pid, self.path), file=sys.stderr)

    def release(self):
        if not self.owned:
            return
        self.owned = False
        if self.holder().get("token") == self.token:
            try:
                os.remove(self.path)
            except OSError:
                pass
        if os.environ.get(RUN_LOCK_ENV) == self.token:
            del os.environ[RUN_LOCK_ENV]
