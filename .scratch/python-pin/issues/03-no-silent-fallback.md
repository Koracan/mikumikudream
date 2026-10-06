# 03: 不留回落 —— 需要 CPython 的地方只认 `MMDM_PYTHON_ROOT`，找不到就报错

**What to build:** 仓库里还剩**两处**把"某一台机器上的绝对路径"当**回落**写死，另有一处文档拿它当例子。按"仓库用的 python 只有一处来源"这条口径收口：**需要 CPython 的地方只认 `MMDM_PYTHON_ROOT`；拿不到（未设、或那份前缀里没有 `python.exe`）就报错并点名这个变量** —— 不许回落到写死的路径，也不许静默换一个解释器。

**Blocked by:** None

**Status:** ready-for-agent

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
