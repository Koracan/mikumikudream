# 01: CLI 骨架、构建系统与 Bullet 2.76 烟雾测试

**What to build:** 仓库能构建出一个可执行的 CLI，且它已经是「算子」的前端——脚本与界面将来调用的是同一批算子。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 干净检出后在 Windows 上一条命令完成构建（VS 18 / MSVC 14.51 / 仓库自带构建文件）
- [x] mmdm --version 退出码 0，并报告链接进来的 Bullet 版本
- [x] mmdm -b --python script.py 能驱动算子；脚本中一个失败的断言让进程以非零码退出
- [x] 算子注册表存在，至少含 version 与 physics_selftest 两个算子；每个算子有稳定名称
- [x] physics_selftest：单刚体在 MMD 重力约定下下落并静止于地面（y ≈ 半高），断言全绿
- [x] physics_selftest 含「越界阻尼被夹取到 1.0」这条实测断言
- [x] Bullet 以 vendored 源码编入：不使用它自带的构建脚本，也不修改它的源码
- [x] 编译自身与 Bullet 时显式指定同一个运行时库选项，不依赖编译器默认值
- [x] 测试在 CLI 缝上运行：断言只看退出码与标准输出

## Comments

**2026-09-28 tech lead 独立验收**（分支 `t01-build-cli`，合入 `impl/cli-bake-pipeline` @ `fca80db`）

提交：`2f69631` t01a（构建系统/算子注册表/version）、`fb7fca5` t01b（physics_selftest）、`c0a12de` t01c（嵌入 CPython + 子步语义修正）、`24950c2` t01d（修 autocrlf 归一化）。

验收在**干净检出**里做（`git worktree add --detach .dsh/wt/verify-t01f 24950c2`），不采信作者工作树：

- 从零 `cmd //c tools\test.bat`：configure `MSVC 19.51.36248.0` → 122 步编译 → `Ran 19 tests … OK` / `[OK] tests` / `TEST_EXIT=0`。
- `mmdm --version` rc=0：`[INFO] MikuMikuDream 0.1.0 (tool version)` / `[INFO] Bullet 2.76 (BT_BULLET_VERSION=276)` / `[INFO] MSVC _MSC_VER=1951 (C++17)`。
- `mmdm physics_selftest` rc=0 且全 `[OK]`；`--substeps 1` → `frames=90 @30fps substeps N=1 dt=1/(30*1) steps=90`；`--substeps 4` → `steps=360`。含 `[OK] angularDamping 2.0 clamped to 1.0 (stored 1.000000)`、`[OK] damping 0 body rests at y ~ half height (0.500000 in [0.30, 0.70])`、`[OK] damping 1.0 body is frozen in place`。
- `mmdm -b --python bad.py`（脚本里 `assert False`）→ `AssertionError: boom` + `[FAIL] python script failed: … (exit 1)`，rc=1；`mmdm no_such_op` → rc=2。
- `tools/verify_bullet_vendor.py` → `files: tarball 校验 295 (.cpp 115 / .h 173 / 根头文件 3) | disk 295`、`VERDICT : 逐字节一致，未打补丁`、`VENDOR_RC=0`。
- 运行时库：Bullet 的编译 FLAGS 里显式 `-MD`（`FLAGS = /DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD …`），exe 与 `bullet276` 链接无 `LNK2038`。

**两次返工（已修并复验）**

1. `--substeps N` 被实现成「总步数」，`--substeps 4` 时刚体尚未落地就断言失败（语义与 plan §3/§5 的「每帧子步数 N，dt=1/(30N)」相反，会带偏票 05）→ 改为固定 90 帧 @30fps、`steps=90*N`，N∈{1,2,4} 全绿。
2. **写进版本库的 vendored Bullet 不是上游字节**：`core.autocrlf=true` 把 21 个上游带 CRLF 的文件在提交里归一化成 LF（`btRaycastVehicle.h`：tarball 5877 B / 236 CRLF → blob 5641 B / 0 CRLF）；`.gitattributes` 在这些文件已 `git add` 之后才补，索引没有回填。作者第一版校验跑在自己的工作树上（校验的是复制品，不是提交）→ 假绿；我在干净检出上跑才暴露。已 `git add --renormalize third_party/bullet-2.76` 修复（`git ls-files --eol` 现为 `i/crlf w/crlf attr/-text`）。
   教训写进 `plan.md` §7：**逐字节 / 无损类断言必须在「从版本库 checkout 出来的树」上做**。

**与 plan 的偏离（tech lead 接受）**：`execute_operator` 的失败语义（`ok=false` → `RuntimeError`，异常上挂 `.result`；`invoke_operator` 无头抛 `NotImplementedError`，ADR-0007 的槽位）；`--substeps` 限 [1,64]；`.bat` 一律纯 ASCII + CRLF；vendored Bullet 只取 LinearMath/BulletCollision/BulletDynamics 三模块 + `src/` 根 3 个头文件。
