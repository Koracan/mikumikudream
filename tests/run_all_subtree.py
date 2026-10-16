#!/usr/bin/env python3
"""一个块的**子树**：整跑起的那个进程，以及它起的一切（窗口就在里面）。

为什么要有这一层：块是整跑起的进程，而块里的用例会起**窗口**（`build/mmdm_gui.exe --port 0`
那种一直活着的进程）。整跑被中断（Ctrl-C / 被杀 / 崩）之后，那些窗口今天还活着 —— 不只是脏：
它**按住** `<tree>/build/mmdm_gui.exe`，下一次 `mise run build` 于是以 LNK1104 失败；而一个没人
打算在跑的窗口也可能正好站在某条判据的路上 —— 那正是这一族要消掉的那类「机器状态决定判决」。

收法只有一条：**收整棵**。每个块挂在一个**作业对象**上（`KILL_ON_JOB_CLOSE`），而那个句柄
**只有整跑拿着**：

  * 块跑完 / 被停滞检测杀掉 / 自己崩掉 ⇒ 整跑放掉句柄 ⇒ 内核把这一棵树（块 + 它起的窗口）一起收走；
  * 整跑自己被硬杀（没有人跑得到 Python 代码）⇒ 进程退出时内核关掉它手上的句柄 ⇒ 同样整棵收走。

于是「所有退出路径都经过这里」在结构上成立：那条路就是整跑手里那个句柄，而它只在一处被放掉
（`run_all.run_one_block` 那个 finally：正常结束、被杀、抛异常都从它出去）。

**句柄只有整跑拿着**这一点是要害：块自己不拿（它只按名字核对一下自己的归属，随后立刻放掉）。
否则整跑一死、块还活着时句柄还在，这棵树就收不掉了。

放不下去的时候（这台机器没有作业对象、或者挂不上去）**不装看不见**：块自己把这件事写进它那份
转录（`[SUBTREE] ...`），而「收」那一步退化成**按父进程号走一遍进程表、逐个按身份收**
（`tools/process_identity.py`：号 + 它自己那份创建时间读在它自己的句柄上；**从不按映像名杀**）。
那种状态下「整跑被硬杀」这一条路谁也保不住 —— 它由块那行自报点名，不静默。
"""
import ctypes
import ctypes.wintypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

#: 那个作业对象的名字怎么交给块：块按名字**核对**自己是不是真挂上去了（不是靠约定，也不是靠转述）。
BLOCK_JOB_ENV = "MMDM_TEST_BLOCK_JOB"

#: 这台宿主上没有作业对象时那句话（具名，不静默降级）。
NO_JOB_HOST = "this host has no job objects, so a block's subtree cannot be held against an abrupt kill"

#: 块把「我的子树归谁管」写出来的那一行（判据与现场都读它；见 subtree_line）。
SUBTREE_LINE = "[SUBTREE]"

_IS_WINDOWS = os.name == "nt"

#   这一份跨平台也能 import（这一层在别的宿主上只是**不成立**，不是坏掉）；句柄那一族只有
#   Windows 有。
wintypes = ctypes.wintypes

if _IS_WINDOWS:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                  wintypes.DWORD)
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel32.OpenJobObjectW.restype = wintypes.HANDLE
    _kernel32.OpenJobObjectW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    _kernel32.IsProcessInJob.restype = wintypes.BOOL
    _kernel32.IsProcessInJob.argtypes = (wintypes.HANDLE, wintypes.HANDLE,
                                         ctypes.POINTER(wintypes.BOOL))
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.GetCurrentProcess.argtypes = ()
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    _kernel32.Process32FirstW.restype = wintypes.BOOL
    _kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    _kernel32.Process32NextW.restype = wintypes.BOOL
    _kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
else:
    _kernel32 = None

#: 挂上去 / 重新打开 / 问归属各要的一种权利（三个数都是 Windows 的常量，不是随手写的）。
JOB_OBJECT_QUERY = 0x0004
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
#: 最后一个句柄一关就收掉整棵树；除此之外**一个限额都不设**（这不是沙箱，是收尾）。
KILL_ON_JOB_CLOSE = 0x2000
JobObjectExtendedLimitInformation = 9
#: x64 的 JOBOBJECT_EXTENDED_LIMIT_INFORMATION 里 LimitFlags 那一格的位置与整块的大小。
#: 用**原始缓冲**而不是结构体：这一层只要那两个数，字段名写全了反而多一份会漂的抄写。
_LIMIT_FLAGS_AT = 16
_EXTENDED_SIZE = 144
TH32CS_SNAPPROCESS = 0x00000002
MAX_PATH = 260


