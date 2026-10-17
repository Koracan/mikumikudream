# 关节崩坏那一轮的仪器（代码部分）

这些是物理崩坏（`.scratch/physics-collapse/`）调查期间用来自证的工具。它们**不是**产品、不是判据，
也不被任何测试调用 —— 留着是因为票 04 / 05 要重测的那些数字是用它们量出来的，而原文只写在别处。

## 里面有什么

| 文件 | 量什么 |
|---|---|
| `separation_all.js` | **与关节坐标系无关**的分离量：每对刚体的相对平移在同一体自身坐标系里移动了多少。不含任何 frame 概念，所以它是当时最可信的一把尺子。入参：模型清单 json + 逐帧刚体轨迹 jsonl。 |
| `engine_euler.js` | 按 Bullet 的**原式**分解相对旋转。 |
| `mode2_engine_scan.js` | 用同上那把尺子复算「28 / 4235、最坏 39.471 度」与「f0..f8 共 17 个、之后 11 个」的分档。 |
| `separation.js` | `separation_all.js` 的早期版本（带 frame 的那一支），留着做对照。 |
| `rest_start.js` | 把「静置起跑」（saba 那条路）与现在这条并排算同一帧同一个关节。 |
| `angular.js` / `jointguard.js` / `frameprobe.js` / `modes.js` | 角限位、关节守卫、逐帧探针、刚体模式分布的小工具。 |
| `accept.sh` | 验收脚本（tech lead 的手工臂）。**它的红臂依赖 `.dsh/wt/physics-judge/build/mmdm.exe`（修前二进制），别删那棵树。** |

## 它们吃什么

**入参不在这里**（派生自 `.dsh/tda/miku.pmx` 与 `.dsh/lamb/lamb-long.vmd`，再配布不可 ⇒ 不入库，
按 `docs/agents/dsh-layout.md` 只留在 `.dsh/` 下）。当时那份副本在 `.dsh/recon/`，
重生成的全部命令写在 `accept.sh` 里。要复算某个数字就按 `accept.sh` 里对应的那一段重跑，
再把产物喂给上面的脚本。

## 两条用错过的尺子（引用任何角限位数字前先看）

1. 把**两体的相对旋转乘上一条常力臂**当成「分离量」⇒ 假阳性。
2. 用**教科书的行主序**做欧拉分解 —— 而引擎读的是**转置后的元素**
   （`btGetMatrixElem(mat,k)=mat[k%3][k/3]` 配 `operator[]` 返回行）。

两条都已在 `.scratch/physics-collapse/issues/` 的 05 / 06 里登记。
