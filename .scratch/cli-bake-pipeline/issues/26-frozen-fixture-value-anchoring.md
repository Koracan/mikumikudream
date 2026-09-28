# 26: 历史负例的字节锚：从「等于生成器输出」改成「按值锚定」（冻结值唯一活副本在 manifest）

**Status:** done
**分支:** `fix-frozen-fixtures`（worktree `.dsh/wt/frozen`）
**实现提交:** `3aa98b3`（本票文件本身另有一个记账提交）

## 现象（票 24 的直接后果）

票 24 把相机键 24 字节插值块的**组内字节序**改成 `(x1, x2, y1, y2)`（写侧修正，已进集成 `2a62c1e`）之后，
`tests/test_02_fixtures.py::test_committed_assets_match_the_current_code` 立刻变红：它断言
「`assets/fixtures/**` 里**提交的字节** == **当前代码**生成出来的字节」，而样机里有 10 份含相机段。

逐字节核对（第一轮证据，在被取代的那版用例上跑的）：**10 份**每份只差 **32 字节**，**全部**落在相机
24 字节块内 —— `14 14 6b 6b` -> `14 6b 14 6b`（默认/线性）、距离通道 `0c 2c 58 64` -> `0c 58 2c 64`；
PMX 一个字节没变，`manifest.json` 只差 sha256。这 10 份 = **9 份历史负例**（7 份老样机 +
`ik-toggle-on/off.vmd`）+ `camera-only.vmd`。

## 分类：(b) 类 —— **前提本身不再成立**

不是「数字过期」，而是判据的**前提**被推翻了：

* 「提交的样机 == 当前生成器的输出」只在**写侧未变**时成立。写侧一修（票 24），**历史产物**就再也
  生成不出来 —— 那 9 份的字节是**当时真正喂给 MMD 的字节**（sha256 被 manifest 与已入库的真值
  `provenance.json` 钉着）。
* 因此**不能靠重造来凑绿**：重造会断掉「真值 ↔ 它当时消费的输入」这条链；而「相机段的**内容**是否
  也参与决定 MMD 的读取行为」至今**没有定论**（plan §21.5：`ikoff-goodcam` 实验已取消）。
* 正确处置：锚从「生成器输出」换成**冻结常量**，漂移照抓（改 1 字节就红），只是不再以生成器输出为锚。

（对照 (a) 类「数字过期」：那种情况下重新生成 + 更新记账就对了；这里重新生成 = 毁掉证据。）

## 设计：冻结值只有一份活副本

```
src/fixtures/fixtures_operator.cpp          kFrozenAnchors[]       <- 唯一写死的地方（名字 + 冻结 sha256）
                                            frozen_anchors_match() <- 申报 pollution 与锚必须一一对应，少一边拒绝写 manifest
        | 生成器写
        v
assets/fixtures/manifest.json               pollution: {note, frozen_sha256}   <- 唯一活副本
        | 用例读
        v
tests/test_02_fixtures.py                   frozen_fixture_registry()
tests/test_fixture_channel_discipline.py    frozen_registry()（名字集合 KNOWN_VIOLATIONS 写死在这里）
```

* manifest 条目里的 `sha256` 是**另一个东西**：**本次生成器运行**产出的字节摘要（manifest 的 `note`
  写明了）。对这 9 份它**本来就不等于**提交字节 —— 那正是「生成器再也重现不了它们」的可核查记录；
  **提交字节的锚是 `pollution.frozen_sha256`**。
* 测试里**不再写死任何 fixture 的哈希**：`NEW_FIXTURES` 只留名字，值只有 manifest 一份。
  （票 25 的 `camera-only.vmd` 就是「测试里另抄一份 sha256」飘掉的样本。）
* 生成器在「本次生成 != 冻结值」时打 `[WARN]` 并**同时打印两个值**，例：
  `[WARN] single-body-drop.vmd: 本次生成的字节与冻结值不同（登记 2b453164…，本次 6b3b8222…）—— 已记账的历史负例（票 26）按值锚定、不重造`
  （否则「生成器输出 != 提交字节」会被人当成缺陷去追）。

## `camera-only.vmd`：这 1 份**要**再生（它不是历史负例）

| | 那 9 份历史负例 | `camera-only.vmd` |
|---|---|---|
| 是否被 MMD 消费过 | 是（真值就是它们采出来的） | **否** |
| 有没有真值钉 sha256 | 有（`assets/oracle/**/provenance.json`） | **没有** |
| 处置 | 冻结、按值锚定、不重造 | **重新生成**成写侧现在的正确字节 |

「没被消费过」的 grep 证据（实测；`assets/oracle` 在 worktree 里跑，`.dsh/ground` 在主工作树根上跑）：

```
$ grep -rn "camera-only" assets/oracle/                                     -> 0 命中
$ find .dsh/ground -name 'camera-only*'                                     -> 0 命中
$ grep -rn "camera" .dsh/ground/collect2/*/mmd_oracle_collect.config.json    -> 0 命中
$ grep -rln "camera-only" .dsh/ground/                                       -> 1 命中，但只是
    .dsh/ground/collect/README.md:399 的一句正文（「要覆盖相机段的实验，就另存一份 camera-only 的 VMD」）——
    不是任何采集的输入，也不被任何 oracle / provenance 引用
```

