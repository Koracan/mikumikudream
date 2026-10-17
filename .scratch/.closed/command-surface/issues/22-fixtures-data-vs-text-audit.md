# 22: src/fixtures 的数据与文本审计，并把接口文本改英文

**类：** A（硬要求：产物字节逐位不变）
**档位：** 必须做（最容易误伤的一块）
**来源：** spec 的「语言」与 Further Notes 的三分法。

**What to build:** src/fixtures 里有 634 个含中日韩字符的字面量，但这一块混着两种东西：一种是我们自己写的诊断与报告行（该改英文），另一种是会写进产物字节的名字——fixture 的模型名、骨名、材质名、形态名，例如 全ての親 地面 落下物 材質 単体落下 テスト押上 壊れた剛体。后者不是我们的文本，它是 MMD 语义里的名字（全ての親 就是 MMD 的根骨名），改它就是改产物字节，会连带 assets/fixtures 的清单 sha256 与 oracle 的 provenance 全要重锚。本票先把两者逐条分清，再把文本那一类改成英文。

**Blocked by:** None (can start immediately)

**Status:** accepted（2026-10-04 合入 master）

- [ ] 634 个字面量逐条归类完（文本 / 数据），数据类每一条都进票 23 的 allowlist 并写一句理由（它是什么、为什么不能翻）
- [ ] 核心判据：改完之后，同一 exe 加同一输入产出的 fixture 字节逐位不变（这是本票的验收中心，比「英文对不对」重要）
- [ ] 文本类改成英文，判据里比对的期望文本同步；数据类的名字一个字符都不动
- [ ] assets/fixtures 的 manifest 里的 sha256 一条都不需要重锚；oracle 的 provenance 也不需要
- [ ] 反证：故意把根骨名翻成 root，fixture 产物的字节必须变，上一条必须红（证明这条判据真的在看着数据）
- [ ] 反证：故意留一条中文诊断不改，票 23 的整树判据必须红

## 边界

**归本票：** src/fixtures 下的字符串字面量、assets/fixtures 与 assets/oracle 的记账（只读核对，不重锚）、tests 里比对 fixture 诊断文本的期望。

**不碰：** 任何写进产物字节的名字（那是本票要保护的对象）；fixture 的形状与内容；票 23 的判据实现（本票只向它登记 allowlist 条目）。
## Comments（2026-10-05，票 22 落地；分支 `t22-fixtures-data-vs-text-audit`）

### 1. 三分法的实测计数（本票最重要的读数之一）

初始 **667** 条（票面写的 634 是技术负责人量的旧数；以本票自己那条可复查命令为准）。
命令（本票自带的扫描器，先剥注释再扫字面量，标 best-effort）：

```
python .dsh/scan_cjk.py src/fixtures >/dev/null   # => TOTAL 667
```

| 类 | 条数 | 落点 |
|---|---|---|
| **界面文本** | **0** | src/fixtures 不产界面文本（没有窗口控件文案；菜单/面板/状态栏是票 13 与票 20 的活儿） |
| **接口文本** | **24** | 只进 `result.log` 的诊断行 |
| **数据** | **643** | 会写进 `assets/fixtures/**` 产物字节的名字与散文 |

改完之后再量一次：**643**（恰好少了那 24 条接口文本，其余一条没动）。
按文件：`fixture_specs.cpp` 575 → 560，`fixtures_operator.cpp` 92 → 83，`probe.cpp` **0**（只有中文注释）。

### 2. 改动清单（改了多少条）

| 文件 | 改的条数 | 改了什么 |
|---|---|---|
| `src/fixtures/fixture_specs.cpp` | 15 条字面量 / 3 个函数 | `channel_discipline_problem()`（3）、`vmd_class_problem()`（9） |
| `src/fixtures/fixtures_operator.cpp` | 9 条字面量 / 4 处 | `frozen_anchors_match()` 的对账消息（3）、纪律告警的记账后缀（2）、冻结值漂移告警（3）、`冻结值登记表:` 前缀（1） |
| `tests/test_fixture_channel_discipline.py` | 2 处期望文本 | 判据里比对 fixture 诊断文本的那两行 |

合计 **24 条接口文本 + 2 处判据期望**。**期望值、退出码、产物字节、数量一格都没动。**

