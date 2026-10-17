"""产品侧那一处「手里已经有那个句柄，却按号找回来收」的两种收法，搭在**号真的被回收给别人**这个局面上。

读法：py build/test-tmp/pidfix/handleprobe.py build/mmdm.exe

那两行住 src/cli/session_host.cpp 的 start_the_host 里那条「到点没发布」的路（收尾那一处）：
旧形状是 OpenProcess(PROCESS_TERMINATE, FALSE, child_pid) 再 TerminateProcess（按号找回来），
现在那一处改成 TerminateProcess(child.hProcess) —— CreateProcess 交回父进程的那一份句柄。

局面怎么来的（与 .scratch/killing-a-child-by-bare-pid/evidence/recycle.py 同一个形状）：
  * 起若干子进程（我们起的那一批）、把它们的号与**它自己的创建时间**记下来（tools/process_identity
    那一份凭据），然后让它们走掉、**手里那份句柄也放掉** —— 于是这些号真的回到了系统手里；
  * 再起受害者（一台**真的在答一条请求**的宿主）直到某一个拿到了那些号里的一个：那一刻那个号在
    进程表里归一个**别人**的、刚起的健康宿主所有。

A 臂 = 旧形状那两行逐字；B 臂 = 01 的身份路（凭据）在同一局面上；C 臂 = 新形状那条路收得到它自己
那一个（对照）；D 臂 = **那个局面在"句柄还攥着"的时候根本造不出来**（这一臂就是"凭什么不可能打到
别人"的读数）；E 臂 = 真跑一次产品那条路。
"""
import ctypes
import ctypes.wintypes as wintypes
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))
import process_identity  # noqa: E402

EXE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "build", "mmdm.exe"))
TMP = os.path.join(HERE, "data", "handleprobe")
#: 池子（"我记下的那些已经退出的进程"）要多大：本机实测十几个不够、一百多个就够（下面打出来的读数）。
POOL = 150
#: 每一轮起受害者去找回收号最多这么多次（本机实测：池子够了之后 5～26 次之内就撞上，但它有方差）。
HUNT_CAP = 120
#: 最多退役这么几轮（一轮没撞上就再退役一批：池子越大，号回来的越快）。
ROUNDS = 3
#: 那台"正在答请求"的宿主跑多久（秒）：它得比开枪那一刻晚到，答案才有"来不来"之分。
ANSWER_DELAY = 6.0

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_k32.TerminateProcess.restype = wintypes.BOOL
_k32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
_k32.CloseHandle.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = (wintypes.HANDLE,)

PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def open_by_number(pid, access=PROCESS_TERMINATE):
    """按**号**找回来一个句柄（旧形状那一步）。"""
    return _k32.OpenProcess(access, False, int(pid))


def terminate(handle, code=1):
    """两条收法唯一的那一下（同一个函数上，只有句柄从哪来不同）。-> (成了吗, Win32 错误号)"""
    ok = bool(_k32.TerminateProcess(handle, code))
    return ok, (0 if ok else ctypes.get_last_error())


def env_for(data):
    env = dict(os.environ)
    env.pop("MMDM_SESSION_HOST_PUBLISH", None)
    env["MMDM_DATA_DIR"] = data
    return env


def a_data_root(label):
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ============================ 我们起的那一批（它们走了，号回到系统手里） ============================