=> 再生**不使任何已入库证据失效**；反过来，留着旧字节序等于给下一次 oracle 采集
（`docs/mmd-oracle-refresh.md` 说 `camera-only.vmd` 就是那一步要用的合法相机动作）一份 MMD 不认的相机段。
sha256：`5d7d9827…` -> `d74d8833…`（差 32 字节，全在相机 24 字节块内）。那 9 份历史负例**一个字节未动**。

## 顺带钉住的一条：`-nocam` 两份与采集现场逐字节相同

`ik-toggle-on-nocam.vmd` / `ik-toggle-off-nocam.vmd` **不在**冻结名单里（生成器能逐字节重现它们，
所以「提交 == 生成器输出」会自动绿），但真值「腿动 / 腿不动」之所以能**直接**套到仓库样机上，靠的是
「仓库样机 == 采集时那份文件」这条**字节同一性**：

```
assets/fixtures/ik-toggle-on-nocam.vmd   ==  .dsh/ground/collect2/ikon-nocam/ikon-nocam.vmd     996e163e…（386 B）
assets/fixtures/ik-toggle-off-nocam.vmd  ==  .dsh/ground/collect2/ikoff-nocam/ikoff-nocam.vmd   aabae791…（386 B）
```

一旦有人改了生成器（例如 IK 段的形状）又顺手重新生成，这两份就会漂移，而 `pollution`（只登记历史
负例）**抓不到** —— 那时「真值还适用」就是假的了。所以新增两条用例：

* `test_nocam_fixtures_are_byte_identical_to_the_files_the_ground_truth_consumed`（采集现场不在本机时
  **skip** 并打印缺哪个文件 —— 不静默通过）；
* `test_the_ground_identity_check_catches_one_flipped_byte`（★ 反证：把副本改 1 字节 ⇒ 判据必须红）。

## 验收（实测）

| 状态 | 命令 | 结果 |
|---|---|---|
| 改前红（票 24 之后、本票之前） | `python tests\test_02_fixtures.py` | 红：`append-chain.vmd` 的 `14 14 6b 6b != 14 6b 14 6b` |
| 改后绿 | `cmd /c tools\test.bat` | **Ran 435 tests, OK**（构建 + 全量） |
| 反证 1 冻结样机改 1 字节 | `single-body-drop.vmd` 偏移 20 | 红：`'2b453164…' != '40765ddb…'`（test_02 与 discipline 的冻结断言各一条） |
| 反证 2 未冻结样机改 1 字节 | `camera-only.vmd` 偏移 20 | 红：`assets/fixtures 与当前代码生成的不一致: camera-only.vmd`（+ discipline 的 manifest 记账红） |
| 反证 3 manifest 冻结值改 1 位 | `pollution.frozen_sha256` 末位 | 红：`'2b453164…f3' != '2b453164…f2'`（登记值红） |

三个反证都是改完当场跑、`git checkout` / 备份还原；还原后两条模块复跑全绿（19/19、15/15）。
全量里的用例数：静态 `def test_` 436 个，实际收集 435 个（`tests/test_run_all_stale_guard.py` 里的
`test_trivial_runs` 是写在**字符串常量**里的模板，不是本仓库的用例）。

## 边界与未证项

* **MMD 能不能加载我们写的相机段**：仍未在真实 MMD 里复测（票 24 留的同一条未证项）。本票只保证
  「我们写的 24 字节块组内字节序符合 mmd_tools 的打包口径 + 真实 MMD 导出的默认块」。
* 采集现场（`.dsh/ground/`）在仓库外：换机器那条字节同一性用例会 skip（不会假绿）。
* 本票**没有**重造那 9 份历史负例（这正是本票的结论），也**没有**改 `assets/oracle/**` 的真值。

## Comments

**分支** `fix-frozen-fixtures`（worktree `.dsh/wt/frozen`）；**实现提交** `3aa98b3`。

### 被否掉的两条设计（第一轮草稿，已删）

1. **跨测试模块 import 拿 `FROZEN_SHA256`**：`tests/test_02_fixtures.py` 里 `import test_fixture_channel_discipline`
   取那份哈希字典 —— 既是**第二份活副本**（改了字节要改两处），在 `python -m unittest` 的路径下还会直接
   `ModuleNotFoundError`。=> 只保留名字集合（discipline 那份），值一律从 manifest 读。
2. **`assertEqual(manifest[rel]["sha256"], 提交字节的实际 sha256)`**：方向反了 —— 该字段的含义是
   「**本次运行产出的字节**」，对冻结的 9 份**本来就不等于**提交字节。留着它要么红，要么诱导人覆写该
   字段（= 悄悄毁掉「生成器再也重现不了它们」这条记录）。=> 冻结那 9 份比 `pollution.frozen_sha256`；
   「生成字节 == manifest 的 `sha256`」只在**生成的**那份 manifest 上比
   （`test_manifest_matches_the_files_it_describes`）。

### 第一轮证据（在被取代的那版用例上跑的，仍作参考）

* 423d15f4 实测：10 份与生成器不一致、每份差 32 字节、全在相机 24 字节块内；PMX 全同；manifest 只差
  sha256；它那版 `Ran 34 tests / OK`（含上面两条 `-nocam` 用例）。
* 它没跑的两条反证（冻结样机改 1 字节 / 未冻结样机改 1 字节）与第三条（manifest 冻结值改 1 位）由本
  票补跑，见上表。

### 与 plan 的偏离

无。plan §21.4 第 8 条（样机通道纪律）与 §21.5 的取舍（「要不要重造这批样机」）由 tech lead 裁决为
**只登记、不重造**，本票按此执行。
