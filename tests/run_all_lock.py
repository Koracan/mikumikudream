#!/usr/bin/env python3
"""整跑锁：同一 checkout 里只允许一份整跑，锁文件住在 build/test-tmp/run-all.lock。

它是 tests/run_all.py 拆出来的一层；run_all.py 是入口，把这些名字原样再导出，
所以 `import run_all` 看到的表面与拆分之前一样。
"""
import json
import os
import sys
import time

from run_all_collect import RUN_LOCK_ENV, RUN_LOCK_PATH
from run_all_report import utc_stamp


# ==================================== 整跑锁：同一 checkout 只允许一份整跑 ====================================


def process_alive(pid):
    """那个 pid 上**现在**还有没有进程在跑（锁上写的就是别人的 pid，判据里还会手动放几把）。

    Windows 上不能用 os.kill(pid, 0)：那里的 os.kill 是 TerminateProcess，会**把那个进程杀掉**
    —— 而我们正要问的是「它是不是还活着」。所以走 OpenProcess + GetExitCodeProcess：
    一个已经退出的进程（哪怕句柄还被别人攥着）返回的退出码不是 STILL_ACTIVE(259)。

    「查不到」一律当**不在**：宁可接管一把陈旧锁，也不把整个 checkout 永久卡住。
    """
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
        #   句柄在 64 位上是 64 位宽：ctypes 的默认 restype 是 c_int，不显式说就会把高 32 位截掉。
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
        return True                          # 存在，只是不是我们的人
    except OSError:
        return False
    return True


class RunLock(object):
    """同一 checkout 里一份整跑一把锁：锁文件是 `<checkout>/build/test-tmp/run-all.lock`。

    为什么要有它：两份整跑共用 `build/test-tmp/<module>/`，实测第二份会把第一份的产物删掉
    （一条判据假红 + 那个模块的冷启计数少一次）。跨 worktree 各自的 build 目录互不影响，
    所以这把锁只管「同一个 checkout 里的并发」。

    四种情形，落成三种动作：

    * 锁不存在 ⇒ 放一把进去（整跑正常往下走）。
    * 锁在、持锁 pid **已经不在** ⇒ 接管（陈旧锁不许把 checkout 永久卡住）。
    * 锁在、pid 还活着、而**我是持锁者的后代** ⇒ 放行，且**不拿**这把锁（持锁者自己起的
      嵌套整跑：`tests/test_run_all_skip_path.py` 就是这么在同一个 checkout 里起第二份
      run_all.py 的，它必须绿）。
    * 锁在、pid 还活着、而我不是它的后代 ⇒ 点名拒绝（rc=2，消息里有锁文件路径与那个 pid）。

    「后代」怎么认：持锁者把自己那把锁的 token 写进**自己的 os.environ**，子进程按例继承
    （`run_one_block` 传下去的 env 就是 `dict(os.environ)`），于是它的所有后代都带着同一把
    token，而 token 只对得上**它自己那把**锁的锁文件。这么判的理由有两条：

    1. 不查进程拓扑。Windows 上没有不额外依赖（WMI / psutil）就能一节一节问的 ppid 链，
       `os.getppid()` 只给直接父亲；从「我」往上问到「持锁者」要自己一节节问，而中间那一节
       可能已经退出（那时候这条链就断了，认不出后代）。
    2. pid 不是身份。pid 会被回收复用，判据里那几把**手动放的**锁就是这件事的证据；token
       每次运行都是新的（pid + 毫秒时间戳），复用的 pid 认不出「上次那次整跑」。

    拿不到锁的时候只拒绝、**不动**别人的锁文件（除非要接管）；正常结束（或者任何一条退出的
    路径，包括 Ctrl-C 打断）由 `release()` 删掉自己那把。
    """

    def __init__(self, path=RUN_LOCK_PATH):
        self.path = path
        self.token = None
        self.owned = False

    # ---- 锁文件本身 ----------------------------------------------------------

    def payload(self, token):
        return json.dumps({"pid": os.getpid(), "token": token, "started": utc_stamp(),
                           "argv": list(sys.argv)}, ensure_ascii=False)

    def holder(self):
        """-> 锁里的内容（dict）；没有锁 / 读不出来 / 内容是空的 => None（还不存在或读不了）。"""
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
            return {}                      # 内容坏了：陈旧，接管（它不该把 checkout 永久卡住）
        return payload if isinstance(payload, dict) else {}

    def create_exclusive(self, token):
        """抢锁：O_CREAT|O_EXCL 是唯一的原子动作（两个人同时来，只有一个建得出来）。"""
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
        """接管一把陈旧锁：先写进旁边的临时文件，再 os.replace 过去（发布是原子的）。"""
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

    # ---- 拿 / 放 ------------------------------------------------------------

    def acquire(self):
        """-> True 继续跑（要么拿到了锁，要么是持锁者的后代）；False 已经点名拒绝了。"""
        mine = "%d-%d" % (os.getpid(), int(time.time() * 1000))
        for _round in range(4):
            if self.create_exclusive(mine):
                self.claim(mine)
                return True
            holder = self.holder()
            if holder is not None:
                if process_alive(holder.get("pid")):
                    if holder.get("token") == os.environ.get(RUN_LOCK_ENV):
                        return True         # 持锁者的后代：放行，且不拿这把锁（结束时不删它）
                    self.refuse(holder)
                    return False
                self.overwrite(mine)         # 陈旧锁（pid 已经不在）：接管
                if self.holder().get("token") == mine:
                    self.claim(mine)
                    return True
                continue                    # 有人跟我同时接管：按现在锁里那一把重新判
            if os.path.exists(self.path):
                time.sleep(0.05)            # 刚被别人建出来、内容还没写进去：等一下再读
            #   锁不在了（被别人释放了）：下一轮再抢一次
        #   四轮都没定下来（一直有人跟我抢）：按现在锁里那一把给一个说法。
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
        os.environ[RUN_LOCK_ENV] = token   # 后面 fork 出去的进程据此认出「我是后代」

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
        #   只删自己那把：中途被人接管了（陈旧锁 + 并发接管）就别把别人的锁删掉。
        if self.holder().get("token") == self.token:
            try:
                os.remove(self.path)
            except OSError:
                pass
        if os.environ.get(RUN_LOCK_ENV) == self.token:
            del os.environ[RUN_LOCK_ENV]
