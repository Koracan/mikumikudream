# 02: 纪律落地：skip 契约、CPython pin、vendor 校验

**What to build:** 把「每个守护检查必须有一条会失败的路径」写成仓库规矩，并修掉两处「看起来做了其实没做」的机制。

**Blocked by:** 01

**Status:** done

- [x] AGENTS.md 记下两条：每个守护检查必须有一条会失败的路径；跳过用例必须打印原因与它找过的所有路径
- [x] 嵌入的 CPython 显式 pin 到确定版本（或显式声明由环境决定），版本不符时构建**红**；不再默认到某台机器的绝对路径而不检查
- [x] 三个 vendor 校验脚本的输入可再生成（脚本能自己取回/重建），或在文档与 THIRD_PARTY_NOTICES 里记账并删除
- [x] 至少一个 vendor 校验脚本被构建或测试流程**实际调用**，不再是没人跑的死脚本
- [x] 反证：把某个 vendor 校验脚本的钉死哈希改掉，流程必须红


## Comments

### 票 02 的落地（2026-09-29，分支 `impl/t02-discipline`，基线 `211b0d4`）

tip commit（本票的工作提交）：`eb1572e`。

**1) AGENTS.md 记下两条硬规矩**（`+35` 行；除新增这一节外一字未动）。
每条都**点名强制机制**，措辞可以直接当验收依据：

* 「每个守护检查都必须有一条**会失败的路径**」→ 正控 + 反证 + **报告里贴三次原始输出**（先红 → 转绿）+
  「**自证不算证据**」（期望值必须来自资产/规范/上游）。
* 「跳过用例必须打印**原因**与**它找过的所有路径**」→ 缺哪个具体文件 / 找过的全部候选 / 怎么补回来；
  强制机制 = `tests/run_all.py` 的 `[SKIP-CENSUS]`；定位唯一实现 = `tests/ground_truth.py` +
  `tools/vendor_refs.py`；判据（整体不在 ⇒ skip；显式指定却不在 ⇒ 红；现场在而文件缺 ⇒ 红）与
  「skip 数只许减不许增（基线 5）」也写进去了。

**2) 嵌入 CPython 显式 pin 到 3.14.6，三条链路共用一个校验器**（`tools/verify_python_pin.py` 是
pin 的**唯一来源**）。`tools/build.bat` 与 `tools/test.bat` 那两条「钉死到某台机器绝对路径」的行
不再是"设了就算"：两条都在用之前跑同一个校验器（`build.bat` rc 5/6、`test.bat` rc 1/5/4），
`src/cli` 编译期写死进 `MMDM_PYTHON_HOME` 的那个前缀也由 **configure 阶段**的
`cmake/mmdm_python.cmake`（经既有的 `include(mmdm_common)` 缝接入，顶层 `CMakeLists.txt` 未动）
变成 `FATAL_ERROR`，消息里**找到的版本 / pin 的期望版本 / 从哪个路径来的**三样齐全。
另有 `tests/test_02_python_pin.py` 用 `mmdm -b --python` 证明**运行期**的解释器就是 pin 的那个。

**3) 三个 vendor 校验脚本的输入可再生成，且真的被跑**。
新增 `tools/vendor_refs.py`（参考源定位/取回的唯一实现：`$MMDM_VENDOR_DIR` > `<anchor>/.dsh/vendor` >
祖先链上的 `.dsh/vendor`；跳过 vs 红与 `tests/ground_truth.py` 同一份契约）与
`tools/fetch_vendor_refs.bat`（一条命令取回三份，**取回时就核 pin**：nanoem 核 commit、
alembic/imath 核 tag→commit、bullet 核 tarball sha256）。三个脚本各自新增 `--fetch`，
默认路径改为走定位规则（旧的写死绝对路径全部删掉），位置参数调用方式**逐字兼容**。
新增 `tests/test_02_vendor_verify.py`：参考源在盘上时**真跑**三个脚本（rc=0 + 摘要行），
不在盘上时按票 01 的 skip 契约 skip（理由带取回命令与找过的所有候选）。

**4) 反证（每条都先红 → 改回 → 绿；原始输出见下面「验收」）**：
把 `verify_nanoem_vendor.py` 的 `NANOEM_SHA` 改掉一个字符 ⇒ 测试流程红（`fatal: not a tree object`）；
改回 ⇒ 绿且文件与备份逐字节相同。把 pin 写成别的**系列**（今天叫 `PIN_SERIES`，例如 `3.13`）⇒ `build.bat` rc=6 + 直接 configure（**2026-10-03 修订**：pin 已放宽成**系列** —— 只钉 `3.14`，不钉 patch；随附的 embeddable 那一份仍是 `3.14.6`，但它是**事实**（打包物的身份由它自己的 sha256 决定），判据只比**系列**。见 `.scratch/python-pin/issues/01-pin-is-a-series.md`。）
`FATAL_ERROR`（点名三个信息）；改回 ⇒ `[OK] …mmdm.exe`。
另有四条**不需要网络**的常驻反证在测试里（坏 tarball、改坏 pin 的临时副本、改一个 vendored 字节、
显式指了根却不齐）。

