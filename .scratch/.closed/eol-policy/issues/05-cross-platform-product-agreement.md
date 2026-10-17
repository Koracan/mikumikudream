# 05: 跨平台产物一致（**本票不开工**）

**Status:** 不做（记录用）—— **不要开工本票**

**What to build:** 记录一个**将来的**决定：如果有一天要"同一个 bake 在任何平台上产出逐字节相同的 `manifest.json`"，那么现在被钉成 CRLF 的那些值（首当其冲是 `profiles/stable.json`，进 `manifest.json` 的 `physics.profile_sha256`）都要改成 `text eol=lf` 的口径并**一次性重记**，同时同步文档里的复算配方与 `tools/check_purged_summaries.py` 的登记面。

**Blocked by:** 01

- [ ] （本票不开工）真要跨平台对齐产物那天，从"哪些文件当前被钉成 CRLF"这份清单开始：`profiles/stable.json`、`scripts/mmd_oracle_collect.py`（后者只在"采集器身份"这条链上，跨平台含义不同，需要单独裁决）
- [ ] 重记时必须同时更新：测试里的字面常量、`provenance.json` 的历史记录（**不许改历史**——新采集写新值，旧记录标注）、文档复算配方

## Comments

**为什么记下来**：今天是 Windows-only（用户明确"只在 Windows 上测试"），所以"确定但平台相关"的 CRLF 是**正确的**选择——它零迁移、且不动 `provenance.json` 的历史。等真要跨平台那天，代价是**一次性的重记**，而不是现在就要付。