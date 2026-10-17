# 03: 不留回落 —— 需要 CPython 的地方只认 `MMDM_PYTHON_ROOT`，找不到就报错

**What to build:** 仓库里还剩**两处**把"某一台机器上的绝对路径"当**回落**写死，另有一处文档拿它当例子。按"仓库用的 python 只有一处来源"这条口径收口：**需要 CPython 的地方只认 `MMDM_PYTHON_ROOT`；拿不到（未设、或那份前缀里没有 `python.exe`）就报错并点名这个变量** —— 不许回落到写死的路径，也不许静默换一个解释器。

**Blocked by:** None

**Status:** done（已合入 `db40e47`）

- [ ] `tests/test_04_eval.py:44`：今天是 `PYTHON = os.environ.get("MMDM_PYTHON") or "C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe"`。改成从 `MMDM_PYTHON_ROOT` 取 `python.exe`；**未设或取不到 ⇒ 红并点名**（用途见 `:1174`：跑 vendor 的 `compare_bone_dumps.py`）。`MMDM_PYTHON` 这个既有的显式覆盖是留是删，由实现者决定并在票面说清 —— 注意它**在 `mise.toml` 里没有声明**，所以那条 `or` 的回落**每次都被走到**（这正是本票的症状）
- [ ] `tools/saba_harness/selftest.py:27` + `:49`：`DEFAULT_PYTHON` 写死同一类路径。同一个规则：`--python` 显式参数仍优先；缺省从 `MMDM_PYTHON_ROOT` 拼 `python.exe`；拿不到就报错并说清怎么给（也说清是哪个变量）
- [ ] `tools/mmd_harness/README.md:27` 与 `:34`：示例里的绝对路径换成 `<MMDM_PYTHON_ROOT>\python.exe` —— 文档不该教人写死一台机器的路径
- [ ] **判据（要能红）**：一条"仓库里不再有写死的机器 python 路径"的判据：扫**被跟踪**的文件，命中 `Programs[\\/]Python[\\/]Python3\d\d` 的只允许两个**具名例外** —— `docs/adr/0015-*.md` 那处（它是**举例**说明"会被烘进去的那类路径"）与 `third_party/nanoem/README.md:81`（**给第三方跑的命令示例**）；其余任何命中 ⇒ 红并点名文件 + 行
- [ ] 反证（每条贴原始输出）：① `env -u MMDM_PYTHON_ROOT` 下那两个脚本**红并点名变量**（不是静默走到某条路径）；② 在 mise 环境里（`mise run test`）它们照常绿；③ 判据那条：临时在某个被跟踪文件里塞一行写死路径 ⇒ 红，删掉 ⇒ 绿
- [ ] 票面记**边界**：本票**不含** `mise.toml` 那一行的 `${MMDM_PYTHON_ROOT:-…}` —— 那是**声明的地方**，"显式给的仍然优先"是它的接口（`test_tools_mise_build` / `test_tools_mise_test` 的假仓库臂靠它）。本票收的是**消费者**侧的回落

## 为什么

用户指令（*不留回落，找不到 `MMDM_PYTHON_ROOT` 就报错*）+ 症状：`MMDM_PYTHON` 在 `mise.toml` 里**没有声明** ⇒ 那两处写死的回落**每次都被走到** ⇒ 它们跑的解释器与仓库其余部分不是同一份（票 02 之后，仓库其余部分跑的是 mise 解析出来的那份）。要么让它来自唯一来源，要么让它红着说出来 —— 不要第三种。

## 不算本票的（看见了，别顺手改）

- `tools/mmd_harness/desktop_lock.py:8` 里的 `C:\Users\korac\Blender\mmd-desktop.lock`：那是**桌面锁文件的位置**，不是 CPython，属 mmd-harness 的地盘。
- `tests/test_09_oracle.py:32` 与 `tests/test_27_collect_semantics.py:33` 现在是 `or sys.executable`：**这不是回落** —— 它们要的就是"跑我这份 suite 的那个解释器"，而那份现在是 mise 给的、且落在 pin 系列内。实现者在这两处各加一句注释说清这个选择即可，**不要改行为**。
- `src/**`、打包线（`tools/python_embed.py` 等）、`tools/verify_python_pin.py` 的 `PIN_SERIES`、`mise.toml` 那一行。
- `docs/build/python-pin.md`：若有合适的落点，加**一句**"需要 CPython 的脚本只认这个变量、拿不到就报错"（保持极简，不要写历史）。
## Comments

**交付路径（值得记一笔）**：实现由子代理写出，但它在提交之前**死了（没有收尾消息）**，把 6 个文件的改动留在工作树 `pp03-no-fallback` 未提交状态。判官读了那份 diff、按下「验收」逐条自己跑了一遍，然后补提交（`c0f36eb`）并合入（`db40e47`）。也就是说：**代码是子代理写的，验证与提交是判官做的**。

### 判官复验（原始读数）

