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
## Comments（2026-09-30 实现轮）

**分支** `impl/lamb-standard-motion`（工作树 `.dsh/wt/lamb`，从 master `eb7bf0e` 起）——
**实现提交** `e936009e1fec1d680b6cc5f3cd0948a7eaa4e5ca`（4 files changed, 739 insertions(+), 18 deletions(-)）：
`tools/dsh_root.py`（lamb 加成**第五类**资源：`SUB_LAMB` / `$MMDM_LAMB_DIR`；寻址顺序一个字没动）、
`tests/ground_truth.py`（**只在尾部追加** lamb 那一份：`require_lamb()` / `lamb_override()` / `lamb_candidates()` /
`_describe_lamb_candidates()` / `_lamb_missing_details()` + 5 个常量；miku 那一段与既有红/skip 判定**零改动**）、
`tests/test_50_lamb_witness.py`（新增 13 条）、`docs/agents/dsh-layout.md`（§0 表格 (b) 行 / §0.1 / §0.2 / §2）。

### 实测事实（本机 `.dsh/lamb/`，复核 tech lead 的数字 —— 三个变体都量了）

| 文件 | 字节 | sha256 | 结构事实 |
|---|---|---|---|
| `lamb-long.vmd`（**标准件**） | 1718144 | `90d012e94a8879c77bdc93c63a5dd4ab83f8325325e4666e9147c13a9832e0e2` | 骨 **15037** 帧键 / **219** 轨；形态 **2129** / **98**；**相机 0**；IK 0；末帧 **7191**；fps 30；模型名 `真田幸村没第二ver.1.`；**非规范插值块 15037/15037**；**非法名 0**；★ **缺「表示枠」段的计数（文件比规范短 4 字节）** ★ |
| `lamb足ボーン長い人用.vmd` | 1718144 | 同上（**逐字节相同** ⇒ 备用名） | 同上（下载包里的原名） |
| `lamb足ボーン短い人用.vmd`（**不是**标准件） | 1718255 | `98934aac5067f815e7b46cc5aaab36e846c4064e2ea6171cae969c6cb3ee36b9` | 骨 **15038** / 219；形态 2129 / 98；相机 0；IK 0；末帧 7191；非规范插值块 15038/15038；非法名 0；同样缺「表示枠」段计数 —— 与标准件**只差一条骨键（111 B）** |

★ 两个「非规范」不是一回事，用例里分开报 ★：
1. **（体积数字按政策移除）插值块**：这份动作**每一条**骨键的块都与规范形状不同（我们写侧那张规范形状被真实产物 `那份第三方动作见证` 的 （比率数字按政策移除） 校准过）
   ⇒ 读侧为每一条键保留原字节（`VmdBoneKey::raw_interpolation`）；曲线语义**读得对**（通道值落在同一批位置上），只是字节形状不同。
2. **文件级**：自阴影段之后少了一个 int32（表示枠段的计数）⇒ 严格的文件级读侧读不完它。产品自己的两句话（用例里各钉一条）：

    [FAIL] lamb-long.vmd: read_vmd_file (the file ends inside a 32 bit field (offset 1718144, 4 bytes needed, 0 left))
            —— mmdm_io_selftest.exe <out> .dsh/lamb/lamb-long.vmd
    [FAIL] motion_delete_key: motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit
            gives 1718148 bytes against the source file's 1718144, and the first difference is at byte 103.
            —— 多出的 4 字节正是缺掉的那个段计数

### 判据（每条都有会失败的路）

