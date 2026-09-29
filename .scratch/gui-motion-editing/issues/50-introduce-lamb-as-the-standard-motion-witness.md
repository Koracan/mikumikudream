# 50: 引入标准动作 **lamb**（`.dsh/lamb/lamb-long.vmd`）—— 与 miku 同规矩：缺失 ⇒ **红** + 下载与密码指引

**Status:** proposed（**排在票 47 之后**：两者都要动 `tests/ground_truth.py` 的定位面，先让 47 落地再改，避免同文件撞车）

**决定人**：用户（2026-09-29）。**用途**：与 miku 配对 —— miku = **完整人物模型**的标准用例，lamb = **标准动作**的用例。

## 事实与来源

* 落点：`.dsh/lamb/lamb-long.vmd`（在 `.dsh/` 下 ⇒ **不入库**，属 **(b) 第三方、不能入库**；见 `docs/agents/dsh-layout.md`）；
* 缺失时的提示必须**同时**给出两条：
  * 下载：★ `https://bowlroll.net/file/30717` ★；
  * **密码在视频简介**：★ `https://www.nicovideo.jp/watch/sm22498017` ★；
* ★ **缺失 ⇒ 红，不许 skip** ★（与 `.dsh/tda/miku.pmx` 同档：这是"**判产品所需**"的资源，不是"交叉验证参照源"）；
* 消息还必须带：**找过的全部候选路径（按查找顺序、标存在/不存在）** + **为什么它不 skip**（照 `ground_truth.py` 的 miku 样板），
  以及**显式覆盖** `$MMDM_LAMB_DIR` / `$MMDM_LAMB_FILE`（照 `$MMDM_TDA_DIR`/`$MMDM_TDA_MIKU` 的形状）。

## 实现要点

1. ★ **一处实现** ★：`require_lamb()` 与 `require_miku()` 放在**同一个模块**（`tests/ground_truth.py`），共用**同一个**寻址助手
   （票 47 正在引入的 `tools/dsh_root.py` / 其候选顺序：**覆盖 → 主检出 `.dsh/` → anchor → 祖先**）⇒ 规矩只此一处；
2. **`RequiredAssetMissing` 的形状照抄 miku**（`AssertionError` 子类 ⇒ 是一条**失败**，不被 `[SKIP-CENSUS]` 当"少跑了一条"）；
3. **文档同步**：`docs/agents/dsh-layout.md` 的 §0.1「判产品所需」那一档从"**目前只有 miku**"改成"**miku + lamb**"；`assets/README`/`docs/` 若有资产清单也补一行；
4. ★ **给它一条会失败的判据** ★：新增用例（`tests/test_50_lamb_witness.py`）——
   * (a) **缺席模拟**（照票 28 的换机器招：把 `tests/` 拷到仓库外、且 `$MMDM_LAMB_FILE` 指向不存在）⇒ 必须**红**，且消息里**两条 URL 都在**、候选表齐全（贴原始输出）；
   * (b) **在场**（本机 `.dsh/lamb/lamb-long.vmd`）⇒ 真跑：用我们的读取器读它并**报出结构事实**（记录数 / 段数 / 相机段有无 / 是否有非规范块 / 非法名），**sha256 记账**；
   * * 若本机暂时没有这个文件 ⇒ (b) **红**且消息点名路径与两条 URL（**这就是预期行为**，不是 skip）★。

## 边界

拥有：`tests/ground_truth.py`（**在 47 的改动之上**追加，不许回退 47）、新增 `tests/test_50_lamb_witness.py`、`docs/agents/dsh-layout.md` 那一档、票面。
不许碰：`src/**`、`assets/**`、`docs/adr/**`、`tests/run_all.py`、`tests/ground_truth.py` 里**既有**的红/skip 判定（只许**新增** lamb 那一份）、别人的票面。**不要 merge/push。**