def our_children_and_their_records(count, label, hold_the_handle):
    """起一批子进程、记下凭据、让它们走掉。-> ({号: 凭据}, [句柄])

    hold_the_handle=True ⇒ **不放**那一次拿到的句柄（那就是"我们手里还攥着它"那一档）。
    """
    pool = {}
    handles = []
    for index in range(count):
        child = subprocess.Popen([EXE, "--data-dir"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 env=env_for(a_data_root("%s-%d" % (label, index))))
        if hold_the_handle:
            handle = open_by_number(child.pid, PROCESS_QUERY_LIMITED_INFORMATION)
            if handle:
                handles.append(handle)
        record = process_identity.of(child.pid, "the record was taken while it was alive")
        child.wait(timeout=120)
        if record is not None:
            pool[record.pid] = record
    return pool, handles


def an_innocent_holding_one_of_the_numbers(label, hold_the_handle=False):
    """一轮一轮地退役（每轮 POOL 个），每轮之后起受害者（一台**真正在答请求**的宿主）找回收号。

    -> (它, 端口, 号, 池子, 手里攥着的句柄)；找不到就是四个 None / 空池子。
    hold_the_handle=True ⇒ 退役时拿到的那份句柄**不放**（那一档就是"我们还攥着它"）。
    """
    pool = {}
    handles = []
    for index in range(ROUNDS):
        fresh, fresh_handles = our_children_and_their_records(
            POOL, "%s-%d" % (label, index), hold_the_handle)
        pool.update(fresh)
        handles += fresh_handles
        print("   round %d: %d records in the pool, %d handles held"
              % (index + 1, len(pool), len(handles)))
        for attempt in range(HUNT_CAP):
            data = a_data_root("%s-hunt-%d-%d" % (label, index, attempt))
            port = free_port()
            victim = subprocess.Popen([EXE, "--session", "host", "--port", str(port)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_for(data))
            if victim.pid in pool:
                print("   a number came back (round %d, spawn %d): %s"
                      % (index + 1, attempt + 1, pool[victim.pid].described()))
                print("   it is held now by a healthy host that just started (pid %d)" % victim.pid)
                return victim, port, victim.pid, pool, handles
            victim.kill()
            victim.wait(timeout=120)
        print("   round %d: none of those %d numbers came back within %d spawns"
              % (index + 1, len(pool), HUNT_CAP))
    return None, None, None, pool, handles


def wait_until_answering(port, seconds=30):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=1)
        except OSError:
            time.sleep(0.02)
            continue
        sock.close()
        return True
    return False


def ask(port, request, timeout=60):
    """一条请求一封答案（请求的结束就是那个 NUL 字节）。-> (bytes, 一句为什么)"""
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    except OSError as exc:
        return b"", "the connection was never made: %s" % exc
    try:
        sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\x00" in chunk:
                break
    except OSError as exc:
        return b"", "the connection broke before the answer came: %s" % exc
    finally:
        sock.close()
    body = b"".join(chunks)
    return body, ("answered %d B" % len(body) if body else "closed with 0 bytes")


SCRIPT = "import time\ntime.sleep(%r)\nprint('ANSWER')\n" % ANSWER_DELAY


def a_request_on_its_way(port):
    seen = {}

    def worker():
        seen["answer"], seen["why"] = ask(port, {"op": "run_script", "script": SCRIPT})

    thread = threading.Thread(target=worker)
    thread.start()
    return thread, seen


# ============================ A 臂：旧形状那两行（逐字） ============================

print("== A arm: the old shape, verbatim -- OpenProcess(PROCESS_TERMINATE, FALSE, <the number>) ==")
victim, port, number, pool, _ = an_innocent_holding_one_of_the_numbers("a")
if victim is None:
    print("   no number came back within %d spawns: this arm judged nothing" % HUNT_CAP)
else:
    print("   it starts answering = %s" % wait_until_answering(port))
    thread, seen = a_request_on_its_way(port)
    time.sleep(1.0)
    found = open_by_number(number)
    print("   OpenProcess(PROCESS_TERMINATE, FALSE, %d) -> handle=%r" % (number, found))
    ok, err = terminate(found)
    print("   TerminateProcess(that handle) -> ok=%s Win32 error=%d" % (ok, err))
    if found:
        _k32.CloseHandle(found)
    thread.join(timeout=60)
    print("   the host that was NOT ours: rc=%r ; it was answering, and the client read: %s"
          % (victim.poll(), seen.get("why", "still running")))
    if victim.poll() is None:
        victim.kill()
    victim.wait(timeout=60)

# ============================ B 臂：01 的身份路在同一局面上 ============================

print("== B arm: the identity road (process_identity.collect) on the same scene ==")
victim, port, number, pool, _ = an_innocent_holding_one_of_the_numbers("b")
if victim is None:
    print("   no number came back within %d spawns: this arm judged nothing" % HUNT_CAP)
else:
    thread, seen = a_request_on_its_way(port)
    time.sleep(1.0)
    outcome, why = process_identity.collect(pool[number])
    print("   collect -> %s: %s" % (outcome, why))
    thread.join(timeout=60)
    print("   the host that was NOT ours: still running=%s, its own answer arrived (%s)"
          % (victim.poll() is None, seen.get("why", "still running")))
    if victim.poll() is None:
        victim.kill()
    victim.wait(timeout=60)

# ============================ C 臂：新形状收得到它自己那一个（对照） ============================

print("== C arm: the control -- TerminateProcess(<the handle we already had>) does collect it ==")
data = a_data_root("c-child")
child = subprocess.Popen([EXE, "--session", "host", "--port", str(free_port())],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_for(data))
own = open_by_number(child.pid)          # 形状与 CreateProcess 交回父进程的那一份相同
print("   our own child pid=%d, alive=%s ; the handle taken while it was alive is %r"
      % (child.pid, child.poll() is None, own))
ok, err = terminate(own)
print("   TerminateProcess(that handle) -> ok=%s Win32 error=%d" % (ok, err))
print("   our own child: rc=%r (collected through the handle we already had)" % child.wait(timeout=60))

# ============================ D 臂：那个局面在"句柄还攥着"的时候造不出来 ============================

print("== D arm: can that scene even be built while the handle is still held? ==")
victim, port, number, pool, _ = an_innocent_holding_one_of_the_numbers("d-open")
print("   handle released: a number came back = %s" % (victim is not None))
if victim is not None:
    if victim.poll() is None:
        victim.kill()
    victim.wait(timeout=60)
victim, port, number, pool, handles = an_innocent_holding_one_of_the_numbers(
    "d-held", hold_the_handle=True)
print("   %d numbers recorded, and **the handles taken while those processes were alive are still"
      " open** (%d of them)" % (len(pool), len(handles)))
print("   handle held: %s came back within %d spawns"
      % ("a number" if victim is not None else "no number", HUNT_CAP))
if victim is not None:
    print("   (this would be the surprising reading: the number moved on while we still hold the"
          " handle for the very process that record is about)")
    if victim.poll() is None:
        victim.kill()
    victim.wait(timeout=60)
for handle in handles:
    _k32.CloseHandle(handle)

# ============================ E 臂：真跑产品那条路 ============================

print("== E arm: the product itself (--session start, the bounded wait runs out) ==")
data = a_data_root("e-product")
port = free_port()
env = env_for(data)
env["MMDM_SESSION_HOST_PUBLISH"] = "silent"   # 验收注入：那一台不发布端口号（别的什么都不改）
done = subprocess.run([EXE, "--session", "start", "--port", str(port)], capture_output=True, text=True,
                      env=env, timeout=120)
print("   rc=%d stdout=%r" % (done.returncode, (done.stdout or "").strip()))
print("   stderr=%r" % (done.stderr or "").strip()[:160])
print("   the host it started is gone: nothing answers on port %d = %s"
      % (port, not wait_until_answering(port, seconds=2)))
