# 01: 守卫硬化：真值定位与 provenance 门

**What to build:** 让「看起来绿」不可能发生——把因为写死工作树深度而永远跳过的用例救回来，让 provenance 硬门槛在缺字段时失败而不是空转。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] tests/ 里所有 dirname(dirname(ROOT))/ground 这类写死深度的定位统一走一个多候选 helper
- [ ] test_24_camera_interp_byte_order 与 test_io_vmd_curve_semantics 的全部用例在仓库根上**真实运行**（实测这 13 个断言补上路径后全绿），不再 skip
- [ ] provenance 门在输入路径/哈希缺失时**红**，并打印它找过的字段与文件；不再出现 exists=None 就静默跳过
- [ ] 采集脚本把「是否做过物理重置」与输入文件哈希写进 provenance
- [ ] 元级反证：把真值目录改名后，相关用例必须红；确需跳过时必须打印原因与它找过的所有路径
- [ ] 全量测试的 skip 数从 10 降到 5（只剩 saba harness 那 5 条），且每条 skip 都带原因与路径
