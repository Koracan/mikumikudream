"""构造出"号已经被回收给别人"这个局面：旧形状那一枪打中的是一台**健康**的子进程。

读法：py build/test-tmp/pidfix/recycle.py build/mmdm.exe

怎么构造：先起一批子进程、把它们的凭据记下来（号 + 它自己的创建时间），让它们走掉 —— 这些号就是
"我记下的那个已经退出的进程"；然后起子进程直到**某一个拿到了这些号里的一个**：那一刻那个号在
进程表里归一个**别人**的、刚起的健康子进程所有，而记下它的那份凭据还没变（创建时间还是旧的）。

两条收法对同一个局面各收一次（各自一个受害者，受害者 = 一台自己原地跑着的宿主，它有一句答案）：
  * 旧形状：taskkill /F /PID <号>（tests/test_133_the_first_windowless_host.py:249 同形）
  * 新形状：tools/process_identity.py 的 collect（按身份）
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..", "tools")))
import process_identity  # noqa: E402

EXE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join("build", "mmdm.exe"))
TMP = os.path.join(HERE, "data")
#: 先退役这么多个号（每个号 = 一次起进程 + 它的凭据）。
RETIRED = 16
#: 找回收最多起这么多次（本机实测：退役的号在几十次之内就会被重新发出来）。
CAP = 200
#: 受害者那一台自己那份数据根（它是一台宿主，要写自己那份端口文件）。
VICTIM_DATA = os.path.join(TMP, "victim")
VICTIM_PORT_FILE = os.path.join(VICTIM_DATA, "config", "control-port.json")


def env_for(data):
    env = dict(os.environ)
    env["MMDM_DATA_DIR"] = data
    return env


def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def a_leaving_child(index):
    data = os.path.join(TMP, "retire-%d" % index)
    shutil.rmtree(data, ignore_errors=True)
    os.makedirs(data)
    return subprocess.Popen([EXE, "--data-dir"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env_for(data))


def a_victim():
    """一台自己原地跑着的健康宿主（它的答案是它自己印出来的那一行）。"""
    if os.path.isfile(VICTIM_PORT_FILE):
        os.remove(VICTIM_PORT_FILE)
    return subprocess.Popen([EXE, "--session", "host", "--port", str(free_port())],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_for(VICTIM_DATA))


print("retiring %d numbers (each one = one child that leaves, and its record):" % RETIRED)
retired = []
for index in range(RETIRED):
    child = a_leaving_child(index)
    record = process_identity.of(child.pid, "the record was taken while it was alive")
    child.wait(timeout=120)
    if record is not None:
        retired.append(record)
print("   %d records kept; e.g. %s" % (len(retired), retired[0].described()))
numbers = dict((record.pid, record) for record in retired)


def a_victim_holding_a_retired_number(label):
    """起受害者直到某一个拿到了退役号里的一个 -> (它, 那份旧凭据)。"""
    for attempt in range(CAP):
        victim = a_victim()
        record = numbers.get(victim.pid)
        if record is not None:
            print("   a number came back: %s" % record.described())
            print("   it is held now by a healthy child that just started (pid %d) -- hit after %d spawn(s)"
                  % (victim.pid, attempt + 1))
            return victim, record
        victim.kill()
        victim.wait(timeout=120)
    return None, None


def let_it_write_its_answer(victim):
    """它是健康的：等它自己那一句答案出来（读它的 stdout），再收干净。"""
    line = victim.stdout.readline()
    return len(line)


print("== the old road: taskkill /F /PID <the recorded number> ==")
victim, record = a_victim_holding_a_retired_number("old-road-victim")
if victim is None:
    print("   no number came back within %d spawns: this arm judged nothing" % CAP)
else:
    done = subprocess.run(["taskkill", "/F", "/PID", str(victim.pid)], capture_output=True, text=True)
    out, err = victim.communicate(timeout=120)
    print("   taskkill: rc=%d out=%r err=%r" % (done.returncode, done.stdout.strip(), done.stderr.strip()))
    print("   the child that was NOT ours: rc=%d stdout=%d B stderr=%d B"
          % (victim.returncode, len(out), len(err)))
    print("   (that child is the one this arm was told to collect -- by number alone)")

print("== the new road: tools/process_identity.py collect() ==")
victim, record = a_victim_holding_a_retired_number("new-road-victim")
if victim is None:
    print("   no number came back within %d spawns: this arm judged nothing" % CAP)
else:
    mine = process_identity.Record(victim.pid, record.created, record.witness)
    outcome, why = process_identity.collect(mine)
    written = let_it_write_its_answer(victim)
    print("   collect -> %s: %s" % (outcome, why))
    print("   the child that was NOT ours: still running=%s, its own answer arrived (%d B)"
          % (victim.poll() is None, written))
    victim.kill()
    victim.wait(timeout=120)
