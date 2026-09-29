# vendor 参考源的取回与校验（票 02）

**Status:** 已实施（落地记录与原始输出见
`.scratch/gui-motion-editing/issues/02-discipline-skip-contract-cpython-pin-vendor-scripts.md` 的 `## Comments`）
**适用平台:** Windows（三个脚本是纯 Python，跨平台；`.bat` 只是 Windows 的入口）

这份文档回答四件事：**参考源是什么、放在哪（为什么不进 git）**、**换一台机器怎么从零取回来**、
**怎么证明取回的就是 pin 的那一份**、**谁在什么时候跑这些校验**。

---

## 1. 三个校验脚本与它们的参考源

| 脚本 | 参考源 | pin | 落在哪 |
|---|---|---|---|
| `tools/verify_nanoem_vendor.py` | 上游 nanoem 的只读 clone | commit `30acffaa29f5d2eb9e997d69418f2e4b97b5894f` | `<vendor 根>/nanoem` |
| `tools/verify_bullet_vendor.py` | 官方 Bullet 2.76 tarball（6193578 B） | sha256 `99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3` | `<vendor 根>/bullet/bullet-2.76.tgz` |
| `tools/verify_alembic_vendor.py` | Alembic / Imath 的只读 clone | tag `1.8.12` → `6f59e4d0c9012c67e242da510b31d96504db8e01`；tag `v3.2.1` → `fbcfb9833fe78277299080e8700fcf749a468bb0` | `<vendor 根>/alembic`、`<vendor 根>/imath` |
| `tools/verify_saba_harness.py` | 上游 **saba** 的只读 clone（构建独立 oracle 用；见 §5） | commit `29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332` | `<vendor 根>/saba-upstream`（clone）、`<vendor 根>/saba`（子集）、`<vendor 根>/saba-harness`（配方副本 + `saba_dump.exe`）|

**pin 只写在校验脚本里**（nanoem → `NANOEM_SHA`；bullet → `TGZ_SHA256`；alembic/imath → `VENDORS[*]["rev"]/["commit"]`；saba → `SABA_REV`）。
`tools/vendor_refs.py` 只提供地址与机制 —— 反证的靶子是那几条 pin，不是机制。

`<vendor 根>` 的解析**只有一份实现**（`tools/dsh_root.py`，`tools/vendor_refs.py` 用它；见 `docs/agents/dsh-layout.md` §0.2）：
`$MMDM_VENDOR_DIR`（显式覆盖，**最高**）> ★ `<主检出>/.dsh/vendor`（= `<git-common-dir>/..`，**第一自动候选**）★ >
`<anchor>/.dsh/vendor` > 从 anchor 往上逐级找 `<p>/.dsh/vendor`（anchor = 仓库/worktree 根）。
所以集成工作树 `<repo>/.dsh/wt/<name>` 与**仓库外**的工作树（`git worktree add ../verify-t05`）都会第一眼命中
主检出的 `<repo>/.dsh/vendor` —— 参考源**全机一份**，不按工作树各存一份。

**为什么不进 git**：第三方字节（6 MB tarball + 两个 clone）没必要进版本库；
真正进版本库的那部分（`third_party/**`）由这三个脚本**逐字节**对账，参考源只要**可再生成**就够了。
`.dsh` 已 gitignore；`git status` 里看不到它们。

---

## 2. 换一台机器：从零取回来（一条命令）

```bat
cmd //c "tools\fetch_vendor_refs.bat"
```

它按顺序跑三个脚本的 `--fetch`，**取回时就把 pin 核过**；任何一步 pin 不符 ⇒ 当场红（rc 2/3/4），
不做"取回来再说"。单独取一份也可以：

```bat
<python> tools\verify_nanoem_vendor.py --fetch
<python> tools\verify_bullet_vendor.py --fetch
<python> tools\verify_alembic_vendor.py --fetch
```

（`--fetch` 之外的调用方式与以前**逐字兼容**：位置参数 `[src_repo] [vendor_dir]` / `[tarball] [vendor_dir]`。）

---

## 3. 怎么证明取回的是 pin 的那一份

| 参考源 | 取回时（`--fetch`） | 校验时（每次都做） |
|---|---|---|
| nanoem | clone 里必须有 pin 的 commit（`git cat-file -e` + `rev-parse`），顺带打印上游 HEAD | `git -c core.autocrlf=false archive <pin> nanoem LICENSE.MIT LICENSE.md` 与 `third_party/nanoem/**` **逐字节**比 |
| bullet | 下载完**立刻**算 sha256，不符就删掉半成品并红 | 再对 `third_party/bullet-2.76/src/**` 逐字节比（295 文件） |
| alembic / imath | tag 必须解析到 pin 的 commit | `git archive <tag>` 与 `third_party/<lib>/**` 逐文件 sha256 比（275 / 56 文件） |

