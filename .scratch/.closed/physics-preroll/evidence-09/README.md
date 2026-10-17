# 标记骨跨帧状态观测的证据包（票 09）

这里是「PMX 一根带 `0x1000`（物理後変形 / deform_after_physics）的骨，在物理那一步看到的是哪一帧的姿态」
那次观测**可复核**的那一面。叙述、判据、否证表、边界在 `../research-09-marker-bone.md`（同目录入库，
含生成器 `../make_marker_fixtures.py`、runner `../run_09_marker_bone.py`、读数器 `../analyze_09_marker.py`）。

## 文件

| 文件 | 是什么 |
|---|---|
| `oracle-marker-m2-rot.jsonl` | **决定性的那一跑**：`marker-m2.pmx`（`Marker` 带 0x1000 且是 mode 2 动态刚体的 host）+ 逐帧稠密键的动作。61 帧 x 3 骨 = 183 行 |
| `oracle-marker-nobody.jsonl` | 对照 1：`marker-nobody.pmx`，`Marker` 保留 0x1000 但**不挂刚体**（刚体挂到普通骨 `Physics` 上）。同一份动作。61 帧 x 4 骨 |
| `oracle-marker-m1f.jsonl` | mode 1 的那一跑：`marker-m1.pmx`（`Marker` 带 0x1000 + mode 1 刚体） |
| `oracle-t08-dense-flag0.jsonl` | **通道的正面对照**：票 08 自己的用例（`assets/fixtures/single-body-drop.pmx` + `evidence/dense-flag0.vmd`），用票 08 的驱动跑我的私有副本。被键的 `落下物` 取到键写的 `x = 3.000000` |
| `*.provenance.json` | 采集器自己写的 provenance（含在跑的那份采集器的 sha256、输出目录、MMD 版本） |

每一行是 `{"frame": n, "bone": "名字", "idx": i, "m": [16 个数]}`：`m` 是骨**世界矩阵**（行主序，
与 `dump_bones` 同布局）。平移是 `m[3], m[7], m[11]`；绕 +Z 的转角可以从 `m[0], m[1]` 取 `atan2` 得到。

四份 `.jsonl` 的 sha256（报告的 §1 引用的是同一批）：

    55d8adaabc900b2d40ce19d35ebeb4052dcd6ae1c99af96150951f3219021bbe  oracle-marker-m2-rot.jsonl
    5b305b8af8441a9249512a9be36b9277beaf51724826a0fecb6d24d664c3926a  oracle-marker-nobody.jsonl
    890e313ea116376ec88f87cf93176ad2e3e64a03470d4a1993d9fb7f8c2a5254  oracle-marker-m1f.jsonl
    b2c776cd16ae2b6b3de0c7d98a1511d0f330f35aeba2483332681f9fba69f503  oracle-t08-dense-flag0.jsonl

## 语料里被观测到的东西（一句话）

`marker-m2-rot` 里 `Marker` 的世界矩阵 **61 帧逐位相同**、等于它的静止姿态 `T=(0, 0.8000, 0)`、旋转为单位四元数，
而同一跑里**不带 0x1000、不挂刚体**的 `Control`（被同一份动作键成常数 X=5.0 + 同一段旋转斜坡）**完全跟随**
（膝点精确落在 f=20/21 与 f=40/41）；`marker-nobody` 里同一根 0x1000 骨在**不挂刚体**时也完全跟随。

## 与票 08 那份证据包的关系（独立佐证）

票 08 的 `../evidence/README.md` 早就在**另一条路径**上记下了同一族现象：
「**MMD 覆盖物理骨上的键**（10 次物理开运行，`落下物` 一次都没有取到键写的姿态；物理关的 `K-C` 恰好是键写的姿态）」，
以及「**帧 0 是历史量**」（同一条输入同一次复位跑三次，帧 0 就跨 16.7 单位）。
本票的 mode 1 / mode 2 读数与这两条一致；本票新加的是 0x1000 标志 + 两个对照（不带标志的对照骨、
同一根 0x1000 骨不挂刚体的对照），以及由此得到的「**满幅冻结**」而不是「一帧滞后」这个形状。

## 环境

私有副本 `C:\Users\korac\Blender\MikuMikuDance-t09`，`MikuMikuDance_CHS.exe`，MMDBridge 1.2.4，
采集器 `scripts/mmd_oracle_collect.py`（sha256 `e44febc0fd941ff22ca87dfc728b21131e5657c94750a5452b72596cebbfe5c2`，
与装机副本逐字节相同）。一次一跑一个全新 MMD 进程；动作从模型之后载入；导出走 MMD 自己的「渲染到 AVI 文件」。
