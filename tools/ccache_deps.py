"""交回一份缓存的命中时，把交回来的依赖行搬进本树：缓存边界的路径改写。

一次命中交回的不只是那份 .obj，还有填这一条那棵树编译器写进 stdout 的东西 —— ccache 原样重播
（实测：另一棵树取用的那次运行，逐行都是填这一条那棵树的字面量）。cl 给「经 include 目录找到的头
文件」印的是搜索目录的拼法（ccache 的 base_dir 把它抹成相对 cwd，于是每棵树字面相同），但给「按
包含者所在目录找到的头文件」一律印绝对路径。这一条在每棵树里都不同，回放到别的树里就指向那棵树。
于是这份对象的依赖表记下了别人的文件：树还在，构建悄悄读了陌生人的头文件；树没了，ninja 手上多了
一条不存在的输入，那条边每一次构建都被判脏。

cl 没有让这两类都变相对的开关（实测：/showIncludes:relative 与 /showIncludes:prefix=xx 都是
D9002「忽略未知选项」，cl 把引号包含解析到的路径一律规范化成绝对）。所以本文件是那个开关：启动器
链里的第二段，跑 ccache，把 stdout 里绝对、且不落在这棵树里的依赖行改写成本树里那份文件相对 cwd
的拼法 —— 每棵树相对 cwd 的形态相同，于是缓存条目可以跨树，而依赖表仍是本树的。

归属判据是**后缀**，不是「哪一段是树根」的猜测：一棵树里那些路径相对于树根的形状，与别的树逐个字
相同（两棵树是同一份源码的同一个布局）。于是一条外来绝对路径搬进本树的办法，是取它最长的、在本树
树根下确实存在的那个尾段 —— 取最长是为了不会把 src/a/x.h 认成 src/b/x.h，要求存在是为了绝不换成
另一份文件。落在这棵树里的行一个字节都不动；系统头（Windows SDK、Qt、Python）在本树树根下找不出
对应的尾段，也一个字节都不动。找不出就原样保留。

承诺只到这两句：改写后的依赖行**不会指向别的树**，也**绝不换成本树里的另一份文件**。
「依赖表一定是本树的」不是这条机制的承诺 —— 一条引号包含的头在本树里找不出同一尾段时它原样保留，
那条边于是与没有本文件时一样（缺一条输入 ⇒ 脏）。这是它做不到的事，写在 ADR-0056 里。

**它坏了不许把编译拖死**：改写只是构建链上一段前置命令，所以这段循环里任何自身异常（编码、正则、
路径形状没想到）都退化成「把这一行原样写出去」，一条 stderr 说明一次，退出码仍然是被代理那条命令
的退出码。最坏情况于是等于没有本文件：编译照跑，ninja 拿到的就是 ccache 原本吐出来的字节。

树根取 CCACHE_BASEDIR（构建那一步本来就给）；本树的外来前缀学到之后按前缀直连，不每条都去探测。
用法：ccache_deps.py <命令> [参数...]。stdout 逐行读一行改一行写一行（构建要看到活的进度），
stderr 直通，退出码就是子进程的退出码。

启动成本按毫秒算（这是每次编译都要付的钱）：只 import os / subprocess / sys，不用 re（依赖行的切分
是手写的），启动器链里带 -S -E（跳过 site 与 PYTHON* 环境）。
"""
import os
import subprocess
import sys


def _binary(stream):
    """stdout 的底层 fd 在 Windows 上可能是文本模式（\n 会被换成 \r\n，路径就断了）。"""
    try:
        import msvcrt
    except ImportError:
        return stream
    try:
        msvcrt.setmode(stream.fileno(), os.O_BINARY)
    except (OSError, ValueError):
        pass
    return stream


def tree_roots(environ):
    raw = environ.get("CCACHE_BASEDIR", "")
    return [os.path.abspath(item.strip()) for item in raw.split(";") if item.strip()]


def inside(path, roots):
    low = os.path.normcase(os.path.abspath(path))
    for root in roots:
        base = os.path.normcase(root)
        if low == base or low.startswith(base + os.sep):
            return True
    return False


def relative_spelling(path, cwd):
    """cwd 相对的拼法，分隔符用 Windows 的（与 base_dir 抹出来的形态同形）。"""
    try:
        text = os.path.relpath(path, cwd)
    except ValueError:
        return None
    return text.replace("/", "\\")


def split_dep(body):
    """依赖行 -> (前缀, 空格, 路径)；不是依赖行给 None。

    切在**最后一个**后面跟着空格的 ':'：本地化前缀自己也含 ':'（中文那句「注意: 包含文件:」）。
    """
    index = len(body)
    while index > 0:
        index = body.rfind(b":", 0, index)
        if index <= 0:
            return None
        end = index + 1
        while end < len(body) and body[end:end + 1] == b" ":
            end += 1
        if end > index + 1 and end < len(body):
            return body[:index], body[index + 1:end], body[end:]
    return None