### 3. 核心判据：产物字节逐位不变（验收中心）

```
./build/mmdm.exe generate_fixtures --output-dir .dsh/fx_before   # 基线 exe（master）
./build/mmdm.exe generate_fixtures --output-dir .dsh/fx_after    # 改完的 exe
cd .dsh/fx_after && find . -type f | sed 's|\./||' | sort | xargs sha256sum > ../fx_after.sha256
diff ../fx_before.sha256 ../fx_after.sha256
```

原始输出：

```
RC=0
=== BYTE COMPARISON (before vs after) ===
IDENTICAL: all 56 fixture files byte-for-byte unchanged
files: 56
```

**56 份产物（49 份 fixture + 5 份畸变样本 + `manifest.json` + `README.md`）逐位相同。**
`git status assets/` = 0 行 ⇒ manifest 的 sha256 一条都没重锚。

### 4. 反证

**反证 ①（做了：改坏 ⇒ 红并点名 ⇒ 改回 ⇒ 绿）：** 把根骨名 `全ての親` 翻成 `root`
（16 处 `make_bone("全ての親", "root", ...)`）。

- 产物字节**必须变** ⇒ 实测 **56 份里 27 份变了**（含 README.md / manifest.json / 全部 PMX）。
- 判据**必须红并点名** ⇒

```
FAIL: test_committed_assets_match_the_current_code (__main__.FixtureGenerationTest.test_committed_assets_match_the_current_code)
  File "…\tests\test_02_fixtures.py", line 329, in test_committed_assets_match_the_current_code
    self.assertEqual(committed_bytes, read_bytes(os.path.join(self.out_a, rel)),
AssertionError: b'…te 2943 (soft_bodies[0].pin_vertex): needs 2 b…' != b'…te 2935 (soft_bodies[0].pin_vertex): needs 2 b…'
  : assets/fixtures 与当前代码生成的不一致: README.md
Ran 1 test in 0.305s
FAILED (failures=1)
```

- 改回 ⇒ 绿，且字节回到本票的干净态：

```
Ran 1 test in 0.305s
OK
RESTORED BYTES == clean ticket-22 bytes (56/56 identical)
```

**反证 ②（做不了，依赖票 23 落地）：** 「故意留一条中文诊断不改 ⇒ 票 23 的整树判据必须红」——
票 23 的判据**尚未实现**，本票**没有去实现它**。等票 23 落地后，拿本票第 5 节的登记当 allowlist，
再故意留一条中文接口文本，那条判据必须红。**现在无法验证，登记为待办。**

### 5. 数据类登记（643 条 ⇒ 票 23 的 allowlist 条目）

**为什么这一类一个字都不能翻**：它们全部写进 `assets/fixtures/**` 的产物字节
（PMX/VMD 二进制 + `manifest.json` + `README.md`）。改一个字符就是改产物字节，
连带 `assets/fixtures` 的清单 sha256 与 `assets/oracle/**/provenance.json` 全要重锚 ——
而本票的硬要求是**一条都不许重锚**。

