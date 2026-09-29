# 46: 让 `test_03_inspect` / `test_03_motion` 别再依赖 (c)（仓里**唯一**真正依赖 `.dsh/ground` 的地方）

**Status:** ★ **被取代（2026-09-29，用户方向）** ★ —— hutao/tok 是**历史遗留**，方向是**替代掉再删**（不是改成响亮 skip）；本票的裁决与理由**留作史料**，替代方案见票 47 之外的 t47 评估轮结论（`impl/legacy-asset-replacement`）。

## 事实（`impl/audit-vendor-missing` 的缺失模拟审计）

* 缺 `.dsh/ground`（**(c)**）⇒ `tests/test_03_inspect.py` **红**（`AssertionError: 真值样本缺失: …hutao.pmx`，`[SKIP-CENSUS] 0 条`）、
  `tests/test_03_motion.py` **红**（`AssertionError: 真值样本缺失` + `[FAIL] cannot read model …hutao.pmx: file not found`）；
* 其余所有依赖面都是 (b)（vendor/Qt ⇒ **响亮 skip**）⇒ ★ **这两个文件是全仓唯一让"干净克隆"变红的地方** ★；
* 它们用的 `hutao.pmx` / `tok.vmd` 依 **ADR-0005 不可入库** ⇒ 没法靠"入库"解决。

## 裁决

**把这两个文件并进真值现场那套"响亮 skip"契约**（`tests/ground_truth.py` 的定位 + 原因里点名**确切路径**与**获取说明**，并进 `[SKIP-CENSUS]`）：

* 理由一：**性质是"交叉验证用的见证"**，不是"协议要求必须判的用例" —— 后者（`.dsh/tda/miku.pmx`）**按用户明令保持红、不许 skip**（样板 `ground_truth.py:346-347`）；
* 理由二：**"不许藏住回归"已经由响声达成**（原因 + 全部候选 + 取回说明 + census 逐条打印），而变红只会训练人忽略红（与 `.dsh/vendor`/Qt 同一形状）；
* 理由三：**产品自身的判据不许依赖见证**（`docs/agents/dsh-layout.md` §0.1 的衍生规矩）—— PMX 读取器本身另有入库样机的用例（`test_02_fixtures` 等）在库内真跑 ⇒ 见证缺席时跳过交叉核对是诚实的；
* ★ **代价要写清楚** ★：干净克隆上这两块"少判了"，`[SKIP-CENSUS]` 会**响亮**列出来 ⇒ 谁在没放 hutao/tok 的机器上跑，**看得见**自己少判了什么。

## 判据

* 模拟缺席（票 28 的换机器招：拷到仓库外）⇒ **skip 且 reason 含"缺哪个文件 + 全部候选路径 + 获取说明"**，`[SKIP-CENSUS]` 计数 = 应有的条数（贴原始输出）；
* 放回去 ⇒ 两文件**全绿、skip 0**（18 / 23 条）；
* 反证：把 reason 里的取回说明删掉 ⇒ 文档纪律守卫（`AGENTS.md`②）**必须红**；
* **不许**放宽任何断言（`test_03_*` 的判据一条都不许动）。