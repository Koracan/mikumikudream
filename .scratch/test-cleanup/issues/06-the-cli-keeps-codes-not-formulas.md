# 06: CLI 判据只留退出码、类型、具名值与标记

**What to build:** 按 `audit-03.md` §2.6 的第 5、9 条改 `tests/test_01_cli.py`。

**Status:** done（分支 `test-cleanup/06-cli`；读数与删除理由见 `## Readings`）
**Type:** task
**Worktree:** `.dsh/wt/tc06`（branch `test-cleanup/06-cli`）
**Files:** 只改 `tests/test_01_cli.py`。
**Depends on:** 无

- 删 `assertIn("dt=1/(30*%d)" % n, out)`；保留 `N=n`、`steps=90*n`、rc=0、无 `[FAIL]`。
- 删 `assertIn('JSON {"ok": true}', p.stdout)`；保留 `SCRIPT_OK` 与 rc。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_01*' -j 2` 绿。
- [x] 删掉的两条写清：dt 没有具名数值读数、探针 JSON 是探针自己的格式化。
- [x] 只改上述文件；没有新测试文件。
- [x] 提交到分支，回报 branch + sha + 原始读数。

## Readings

树 `test-cleanup/06-cli`，基线 `7392e4b7`，只改 `tests/test_01_cli.py` 两行断言。

- 改前（dirty=no，exe-sha256 `7ec20c86…`）：`mise run build` → `[OK] build/mmdm.exe`；`mise run test --no-build --pattern 'test_01*' -j 2` → `counts: cases=19 passed=19 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261026T133426Z-pattern-j2.txt`）。
- 改后（dirty=yes，同一枚 exe）：同一条命令 → `counts: cases=19 passed=19 failed=0 errored=0 skipped=0 unknown=0 => green`，`elapsed=4.6s perf=0`（`build/test-results/20261026T133541Z-pattern-j2.txt`）。用例仍是 19 条：删的是断言，不是用例。
- 提交后（dirty=no）复跑两趟：同一条命令 → `counts: cases=19 passed=19 failed=0 errored=0 skipped=0 unknown=0 => green`，`elapsed=4.3s` / `4.6s`（`20261026T133759Z-pattern-j2.txt`、`20261026T133814Z-pattern-j2.txt`）。三趟读数一致。

### 删掉的两面覆盖

1. `assertIn("dt=1/(30*%d)" % n, out)`（原 L76）

   - 删掉的是：`physics_selftest` 头部那行里 `dt=1/(30*N)` 这段公式的写法 —— 「dt 是每子步 1/(30N) 秒」这条承诺唯一的见证。
   - 为什么不能泛化：同一件事实合法地打印成小数（`dt=0.016666668 s`）就红，产品没有错。dt 的数值今天只出现在一句散文里（`dt=0.016666668 s (= 1/60), simulated 3.000 s total`），没有具名数值格；要从答案里取那个数就得钉住这句话的形状，那又是措辞判据。
   - 留下的：rc=0、`N=n`、`steps=90*n`、无 `[FAIL]`。substeps 按帧作用的关系仍在射程内（dt 与 steps 由同一个 substeps 决定，`N`/`steps` 两条一起红就说明这件事坏了）。
   - 重新立的条件：产品把 dt 做成具名数值读数（答案里的 `dt_seconds=` 这类格，而不是一句话里的 `dt=… s (= 1/N)`）；那时按相对误差判值，不再拼公式。

2. `assertIn('JSON {"ok": true}', p.stdout)`（原 L122）

   - 删掉的是：探针脚本自己那一行 `print("JSON", json.dumps({"ok": True}, sort_keys=True))` 的逐字格式化 —— 键序与空格由 `sort_keys` 决定，是探针的排版，不是产品的行为。
   - 为什么不能泛化：探针多打印一格、换一个分隔符就红，产品一个字节没变。
   - 留下的：rc=0 与 `SCRIPT_OK`。产品面那一半（能 `import json` 就说明编译期写死的解释器 home 生效）由脚本顶部的 `import json` 与 rc 判：任何 Python 侧失败都会让 rc≠0 并把 traceback 带出来。
   - 重新立的条件：产品自己把解释器 / 模块加载结果报成答案里的一格，用那格判，不扫探针 stdout。
   - 探针那行 `print` 与它的注释留着，与 `print("ARGV", sys.argv[1:])` 同形：`273246d7` 删掉 `ARGV` 的断言时也留了打印，这一面按同一形状处理。

文档级说明：这两条都不是「同一件事的第二条正控」，删掉后没有别处需要跟着改；`src/` 与其它 `tests/` 文件未动，没有新增测试文件。
