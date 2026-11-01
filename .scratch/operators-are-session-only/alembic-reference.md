# Alembic 导出的取回点

Alembic 导出按票 03 退场：出口不留，能力以后要以会话算子回来时从这里的提交取回，不从历史里重新推导。

- 最后一版含完整实现的提交：`997cd520`（本批改动的基线）。
- 取回一份文件：`git show 997cd520:src/export/abc_file.cpp`
- 取回整片：`git checkout 997cd520 -- src/export third_party/alembic third_party/imath`
- 看这一轮删了什么：`git diff 997cd520 <退场提交> -- src/export third_party/alembic third_party/imath tests mise-tasks`（退场提交是票 03 在 `t03-capabilities-retire` 分支上删掉它们的那一条，合并后记在本文末尾）

## 当时它住在哪

- 实现：`src/export/abc_file.h` / `abc_file.cpp`（Ogawa 写盘）、`export_abc_operator.cpp`、`abc_selftest_operator.cpp`
- 两条名字：`export_abc`（出口）与 `abc_selftest`（自检）；都只在命令行那一路成立，没有会话孪生。
- 依赖：`third_party/alembic/`（tag `1.8.12` → `6f59e4d0c9012c67e242da510b31d96504db8e01`）、`third_party/imath/`（tag `v3.2.1` → `fbcfb9833fe78277299080e8700fcf749a468bb0`）；pin 与校验在 `tools/verify_alembic_vendor.py`，机制在 `tools/vendor_refs.py`，说明在 `docs/build/vendor-refs.md`。
- 本机参考源：`.dsh/vendor/alembic`、`.dsh/vendor/imath`（未入库，取回命令在上面那份构建文档里）。
- 判据：`tests/test_07_abc.py`、`tests/test_07_export_abc.py`、`tests/blender/abc_check.py`、`mise-tasks/blender_abc_check.py`。
- 当初的勘察：`.scratch/.closed/cli-bake-pipeline/recon/abc-recon.md`。
