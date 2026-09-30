# 15. 发布构建不烘构建机的绝对路径；期望的 ABI 从 pin 来

**状态：** 已接受（2026-09-30）

（本文档刻意不写反引号：见 .scratch/portable-zip/issues/11 的 Comments。）

## 背景

票 01 把「嵌入的 CPython 住哪」从「编译期写死一条绝对路径」改成「运行期先找 exe 旁的 python/」，
但那条绝对路径**留作回退**（开发机上要能用）。于是开发构建的 exe 里仍然烘着
C:\Users\<某人>\AppData\Local\Programs\Python\Python314。

便携打包的用户故事 13 要的是「**包里没有构建机绝对路径**」这条**会红的断言**。两件事直接冲突：
只要发布用的 exe 是那个开发构建，包里就必然带着一条别人的路径。

还有一条不能丢的判据：票 01 的「包里那份运行时对不对得上」是**两条独立来源**的对账，其中一条是
「从编译期那条 home 里 python3XX.* 的文件名读出期望的 ABI」。那条 home 一旦为空，期望值就**消失**
—— 对账退化成空转（本仓反复点名的那个坑）。

## 决定

1. 加一个构建选项 MMDM_PORTABLE_BUILD（默认 OFF）：
   * OFF（开发构建，build/）：照旧烘 MMDM_PYTHON_HOME=<MMDM_PYTHON_ROOT>；
   * ON（发布/便携构建，build/portable-build/）：MMDM_PYTHON_HOME 烘成**空串**（回退等于没有），
     另烘 MMDM_PYTHON_ABI="3.14"。
2. MMDM_PYTHON_ABI 的来源只有一处：**pin**（tools/verify_python_pin.py --print-pin），由
   cmake/mmdm_python.cmake 在 configure 阶段算出来。读不出来就 FATAL_ERROR —— ABI 不是可有可无的：
   没有它，「包里那份运行时对不对得上」就没有判据。
3. src/runtime/runtime_home.cpp 的期望值按有没有编译期 home 二选一：有 ⇒ 读那个目录里 python3XX.*
   的名字（票 01 的原判据）；没有 ⇒ 读 MMDM_PYTHON_ABI。两条都是**外部事实**，都不是实现自己造的
   期望值（自证不算证据）。
4. 打包脚本**先判一次**「这是不是便携构建」（跑 mmdm --python-info，要那一行 baked MMDM_PYTHON_HOME
   是 (undefined)）—— 那样给出的诊断是「你拿开发构建的 exe 来打包了」，而不是「某个文件里出现了某个串」；
   判据层面再由 tools/check_portable.py 逐字节扫兜底。

## 考虑过的其他选项

* **开发构建也改成便携（不烘 home）**：那样 build/ 里必须常驻一份 python/（.dsh/embed 的 12 MB
  归档变成构建期依赖），现有 1200+ 用例赖以成立的「build/mmdm.exe -b --python 直接可用」这条前提
  就没了。改动面远大于收益，而且会把票 01 刚验过的东西推倒重来。
* **发布 exe 里把那条路径当成无关紧要的字符串**：那是**假装**包里没有路径，用户故事 13 的判据
  立刻变成一句谎话。
* **只扫文本文件**：不行 —— 那条路径就烘在 **exe 的字节**里，判据必须逐文件读字节
  （实测：开发构建的 mmdm.exe / mmdm_gui.exe 各命中一次，便携构建的命中 0 次）。
* **打包时把 exe 里的路径 sed 掉**：改二进制是另一堆麻烦（长度、重定位、签名），而我们本来就能在
  编译期不写进去。

## 后果

* 打包要**另建一次**（build/portable-build/，tools/pack.bat 的第一个动作）。代价如实记：冷构建几分钟，
  之后增量。
* --python-info 多一行 baked MMDM_PYTHON_ABI: 3.14 —— 判据有地方问「这个 exe 期望哪套 ABI」。
* 便携构建**没有**任何回退：<exe 旁>/python/ 不在就是**硬错**（不是「悄悄用本机装的」）。这正是发布物
  该有的行为。
* 「包里没有构建机绝对路径」从口号变成一条会红的判据；反证是把**开发构建的 exe** 换进包里 ——
  那就是「把 MMDM_PYTHON_HOME 改回绝对路径」这件事本身。