def path_like(text):
    """这一段看起来是路径，而不是诊断里的散文（'note: see declaration of x' 那种）。"""
    if len(text) < 3 or (os.sep not in text and "/" not in text):
        return False
    if ":" in text[2:]:
        return False
    for char in text:
        if char < " " or char == "\x7f":
            return False
    return True


class Rewriter(object):
    """一条依赖行 -> 这棵树里的拼法（能搬就搬，搬不动一个字节都不动）。"""

    def __init__(self, roots, cwd):
        self.roots = roots
        self.cwd = cwd
        self.learned = {}
        self.own_dirs = {}
        self.unmappable = set()
        self.rewritten = 0

    def dir_is_own(self, directory):
        """这个目录是不是本树自己的（不是别人的工作树、也不是树外）。按目录记忆。"""
        key = os.path.normcase(directory)
        cached = self.own_dirs.get(key)
        if cached is None:
            cached = self._compute_own(key)
            self.own_dirs[key] = cached
        return cached

    def _compute_own(self, low_dir):
        for root in self.roots:
            base = os.path.normcase(root)
            if low_dir == base:
                return True
            if low_dir.startswith(base + os.sep):
                return not self._nested_worktree(low_dir, base)
        return False

    def _nested_worktree(self, low_dir, base):
        """树根之下还有一层工作树（.dsh/wt/<名字>/）：那些文件不是本树的。"""
        here = low_dir
        while len(here) > len(base):
            if os.path.exists(os.path.join(here, ".git")):
                return True
            parent = os.path.dirname(here)
            if parent == here or parent == low_dir:
                break
            here = parent
        return False

    def reroot(self, absolute):
        """外来路径 -> 本树里那份文件的绝对路径；搬不动给 None。"""
        low = os.path.normcase(absolute)
        directory = os.path.normcase(os.path.dirname(absolute))
        if directory in self.unmappable:
            return None
        for prefix, root in self.learned.items():
            if low.startswith(prefix):
                fast = root + absolute[len(prefix):]
                if os.path.isfile(fast) and self.dir_is_own(os.path.dirname(fast)):
                    return fast
                break
        parts = os.path.normpath(absolute).split(os.sep)
        for count in range(1, len(parts)):
            suffix = os.sep.join(parts[-count:])
            for root in self.roots:
                candidate = os.path.join(root, suffix)
                if not os.path.isfile(candidate) or not self.dir_is_own(os.path.dirname(candidate)):
                    continue
                if os.path.normcase(candidate) == low:
                    return None
                self.learned[low[:len(absolute) - len(suffix)]] = root + os.sep
                return candidate
        self.unmappable.add(directory)
        return None

    def rewrite(self, line):
        body, eol = line, b""
        if body.endswith(b"\n"):
            body, eol = body[:-1], b"\n"
            if body.endswith(b"\r"):
                body, eol = body[:-1], b"\r\n"
        parts = split_dep(body)
        if parts is None:
            return line
        head, space, raw = parts
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return line
        if not path_like(text):
            return line
        #   相对的依赖行也要管：ccache 存储侧最常见的形态就是相对 cwd 的（base_dir 把命令行抹成
        #   相对，cl 照着印），而它同样可能指向别的树。先按 cwd 解析成本树的绝对路径再判归属。
        absolute = text if os.path.isabs(text) else os.path.normpath(os.path.join(self.cwd, text))
        if os.path.isfile(absolute) and self.dir_is_own(os.path.dirname(absolute)):
            return line
        local = self.reroot(absolute)
        if local is None:
            return line
        spelling = relative_spelling(local, self.cwd)
        if spelling is None:
            return line
        self.rewritten += 1
        return b"%s:%s%s%s" % (head, space, spelling.encode("utf-8"), eol)


def main(argv, environ=None):
    environ = os.environ if environ is None else environ
    if not argv:
        sys.stderr.write("ccache_deps.py: no command given (expected: <command> [args...])\n")
        return 2
    rewriter = Rewriter(tree_roots(environ), os.getcwd())
    try:
        child = subprocess.Popen(argv, stdout=subprocess.PIPE)
    except OSError as exc:
        sys.stderr.write("ccache_deps.py: %s\n" % exc)
        return 1
    out = _binary(sys.stdout.buffer)
    degraded = False
    for line in iter(child.stdout.readline, b""):
        try:
            line = rewriter.rewrite(line)
        except Exception as exc:
            if not degraded:
                sys.stderr.write("[WARN] ccache_deps: this run passes lines through unchanged (%s: %s);"
                                 " the build itself is unaffected\n"
                                 % (type(exc).__name__, exc))
                degraded = True
        out.write(line)
        out.flush()
    child.stdout.close()
    code = child.wait()
    if rewriter.rewritten:
        sys.stderr.write("[INFO] ccache_deps: %d include line(s) of another tree rewritten into "
                         "this one\n" % rewriter.rewritten)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