**5) 既有用例的改动与理由**（都是"该改的地方"，没有弱化任何断言）：
* `tests/test_tools_build_bat.py`：假仓库现在也放一份真校验器（`build.bat` 的 pin 闸门是**无条件**
  的一步，不能靠"假仓库里没有"绕过），并把 `MMDM_PYTHON_ROOT` 指到**跑本测试的那个解释器**；
  新增三条「pin 不过 ⇒ 红且不 configure」的用例（rc=5 缺解释器、rc=6 解释器跑不起来、rc=6 版本不符）。
  另外把 6 处 `assertNotIn("[OK]", out)` 换成**点住构建成功那一行**（`[OK] …\mmdm.exe`）——
  票 02 之后 `build.bat` 会先打**一行 pin 校验器的 `[OK]`**（那是另一步且真的绿了），
  原来的"输出里一个 [OK] 都没有"会把那行也算进来；新判据比原来更准。
* `tests/test_tools_test_bat.py`：同上（假仓库带校验器；`test.bat` 自己先查 pin），
  新增两条「pin 不过 ⇒ 一行测试都不跑」的用例（rc=1 缺解释器、rc=4 版本不符）。
* 三个 `.bat` 的默认前缀由新用例钉住"三者一致 + 版本号只许出现在校验器里"（防漂）。

### 验收（原始输出）

1. `cmd //c "tools\test.bat"` ⇒ `Ran 580 tests`（基线 539 + 新增 41）、`OK (skipped=5)`、`[OK] tests`；
   `[SKIP-CENSUS]` 逐条打印那 5 条（全是 saba harness，带原因与 `.dsh/vendor/saba-harness` 路径）
   —— **skipped 没有增加**。日志：`build/logs/test-full.log`。
   （第一遍全量跑抓出一条**只在全量流程里才现形**的问题：`test.bat` 会把 `MMDM_PYTHON_ROOT`
   继承下去，于是"没有前缀就红"那条用例静默变绿 —— 已修（那条用例自己把环境变量摘掉），
   原始红日志留在 `build/logs/test-full-1-red-envcase.log`。）
2. 三个脚本各自「从零取回 + 校验通过」（取到一个**空**的临时 vendor 根，不动 `<repo>/.dsh/vendor`）：
   `build/logs/refetch-from-zero.log` —— nanoem RC=0 / bullet RC=0（6193578 B，
   sha256 `99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3`）/ alembic+imath RC=0。
   另外 `cmd //c "tools\fetch_vendor_refs.bat"`（真·从零，先删掉整个 vendor 根）一次跑完三份，
   `FETCH_RC=0`：`build/logs/fetch_vendor_refs.log`。
3. 「被测试流程实际调用」的证据：全量日志里 `test_02_vendor_verify` 的 12 条 `ok`
   （`test_nanoem_verify_is_green_using_its_default_reference` 等，见 `build/logs/test-full.log`）。
4. 反证（pin 哈希）：`build/logs/acceptance4-pin-reversal.log`（红 `RED_FLOW_RC=1` → 改回
   `cmp yes` → 绿 `GREEN_FLOW_RC=0`）。
5. CPython pin 反证：`build/logs/acceptance5-python-pin-reversal.log`
   （`BUILD_BAT_RC=6` → `CONFIGURE_ONLY_RC=1` 带 `CMake Error at cmake/mmdm_python.cmake:66` →
   改回 `BUILD_BAT_RC_GREEN=0` + `[OK] …mmdm.exe`）。
6. `AGENTS.md` 的 diff：`git diff -- AGENTS.md`（+35 行，除新增一节外一字未动；已核对首行未被改动）。
7. `git status --short` 干净（`.dsh/vendor`、`build/` 都在 gitignore 里，不进版本库）。

### 与 plan/票面的偏离（都在票面允许的范围内，逐条说明）

1. **`tests/run_all.py` 未改**：票面说强制机制是它的 `[SKIP-CENSUS]`。它**已经**是票 01 交付的
   逐条普查（用例名 + 理由），本票只需要让新的 skip 走同一份契约，所以只加了钉它的用例，
   没动实现（少一次跨票改动 = 少一处冲突面）。
