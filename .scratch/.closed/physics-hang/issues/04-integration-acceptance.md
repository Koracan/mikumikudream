# 04 集成验收（tech lead 自己跑，不外包）

Status: blocked
Type: task
Blocked by: 01, 02, 03

## 目标

1. 在 master 上按顺序合并 01（修复）与 02（判据）；冲突由**拥有那条分支的 agent** 解。
2. mise run build + mise run test（快档）绿；收尾时 mise run test --tier full，贴结果文件路径。
3. 独立复核（不看实现者的结论）：
   - 真资产 + bow.vmd：髪/ﾈｸﾀｲ 的位置今天恰好 0 —— 修后必须动，且稳态下垂；
   - MMD 采集（票 03）与修后的形状并排记下来，回答「方向对不对」；
   - 窗口探针与 CLI 在同一帧上同类结果（ADR-0017）；
   - 被记账字节（physics_probe / --synthetic / physics_selftest 的 sha256）逐条对账。
4. 清理工作树。


## Comments

### 2026-10-02 集成完成（tech lead 自己跑，不外包）

**合并（全在 master）**：`impl/hang-oracle` -> de77696（证据文档 8f2504b）；`impl/hang-fix` -> b779767（7d76542，
与实作者最后回报的 cb3f4c2 **内容逐字节相同**）；`impl/hang-guard` -> c7b0b67（判据 32434c3）+ d56b911（票 05
重新锚 test_74，fast-forward 上来）。最终 tip d56b911；另有 8abff59 记 ADR-0023 与 CONTEXT 那一条。

**集成检查**

| 检查 | 结果 |
|---|---|
| `mise run build` | 绿 |
| `mise run test`（快档，最终树） | **通过 1679 / 失败 0 / 出错 0 / 跳过 0 / 未判定 0****通过 1679 / 失败 0 / 出错 0 / 跳过 0 / 未判定 0**；`build/test-results/20261002T155853Z-fast-j8.txt`（未跑全量档 62 条） |
| `mise run test --tier full`（最终树） | **通过 1741 / 失败 0 / 出错 0 / 跳过 0 / 未判定 0**；`build/test-results/20261002T155141Z-full-j8.txt` |

**tech lead 的独立复核**（用自己的尺子 `.dsh/tmp/hang/ruler.py` 与自己的比较脚本，不用实现者的仪器）
真资产 `.dsh/tda/miku.pmx` + `.dsh/tmp/bow.vmd`，0..120 帧，`--profile stable --substeps 2` 对「物理关」：

| 量 | 修前 | 修后 | 真 MMD 采集（票 03） |
|---|---|---|---|
| 髪/ﾈｸﾀｲ（mode 2）跨臂世界位置最大差 | **0.000000**（逐位相同） | 髪 **2.908**（左髪８）、ﾈｸﾀｲ **1.651**（ﾈｸﾀｲ５）、しっぽ１３ 3.668 | 髪 2.963045@f8、ﾈｸﾀｲ 2.234917@f24、左髪９ 4.285472@f1 |
| f100 链节与正下方夹角 左髪３..８ | 53.8 / 46.4 / 42.6 / 26.8 / 8.8 / 13.4 | **55.4 / 42.1 / 12.6 / 5.1 / 0.7 / 3.9** | 55.32 / 42.61 / 12.61 / 5.14 / 0.70 / 3.91 |
| ﾈｸﾀｲ２..５ | 0.5 / 10.3 / 47.0 / 47.7 | **0.7 / 1.0 / 1.4 / 1.9** | 0.71 / 1.24 / 1.72 / 2.36 |
| （同一跑里旋转被物理改了） | 左髪４ 33.54 度、ﾈｸﾀｲ３ 51.59 度 | 同 | — |

- **判据的红 -> 绿**：`tests/test_76_physics_hang.py` 在**修前**二进制上 **8 通过 / 5 失败 / 0 跳过**
  （我用 `--allow-stale-binary` 指到当时的 master exe 跑出来的，红点：样机 90.000 度、真资产位置恰好 0.000000000、
  ﾈｸﾀｲ４/５ 46.997/47.743 度、髪远端 26.794 度）；在**修后** **13 通过 / 0 失败 / 0 跳过**。
- **逐位承诺**（修前 exe vs 修后 exe，逐字节）：`physics_probe --model .dsh/tda/miku.pmx --frames 240 --bones 0`、
  6 个 `--synthetic`、`physics_selftest` **全部相同**；`dump_bones` 物理关那一跑相同；mode-1 的物理开那一跑相同。
- **烘焙**：产物喂回求值器纯 FK 重放，与物理开的求值最坏差 **6.186e-06 单位 / 4.4e-2 度**（保真）；
  物理开 vs 物理关的世界姿态最坏差 **4.133 单位 / 54.87 度**（产物确实含物理）。
- **窗口 == 导出（ADR-0017）**：`test_65` 报 `GUI 6d4f7e2eeed4d411 == CLI(physics on, stable, 2)`。

**留档的参照二进制**（工作树清掉之前搬出来的）：
`.dsh/tmp/hang/bin/mmdm-pre-fix-9ea0933.exe` sha256 `e4d7fe7ba83d7dfd14b64e078cf23c4d0ad1031882a9e1e0acd3f43a00a3f914`；
`.dsh/tmp/hang/bin/mmdm-post-fix.exe` sha256 `e74df0404786aaf955cd90e22eaa5cd0d2059ace6ac8749d90fe5e77d7cd97de`。
复现红臂时注意：`run_all` 的陈旧守卫会**正确地**拒绝「不是当前构建图 target 的 exe」（记「未跑」，不是「通过」），
所以要用 `MMDM_EXE=<那份 exe>` 直接跑模块（票 05 的实作者与我都是这么复核的）。

**如实留着的尾巴**

1. **两个真相是有意的**：`PhysicsRunReport.bones`（physics_probe / eval_probe 的 writeback）与求值器输出在 mode-2 上
   有意不同（真资产最坏 2.908 单位 @左髪８ f0）；理由与代价写进 ADR-0023，不再当成漏修。
2. mode-2 的**通道 position 仍是 FK 位置**（一个谁都不该消费的值），现在由 `physics_position` 位明说；
   没有把它改写成「导出的世界位置」。
3. `tests/test_76` 真资产臂的 skip 口径是**整对**（缺模型或动作任一份即 skip，理由里带全部候选与取回命令）；
   显式指定却不在、或 sha256 不符 ⇒ 红。这是本票的取舍，接受。
4. 全量档的 `0 跳过` 是**本机**的读数（`.dsh` 资产在、Blender 5.2.1 + mmd_tools 在）。
