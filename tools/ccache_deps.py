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
对应的尾段，也一个字节都不动。找不出就原样保留 —— 那时构建的状态与没有本文件时一模一样（缺一条输
入 ⇒ 那条边脏），不会静默换成别的文件。

树根取 CCACHE_BASEDIR（构建那一步本来就给）；本树的那些外来前缀学到之后按前缀直连，不每条都去
探测。用法：ccache_deps.py <命令> [参数...]。stdout 逐行读一行改一行写一行（构建要看到活的进度），
stderr 直通，退出码就是子进程的退出码。
"""
import os
import re
import subprocess
import sys

#: 依赖行的结构：<本地化的前缀以 ':' 结尾><一到多个空格><路径>。前缀自身也含 ':'（本地化的那句
#: 「注意: 包含文件:」），所以前缀按**最后一个**后面跟着空格的 ':' 切（贪婪）。路径必须至少含一
#: 个分隔符，否则 x.cpp(3): note: see declaration of 'y' 那种诊断也会被判成依赖行。
DEP_LINE = re.compile(rb"^(?P<head>[^\r\n]*):(?P<space> +)(?P<path>[^\r\n]+?)$")
PATHY = re.compile(rb"^(?:[A-Za-z]:[\\/]|[\\/]{1,2}|[.\w][\w .$@+~()-]*[\\/])"
                   rb"[\w .$@+~()\\/-]*[\\/][\w .$@+~()-]+$")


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


class Rewriter(object):
    """一条依赖行 -> 这棵树里的拼法（能搬就搬，搬不动一个字节都不动）。"""

    def __init__(self, roots, cwd):
        self.roots = roots
        self.cwd = cwd
        self.learned = {}
        self.rewritten = 0
        self.kept = 0

    def reroot(self, text):
        """外来的绝对路径 -> 本树里那份同名文件的绝对路径；搬不动给 None。"""
        low = os.path.normcase(text)
        for prefix, root in self.learned.items():
            if low.startswith(prefix):
                return root + text[len(prefix):]
        parts = os.path.normpath(text).split(os.sep)
        for count in range(1, len(parts)):
            suffix = os.sep.join(parts[-count:])
            for root in self.roots:
                candidate = os.path.join(root, suffix)
                if os.path.isfile(candidate):
                    self.learned[low[:len(text) - len(suffix)]] = root + os.sep
                    return candidate
        return None

    def rewrite(self, line):
        body, eol = line, b""
        if body.endswith(b"\n"):
            body, eol = body[:-1], b"\n"
            if body.endswith(b"\r"):
                body, eol = body[:-1], b"\r\n"
        match = DEP_LINE.match(body)
        if not match or not PATHY.match(match.group("path")):
            return line
        try:
            text = match.group("path").decode("utf-8")
        except UnicodeDecodeError:
            return line
        if not os.path.isabs(text) or inside(text, self.roots):
            return line
        local = self.reroot(text)
        if local is None:
            self.kept += 1
            return line
        spelling = relative_spelling(local, self.cwd)
        if spelling is None:
            self.kept += 1
            return line
        self.rewritten += 1
        return b"%s:%s%s%s" % (match.group("head"), match.group("space"),
                               spelling.encode("utf-8"), eol)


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
    for line in iter(child.stdout.readline, b""):
        out.write(rewriter.rewrite(line))
        out.flush()
    child.stdout.close()
    code = child.wait()
    if rewriter.rewritten:
        sys.stderr.write("[INFO] ccache_deps: %d include line(s) of another tree rewritten into "
                         "this one\n" % rewriter.rewritten)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
