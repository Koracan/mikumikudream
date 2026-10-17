# 02: CPython 运行时的获取与校验

**What to build:** 一份**钉死版本**、按哈希校验、随包走的 CPython 运行时。

**Blocked by:** None (can start immediately)

**Status:** 已实施（落地记录见 Comments）

- [x] 取官方 Windows embeddable package，版本**必须属于 pin 系列**（当前 `3.14`；这一份取到的是 `3.14.6`），按文件哈希校验后才用（**2026-10-03 修订**：pin 已放宽成**系列** —— 只钉 `3.14`，不钉 patch；随附的 embeddable 那一份仍是 `3.14.6`，但它是**事实**（打包物的身份由它自己的 sha256 决定），判据只比**系列**。见 `.scratch/python-pin/issues/01-pin-is-a-series.md`。）
- [x] 下载物落在 `.dsh/` 下的第三方目录（按 `docs/agents/dsh-layout.md` 属 (b) 类：可依赖、不入库），带取回命令
- [x] 校验脚本有**会失败的路径**：哈希不对 / 版本不对 ⇒ 红，并打印找到的版本与 pin 的版本
- [x] 断言：包内 `python3XX.dll` 的版本 == 构建时的 pin（两条独立来源对账，不是自己对自己的期望）
- [x] 记录：embeddable 包的文件清单与总体积（实测值写进票面）
- [x] **保留它自带的 `LICENSE.txt`**（PSF-2.0 的条件就是保留许可与版权声明）
- [x] 处理它自带的 `vcruntime*.dll`：与 04 的 CRT 去重，全包**恰好一份**（这是"同名不同副本不可能都加载"的坑）
- [x] 断言：`python3XX._pth` 与运行时目录布局使得它**不依赖注册表与环境变量**（embeddable 形态的既有隔离性不被我们破坏）

## Comments

**落地**：tools/python_embed.py（定位/校验/解包/落地的唯一实现）、tools/fetch_python_embed.bat、
tests/test_02_python_embed.py。.dsh/embed/ 进了 tools/dsh_root.py（SUB_EMBED、$MMDM_EMBED_DIR、
文件级 $MMDM_PYTHON_EMBED_ZIP），docs/agents/dsh-layout.md 同步记了它；取回命令：
cmd //c "tools\fetch_python_embed.bat"。

**实测数字（2026-09-30）**：python-3.14.6-embed-amd64.zip，12,570,832 字节，
sha256 df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c；解出来 36 个成员、24 MB。
**哈希是两条独立来源**：发布页 https://www.python.org/downloads/release/python-3146/ 下载表里那一行
（页面拆成四段显示），以及当天从 python.org 的 FTP 重新下载后本地算的 —— 两次独立取得、值相同。

**实测踩到的两个坑**：
1. 校验要分**两层**：归档那层判字节，盘上解出来那层判「DLL 自称是什么版本」。只写一层时，
   「换掉运行时版本」这条反证是**空转**的：把期望改成 0.0.0，它报的是「找不到 python00.dll」——
   那是**文件名**那条判据，版本比较那条一次都没走到。改法：文件名一律由 pin 的 ABI 决定，
   期望值只替换比较那一侧。
2. 归档**文件名**里也有版本号 ⇒ 顺手成了第二处与 pin 对账的读数。

**三次原始输出（--self-test）**：
    [OK ] 真实归档（rc=0，期望 0）：[OK] CPython embeddable 归档 pin OK：...python-3.14.6-embed-amd64.zip
    [BAD] 反证④ 的反证：... [FAIL] ... 里没有 python00.dll（pin 的 ABI 是 0.0）      ← 改前的空转
    [OK ] 反证④ 的反证：期望版本改成 0.0.0 ⇒ 红，且同时点名找到的与期望的版本：
          [FAIL] python314.dll 自称：3.14.6（取前三段 = 3.14.6）
          [FAIL] pin（tools/verify_python_pin.py）期望：0.0.0

**保留**：LICENSE.txt 原样留在 python/（同一份也进 licenses/Python-PSF-LICENSE.txt，不另抄）；
它自带的 vcruntime140*.dll 不删，去重由票 04 按版本判（实测它带的是 14.42.34438.0，比工具集那份旧）。
**代价**：python/ 17,433,927 B + 包根的 python314.dll/python3.dll 6,852,544 B（见 docs/build/portable.md）。
