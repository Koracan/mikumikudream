"""工具侧那一处「手里有 Popen，却按号 taskkill」的两种收法（tools/mmd_harness/mmd.py 的 MMD.kill）。

读法：py build/test-tmp/pidfix/harnesskill.py build/mmdm.exe

A 臂 = 旧形状那一行逐字（taskkill /PID <一个已经不是它的号> /F）：局面与 evidence/recycle.py 同一个
       形状 —— 先起一批我们自己那一台（Popen），它们走掉、**句柄也放掉**，号真的回到系统手里；再起
       受害者（一台**真的在答一条请求**的宿主）直到某一个拿到了那批号里的一个，然后开枪。
B 臂 = 新形状那一行逐字（self.proc.kill()）：收得到自己那一个；那一台已经走掉的时候一个字都不动
       （那一枪走的是 Popen 手里那份句柄，不是号）。
C 臂 = 模块本身（mmd.MMD.kill）：活着的 self.proc 收得掉，旁边那台正在答请求的健康宿主一根汗毛不动。
D 臂 = **那个局面在 Popen 还攥着的时候造不出来**：句柄把那个号按在**那个进程对象**上（两组对照）。
E 臂 = 那段窗口有多宽：taskkill.exe 自己起一遍，从 subprocess.run 出发到枪落地要多少毫秒。
"""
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
from mmd_harness import mmd as H  # noqa: E402 —— 判的就是这个模块里的那条收尾路

EXE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "build", "mmdm.exe"))
TMP = os.path.join(HERE, "data", "harnesskill")
#: 池子要多大：本机实测十几个不够、一百多个就够（下面打出来的读数）。
POOL = 150
#: 每一轮起受害者去找回收号最多这么多次（本机实测：池子够了之后几次到二十几次就撞上，但它有方差）。
HUNT_CAP = 120
#: 最多退役这么几轮（一轮没撞上就再退役一批）。
ROUNDS = 3
ANSWER_DELAY = 6.0


def a_data_root(label):
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def env_for(data):
    env = dict(os.environ)
    env.pop("MMDM_SESSION_HOST_PUBLISH", None)
    env["MMDM_DATA_DIR"] = data
    return env