class _ProcessEntry32W(ctypes.Structure):
    """Toolhelp 的一句进程表：号 + **父进程号**（走那棵树只需要这两个数）。"""

    _fields_ = [("dwSize", ctypes.wintypes.DWORD),
                ("cntUsage", ctypes.wintypes.DWORD),
                ("th32ProcessID", ctypes.wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", ctypes.wintypes.DWORD),
                ("cntThreads", ctypes.wintypes.DWORD),
                ("th32ParentProcessID", ctypes.wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * MAX_PATH)]


def _last_error():
    if _kernel32 is None:
        return "no kernel32 on this host"
    return "Win32 error %d" % ctypes.get_last_error()


def _make_job(name):
    """造一个具名作业对象、设成「最后一个句柄关掉就收掉整棵树」。-> 句柄 | None"""
    if _kernel32 is None:
        return None
    handle = _kernel32.CreateJobObjectW(None, name)
    if not handle:
        return None
    buffer = ctypes.create_string_buffer(_EXTENDED_SIZE)
    flags = wintypes.DWORD(KILL_ON_JOB_CLOSE)
    ctypes.memmove(ctypes.byref(buffer, _LIMIT_FLAGS_AT), ctypes.byref(flags), ctypes.sizeof(flags))
    if not _kernel32.SetInformationJobObject(handle, JobObjectExtendedLimitInformation,
                                             ctypes.byref(buffer), _EXTENDED_SIZE):
        _kernel32.CloseHandle(handle)
        return None
    return handle


def _open_job(name):
    """按名字打开一个作业对象（块那边核对归属走的就是这一句）。-> 句柄 | None"""
    if _kernel32 is None:
        return None
    return _kernel32.OpenJobObjectW(JOB_OBJECT_QUERY, False, name) or None


def _in_job(job, process_handle):
    """那个进程此刻是不是挂在这一个作业对象上？-> True / False / None（问不出来）"""
    if _kernel32 is None or not job or not process_handle:
        return None
    yes = wintypes.BOOL()
    if not _kernel32.IsProcessInJob(process_handle, job, ctypes.byref(yes)):
        return None
    return bool(yes.value)


def process_table():
    """此刻进程表里的 (号, 父号) 两列。-> list[(pid, ppid)]；拿不到 -> None"""
    if _kernel32 is None:
        return None
    snapshot = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        return None
    rows = []
    try:
        entry = _ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(_ProcessEntry32W)
        ok = _kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            rows.append((int(entry.th32ProcessID), int(entry.th32ParentProcessID)))
            ok = _kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _kernel32.CloseHandle(snapshot)
    return rows


def descendants(root_pid, table=None):
    """那棵树（不含根）：**按父进程号**从根往下走，深的在前。-> list[pid]"""
    rows = process_table() if table is None else table
    if rows is None:
        return []
    children = {}
    for pid, parent in rows:
        children.setdefault(parent, []).append(pid)
    walked, frontier = [], [int(root_pid)]
    while frontier:
        pid = frontier.pop()
        for child in children.get(pid, []):
            if child in walked or child == int(root_pid):
                continue
            walked.append(child)
            frontier.append(child)
    return list(reversed(walked))       # 深的在前：先收叶子，再收它们的父母


def collect_the_tree(root_pid, why):
    """退一步的收法：把根底下那一棵**逐个按身份**收掉。-> list[str]（每一句点名一个进程）

    只用两个数找它们（号 + 父进程号），动手时用的是**它自己那份创建时间读在它自己的句柄上**
    （`tools/process_identity.py`）——号被回收过就一个字都不动。**从不按映像名杀**。

    看不见就如实说看不见，也不抛：这一句跑在整跑的收尾里，它坏掉不许把整跑的记账带崩。
    """
    try:
        import process_identity
    except ImportError as exc:
        return [by_hand_line(root_pid, why, "the identity collector is not reachable here (%s)" % exc)]
    if process_table() is None:
        return [by_hand_line(root_pid, why, "this host's process table could not be read")]
    account = []
    for pid in descendants(root_pid):
        try:
            record = process_identity.of(pid, witness="%s (pid %d)" % (why, pid))
            outcome, reason = process_identity.collect(record)
        except Exception as exc:        # noqa: BLE001 —— 收不掉一个也是一个结局（按名报）
            outcome, reason = "unknown", "this one could not be collected here (%s)" % exc
        account.append("[pid %d] %s: %s" % (pid, outcome, reason))
    return account


def by_hand_line(root_pid, why, ending):
    """退一步那条路上的一句：说清我做了什么、为什么没做（一行，点名 pid）。"""
    return "%s by hand (pid %d): %s; %s" % (SUBTREE_LINE, root_pid, why, ending)


def this_block_is_held():
    """块自己核对：我此刻真的挂在整跑那个作业对象上吗？-> (状态, 一句英文)

    状态是 True / False / None（None = 这台机器上问不出这件事）。块**在跑任何用例之前**问这一句：
    挂是整跑在它起来之后立刻做的事，所以只要此刻挂上了，这一块从这里往后起的一切都在那棵树里。
    """
    name = os.environ.get(BLOCK_JOB_ENV)
    if _kernel32 is None:
        return None, NO_JOB_HOST
    if not name:
        return None, ("$%s was not given, so this block cannot check whether the run holds its"
                      " subtree" % BLOCK_JOB_ENV)
    job = _open_job(name)
    if not job:
        return False, ("the job object the run made for this block is not on this machine any more:"
                       " this block's subtree is not held, so a window it starts could outlive the run")
    try:
        state = _in_job(job, _kernel32.GetCurrentProcess())
    finally:
        _kernel32.CloseHandle(job)
    if state:
        #   这一句进块自己的转录（于是进结果文件），所以**一个字都不许带这一趟的身份**：作业对象的
        #   名字里有这一跑的身份与块序 —— 那正是「-j 1 与 -j N 的结论必须逐行等价」要钉住的那类
        #   东西（名字留在这一层内部用，不往外说）。
        return True, ("this block's subtree is held by the run (a job object the run made, with"
                      " KILL_ON_JOB_CLOSE set)")
    return False, ("this block is not in the job the run made for it: a window it starts could outlive"
                   " the run")


def subtree_line(state, why):
    """块把那件事说出来的那一行（英文；`[SUBTREE]` 是这一层的具名通道）。"""
    if state is True:
        return "%s held: %s" % (SUBTREE_LINE, why)
    if state is False:
        return "%s NOT HELD: %s" % (SUBTREE_LINE, why)
    return "%s cannot check: %s" % (SUBTREE_LINE, why)


class BlockSubtree(object):
    """一块的子树：从这里往后，块起的一切都挂在那个作业对象上。"""

    def __init__(self, slot, name, block, token):
        #   名字里带着这一趟整跑的身份与块序：别人的作业对象撞不上，而块按名字核对的是**这一个**。
        self.job_name = "Local\\mmdm-tree-%s-%d-%s" % (token, int(slot), block)
        self.slot = slot
        self.name = name
        self.block = block
        self.job = None
        self.pid = None
        self.held = False
        self.why = ""

    def hold(self, process):
        """把刚起来的那个块挂上去，并**核对**（不是「叫了就算挂上了」）。-> True / False

        核对是必须的：`AssignProcessToJobObject` 在这台机器上可能被拒（外层作业对象不许嵌套），
        那时「收」必须退化成按身份走一遍那棵树 —— 而那种状态要**被说出来**（块自己那行 + 收尾
        那一步那几行）。
        """
        self.pid = int(process.pid)
        if _kernel32 is None:
            self.why = NO_JOB_HOST
            return False
        self.job = _make_job(self.job_name)
        if not self.job:
            self.why = ("the run could not make a job object (%s), so this block's subtree is not held"
                        % _last_error())
            return False
        handle = _kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE
                                       | PROCESS_QUERY_LIMITED_INFORMATION, False, self.pid)
        if not handle:
            self.why = "pid %d could not be opened to be put in its job (%s)" % (self.pid, _last_error())
            return False
        try:
            assigned = bool(_kernel32.AssignProcessToJobObject(self.job, handle))
            state = _in_job(self.job, handle)
        finally:
            _kernel32.CloseHandle(handle)
        if not assigned or state is not True:
            #   挂不上 ⇒ 把那个空作业对象收掉，让收尾那一步走「按身份」那条路。
            self.why = ("pid %d is not in the run's job (%s; the assignment returned %s), so this"
                        " block's subtree is not held" % (self.pid, _last_error(), assigned))
            _kernel32.CloseHandle(self.job)
            self.job = None
            return False
        self.held = True
        return True

    def release(self):
        """一个块到此为止：放掉那个句柄 ⇒ 内核把这棵树一起收走。-> list[str]（要点名的那些句）

        正常结束、被停滞检测杀掉、抛异常都从这一个地方出去；整跑被硬杀时谁都不跑，走的是内核
        关句柄那一条路。挂不上去时退化成按身份走一遍那棵树（`collect_the_tree`）。
        """
        if self.job:
            _kernel32.CloseHandle(self.job)
            self.job = None
            if self.held:
                return []
        if self.pid is None:
            return []
        why = self.why or "the run never got this block's subtree under a job"
        try:
            account = collect_the_tree(self.pid, why)
        except Exception as exc:        # noqa: BLE001 —— 收不动也不许把整跑的记账带崩（按名报）
            account = [by_hand_line(self.pid, why, "the fallback itself failed (%s)" % exc)]
        if not account:
            account = [by_hand_line(self.pid, why, "nothing of it was left to collect")]
        return ["%s by hand (pid %d): %s" % (SUBTREE_LINE, self.pid, why)] + account