| # | 类别 | 条数 / 互异文本 | 位置 | 它是什么 / 为什么不能翻 |
|---|---|---|---|---|
| D1 | 骨名 | 79 / 44 | `fixture_specs.cpp:526-2589` | PMX 骨名 + VMD 骨轨名。`全ての親` 是 **MMD 的根骨名**、`左足ＩＫ`/`左ひざ` 是真实 MMD 模型的骨名 —— MMD 按**原名**匹配骨，VMD 里写的是这些串的 CP932 前缀。翻成英文 ⇒ 一根骨都驱动不起来，且字节变。 |
| D2 | PMX 名字段 | 71 / 43 | `fixture_specs.cpp:318-2631` | 模型名（`単体落下`/`単関節振り子`/`垂れ鎖`…）、表示枠名（`表情`）、付与标记名、关节型名（`ヒンジ`/`スプリング`/`フリップ`/`インパルス`/`スライダー`/`コーンツイスト`/`P2Pジョイント`）。全在 PMX 的名字字段里，是产物字节。 |
| D3 | 材质名 | 16 / 1 | `fixture_specs.cpp:531-2594` | `材質0` —— PMX 材质段的名字字段。 |
| D4 | 刚体 / 关节名 | 7 / 7 | `fixture_specs.cpp:2185-2198` | `薄板`/`貫通球`/`角減衰`/`線減衰`/`合法高`/`摩擦零`/`巨質量` —— 这七个刚体是**判据按名字点名**的对象。 |
| D5 | VMD 轨名 | 9 / 4 | `fixture_specs.cpp:832-2421` | VMD 的模型名字段与骨轨名（`Tda式ミク`、`左足ＩＫ`），以及一条 notes 片段。 |
| D6 | 形态名 / 记账常量 | 2 / 2 | `fixture_specs.cpp:338,385` | `テスト押上` 是形态名（PMX 形态段 + VMD 形态轨共用）；另一条是 `kLegacyCameraViolation` 的续行，进 `manifest.json` 的 `pollution.note`。 |
| D7 | 畸变样机的 PMX 名 / comment | 6 / 6 | `fixtures_operator.cpp:178-210` | `不正剛体参照`（模型名）、`壊れた剛体の宿主`/`全ての親`（骨名）、`材質`（材质名）、`壊れた剛体`（刚体名）、`model_comment`。**这是畸形样机 `bad-bone-ref.pmx` 的字节本体** —— 它必须能被读侧按名字认出「刚体指向不存在的骨骼」。 |
| D8 | 畸变样机的 purpose | 5 / 5 | `fixtures_operator.cpp:169-293` | 5 份畸形样本的用途说明 ⇒ 写进 `manifest.json` 的 `malformed[].purpose`。 |
| D9 | README / 纪律散文 | 67 / 67 | `fixtures_operator.cpp:116-588` | `readme_md()` 与 `discipline_md()` 生成的整篇 `assets/fixtures/README.md`（含纪律表格与冻结值清单）。判据 `test_readme_documents_the_discipline_and_the_known_violations` **逐字断言其中 7 个中文片段**。 |
| D10 | `blocked_by_camera_text` / 帧计数 | 5 / 5 | `fixtures_operator.cpp:129,674` 等 | `；`、` 段 `、`（相机段之后没有别的段）`、`N 帧 [...]` —— 进 README 的「被相机段挡住的段」列。 |
| D11 | `Fixture::purpose` / `notes` 散文 | 376 / 373 | `fixture_specs.cpp:352-2579` | 每份 fixture 的用途与坑位说明。**同时**进 PMX 的 `comment` 字段（`m.model_comment = "用途：" + f.purpose`）、`manifest.json` 的 `purpose`/`notes`，以及 `README.md` 的清单表。 |

**D1–D7 的全部互异名字（78 个，脚本从源码生成，供票 23 的 allowlist 用）：**

```
P2Pジョイント SDEF肘 Tda式ミク にっこり アンカー インパルス カメラ コーンツイスト ジョイント
スプリング スライダー センター テスト押上 ヒンジ ピン ピン留め鎖 フリップ ブロック ボール リンク
上半身 下游あり 下游なし 不正剛体参照 付与チェーン 付与親 付与鍵 先端 全ての親 内容豊富 剛体あり
剛体なし 動作元 単体落下 単関節振り子 合法高 回転付与子 地面 垂れ鎖 壊れた剛体 壊れた剛体の宿主 対照
左つま先 左ひざ 左ひじ 左手首 左脚ＩＫ 左腕 左足 左足首 左足ＩＫ 巨質量 振子90 摩擦零 支点 材質 材質0
物理後変形 物理親あり 物理親なし 用途： 移動付与 移動付与子 移動付与子1 移動付与子2 線減衰 腕元 落下物
薄板 衝突対A 衝突対B 表情 角減衰 貫通球 軟体 軟体21 退化夾取
```

（D8–D11 是散文，按上表的「位置」列定位到函数即可 —— 它们各自是一个完整的 purpose / notes /
README 段，不是可以逐词枚举的短名字。）

### 6. assets 的只读核对（不重锚）

- `assets/fixtures`：`git status assets/` = **0 行** ⇒ manifest 的 49 条 sha256 一条都没动。
- `assets/oracle`：17 份 `provenance.json`；脚本扫出 21 处引用了 fixture 的 sha256，
  **逐条与 manifest 的 sha 和磁盘上的字节三方核对，0 处不符** ⇒ **provenance 一条都不需要重锚。**

### 7. 快档 / 全量档