**上游 HEAD 漂了不算 pin 不符**：pin 钉的是 commit，不是浮动的 HEAD（HEAD 变了照样取得到 pin 的那份字节）。
`--fetch` 在 HEAD ≠ pin 时打一行 `[WARN]` 留痕，但**不**改判据。

---

## 4. 谁在跑（这条是票 02 的重点：它们不再是死脚本）

* **测试流程**：`tests/test_02_vendor_verify.py` —— 参考源在盘上时**真跑**三个脚本并断言 rc=0 与摘要行
  （不是"文件存在"）；不在盘上时按票 01 的 skip 契约 skip（理由带**取回命令**与**找过的所有候选路径**，
  由 `[SKIP-CENSUS]` 打出来）。同一个文件里还有四条**不依赖网络**的反证：
  ① 坏 sha256 的 tarball ⇒ 红；② 把 pin 改掉一个字符（临时副本）⇒ 红；③ 改一个 vendored 字节 ⇒ `DIFFER`；
  ④ 显式指了一个根却没有这一份参考源 ⇒ 红。
* **文档/通报**：`THIRD_PARTY_NOTICES` 记录每份 vendored 代码的 pin 与这份取回配方；
  `third_party/*/README.md` 的「校验」小节写清怎么重跑。
* **手工**：任何一次"上游换了版本"或"清理了 .dsh"之后，跑 §2 那条命令即可复现参考源。

---

## 5. saba oracle harness（票 26：**配方**进 git，产物不进）

`tests/test_04_eval.py` 的交叉验证需要一个**独立 oracle**：上游 saba 的原封 MMD 求值器。它不在 §1 的表里，
因为性质不同 —— §1 那三份是**上游原始产物**（用来证明「我们没改过 vendored 字节」），而 saba harness 是
**我们写的**一层壳（`saba_dump` + 比较器）加上「按 pin 编译出来的 exe」。

| 脚本 | 参考源 | pin | 落在哪 |
|---|---|---|---|
| `tools/verify_saba_harness.py` | 上游 saba 的只读 clone（构建 harness 用）| `SABA_REV` = `29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332` | `<vendor 根>/saba-upstream`（clone）、`<vendor 根>/saba`（子集）、`<vendor 根>/saba-harness`（配方副本 + `saba_dump.exe`）|

**配方进 git**（`tools/saba_harness/**`：`saba_dump.cpp`、`saba_physics_stub.cpp`、`CMakeLists.txt`、`build.bat`、
`compare_bone_dumps.py`、`README.md`、`selftest.py`、`fidelity.py`）；**产物不进**（`saba_dump.exe` 是构建产物）。
为什么这么切：2026-09 的一次清理把 `.dsh/vendor/saba-harness` 整个删掉之后，5 条 saba 交叉验证用例
**静默跳过**且无法重建 —— 因为源码与构建配方从来没进过 git。

```bat
cmd //c "tools\fetch_saba_harness.bat"          :: 取回 + 部署 + 编译 + 校验
<python> tools\verify_saba_harness.py            :: 只校验
<python> tools\verify_saba_harness.py --deploy   :: 改过配方后只重新部署（不 clone、不编译）
<python> tools\verify_saba_harness.py --status   :: 只打印状态
```

校验分两层（强的在上）：

1. 永远要：`REVISION.txt` 点名的 revision == pin；配方文件齐；产物在；**部署的副本 == 仓库配方**
   （**内容**比较；行尾按 git 的规矩归一化 —— 仓库开着 `core.autocrlf`，检出的工作树是 CRLF、blob 是 LF；
   不归一化会因为行尾假报漂移，2026-09-28 实测过）。
2. 有上游 clone 时再核：clone 的 HEAD == pin，且部署的 `src/` 与 clone 的 `src/` **逐字节**相同
   （源码被改过就说明 pin 是假的）。`$MMDM_SABA_UPSTREAM` 可以指一个已有的干净 clone；
   **显式指定了却不可用 ⇒ 红**。

**跳过契约**：`saba-harness` 登记在 `tools/vendor_refs.py` 的参考源表里，取回命令走
`FETCH_COMMANDS["saba-harness"]`（每份参考源各带自己的取回命令）。缺它时那 4 条用例按票 01 的契约 skip
（理由带**全部候选路径**与**取回命令**，由 `[SKIP-CENSUS]` 打出来）；`$MMDM_VENDOR_DIR` 显式指了却没有
那份参考源 ⇒ **红**。守卫在 `tests/test_26_saba_harness_recipe.py`：配方必须**被 git 跟踪**
（只在盘上而没进版本库 = 同一次事故会重演）、取回链路连通、沙箱里改一个部署字节必须红。

