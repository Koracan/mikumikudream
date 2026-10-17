# 12: 摘要清零判据在本树上的 5 处红（便携包落地之后）

**What to build:** 票 01～11（便携包）落地后，全量套件红 2 条 —— 两条都是 `tests/test_56b_purged_summaries_guard.py`
在跑判据本体 `tools/check_purged_summaries.py`。本票把判据本体那 5 处红按判据**自己的纪律**修掉：
**登记**（类别 + 主题词 + 理由），**不放宽任何形状**、也不删文档里的值。

**Blocked by:** 11（便携包的文档与票面是这 5 处红的来源）

**Status:** 已实施（三份原始输出见 Comments）

- [x] 先复现：判据在本树上红 **5 处**（3 处 B + 2 处 D）
- [x] 先问"红说的是谁"：5 处逐条归因（见下表），没有一处是那份被移除见证的名字 / 测量 / 许可正文
- [x] 用**登记**而不是删值：1 条 `DECLARED_MEASUREMENTS` + 2 条 `DECLARED_DOC_CATEGORIES`
- [x] 主题词要**窄**：两条摘要各自搬到**点名主语**的那一行（嵌入 CPython / zip），登记才不是整文件通行证
- [x] 登记**承重**的反证：抽掉本轮这 3 条 ⇒ 同样那 5 行立刻红并点名（原始输出见 Comments ③）
- [x] 全量套件复跑：绿

## 逐条归因（红说的是谁）

| 命中 | 位置 | 判据认的形状 | 那一行讲的是谁 |
|---|---|---|---|
| B 测量（比率/分数） | 票面 04 的两行 + docs/build/portable.md 的一行 | 数字 斜线 数字 | **Visual Studio 的版本号**（斜线是版本分隔符，不是比率）；语境词 EULA 指的是 VS 可再分发文件的许可正文 |
| D 未登记的长十六进制摘要 | docs/build/portable.md 的嵌入 CPython pin 那一行 | 长十六进制串 | **允许依赖**的嵌入运行时在官方发布页公布的 pin（值由 tools/python_embed.py 唯一持有） |
| D 未登记的长十六进制摘要 | docs/build/portable.md 的 zip 摘要那一行 | 长十六进制串 | **我们自己**那一次打包的 zip（判据是 test_06 的 TheZipIsByteReproducibleTest） |

三条都落在判据**故意保守**的形状上（B 的比率形状、D 的一律登记），而它们讲的都不是那份被移除见证 ——
所以判据的既定出口是**登记**：`DECLARED_DOC_CATEGORIES` 只放类别与主题词，`DECLARED_MEASUREMENTS` 每条带理由。

## 落地

* `DECLARED_MEASUREMENTS` +1：glob 点到 `票面 04` 与 `docs/build/portable.md`，主题词 `VS 2026|REDIST|EULA`；
* `DECLARED_DOC_CATEGORIES` +2（都 `kind=digest`，glob 点到 `docs/build/portable.md`）：主题词分别是
  `CPython|embeddable|python[.]org` 与 `zip 的 sha256|逐字节可复现`；
* `docs/build/portable.md` 两处**搬行**（值搬到点名它的主语那一行），主题词才有得可写。

## Comments

**① 先红**（修之前；复现命令： `<python> tools/check_purged_summaries.py`）：

    [RED] B 测量（比率/分数 / ）.scratch/portable-zip/issues/04-vc-runtime-app-local.md:15: - [x] 记录**许可见证的不确定处**：VS 2026/14.51 专属的 REDIST 页面与 EULA 正文本轮未能取到（已知 VS 2017–…
    [RED] B 测量（比率/分数 / ）.scratch/portable-zip/issues/04-vc-runtime-app-local.md:41: …*许可见证的不确定处**（也写进 docs/build/portable.md）：VS 2026 / 14.51 专属的 REDIST 页面与 EULA
    [RED] B 测量（比率/分数 / ）docs/build/portable.md:93: * **许可见证的不确定处（如实记）**：VS 2026 / 14.51 专属的 REDIST 页面与 EULA 正文本轮没能取到
    [RED] D 未登记的长十六进制摘要 docs/build/portable.md:76:   df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c（12,570,832 字节），
    [RED] D 未登记的长十六进制摘要 docs/build/portable.md:156:     sha256（本机实测，2026-09-30）：854606b63a298ca54b2f0e2686f1c981d74bbfb4f9a787af2db20092ab5f89ad
    [SUMMARY] 扫描 540 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 3 处 / 结论标注 95 处 / D 文档面长十六进制 51 处（未登记 2）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）
    [RED] 判据不成立：5 处（见上）

