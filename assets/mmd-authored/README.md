# 我们自己 MMD 手工产出的见证（`assets/mmd-authored/`）

这个目录放的是**我们自己**在**真实 MikuMikuDance v9.32 x64** 里手工导出的相机动作 ——
**不是第三方资产**，所以按 ADR-0005 第 11 行的裁决（"不入库"针对的是第三方模型 / 第三方作者的动作 /
从它们派生的真值）**可以进仓库**。入库的**主理由**是：仓里早就有人**指着**它们当见证，
而文件本身不在库里 ⇒ 那是一处**悬空引用**：

* `src/io/vmd_file.cpp:60` —— 相机插值块的组内字节序 `(x1,x2,y1,y2)` 的**实证**就是这份产物
  （5 键 × 6 组全是 `14 6b 14 6b`，sha256 `63d71f84…` 写在那条注释里）；
* `src/io/vmd_file.cpp:261` —— 定长模型名字段的**残串**行为（`"カメラ・照明" + 0x00 + "on Data"`）就是它的 20 字节；
* `src/io/selftest/io_selftest.cpp:536-539` —— 两份的相机段字节被抄成自检里的黄金字节；
* `src/core/scene.h:417`、`src/io/vmd_reader.cpp:276,612` —— 相机键**在文件里乱序**（`0,15,7,26,30`）这件事；
* `src/eval/camera.h:51` —— 真实 MMD 相机产物的 `distance` **全是负数**。

> ★ **为什么不在 `assets/fixtures/`** ★（票 48 实现轮实测）：那个目录是**生成物目录** ——
> `tests/test_02_fixtures.py::test_committed_assets_match_the_current_code` 断言
> `assets/fixtures` 的**文件集合**与刚跑出来的 `mmdm generate_fixtures` 输出**恰好相等**，
> 且每个非冻结文件**逐字节相等**；`manifest.json` / `README.md` 也是生成器写的
> （`src/fixtures/fixtures_operator.cpp:847`）。所以一份**手工**文件放进那里会让那条判据变红，
> 而为了把见证放进某个目录去**放宽判据**是本末倒置 ⇒ 另开这个**非生成**目录。
> （判据一个字都没动：`git diff tests/test_02_fixtures.py` 为空。）

## 记账（作者 / 日期 / 工具与版本 / sha256 / 结构）

| 文件 | 字节 | sha256 | 作者（执行人） | 日期（导出时间，= 采集现场 mtime） | 工具与版本 | 相机键（文件里的顺序） |
|---|---|---|---|---|---|---|
| `cam-authored.vmd` | **416** | `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063` | Koracan（用户自己在 MMD 界面里导出） | 2026-09-28 11:49 (+08:00) | MikuMikuDance v9.32 x64（= 仓里采集记录里的那一份 MMD） | 5 键：**0, 15, 7, 26, 30**（不升序） |
| `cam-authored-2.vmd` | **233** | `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55` | 同上 | 2026-09-28 11:57 (+08:00) | 同上 | 2 键：0, 20 |

采集现场（仓库外）：`.dsh/ground/collect2/{cam-authored.vmd,cam-authored-2.vmd}`。
入库是**逐字节复制**（`cmp` 无声）：入库副本与采集现场那份（`.dsh/ground/collect2/`）**逐字节相同**，上面的 sha256 是**两边各算一次**都得到同一个值。

★ 入库时**没有**给它们加任何 `ingest` 记账块（对照票 28 的 provenance）—— 这两份文件是**自足的字节**，
它们的「来历」写在**本 README**（作者 / 日期 / 工具与版本 / sha256 / 逐段核；见上面的表）。

> **★ 数字要在使用点重新量 ★** t47 评估报告 §5-⑤ 把这两份写成"各 416 B"——**只有第一份是**；
> 第二份是 **233 B**（票 24 的实现轮早就记对了：`.scratch/gui-motion-editing/issues/24-camera-rewrite-through-file-level-read.md:71-72`）。
> 本次入库在**使用点**重新量了一遍：`stat` + `sha256sum` 的原始输出在下面「逐段核」里。

## ★ 逐段核：为什么它**可以**入库（用我们自己的读取器）★

