# 10j: 冠词规则退休

**What to build:** `scripts/lint/source_hygiene.py` 里那条**冠词规则**（类型与文件名不许带冠词、`the_` 前缀）**退休**——它只应在迁移期起作用：那时它逼着影子层的新名字不带冠词。迁移结束，影子层成了产品本身，这条规则的存在理由消失；它现在只扫三个目录（`NEXT_LAYERS`），既不是全仓规矩，也不是产品规矩。

**Blocked by:** 10g（目录名已回正）

**Status:** ready-for-agent

- [ ] 从 `scripts/lint/source_hygiene.py` 删掉冠词那一条判据（连同 `NEXT_LAYERS` 与它相关的函数），**留下该脚本里其余判据**
- [ ] `mise run lint` 不再调用它（若整个脚本只有冠词这一条，则整个脚本退休，并从 `mise run lint` 的清单里删掉）
- [ ] `git grep -n 'source_hygiene\|冠词\|article' -- docs AGENTS.md mise.toml mise-tasks scripts` 里指向它的说明改掉或删掉（**文档说一件不存在的事，比没有文档坏**）
- [ ] `mise run lint` exit 0；`mise run build` exit 0；fast 134 · **self-test 383** · full 196 绿
- [ ] 报告写清：这条规则当年判什么、为什么现在不该判、删掉之后**没有东西替它**（这是有意的：产品不再靠 lint 约束命名）

## Comments

为什么退休而不是扩到全仓：它是一条**迁移期工具**——目的是让影子层的名字在还没进产品时先长对。现在名字已经在产品里了，再让一条 lint 去判“名字里有没有冠词”，是把一次性的搬家规矩变成永久的命名审查，而后者没有任何产品理由。
