"""每个入口的共同前置：解释器在盘上、且是 pin 认的那个系列（系列住在 tools/verify_python_pin.py）。

退出码由调用方给：每个入口对外的码族是**它自己的**接口（构建 5/5/6、测试 1/5/4、取回 5/5/6），
所以这一份只负责判与把判词打出来 —— 四条链路不许各自漂一份 pin 判词出来。

「起不来」也收敛到 pin 不符这一路：Windows 上 Python 对「不是可执行文件」抛 OSError，而 cmd
那边是 errorlevel 1；两条路必须给出同一个码，否则调用方看到的是解释器的 1 而不是这条前置的红。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_CHECK = os.path.join(HERE, "verify_python_pin.py")
ENV_ROOT = "MMDM_PYTHON_ROOT"


def python_exe(root):
    return os.path.join(root, "python.exe") if os.name == "nt" else os.path.join(root, "bin", "python3")


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def is_a_windows_image(path):
    """这个文件像不像 Windows 能加载的映像（MZ 头）。

    为什么要先看这一眼：把一个**不是映像**的文件交给系统去起，Windows 会弹一个模态框
    （「不支持的 16 位应用程序」），整跑就挂在那儿等人点确定 —— 自动化里不能有这种副作用，
    而且那个框说的是加载器的事，不是我们判的那件事。判词由我们自己给，路径与原因都点名。
    别的平台没有这一步：那边「不是可执行文件」是 execve 的一个 errno，不会弹框。
    """
    if os.name != "nt":
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(2) == b"MZ"
    except OSError:
        return False


def check(root=None, env=None, exit_missing=5, exit_no_checker=5, exit_pin=6):
    """-> (解释器, 0) 或 (None, 退出码)。pin 必须**在任何东西跑起来之前**过。"""
    env = os.environ if env is None else env
    root = root if root is not None else env.get(ENV_ROOT, "")
    python = python_exe(root)
    if not os.path.isfile(python):
        fail("the pinned CPython was not found: \"%s\" (%s=%s); tools\\verify_python_pin.py pins "
             "the major.minor series" % (python, ENV_ROOT, root))
        return None, exit_missing
    if not is_a_windows_image(python):
        fail("the pinned CPython is not a program that can be started: \"%s\" (it does not begin with "
             "the Windows image header, so the system would not load it either; it is refused here "
             "instead of being started, because starting it puts a modal dialog in the middle of an "
             "unattended run)" % python)
        return None, exit_pin
    if not os.path.isfile(PIN_CHECK):
        fail('the CPython pin checker is missing: "%s"; refusing to go on without checking the '
             "interpreter" % PIN_CHECK)
        return None, exit_no_checker
    print("[INFO] embedded CPython pin check: %s" % python)
    try:
        rc = subprocess.run([python, PIN_CHECK, "--root", root]).returncode
    except OSError as exc:
        fail("%s could not be started: %s" % (python, exc))
        rc = 1
    if rc != 0:
        fail("embedded CPython pin check failed (rc=%d): \"%s\" is not of the pinned series; the "
             "[FAIL] lines above name found version, pinned series and the path that was checked"
             % (rc, root))
        return None, exit_pin
    return python, 0