def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def a_host(label, index):
    """一台**真正的宿主**（它答请求）。-> (端口, 进程)；端口是它绑的那一个，不是我另挑的。"""
    port = free_port()
    proc = subprocess.Popen([EXE, "--session", "host", "--port", str(port)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env_for(a_data_root("%s-%d" % (label, index))))
    return port, proc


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


def our_children(count, label, keep_the_handle):
    """起一批"我们自己那一台"（Popen —— 就是 self.proc 那个对象），让它们走掉。-> ([号], [Popen])

    keep_the_handle=True ⇒ 那一份 Popen 留着（句柄开着，就是 mmd.py 手里的样子）；
    False ⇒ 等它走掉之后**把那份句柄放掉** —— 那个号这时才真的回到系统手里。
    """
    numbers = []
    popens = []
    for index in range(count):
        proc = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        numbers.append(proc.pid)
        proc.wait(timeout=60)
        if keep_the_handle:
            popens.append(proc)
        else:
            proc._handle.Close()
    return numbers, popens


def an_innocent_holding_one_of_them(pool, label):
    """起一台**真正在答请求**的宿主，直到某一个拿到了池子里的一个号。-> (它, 端口, 号) | (None,…)"""
    for attempt in range(HUNT_CAP):
        port, host = a_host("%s-hunt" % label, attempt)
        if host.pid in pool:
            print("   a number came back (spawn %d): pid %d -- it is held now by a healthy host that"
                  " just started" % (attempt + 1, host.pid))
            return host, port, host.pid
        host.kill()
        host.wait(timeout=60)
    return None, None, None


# ============================ A 臂：旧形状那一行（逐字） ============================

print("== A arm: the old shape, verbatim -- taskkill /PID <the number> /F ==")
numbers, _ = our_children(POOL, "a", keep_the_handle=False)
pool = set(numbers)
print("   %d children of ours had started and left, and the handles were let go with them (%d"
      " numbers went back to the system)" % (POOL, len(pool)))
host, port, number = None, None, None
for index in range(ROUNDS):
    host, port, number = an_innocent_holding_one_of_them(pool, "a-%d" % index)
    if host is not None:
        break
    print("   round %d: none of those %d numbers came back within %d spawns"
          % (index + 1, len(pool), HUNT_CAP))
    more, _ = our_children(POOL, "a-more-%d" % index, keep_the_handle=False)
    pool |= set(more)
    print("   ... retired %d more of ours; %d numbers in the pool now" % (POOL, len(pool)))
if host is None:
    print("   no number came back within %d rounds: this arm judged nothing" % ROUNDS)
else:
    print("   it starts answering = %s (pid %d, port %d)" % (wait_until_answering(port), host.pid, port))
    thread, seen = a_request_on_its_way(port)
    time.sleep(1.0)
    done = subprocess.run(["taskkill", "/PID", str(number), "/F"], capture_output=True, text=True)
    print("   taskkill /PID %d /F -> rc=%d out=%r err=%r"
          % (number, done.returncode, done.stdout.strip(), done.stderr.strip()))
    thread.join(timeout=60)
    print("   the host that was NOT ours: rc=%r ; it was answering, and the client read: %s"
          % (host.poll(), seen.get("why", "still running")))
    if host.poll() is None:
        host.kill()
    host.wait(timeout=60)

# ============================ B 臂：新形状那一行（逐字） ============================

print("== B arm: the shape mmd.py has now -- self.proc.kill() ==")
ours = subprocess.Popen([sys.executable, "-c", "import time\ntime.sleep(30)"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
print("   our own child pid=%d alive=%s" % (ours.pid, ours.poll() is None))
port, by_stander = a_host("b-bystander", 0)
print("   a by-stander healthy host pid=%d on port %d, answering a request of its own"
      % (by_stander.pid, port))
print("   the by-stander starts answering = %s" % wait_until_answering(port))
thread, seen = a_request_on_its_way(port)
time.sleep(0.5)
ours.kill()
print("   self.proc.kill() -> our own child: rc=%r (collected through the handle)"
      % ours.wait(timeout=60))
print("   -- and the same line on a child that had already left --")
gone = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
gone.wait(timeout=60)
code_before = gone.returncode
gone.kill()
print("   self.proc.kill() on the one that left: rc=%r -> %r (nothing happened to anybody)"
      % (code_before, gone.returncode))
thread.join(timeout=60)
answer = seen.get("answer", b"")
print("   the by-stander: still running=%s, its own answer arrived (%s)"
      % (by_stander.poll() is None, seen.get("why", "still running")))
print("   and the answer is: %r" % answer[:40])
if by_stander.poll() is None:
    by_stander.kill()
by_stander.wait(timeout=60)

# ============================ C 臂：模块本身（mmd.MMD.kill） ============================

print("== C arm: the module itself -- mmd.MMD.kill() ==")
live = subprocess.Popen([sys.executable, "-c", "import time\ntime.sleep(30)"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
port, by_stander = a_host("c-bystander", 0)
print("   our own child pid=%d alive=%s ; by-stander host pid=%d on port %d"
      % (live.pid, live.poll() is None, by_stander.pid, port))
print("   the by-stander starts answering = %s" % wait_until_answering(port))
thread, seen = a_request_on_its_way(port)
time.sleep(0.5)
harness = H.MMD(sys.executable)
harness.proc = live
harness.kill()
print("   MMD.kill() -> our own child: rc=%r (collected)" % live.wait(timeout=60))
gone = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
gone.wait(timeout=60)
harness.proc = gone
harness.kill()
print("   MMD.kill() on the one that had already left: nothing was fired (its guard looked first and"
      " saw rc=%r)" % gone.returncode)
thread.join(timeout=60)
print("   the by-stander: still running=%s, its own answer arrived (%s)"
      % (by_stander.poll() is None, seen.get("why", "still running")))
if by_stander.poll() is None:
    by_stander.kill()
by_stander.wait(timeout=60)

# ============================ D 臂：那个局面在句柄还攥着的时候造不出来 ============================

print("== D arm: can that scene even be built while the handle is still held? ==")
numbers = []
popens = []
host, port, number = None, None, None
for index in range(ROUNDS):
    more, more_popens = our_children(POOL, "d-held-%d" % index, keep_the_handle=True)
    numbers += more
    popens += more_popens
    pool = set(numbers)
    print("   %d children of ours had started and left, and **their handles are still open** (%d"
          " numbers)" % (len(numbers), len(pool)))
    host, port, number = an_innocent_holding_one_of_them(pool, "d-held-%d" % index)
    if host is not None:
        break
    print("   round %d: none of those %d numbers came back within %d spawns"
          % (index + 1, len(pool), HUNT_CAP))
print("   handle held: %s came back within %d rounds of %d spawns"
      % ("a number" if host is not None else "no number", ROUNDS, HUNT_CAP))
if host is not None:
    if host.poll() is None:
        host.kill()
    host.wait(timeout=60)
for proc in popens:
    proc._handle.Close()
pool = set(numbers)
host, port, number = an_innocent_holding_one_of_them(pool, "d-open")
print("   and then those handles were closed (same %d numbers): %s came back within %d spawns"
      % (len(pool), "a number" if host is not None else "no number", HUNT_CAP))
if host is not None:
    if host.poll() is None:
        host.kill()
    host.wait(timeout=60)

# ============================ E 臂：那段窗口有多宽 ============================

print("== E arm: the width of the window the old shape leaves open ==")
sleeper = subprocess.Popen([sys.executable, "-c", "import time\ntime.sleep(30)"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
t0 = time.time()
done = subprocess.run(["taskkill", "/PID", str(sleeper.pid), "/F"], capture_output=True, text=True)
landed = time.time() - t0
sleeper.wait(timeout=60)
print("   taskkill /PID %d /F -> rc=%d, the shot landed after %.0f ms (%r)"
      % (sleeper.pid, done.returncode, landed * 1000, done.stdout.strip()))