- **判据本身**：`python tests/test_02_python_pin.py` ⇒ `Ran 16 tests in 2.005s` `/ OK`（改前 14 条）。它扫的是 `git ls-files` 的**整棵被跟踪树**：**1605 个文件 / 5.17 MB** ⇒ 折进快档不到 1 秒。
- **反证**：往一个被扫的跟踪文件（`tools/hashing.py`）追加一行 `...\Programs\Python\Python314\python.exe` ⇒ `FAIL: test_no_tracked_file_hardcodes_someones_python_install`，判词点名 `tools/hashing.py:49` 与那一行原文；`git checkout --` 还原 ⇒ `OK`。
- **mise 环境里（变量在）**：新增那 3 条用例 `Ran 3 tests … OK`；整个 `test_04_eval.py` 过 runner ⇒ `passed 47, failed 0, errored 0, skipped 0, unknown 0`（改前 44 条，多出来的正是这 3 条）；`test_09_oracle.py` ⇒ `passed 14, failed 0`（只加了注释那条改动）。
- **变量不在时（`env -u MMDM_PYTHON_ROOT`）**：`SabaPythonResolutionTest` ⇒ 1 红 2 绿，红的判词点名 `MMDM_PYTHON_ROOT` 并给出去哪拿（`mise run test` / `mise env` / 显式给），且**不含**任何写死路径；`tools/saba_harness/selftest.py --help` 照常（不需要那个变量），不带 `--python` 直接跑 ⇒ 以 `rc=2` 指名拒绝。

### 实现者做的三个我认可并留档的决定

1. **扫描排除 `.scratch/`**（具名目录，注释写了理由）：issue tracker 里**记录**"当时那台机器上是什么"正是本意（本票的票面自己就引用着那条旧代码），改写它等于改历史。它在唯一的判词里写明"真要收口它得另开一张票"。
   - **判官核过为什么必须排除**：不排除的话，本 feature 自己的 `.scratch/python-pin/issues/02-*.md` 与 `spec.md`（都引用着那条旧路径）会当场把这条判据判红 —— 而按 `docs/agents/issue-tracker.md`，那些文件是记录，不是被收口的对象。`.scratch/` 不进产物，机器路径留在那里无害。
2. **`MMDM_PYTHON` 保留为显式覆盖**（不是回落）：与 `test_01_python_home.py` 对 `$MMDM_TEST_RUNTIME` 的口径一致 —— 显式给的就是显式给的，缺省不猜第二份。它在 `mise.toml` 里没有声明这件事，在代码注释里写清了。
3. **两条正控 + 一条"例外不过期"的判据**（比票面要求的更强）：`read + skipped == tracked`（没有第三种悄悄溜过去的文件）、`read > 500`（证明它真在看整棵树），以及"具名例外指的那些文件如果哪天不再含那种路径，判据自己会红"——例外不会退化成一句"反正有例外"。

### 新的操作后果（有意，写在票面）

**不走 mise 直接跑 runner**（`python tests/run_all.py`）时，`test_04_eval` 会红 —— 判词点名 `MMDM_PYTHON_ROOT` 并说清怎么给。这是 `不留回落` 的直接后果，不是回归：正式入口 `mise run test` 会给上这个变量。
### 权威快档抓到的一条：改了 `tools/saba_harness/**` ⇒ 本机那份**部署副本**要重新部署

第一次权威快档（合入后）**红了一条**，而它正是本票的连带：

```
[FAIL] test_26_saba_harness_recipe.SabaDeployedHarnessTest.test_the_verifier_is_green_on_this_machine:
  the deployed harness differs from the repository recipe: selftest.py (recipe 1a1ddf4b704d / deployed c0f15bb2fc9f)
  -- they differ byte for byte ... the fix: <python> tools/verify_saba_harness.py --deploy
```

原因：配方（`tools/saba_harness/**`）**进 git**，而部署副本（`.dsh/vendor/saba-harness/**`）是**派生产物、不进 git**，判据要求两边逐字节相同（CRLF 也钉）。所以"改配方"这台机器上必须跟着重部署 —— `tools/verify_saba_harness.py` 自己的 docstring 就是这么写的（`--deploy`：只重新部署配方，不 clone、不编译）。

```
$ mise exec -- python tools/verify_saba_harness.py --deploy
[INFO] recipe deployed: …\tools\saba_harness -> …\.dsh\vendor\saba-harness (7 files)
[OK] saba harness is in place: … (saba 29b8efa8b31c; deployed == recipe)
$ sha256sum tools/saba_harness/selftest.py .dsh/vendor/saba-harness/selftest.py
1a1ddf4b704df34af7a36f4087dab0e060d48ca80033317504c4d792c193de14 *tools/saba_harness/selftest.py
1a1ddf4b704df34af7a36f4087dab0e060d48ca80033317504c4d792c193de14 *.dsh/vendor/saba-harness/selftest.py
```

重部署后 `test_26_saba_harness_recipe.py` ⇒ `passed 8, failed 0`。**这是机器本地步骤，不改仓库**（`.dsh/` 是 gitignore 的），但任何**装过这份 harness 的机器**在拉到这个改动后都要跑一次 `--deploy` —— 值得写进收尾说明。
