"""按**裸 pid** 收尾会收到一个健康的、正在写答案的子进程：它的答案一个字都到不了。

读法：py build/test-tmp/pidfix/killprobe.py build/mmdm.exe

两条臂都是"照今天这么写"，收法只有一处：taskkill /F /PID <号>
（tests/test_133_the_first_windowless_host.py:249 与 tools/check_portable_host.py:503 同形）。

  A 臂：直接起的那个子进程自己那份答案（票面那一条读数的形状）；
  B 臂：**这两个站点真正要收的东西** —— 一台后台宿主，它正在答一条请求，而答案还没送到。
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

EXE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join("build", "mmdm.exe"))
TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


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


def kill_by_number(pid):
    """旧形状的唯一一处收法。"""
    done = subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, text=True)
    return "rc=%d out=%r err=%r" % (done.returncode, done.stdout.strip(), done.stderr.strip())


def ask(port, request, timeout=60):
    """一条请求一封答案（请求的结束就是那个 NUL 字节，客户端不半关）-> (bytes, why)"""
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


# ============================ A 臂：那个子进程自己那份答案 ============================

def a_child(port, label):
    """一个直接起的子进程（它自己就是一台宿主，原地跑着）。"""
    return subprocess.Popen([EXE, "--session", "host", "--port", str(port)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env_for(a_data_root(label)))


def wait_until_answering(port, seconds=30):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=1)
        except OSError:
            time.sleep(0.05)
            continue
        sock.close()
        return True
    return False


def show_the_child(child, label):
    out = child.stdout.read()
    child.stdout.close()
    err = child.stderr.read()
    child.stderr.close()
    print("   %-22s rc=%d stdout=%d B stderr=%d B" % (label, child.wait(timeout=60), len(out), len(err)))


print("== A arm: the child's own answer (mmdm.exe --session host) ==")
port = free_port()
child = a_child(port, "a-control")
print("   control child pid=%d, it starts answering = %s" % (child.pid, wait_until_answering(port)))
answer, why = ask(port, {"op": "quit"})
print("   control: asked it to quit -> %s (rc=0 means its own answer arrived)" % why)
show_the_child(child, "control")

for delay in (0.002, 0.060):
    port = free_port()
    child = a_child(port, "a-killed-%s" % delay)
    if child.poll() is not None:
        print("   the child exited before the shot (rc=%r): this arm judged nothing" % child.returncode)
        continue
    time.sleep(delay)
    print("   kill after %.3fs (pid %d): %s" % (delay, child.pid, kill_by_number(child.pid)))
    show_the_child(child, "kill after %.3fs" % delay)

# ============================ B 臂：这两个站点要收的那台宿主（正在答一条请求） ============================

SCRIPT = "import time\ntime.sleep(6.0)\nprint('ANSWER')\n"


def start_a_host(data, port):
    done = subprocess.run([EXE, "--session", "start", "--port", str(port)], capture_output=True,
                          text=True, env=env_for(data))
    line = [l for l in (done.stdout or "").splitlines() if l.startswith("[SESSION] start")]
    fields = dict(piece.split("=", 1) for piece in line[-1].split(" ")[1:] if "=" in piece)
    return done.returncode, int(fields["pid"]), int(fields["port"])


print("== B arm: the host those two sites collect, answering a request ==")
port = free_port()
rc, host_pid, host_port = start_a_host(a_data_root("b-control"), port)
print("   --session start rc=%d host pid=%d port=%d" % (rc, host_pid, host_port))
answer, why = ask(host_port, {"op": "run_script", "script": SCRIPT})
print("   control: the request's answer -> %s" % why)

port = free_port()
rc, host_pid, host_port = start_a_host(a_data_root("b-killed"), port)
print("   --session start rc=%d host pid=%d port=%d" % (rc, host_pid, host_port))
seen = {}


def ask_in_the_background():
    seen["answer"], seen["why"] = ask(host_port, {"op": "run_script", "script": SCRIPT})


worker = threading.Thread(target=ask_in_the_background)
worker.start()
time.sleep(1.0)
print("   the collection fires while it is answering (pid %d): %s" % (host_pid, kill_by_number(host_pid)))
worker.join(timeout=60)
print("   the answer that was on its way: %s" % seen.get("why", "still running"))