**② 转绿**（登记 + 搬行之后）：

    [SUMMARY] 扫描 540 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 95 处 / D 文档面长十六进制 51 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）
    [OK] 判据成立：无未登记的名字、无测量、文档面没有未登记的摘要 / 外部来源字节数、tests+.scratch+src+assets 面上没有挂在见证语境旁的测量（E 的类别登记表那几条豁免由 verify_registry 与反证盯着）

**③ 登记承重**（反证：在进程内抽掉本轮新加的那 3 条登记 ⇒ 同样那 5 行立刻红并点名）：

    [去掉登记前] rc=0  [OK] 判据成立：…（同上）
    本轮新加的登记：DECLARED_MEASUREMENTS 1 条 + DECLARED_DOC_CATEGORIES 2 条
    [抽掉登记后] rc=1
    [RED] B 测量（比率/分数 / ）.scratch/portable-zip/issues/04-vc-runtime-app-local.md:15: - [x] 记录**许可见证的不确定处**：VS 2026/14.51 专属的 REDIST 页面与 EULA 正文本轮未能取到（已知 VS 2017–…
    [RED] B 测量（比率/分数 / ）.scratch/portable-zip/issues/04-vc-runtime-app-local.md:41: …*许可见证的不确定处**（也写进 docs/build/portable.md）：VS 2026 / 14.51 专属的 REDIST 页面与 EULA
    [RED] B 测量（比率/分数 / ）docs/build/portable.md:93: * **许可见证的不确定处（如实记）**：VS 2026 / 14.51 专属的 REDIST 页面与 EULA 正文本轮没能取到
    [RED] D 未登记的长十六进制摘要 docs/build/portable.md:75: …：官方 Windows embeddable 包（python.org），sha256 df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c
    [RED] D 未登记的长十六进制摘要 docs/build/portable.md:156:     zip 的 sha256（本机实测，2026-09-30）：854606b63a298ca54b2f0e2686f1c981d74bbfb4f9a787af2db20092ab5f89ad
    [SUMMARY] 扫描 540 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 3 处 / 结论标注 95 处 / D 文档面长十六进制 51 处（未登记 2）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）
    [RED] 判据不成立：5 处（见上）

    （反证脚本是一次性物：产物已被本票面消费，跑完即删，不进仓库。）

**④ 全量套件**（`<python> tests/run_all.py --mmdm build\mmdm.exe`，本修复之后）：

    Ran 1344 tests in 673.080s
    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 1344 个用例全部通过
    RC=0

**⑤ 本票面自己也要被扫到才算数**：它是**受版本控制**的文件时才进扫描面。`git add` 之后扫描面从 540 涨到 **541**、
判据仍然绿 —— 上面那条 `line="."` 的登记**真的在给这份票面兜底**，不是"还没入库所以看不见"：

    [SUMMARY] 扫描 541 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 95 处 / D 文档面长十六进制 51 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）
    [OK] 判据成立：无未登记的名字、无测量、文档面没有未登记的摘要 / 外部来源字节数、tests+.scratch+src+assets 面上没有挂在见证语境旁的测量（E 的类别登记表那几条豁免由 verify_registry 与反证盯着）

## 退役（用户裁决）

**判据本体 `tools/check_purged_summaries.py` 与它的闸门用例 `tests/test_56b_purged_summaries_guard.py` 已删除**
（用户：「它应该是清理第三方见证用的一次性检查，现在不需要了」）。本票面记录的 3+1 条登记随判据一起消失；
`docs/build/portable.md` 的两处「搬行」保留（可读性更好，且不再依赖任何登记）。

**退役前的最后一次运行**（判据在本树上的最终状态）：

    [SUMMARY] 扫描 541 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 95 处 / D 文档面长十六进制 51 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）
    [OK] 判据成立：无未登记的名字、无测量、文档面没有未登记的摘要 / 外部来源字节数、tests+.scratch+src+assets 面上没有挂在见证语境旁的测量（E 的类别登记表那几条豁免由 verify_registry 与反证盯着）
    RC=0

**名字清点**：那两份见证的名字在受版本控制的文件里只剩 `.scratch/**` 的历史票面与
`scripts/mmd_oracle_collect.py:80` 的运行期体积警告 —— 后者**故意不动**：改它 = 改采集器的字节身份 =
动入库 provenance 的 `collector_sha256`（另开票）。裁决与收尾记录见
`.scratch/verify-suite/issues/01-retire-the-purge-judge.md`。
