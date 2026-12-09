# 我们自己手工产出的 MMD 相机动作（`assets/mmd-authored/`）

## 目的

让「我们自己的真实 MMD 相机动作」这句话有**字节可读**的载体：这两份 `.vmd` 是**我们自己**在真实
MikuMikuDance 界面里手工导出的**相机**动作，**不是第三方资产** ⇒ 按可以进仓库。
仓里的注释与用例指着它们当见证（相机插值块的组内字节序、定长模型名字段的残串、相机键在文件里
乱序、`distance` 为负等）。

## 怎么用

* 把它们当**见证字节**（不是可再生的产物）对待：改一个字节就等于换掉见证。
* 判「这两份只含相机段」用**我们自己的读取器**：
  `mmdm camera_dump --motion <file> --output <jsonl> --rewrite <out.vmd>` ⇒ 必须 rc=0、自报
  `1 light / 1 self shadow / 0 IK / 0 bone / 0 morph`、且 `--rewrite` 产物与源**逐字节相同**。
  它带失败的一侧：对**带骨段**的动作**点名拒绝**（`an MMD camera action holds nothing but camera keys`）。
* 守门与消费者：`tests/modules/test_48_ingest_witnesses.py`（本目录的门槛，只读仓库内的字节）；
  `tests/modules/test_{04c,17,23,24,32,34,36}*.py` 读的也是**库内**这一份。

## 记账（作者 / 日期 / 工具与版本 / 字节 / sha256）

| 文件 | 字节 | sha256 | 作者 | 日期 | 工具与版本 |
|---|---|---|---|---|---|
| `cam-authored.vmd` | **416** | `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063` | Koracan | 2026-09-28 | MikuMikuDance v9.32 x64 |
| `cam-authored-2.vmd` | **233** | `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55` | Koracan | 2026-09-28 | MikuMikuDance v9.32 x64 |

这五列（作者 / 日期 / 工具与版本 / 字节 / sha256）是**仓库里探索不出来**的那一部分，所以留在这里；
`tests/modules/test_48_ingest_witnesses.py` 每次跑都拿它们与盘上的字节互核（字节数、sha256 都能自己复算）。

**别把手工产物搬进 `assets/fixtures/`**：那是已提交样机的目录，`tests/modules/test_04_fixtures.py`
把盘上每一份 pmx 读到最后字节 —— 手工产物进去要么被当成样机，要么让这条读法变红，这正是本目录单独存在的理由。