```
mise run test --no-build        # 快档
mise run test --tier full       # 全量档（另建便携版）
```

原始输出：

```
[RESULT] 通过 1865，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 424 条
[FILE] …\build\test-results\20261005T024225Z-fast-j8.txt

[RESULT] 通过 2289，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 0 条；异配置 0 条
[FILE] …\build\test-results\20261005T031000Z-full-j8.txt
[FILE] …\build\test-results\20261005T031000Z-full-j8.jsonl
```

用例数仍是 **1865（快档）/ 2289（全量档）**，**0 跳过**。

### 8. 登记但不修（不在本票射程内）

1. **`assets/fixtures/README.md` 是一篇中文文档，却被判据逐字断言中文片段。**
   `test_fixture_channel_discipline.py:469-473` 断言 `模型动作与相机动作`、`分成两个文件` 等 7 个片段。
   它既是产物字节（本票不能碰），又是判据比对的期望文本（票 14 的活儿）。**两边要一起定**，本票原样保留并登记。
2. **`tests/test_fixture_channel_discipline.py:99-186` 的 `channel_problems()` 是一份 Python 复刻的纪律检查**，
   它的 problems 文本仍是中文。它是**判据自己的**诊断文本（票 14），不是产品接口文本
   （产品那份已在本票改英文），所以本票不动它。
3. **`docs/` 里没有引用本票改掉的任何一行**：`docs/adr/0007` 补记二引的是
   `tests/test_29_silent_flags.py` 的 `REFUSAL_HEAD`、`src/gui/timeline.cpp:959-965`、
   `src/cli/main.cpp` 的 rc 约定，都在别的模块。**本票没有制造新的文档漂移。**

**2026-10-04（技术负责人，验收）：** 票 22 已合入 master（分支 `t22-fixtures-data-vs-text-audit`，commit `79fce6e`，合并 `4c28c9a`）。自己重跑过的：

| 我自己量的 | 结果 |
|---|---|
| 相对 master 改了哪些文件 | 4 个（两个 `src/fixtures/*.cpp`、一个判据、票面本身） |
| `git diff --stat master -- assets/` | **空**（没有重锚任何 sha256 / provenance） |
| `python -m unittest tests.test_02_fixtures` | `Ran 19 tests in 2.920s` / `OK` |
| **验收中心那条判据单独跑**：`tests.test_02_fixtures.FixtureGenerationTest.test_committed_assets_match_the_current_code` | `ok`（它把刚生成的树与 `assets/fixtures` 逐文件比；`assets/` 相对 master 逐位未变 ⇒ 产物字节未变） |
| 合入后的快档 | `[RUN] tier=fast … cases=1865 pass=1865 fail=0 error=0 skip=0 unknown=0`（`20261005T032325Z-fast-j8.txt`） |

**票面那个数按实测改判**：票面写的 634 已过时，实测 **667**（667 − 24 = 643 条数据）。票 23 收拢 allowlist 时**按 667/643 这组数**，别按 634。

**它登记、我确认保留的两条跨票摩擦（不是本票的活儿）：**
1. `assets/fixtures/README.md` 是**中文文档**，而 `tests/test_fixture_channel_discipline.py:469-473` 逐字钉着它 7 个中文片段 —— 它**同时**是产物字节（本票不能碰）与判据期望（票 14 的地盘）。**裁定：那 7 个中文片段是期望值，不许翻**（它们描述的是那份中文文档的既有内容）；票 14 只翻那条断言的**消息**。票 23 的整树判据只扫 `src/` 的字面量，**不覆盖** `assets/` 里的文档 —— 票 23 的说明里要写清这一点。
2. `tests/test_fixture_channel_discipline.py` 里的 `channel_problems()`（判据自带的 Python 复刻）文本仍是中文 ⇒ 票 14 的范围。

**反证 ② 待办**：票面第二条反证（"故意留一条中文接口文本 ⇒ 票 23 必须红"）依赖票 23 落地，它**没有**越界去实现票 23 —— 处置正确；票 23 落地后回来补做这一条。

**过程事故**：它在一次 `--tier full` 构建中途改了源码、污染了那一次运行，自己 kill + 还原 + 重跑，并如实登记，被污染的那次结果没有计入。**处置正确**（污染的读数不许当读数）。
