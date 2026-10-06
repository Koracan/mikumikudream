# 02: 第三条档 self-test 与 pattern 覆盖档位

**What to build:** 端到端让「判测试机器的那批用例」有自己的档，并让显式 pattern 越过档位：

* `mise run test --tier self-test` 只收集那 14 个自检模块，只建开发版（绝不建便携版），一次 configure；
* 显式 `--pattern` 取消档位、收集所有匹配模块（跨三档），结果文件头部写 `tier = pattern` + `tier-requested = <档>`（只在覆盖时出现）；
* 显式写默认那个 pattern 串（`test_*.py`）在**建之前**被拒（rc=2，判词说明这是默认 pattern、收集集由档位决定）；
* 射程自报：快档跑报 full + self-test 两个桶、全量档跑报 self-test 一个桶（单位 cases、顺序固定）；`self-test` 与 pattern 两种模式**三处都不报**（`[RESULT]` 从句、头部 `not-run` 键、`--list` 的 `[INFO]` 行）；
* 「哪些模块算自检」由模块源码里的 `# SELF-TEST-MODULE: <被测入口>` 标记自报，登记表与标记双向判。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `--tier self-test` 收集恰好 14 个模块（`--list` 可查），且入口点只 configure 一次、不建便携版
- [ ] 三档集合：快档 = 全集 −(FULL ∪ SELF)、全量档 = 全集 − SELF、自检档 = SELF；两表不相交；三档并集恰好覆盖 `tests/test_*.py`（双向，多出来/漏掉的都点名）
- [ ] 标记 ↔ 登记表双向判：漏登记 ⇒ 红；多登记（表里有、源码无标记）⇒ 红；标记里被测入口为空 ⇒ 红；每条理由非空且说出被测对象
- [ ] pattern 覆盖：显式 pattern 能收到全量档模块（正控）；头部有 `tier = pattern` 与 `tier-requested`；不给 pattern 时**没有** `tier-requested`（反证）
- [ ] 默认 pattern 串被拒（rc=2，判词点名它、并说清收集集由档位决定），且**在建之前**判；窄一点的 pattern 不被拒（反证）；命中不存在的名字仍 rc=0（既有断言必须仍绿）
- [ ] 射程句按模式出现/消失，双向钉：快档两句、全量档一句（都带 cases 与「用哪条命令跑到」）、self-test 与 pattern 三处都没有
- [ ] 入口点 usage 与判词列出三个档名；非法档名仍在建之前被拒（既有那条加粗标记的判法照用）
- [ ] 14 个模块源码各加一句标记；三份同源的「清空登记表」夹具函数都多清一张表
- [ ] ADR-0028 写好（第三条档、full 不含自检、每档建什么、pattern 覆盖、两种模式不报射程的理由），ADR-0020 加指针，ADR 索引 / AGENTS.md 命令列表 / 测试准则 §4（只写一句方向性建议，不写文件清单）/ 构建文档的两行命令 / `mise.toml` 注释与 `portable-build` 描述 同步
- [ ] 三次整跑绿并各贴结果文件路径：`mise run test`、`mise run test --tier full`、`mise run test --tier self-test`
- [ ] 每条新判据都有正控 + 反证（准则 §1：反证要能让那条判据真的红，并贴红/绿原始输出）