**(a) 缺席模拟**（票 28 的换机器招：`tests/` + `tools/dsh_root.py` 拷成仓库外的一棵仓库形状的树，`$MMDM_LAMB_FILE`
指向不存在的路径）⇒ **子进程 rc=1 / FAILED (errors=1)**。原始输出（候选表 8 条逐条标了存在/不存在；
祖先链那几条路径与上面的形状相同，为可读性用 `…` 省去重复的绝对路径）：

    ### rc = 1
    setUpClass (test_50_lamb_witness.TheLambMotionIsReadTest) ... ERROR
    ======================================================================
    ERROR: setUpClass (test_50_lamb_witness.TheLambMotionIsReadTest)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "C:\Users\korac\AppData\Local\Temp\t50-evidence-i60j73tx\tests\test_50_lamb_witness.py", line 444, in setUpClass
        cls.motion = gt.require_lamb()
                     ~~~~~~~~~~~~~~~^^
      File "C:\Users\korac\AppData\Local\Temp\t50-evidence-i60j73tx\tests\ground_truth.py", line 501, in require_lamb
        raise RequiredAssetMissing(
    ground_truth.RequiredAssetMissing: $MMDM_LAMB_FILE（显式指定文件）=C:\Users\korac\AppData\Local\Temp\t50-evidence-i60j73tx\no-such-lamb.vmd 显式指向的这个文件不存在（显式指定却不在 = 环境坏了，不是「没有标准动作」；而且显式指定**不回落到猜测**）。
      找过的候选（按查找顺序）：$MMDM_LAMB_FILE（显式指定文件） -> C:\Users\korac\AppData\Local\Temp\t50-evidence-i60j73tx\no-such-lamb.vmd(不存在); <anchor>/.dsh/lamb/lamb-long.vmd（anchor=C:\Users\korac\AppData\Local\Temp\t50-evidence-i60j73tx） -> ...\t50-evidence-i60j73tx\.dsh\lamb\lamb-long.vmd(不存在); 祖先 C:\Users\korac\AppData\Local\Temp 下的 .dsh/lamb/lamb-long.vmd -> ...(不存在); 祖先 C:\Users\korac\AppData\Local 下的 ...(不存在); 祖先 C:\Users\korac\AppData 下的 ...(不存在); 祖先 C:\Users\korac 下的 ...(不存在); 祖先 C:\Users 下的 ...(不存在); 祖先 C:\ 下的 ...(不存在)；主检出那条候选不可用（git rev-parse --show-toplevel --git-common-dir rc=128（fatal: not a git repository））
      为什么它不在仓库里：它是**第三方动作**（分发条件**不允许再配布**）——所以它只能本机放一份（.dsh/ 已被 .gitignore 覆盖，git check-ignore 认得它）。
      怎么补：去 https://bowlroll.net/file/30717 下载（★ **密码在视频简介**里：https://www.nicovideo.jp/watch/sm22498017 ★），最终路径 = <repo>/.dsh/lamb/lamb-long.vmd（也可用 $MMDM_LAMB_FILE 指文件、$MMDM_LAMB_DIR 指目录显式覆盖）。下载包里那一份若叫 lamb足ボーン長い人用.vmd，它与标准件**逐字节相同**（本机实测同一个 sha256），改名或复制过来即可。
      为什么不像别的资产那样 skip：标准动作**只有这一份**用例（用户 2026-09-29 的决定：lamb 是标准动作的样板）；静默跳过会让「动作读得进来、驱动得上、折叠得对」这一整类覆盖变成 0，而 [SKIP-CENSUS] 看起来只是「少跑了一条」。

    Ran 0 tests in 0.111s
    FAILED (errors=1)

**反证 ①**：把 `require_lamb()` 降级成 `raise unittest.SkipTest(...)`（只改拷贝出来的那棵树里的那份）⇒ 同一个缺席模拟变成
`rc = 0` / `OK (skipped=1)` —— 用例里那三条（`rc != 0` / `FAILED (` / 不许 `OK (skipped`）就是这条判据的失败路径。

**(b) 在场 ⇒ 真读它**（本机 `.dsh/lamb/lamb-long.vmd`，真跑、不 skip）：

    [t50] lamb = D:\Koracan\source\cpp\mikumikudream\.dsh\lamb\lamb-long.vmd
    [t50] 记录数（我们的读取器）：骨 15037 帧键 / 219 轨、形态 2129 帧键 / 98 轨、相机 0、IK 0、末帧 7191、fps 30、target='真田幸村没第二ver.1.'
    [t50] 段（独立字节走查）：有记录的 ['bone', 'morph']；声明为空的 ['camera', 'light', 'self_shadow']；★ 缺的段计数 ['ik'] ★；非规范插值块 15037；非法名字段 0；末尾余 0 字节
    [t50] 短骨变体 lamb足ボーン短い人用.vmd：1718255 字节、骨 15038 帧键 / 形态 2129、相机 0、缺的段计数 ['ik']、非规范插值块 15038、非法名 0
    Ran 13 tests in 3.911s
    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 13 个用例全部通过

**反证 ②**（sha256 记账的会失败的路）：把 `lamb足ボーン短い人用.vmd` 的副本当标准件喂进去
（`$MMDM_LAMB_FILE=<副本>`）⇒ **6 条当场红**，各自的理由是「字节数 1718255 != 1718144」「sha256 对不上」
「bone_keyframe_count 15038 != 15037」「非规范插值块 15038 != 15037」「文件级读侧的 offset 变成了 1718255」等。

### 既有守卫：**期望文本零改动**（旧 → 新 = 无）

`test_02_dsh_root.py` 22/22、`test_02_discipline_docs.py` 15/15、`test_ground_truth_location.py` 11/11、
`test_02_vendor_verify.py` 12/12、`test_29_tda_miku_full_character.py` 12/12 —— 全绿、skip 0，**一条既有判据/期望文本都没改**
（`docs/agents/dsh-layout.md` 里那句「现在**目前只有 miku**」是**文档**、按票面要求改成了 miku + lamb；没有任何用例钉那句话）。

### 窄跑（本轮只跑了窄的；全量由 tech lead 跑）

    cd .dsh/wt/lamb
    MMDM_EXE=<主检出>/build/mmdm.exe MMDM_IO_SELFTEST=<主检出>/build/mmdm_io_selftest.exe \
      <python> tests/run_all.py --pattern test_50_lamb_witness.py --mmdm <主检出>/build/mmdm.exe --allow-stale-binary

（工作树里没有 `build/`：陈旧守卫会退化成保守判定 ⇒ 对「用主检出那一份 exe」的窄跑要 `--allow-stale-binary`，它会打 WARN。
产物落在工作树的 `build/test-tmp/t50/`，全是 (a) 一次性物。）

### 没做到 / 边界（说清，不留盲区）

1. **备用名没做成第二个候选**：本票的落点只有 `lamb-long.vmd` 一条。下载包里那份若叫 `lamb足ボーン長い人用.vmd`
   （与标准件逐字节相同），红的话里点名了这件事并给了两条出路（改名/复制，或用 `$MMDM_LAMB_FILE` 显式指）。
   要「自动接受备用名」得动候选表顺序，是另一票。
2. 短骨变体那一条在**本机没有**它时只打印一句 `[INFO]`（不 skip、不红）：它是**另一个变体**，不是判产品所需的那一份；
   在本机时是硬判据（字节/sha/键数/同构）。
3. 第三方 Read me（`.dsh/lamb/Read me.txt`）的内容**没有**进任何受版本控制的文件（按纪律）；红的话里只留一句结论
   （「第三方动作，分发条件不允许再配布」）。
4. 全量回归（`Ran N tests / [SKIP-CENSUS]`）不在本轮 —— 由 tech lead 跑。
5. 这份动作**只被读**（inspect / 文件级读侧），没有被用来驱动任何模型：lamb 是 219 轨、15037 键、7191 帧的整段编舞，
   本票要的是「标准动作**读得进来**」这条覆盖；把它接到 miku 或样机上做端到端驱动是下一票的事（而且需要一个骨名对得上的模型）。

### 补做（tech lead 裁决 2026-09-30）① 派生纪律进 §0.1；② 骨名交集量出来

#### ① 文档（本轮改动，`docs/agents/dsh-layout.md` +18 行）

* §0.1 新增两条（原文见文档）：★ **派生纪律** ★ —— 从 lamb（以及任何「再配布不可」的 (b) 资产）**派生**的动作/切片
  **同样不可入库**；依据只写成一句结论「该包随附的 `Read me` 声明**再配布不可**」（改変自由 ≠ 可配布），
  ★ 不抄正文、不抄条款措辞 ★；派生物只能留在 `.dsh/` 下或按 §1「摘要化后删」。
* §0.2/§0.1 之后新增 ★ **lamb 的定位** ★（下面那一段的结论）。§2 库存点名 `.dsh/lamb/` 三份：标准件一个路径、
  备用名（逐字节相同）、短骨变体（不是标准件）。

#### ② 实测：lamb 的 219 条骨轨 vs miku（`Tda式ミク・アペンド`，206 骨）的骨名

**交集 = 83 / 219**（= 全身标准人形那一段；逐条）：

    センター, グルーブ, 下半身, 上半身, 上半身2, 首, 頭, 右肩P, 右肩, 右肩C, 右腕, 右腕捩, 右腕捩1, 右腕捩2, 右腕捩3, 右ひじ, 右手捩, 右手捩1, 右手捩2, 右手捩3, 右手首, 右親指０, 右親指１, 右親指２, 右人指１, 右人指２, 右人指３, 右中指１, 右中指２, 右中指３, 右薬指１, 右薬指２, 右薬指３, 右小指１, 右小指２, 右小指３, 左肩P, 左肩, 左肩C, 左腕, 左腕捩, 左腕捩1, 左腕捩2, 左腕捩3, 左ひじ, 左手捩, 左手捩1, 左手捩2, 左手捩3, 左手首, 左親指０, 左親指１, 左親指２, 左人指１, 左人指２, 左人指３, 左中指１, 左中指２, 左中指３, 左薬指１, 左薬指２, 左薬指３, 左小指１, 左小指２, 左小指３, 腰, 腰キャンセル右, 右足, 右ひざ, 右足首, 右つま先, 右足ＩＫ, 右つま先ＩＫ, 腰キャンセル左, 左足, 左ひざ, 左足首, 左つま先, 左足ＩＫ, 左つま先ＩＫ, 両目, 右目, 左目

**缺 = 136 / 219**（lamb 要驱动 miku 时 miku 没有的轨）：

    右腕捩軸, 左腕捩軸, 揺れ速度, 揺れ速度x100, 揺れ幅1, 揺れ速度x-200, 揺れ幅2, 揺れ, 頭上, 頭下, 右槍, 右袴, 左槍, 左袴, 六文銭, 腰布_0_0, 腰布_0_1, 腰布_0_2, 腰布_0_3, 腰布_0_4, 腰布_0_5, 腰布_0_6, 腰布_0_8, 腰布_0_9, 腰布_1_0, 腰布_1_1, 腰布_1_2, 腰布_1_3, 腰布_1_4, 腰布_1_5, 腰布_1_6, 腰布_1_8, 腰布_1_9, 腰布_2_0, 腰布_2_1, 腰布_2_2, 腰布_2_3, 腰布_2_4, 腰布_2_5, 腰布_2_6, 腰布_2_8, 腰布_2_9, 腰布_3_0, 腰布_3_1, 腰布_3_2, 腰布_3_3, 腰布_3_4, 腰布_3_5, 腰布_3_6, 腰布_3_8, 腰布_3_9, 腰布_4_0, 腰布_4_1, 腰布_4_2, 腰布_4_3, 腰布_4_4, 腰布_4_5, 腰布_4_6, 腰布_4_8, 腰布_4_9, 腰布_5_0, 腰布_5_1, 腰布_5_2, 腰布_5_3, 腰布_5_4, 腰布_5_5, 腰布_5_6, 腰布_5_8, 腰布_5_9, 前草摺１, 前草摺２, 前草摺３, 目, 目右, 右まぶた, 右上まぶた, 右下まぶた, 右目頭, 右目尻, 目左, 左まぶた, 左上まぶた, 左下まぶた, 左目頭, 左目尻, 右頬, 左頬, 鼻先, 上唇, 上歯, 下あご, 口右, 口左, 下唇, 下歯, 舌, 舌先, あご先, 後ろ髪１, 後ろ髪２, 後ろ髪３, 後ろ髪４, 後ろ髪５, 後ろ髪６, 後ろ髪IK, 左髪の毛１, 右髪の毛１, 髪の毛後ろ, 涙右, 涙左, 汗右, 汗左, 左鉢巻１, 左鉢巻２, 左鉢巻３, 左鉢巻４, 左鉢巻５, 左鉢巻６, 左鉢巻７, 左鉢巻８, 左鉢巻９, 左鉢巻１０, 左鉢巻, 左鉢巻IK, 右鉢巻１, 右鉢巻２, 右鉢巻３, 右鉢巻４, 右鉢巻５, 右鉢巻６, 右鉢巻７, 右鉢巻８, 右鉢巻９, 右鉢巻１０, 右鉢巻, 右鉢巻IK

**miku 有而 lamb 一条都不驱动的（123 条，分类）**：`全ての親 / 操作中心 / 右足IK親 / 左足IK親`、
TDA 的 D 骨与足先（`右足D / 右ひざD / 右足首D / 右足先EX` 及其左）、`右胸１・２ / 左胸１・２`、
`アホ毛１・２ / 右もみあげ１・２ / 左もみあげ１・２ / 前髪１〜３（＋_２） / 右髪１〜９・ＩＫ / 左髪１〜９・ＩＫ`、
`右ひじ補助 / +右ひじ補助 / 左ひじ補助 / +左ひじ補助 / 右ダミー / 左ダミー / 手先・指先（８＋８）`、
`腕ベルトＡ_１・２ / 腕ベルトＢ_１〜３ / ﾈｸﾀｲ１〜６・ＩＫ / 腰パーツ親 / しっぽ１〜１３・ＩＫ / 右ｽｶｰﾄ前 / 左ｽｶｰﾄ前`、
`右腰羽１〜４ / 左腰羽１〜４ / 右腰ベルト１〜６・ＩＫ / 左腰ベルト１〜６・ＩＫ / メガネ / 舌１〜３ / 右目戻 / 左目戻`。

**morph：交集 22 / 98**（命中那 22 条：`下, 困る, まばたき, 笑い, ウィンク右, じと目, びっくり, 瞳小, あ, い, う, え, お, にこり, にやり, ω, にっこり, ∧, ▲, 口角上げ, 口角下げ, 照れ`）。

**`target_model_name` = `真田幸村没第二ver.1.`** —— 该文件自己写着这条动作是**为另一个骨架录的**
（不是 miku 的骨架）。读侧把它如实报出来（原始告警，在 miku 身上跑 `inspect --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd`）：

    [vmd.bone_tracks_not_in_model] 136 of 219 bone tracks name a bone that this model instance does not have; those tracks are kept (evaluation is name indexed) but they cannot affect this instance
    [vmd.morph_tracks_not_in_model] 76 morph tracks name a morph that this model instance does not have
    [vmd.target_model_name_mismatch] the motion was recorded for model '真田幸村没第二ver.1.' but this instance is 'Tda式ミク・アペンド'; tracks are matched by bone and morph name only

★ **结论句（已写进 §0.1）** ★：lamb 的定位是「**动作文件级的标准件**」（读 / 曲线 / 折叠 / 写回的文件级与键级事实），
**不是**「能驱动 miku 的动作」——「lamb + miku 就能端到端跑」是错的读法；要端到端驱动它，得有一个骨名与
**真田幸村**那套骨架对得上的模型（那是另一票，且需要另一个模型资产）。

#### ③ `--allow-stale-binary` 的理由（tech lead 要求写明）

本支**没有碰 `src/**`** ⇒ 主检出那份 exe 与工作树的源码等价，用它可以；这条开关的正常含义是「我在跑一个可能过期的
二进制」，★ 只要分支碰了 `src/**` 就必须先在本树构建、不许用这个开关 ★（这条已写进上面的窄跑小节）。