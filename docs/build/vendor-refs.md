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

**pin 只写在校验脚本里**（nanoem → `NANOEM_SHA`；bullet → `TGZ_SHA256`；alembic/imath → `VENDORS[*]["rev"]/["commit"]`）。
`tools/vendor_refs.py` 只提供地址与机制 —— 反证的靶子是那几条 pin，不是机制。

`<vendor 根>` 的解析**只有一份实现**（`tools/vendor_refs.py`）：
`$MMDM_VENDOR_DIR` > `<anchor>/.dsh/vendor` > 从 anchor 往上逐级找 `<p>/.dsh/vendor`（anchor = 仓库/worktree 根）。
所以集成工作树 `<repo>/.dsh/wt/<name>` 会命中主工作树的 `<repo>/.dsh/vendor` ——
参考源**全机一份**，不按工作树各存一份。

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
