# 21a: 抽读出来的判据自身措辞与手抄名单（A/C）

**What to build:** 按 `.scratch/test-cleanup/audit-03-spotcheck.md` §2、§4 的候选改下列模块；§7 抽读后留的不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc21a`（branch `test-cleanup/21a-spotcheck-a`）
**Files:** `tests/test_06_portable_package.py`、`tests/test_08_manifest.py`、`tests/test_70_atomic_bake_products.py`、`tests/test_85_link_determinism_flag.py`、`tests/test_07_export_abc.py`、`tests/test_09_oracle_vertices.py`、`tests/test_13_oracle_samples.py`、`tests/test_23_vmd_key_order.py`、`tests/test_25_interleaved_tracks.py`。其它文件禁止改。
**Depends on:** 无

- 删判据自身的报告措辞 / git check-ignore 片段 / 散文复述（§2.1-2.4、§4.3）。
- 把"有且仅有 / 有序"改成 `assertIn`：test_07 的 inputs/outputs、test_09 的两个输出文件、test_23 的"恰好十二"。
- test_13 的 `matrix_layout` 改成结构化格或与声明常量比；test_25 的 `棒@10 ...` 改成按 `<name>@<frame>` 解析记号。
- 留 rc / 退出码 / 具名格 / 资产值。

**Acceptance:**
- [ ] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。
- [ ] 至少两条改写反证（多一件 output / 多一份 sample 仍绿；删掉名字红）。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