入库的**唯一依据**是"这两份里**只有相机段 + 灯光段 + 自阴影段**，没有任何模型动作内容、
也没有任何第三方内容"。判据由**我们自己的读取器**给出（`mmdm camera_dump`，走 `src/io` 的文件级读入）：

    $ mmdm camera_dump --motion .dsh/ground/collect2/cam-authored.vmd \
          --output /tmp/cam-authored.dump.jsonl --format json --rewrite /tmp/cam-authored.rewrite.vmd
    [INFO] camera motion '.dsh/ground/collect2/cam-authored.vmd' parsed in 1.8 ms | 5 camera keyframes (frames: 0 15 7 26 30)
    [INFO] wrote 31 frames to /tmp/cam-authored.dump.jsonl as json (5622 bytes)
    [INFO] rewrote 5 camera keyframes to /tmp/cam-authored.rewrite.vmd (read at the file level; only the camera
    section was rewritten, the model name field and the **1 light / 1 self shadow / 0 IK / 0 bone / 0 morph** key(s)
    were handed through byte for byte; the 24 byte interpolation blocks are carried through)
    [OK] camera_dump (31 frames, 5 keys)        # rc=0

    $ mmdm camera_dump --motion .dsh/ground/collect2/cam-authored-2.vmd \
          --output /tmp/cam-authored-2.dump.jsonl --format json --rewrite /tmp/cam-authored-2.rewrite.vmd
    [INFO] camera motion '.../cam-authored-2.vmd' parsed in 0.3 ms | 2 camera keyframes (frames: 0 20)
    [INFO] rewrote 2 camera keyframes to /tmp/cam-authored-2.rewrite.vmd (… **1 light / 1 self shadow / 0 IK / 0 bone / 0 morph** …)
    [OK] camera_dump (21 frames, 2 keys)        # rc=0

**这两条输出的每一段都要读成证据**：

* `0 bone / 0 morph / 0 IK` ⇒ 文件里**根本没有骨名 / 形态名 / IK 名**（那三段是 0 条记录）⇒
  既没有第三方模型的动作，也没有任何第三方作者的骨名；
* `1 light / 1 self shadow` = MMD 导出相机动作时**自己写的**两条默认记录（不是模型内容）；
* 模型名字段 = `83 4a 83 81 83 89 81 45 8f c6 96 be 00 6f 6e 20 44 61 74 61`（CP932 的
  `"カメラ・照明"` + `0x00` + `"on Data"`，共 20 字节）—— 是"相机・照明"这种**场景名**的残串，
  **不是任何模型的名字**；
* `--rewrite` 产物与源文件**逐字节相同**（`cmp` 无声、rc=0）⇒ 读→写没有丢段、也没有多段。

**这条路有会失败的一侧**（不是"读得出来就算过"）：`camera_dump` 的 `--rewrite` 对**带骨 / 形态 / IK 键**
的输入是**点名拒绝**（`an MMD camera action is camera-only`），所以"能 rc=0 地读完并原样写回"
本身就证明了三段（bone/morph/IK）是空的。仓库里的守门用例
（`tests/test_48_ingest_witnesses.py`）把这一侧做成了**反证**：给一份副本**接上**一条骨段 ⇒
那条用例必须红（读→写不再恒等 / 段计数不再为 0）。

## 消费方与"换机器"

* 本目录**不依赖** `.dsh/`：`tests/test_48_ingest_witnesses.py` 读的就是这里的字节，
  换机器（把 `tests/` + `assets/` 拷到仓库外）照样绿、0 skip；
* 原始消费者（`tests/test_04c_camera.py` / `test_24_camera_interp_byte_order.py` / `test_34_session_camera.py` /
  `test_23_vmd_key_order.py` / `test_36_session_honesty.py` / `test_32_motion_edit.py` / `test_17_undo.py`）
  **仍然**通过 `ground_truth.require("collect2", "cam-authored.vmd")` 读**采集现场**那份 ——
  把它们的读取路径改到本目录是**另一个动作**（t47 报告 §5-⑤ 的"落地后能删"那一步），
  不在票 48 的边界内（票面给 `tests/**` 的是"新增用例 + 计数钉子"）。★ 清场之前必须先做那一步 ★：
  否则删掉 `.dsh/ground/collect2/cam-authored*.vmd` 之后，那些用例会因为"现场在而文件缺"而**红**。
