# 04 票 01 的漏网：`test_58` 里那条「现场不在就打印一行返回」的死判据（顺带把这一类全扫一遍）

## 为什么

票 01 的 grep 模式**没命中**用 `os.path.join(ROOT, ".dsh", "ground", …)` **拼**出来的路径 ⇒ 树里还留着至少一条死判据：
`tests/test_58_real_mmd_attribution.py` 的 `test_zero_edit_against_the_collected_site_when_present` —— 现场不在就打印一行然后 `return`。
现场在入库之后就该清掉，于是它**在任何机器上都再也判不了任何东西**。这正是票 01 治的那个病：**skip / 空转读起来像绿**。

## 要做的

1. **把这一类全扫一遍**，判据不要靠 grep 模式，靠**实测**：跑一遍快档，
   grep 输出里那类死分支的打印（`not on this machine`、`only the in-repo chain`、`=> skip`、`is not on this machine` 等），
   再配合 `grep -rn 'ground' tests/*.py` 逐条看**路径是不是拼出来的**。把清单列进回报。
2. 对每一条：**能改指的改指**（材料在 `assets/oracle/**` 等仓库内那份，判据的牙齿一根不许松）；
   **改不了的删掉**（例如「仓库那份 == 采集现场那份」这种比对本身 —— 材料就是现场那份拷贝，永远比不出东西），
   并在提交信息里写清为什么它**不可能**被改指。
   `test_58` 那一条：先看它有没有**只属于它的、可改指的仓库内那一半**；有就留下改指，没有就删掉。
3. `tools/dsh_root.py` 文件头第 3 行写「五类第三方资源（tda / vendor / qt / ground / lamb）」，而实际 `SUBS` 是**六类**（含 `embed`）
   ⇒ 只改这一行文字（**不许动任何行为**，`SUB_GROUND` / `$MMDM_GROUND_DIR` 的实现也不要动）。

## 验收

- 快档 `0 failed / 0 skipped`，而且输出里**不再有**那类「不在本机就空转」的打印（把 grep 的结果贴进回报：删干净之后应该是零命中）。
- `test_58` 剩下的用例全绿；被删用例的模块自己再单跑一遍确认没有连带。
- 只动 `tests/` 与 `tools/dsh_root.py` 那一行注释；**不碰 `src/`**。
