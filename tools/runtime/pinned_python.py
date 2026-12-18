"""每个入口的共同前置：解释器在盘上，且是 pin 认的那个系列。

退出码由调用方给（各入口的码族是自己的接口）；这里只判并打判词。
Windows 上把不是可执行文件的东西交出去会弹模态框挂住整跑，所以先自己判、自己给码。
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
    """文件像不像 Windows 能加载的映像（MZ 头）。

    Windows 上把不是映像的文件交出去起会弹模态框、挂住无人值守的整跑，所以这里先判。
    """
    if os.name != "nt":
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(2) == b"MZ"
    except OSError:
        return False


def check(root=None, env=None, exit_missing=5, exit_no_checker=5, exit_pin=6):
    """-> (解释器, 0) 或 (None, 退出码)；pin 必须在任何东西跑起来之前过。"""
    env = os.environ if env is None else env
    root = root if root is not None else env.get(ENV_ROOT, "")
    python = python_exe(root)
    if not os.path.isfile(python):
        fail("the pinned CPython was not found: \"%s\" (%s=%s); tools\\runtime\\verify_python_pin.py pins "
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
