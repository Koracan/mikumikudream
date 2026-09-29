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
1. **64 字节插值块**：这份动作**每一条**骨键的块都与规范形状不同（我们写侧那张规范形状被真实产物 `tok.vmd` 的 146/2028 校准过）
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