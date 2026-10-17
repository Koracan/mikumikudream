# 07: 许可与通知随包

**What to build:** 让拿到包的人知道里面有什么、许可是什么、源码在哪拿。

**Blocked by:** 06

**Status:** 已实施（落地记录见 Comments）

- [x] 随包发布 `licenses/Qt-LGPL-3.0.txt`、`licenses/Qt-GPL-3.0.txt`（仓库已有）与本仓库的 `LICENSE`
- [x] `THIRD_PARTY_NOTICES` **补上 Qt 与 CPython 两条运行期依赖**，以及 VC++ 运行库的条款
- [x] 附 Python 的 PSF 许可全文（来自 embeddable 包自身，不另抄）
- [x] 给出 **Qt 源码获取途径**（书面要约或直接提供）——**随包分发 Qt 的 DLL 正是触发这条义务的动作**，不是"因为我们改了 Qt"
- [x] 声明我们只用 qtbase、未使用 GPL-only 模块（附核对方式）
- [x] 断言：包内每个第三方组件在 `THIRD_PARTY_NOTICES` 里都有对应条目；缺一条就红
- [x] 反证：从 notices 里删掉 Qt 那条 ⇒ 断言必须红

## Comments

**落地**：licenses/ 里 6 份（Qt 两份全文、本仓库 LICENSE、THIRD_PARTY_NOTICES、
Python-PSF-LICENSE.txt（从运行时里**原样搬**，不另抄）、Qt-SOURCE-OFFER.txt（脚本生成））；
THIRD_PARTY_NOTICES 新增「运行期依赖（随发行包分发）」一节，逐条写 Qt / CPython / Microsoft Visual C++
runtime 的分发依据、许可出处、源码或取回途径。判据在 tools/check_portable.py 的 check_licenses。

**源码获取途径**（LGPLv3 第 4 节的书面说明，包内 Qt-SOURCE-OFFER.txt）：给出官方源码发布页
（download.qt.io，按版本找 qtbase everywhere-src）与 git（code.qt.io/cgit/qt/qtbase.git，tag v6.11.2），
并声明只用 qtbase、未使用任何 GPL-only 模块，以及**核对方式**（tools/verify_qt.py 的
QT_ARCHIVES=["qtbase"] + 白名单）。"随包分发 Qt 的 DLL 正是触发这条义务的动作"这句话写在文件第一段。

**会红的路径**：把 THIRD_PARTY_NOTICES 里的 Qt 改掉 ⇒ check_licenses 红并点名。
原始输出：
    [OK] 许可齐：6 份许可/声明，3 个第三方组件都在 THIRD_PARTY_NOTICES 里有条目
    [FAIL] THIRD_PARTY_NOTICES 里没有 Qt 这一条（包里有它，就必须声明它）
    [OK] 包内 vcruntime*.dll 每个名字恰好一份 ...（去重之后才判许可，顺序也是判据的一部分）

**同一份不是两份**：python/LICENSE.txt 与 licenses/Python-PSF-LICENSE.txt 的 sha256 必须相等
（用例里真的比了 sha256）——PSF-2.0 的条件是保留它，不是抄一份像它的。