2. **partial fetch 是 skip（不是红）**：票面只说「参考源不在盘上时按票 01 的 skip 契约 skip」。
   `tools/vendor_refs.py` 把"现场"定义成**那一份参考源**（缺一份就为那一份 skip，理由进
   `[SKIP-CENSUS]`），而"显式指定了却不在"仍然是**红**。理由：三个参考源可以分别 `--fetch`，
   而且本机有并行的集成 worktree；把"只取了 nanoem"判成红会在别人的树上产生假警报。
   AGENTS.md 第 2 条把这条细微差别写明了。
3. **`.dsh/vendor` 落在**：没有现成的 vendor 根时，取回落**祖先链上已有的 `.dsh`**
   （= 主工作树的 `<repo>/.dsh/vendor`），而不是当前 worktree 的 `<wt>/.dsh/vendor` ——
   参考源是全机共用一份，避免每个 worktree 各克隆一份。这一条写在 `vendor_refs.target_root()` 的注释里。
4. **新文件 `tools/vendor_refs.py` / `tools/verify_python_pin.py` / `cmake/mmdm_python.cmake` /
   `docs/build/{vendor-refs,python-pin}.md`**：票面的"拥有"里给了 `tools/fetch_vendor_refs*.bat`、
   `cmake/**`、`docs/**`、`tests/**`；两个 `.py` 与那个 `.cmake` 是"参考源可再生成"与
   "三条链路共用一个 pin"的必要机制（共用一份实现，而不是三个脚本各写一遍）。**都是新文件**，
   与任何票的既有文件不冲突；顶层 `CMakeLists.txt`、`src/**` 一字未动。
5. **`tools/verify_bullet_vendor.py` 多了一处健壮性修复**：坏 tarball（不是 gzip tar）以前会以
   `tarfile.ReadError` 的 traceback 收场（rc 无语义），现在变成一条干净的 `[FAIL]` + `VERDICT : 有 …`。
   这是"反证要能跑出干净的红"的必要条件。

### 未做成 / 没证到的

1. **没有在「从版本库 checkout 出来的树」上复验**逐字节断言（plan §7 对这类断言的要求）。
   本票的逐字节比对是对**本工作树的** `third_party/**` 做的；clean checkout 上要重跑
   `tools\fetch_vendor_refs.bat` 才能复现（参考源不进 git）——这一步没做。
2. **三个脚本的 `--fetch` 只在 Windows + 本机 git-bash/cmd 下验过**，非 Windows 未验
   （spec 把非 Windows 构建放在 Out of Scope，但脚本本身是纯 Python，值得将来验一次）。
3. **"上游 HEAD 漂了"这条路只在代码里实现了**（`--fetch` 时打 `[WARN]`、判据仍对 pin 的 commit），
   没有真的制造过 HEAD 漂移（nanoem 的 HEAD 恰好还是 pin）。
4. **`fetch_vendor_refs.bat` 的失败分支只真红过一次**：不是刻意造的，是**我自己在重写
   `verify_bullet_vendor.py` 时把 `TGZ_SHA256` 打错了**（多了 `ae` 两个字符 ⇒ 65 个十六进制字符；
   顺带一记：**付款方 prompt 里给的也正是这个 65 字符的值**，仓库里的真值是 64 字符的
   `…644796daaeecbae1618385a3`）。那次 `cmd //c "tools\fetch_vendor_refs.bat"` 当场红：
   `[FAIL] bullet tarball sha256 不是 pin 的值：拿到 …bae1618385a3，pin …baeae1618385a3（已删掉半成品 …part）`
   + `FETCH_RC=3`。改成真值后重跑（`build/logs/fetch_vendor_refs.log`，`FETCH_RC=0`）。
   **那份红的原始日志被第二次运行覆盖了**（同一路径），只剩这份文字记录 —— 记账。
   另外两条（nanoem 的 commit 不在 clone 里、alembic 的 tag 指向别的 commit）**只做了实现，没有真造过红**。
5. **`mmdm_gui` / Qt 相关一律未碰**（本票不涉及 GUI；`tools/verify_qt.py` 与 `fetch_qt.bat` 一字未动）。
6. **`tools/test.bat` 的 `:no_python_check`（缺校验器，rc=5）分支没有自动化用例**；
   它的 `rc=1`（缺解释器）与 `rc=4`（版本不符）两条有。`build.bat` 的三条（rc=5 缺解释器、
   rc=5 缺校验器、rc=6 版本不符/解释器跑不起来）都有。
7. **没有做本科的 GUI/IDE 集成**：`tests/test_02_*` 只走 CLI 与文件系统，符合 plan §7 的"唯一缝"。
