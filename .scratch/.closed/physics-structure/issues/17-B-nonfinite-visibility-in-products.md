# T17 [B] 非有限值与「拒绝的理由」的可见性：JSON 打印器把非有限值洗成 0 + 探针发散支丢 warnings

**类：** B（会改 JSON 产物在「非有限值真的到达打印器」这一族输入上的字节；正常输入预计一个字节都不变）。
**档位：** 登记不做（第三轮之后）　**来源：** T14 的判官复核（2026-10-03）在验收判据时量到的两条。

## 症状与证据

**A. `json::number` 把非有限值印成 `0`**（`src/io/json_writer.cpp:114-121`）。
后果：对任何 JSON 产物来说「扫描产物里有没有 `nan`/`inf`」这条判据**恒真、没有分辨力** —— 一件非有限的事被
写成一个看起来正常的 0，读的人没有任何办法分辨它。T14 实测的痕迹：同一份 NaN 动作，干净那一跑的
`--ground-truth` 是 1084 字节，红臂那一跑 723 字节（数被压短），而两跑里字面 `nan` 一个都没有。
T14 因此把判据改落在结构化判（解析 VMD 浮点逐一 `isfinite`）+ 拒绝产出 + 同二进制差分上；
T14 修好的那两道门只保证 **bake 的产物**不会带着非有限值出门，**打印器本身**还是会把到达它的非有限值洗成 0。

**B. 探针在发散那一支丢掉整批 `report.warnings`**（`src/physics/physics_probe_operator.cpp` 里那条提前返回）。
原因其实**被点名了**（`--output` 的 `warnings` 数组里有），但 stdout 上看不到 ⇒ 打在 mode 1 上的 NaN 阻尼
只能看到「发散」，看不到原因。T14 用 `test_the_probe_drops_the_report_warnings_when_it_refuses_a_diverged_run`
把现状钉住了（谁改好它会红）—— 那是正确的处理，但这条债还在。

## 不变量与主人

- **不变量**：非有限值与「拒绝的理由」都必须**可见** —— 不许被洗成「看起来正常的 0」，也不许在拒绝时丢掉。
  **产生者**：JSON 打印器（`src/io/json_writer.cpp`）+ 探针的拒绝路径。
  **判据**：① 非有限值到达 JSON 打印器时给出**显式的不可表示标记**（不是 0，且读的人能一眼分辨），
  红臂 = 改回 `return "0";` 就红；② 探针拒绝一条发散的运行时，原因也写到 stdout（一行），
  红臂 = 去掉那一行就红；③ T14 那两道门与 feasibility 那一半（已修）不许被弄回去。
  **说法**：ADR-0019（「只说代码做的事」）与 T14 的说法一起写。

## 验收

1. 决定不可表示标记的形态（例如 `null` + 一条点名，或一个显式的字符串哨兵）并说明理由；
   要回答「谁在读旧产物」：换了标记之后旧读法会怎样，是不是只影响「本来就有非有限值」的那些产物。
2. 两条判据 + 红臂（先红 → 修好 → 转绿）+ 反证三问。
3. 字节墙：预计正常输入 0 条不同；若有一条动，按 B 类三件套交。
4. `mise run test --tier full` 0 fail / 0 skip。

## 边界

归本票：`src/io/json_writer.cpp`、`tests/**`（JSON 打印器与探针那两块）、`src/physics/physics_probe_operator.cpp`
（只动拒绝路径上的日志顺序）、`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/*`、T14 的两道门、`src/physics/physics_feasibility.cpp`。
