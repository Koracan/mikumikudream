# 29: 完整人物模型 = **必需但不可提交**的资产（缺了**红**，不许 skip）

**What to build:** 把用户 2026-09-28 的决定落成**机制**：以后所有需要完整人物模型的测试都用
TDA 式ミク・アペンド（.dsh/tda/miku.pmx）为用例；她**不进 git**（法律原因），
但**禁止 skip** —— 不在本机就**报红**，并要求测试者去 https://bowlroll.net/file/4576 下载。

**Status:** done（tech lead 直接落地：这是政策 + 定位器，不是普通实现票）

**Blocked by:** None

## 为什么要单开一类（与仓库原有的跳过契约**故意不同**）

docs/agents/test-disciplines.md 那条「跳过必须打印原因/全部路径/取回命令」说的是
**现场或参考源整体不在本机**（干净克隆的合法状态）。这一条不一样：

* 她是「需要完整人物模型的测试」的**唯一**用例；静默跳过 = 这一整类覆盖变成 0，
  而 [SKIP-CENSUS] 只会显示「少跑了一条」—— 看起来还是绿的。
* 她**不可提交**是法律原因，不是「懒得放」：条款 **Prohibitions #1**
  「不得再分发未处理的原始模型」（Redistributing the unprocessed original model is forbidden）。
  .dsh/ 已被 .gitignore 覆盖，有一条护栏钉着这件事。

## 落地

* tests/ground_truth.py：新增第三类资产的定位器 RequiredAssetMissing(AssertionError)
  （**不是** SkipTest）+ require_miku() / miku_path() / miku_candidates()；
  $MMDM_TDA_MIKU（文件）/ $MMDM_TDA_DIR（目录）显式覆盖**权威且不回落**
  （指错了 ⇒ 红，绝不偷偷用祖先里那份）。
* tests/test_29_tda_miku_full_character.py（12 条，**没有一条 skip**）：
  * TheModelIsRequiredNotSkippedTest：类型学（AssertionError 而非 SkipTest）、显式指定却不在一律红、
    红的话里必须带下载地址与全部候选、**她必须被 git 忽略**（含旁边的贴图）。
  * TheFullCharacterModelLoadsTest：setUpClass 直接 require_miku()（缺 ⇒ 整类 ERROR，话里带地址），
    然后钉身份、206 骨、IK 链、蒙皮顶点、以及拿一份**既有 fixture 动作**驱动她。
* docs/agents/test-disciplines.md：新增「第三类」一节，写明这条路**没有 skip**。

## 她的资产事实（我们读侧实测，写下来给后面的人）

| 项 | 值 |
|---|---|
| 名字 / 版本 | Tda式ミク・アペンド / PMX 2.0，1799172 字节 |
| 顶点 / 面索引 | 25164 / 100233；材质 17；贴图 13 |
| 骨 / 形态 | 206 / 70 |
| 刚体 / 关节 | 90 / 69 |
| IK 链 | **10 条**：右足ＩＫ/左足ＩＫ = 40 次迭代（angle_limit 2，links 2），两个脚尖 IK = 3 次（links 1），另有 5/5/5/10/10/10 六条（着衣/胸/ネクタイ 等） |
| 变形层 | 基准骨 layer 0；左足D/左ひざD layer 1，用**付与**（append_parent=基准骨, ratio=1）跟着基准骨走 ⇒ **IK 的链节是基准骨**，D 骨只是跟随 |

最后一行是这次做测试才看清的结构：**只动 D 骨 = 我们把 IK 链节读错了**，所以
test_an_existing_fixture_motion_drives_her 要求「基准骨与 D 骨**都**动」，并且右腿/中心骨一个都不许动。

## 验收（原始输出）

    $ python -m unittest tests.test_29_tda_miku_full_character -v
    Ran 12 tests in 1.345s
    OK

反证四处（先红 → 还原 → 绿，全部逐字节还原）：

| 反证 | 改成什么 | 结果 |
|---|---|---|
| A | RequiredAssetMissing(AssertionError) 改成 (unittest.SkipTest) | FAILED (failures=1)，点名主钉「不许是 SkipTest」 |
| B | .gitignore 里那条 .dsh 改名（= 她不再被挡住） | FAILED，点名「必须被 git 忽略…提交它 = 违反许可」 |
| C | ★干净克隆★ $MMDM_TDA_MIKU 指一个不存在的文件 | FAILED (errors=1)，**是 ERROR 不是 skip**，话里带 https://bowlroll.net/file/4576 |
| D | miku_path 去掉「显式指定权威」那三行 ⇒ 会回落 | FAILED，点名「必须返回 None（不回落）」 |

**C 就是用户要的那条**：模型不在 ⇒ 红 + 下载地址，而且**没有 skip 这条路**。

## 披露

* 身份常量（206 骨 / 25164 顶点 / 70 形态 / 90 刚体 / 69 关节 / 17 材质 / 13 贴图 / 10 条 IK 链）
  钉的是**这份资产的字节事实**：换一份 miku.pmx（或别的版本）会在这里红 —— 那是**要的**，
  测试者必须知道自己手上不是这份用例。
* 这一条**故意**让干净克隆从「绿但少跑」变成「红」，所以它**必须**配一个诚实的红：
  红的话里带下载地址、全部候选、法律原因、以及怎么补。
* 她的 90 个刚体在没有 --profile 时**不推进**（physics_not_advanced 会打出来）——
  有用例钉着这是「被说出来的」，不是静默的。
