Status: resolved

# 清扫 ADR 引用

`docs/adr` 之外约 240 处 `ADR-\d{4}`：tests 55、tools 58、benchmarks 29、src 18、mcp 16、scripts 15、assets 12、仓库根 24（其中 `THIRD_PARTY_NOTICES` 21）、`mise-tasks` 5、`i18n` 3，另 `docs/` 33 处。

做法：只摘指针、就地最小改写让句子自洽；整句只是指针的整句删。`docs/` 与仓库根允许改成按名字引（“按‘判据不读负载’那一条”），`src/` 注释一律不指。

不动：`.scratch/`、`assets/oracle/**`、`third_party/**`。`tests/test_02_python_pin.py` 的 `docs/adr/0015-*.md` 豁免随之删掉。

判据：三读数见 `spec.md`；`mise run test` 快档绿。

## Answer

扫掉 242 处：src/ 与 cmake/ 的 18 处直接删（那里本来就禁止文档指针），其余按「删到句子自洽」最小改写；docs/build/ 曾被 SKIP_DIRS 的 build 误跳，后补齐 12 处。三读数归零。
