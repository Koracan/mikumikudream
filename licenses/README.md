# licenses/

这里是**发布二进制时必须随包附上的许可证全文**（ADR-0005：发行包附 `THIRD_PARTY_NOTICES`，
Qt 是动态链接所以要同时能替换库、并提供源码获取路径）。本目录只放第三方许可证全文，
**不是**本仓库自己的许可证 —— 我们自己的许可是仓库根的 `LICENSE`（MIT）。

## 文件

| 文件 | 内容 | 来源 | 字节数 | sha256 |
|---|---|---|---|---|
| `Qt-LGPL-3.0.txt` | GNU LESSER GENERAL PUBLIC LICENSE Version 3, 29 June 2007 | qtbase v6.11.2 源码里的 `LICENSES/LGPL-3.0-only.txt`：<br>`https://raw.githubusercontent.com/qt/qtbase/v6.11.2/LICENSES/LGPL-3.0-only.txt` | 7651 | `da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768` |
| `Qt-GPL-3.0.txt` | GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007 | qtbase v6.11.2 源码里的 `LICENSES/GPL-3.0-only.txt`：<br>`https://raw.githubusercontent.com/qt/qtbase/v6.11.2/LICENSES/GPL-3.0-only.txt` | 35147 | `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903` |

两份都是**未经改动**的 GNU 全文。与 gnu.org 上今天的副本的**唯一**差异是 FSF 地址
（qtbase 里那份写 `http://fsf.org/`，gnu.org 今天写 `https://fsf.org/`）—— 也就是**同一个许可的两份
同义副本**，内容条款一字不差（LGPL: 1 行，GPL: 3 行，全是 URL 的 scheme）。所以这里的 sha256
只能与**上面那两个 URL** 对上，不要拿 gnu.org 的副本去比：
gnu.org 的 LGPL-3.0 是 `e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118`（7652 B）、
GPL-3.0 是 `3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986`（35149 B）。

**为什么取 qtbase 里那一份而不是 gnu.org 的**：LGPLv3 的义务是「附上与本软件一起分发的那份许可正文」，
而我们要提供源码获取路径的对象正是 qtbase 6.11.2 ⇒ 附**它自己带的那一份**是最没有歧义的选法
（读者按 URL 就能自己复算 sha256）。

**为什么 GPL-3.0 也要附**：LGPLv3 是「加在 GPLv3 之上的一组额外许可」（LGPL-3.0 第 3 节把两者绑在一起），
Qt 自己的二进制包也是两份一起发；只附 LGPL 会让「LGPLv3 的第 2、4 节到底指哪份 GPL」无从查起。

## 怎么用

- `tools/verify_qt.py` 会**逐字节**校验这两个文件（sha256 钉在脚本里），所以它们在本目录里
  既不能改也不能删 —— 改了就是构建红。
- 发布二进制时的最小附带集合：`THIRD_PARTY_NOTICES` + 本目录两份 + 你实际链接的那几个 Qt DLL
  （`THIRD_PARTY_NOTICES` 的 10.2 节是这份集合的权威说明；怎么构建与打包见 `docs/build/qt-gui.md`）。
- 这里**没有**Qt 的源码：Qt 源码按包内生成的那一份 `licenses/Qt-SOURCE-OFFER.txt` 记的官方发布页获取
  （那边同时给出 `code.qt.io` 的 git tag，并写明本包为什么不转抄官方发布页的哈希）。
