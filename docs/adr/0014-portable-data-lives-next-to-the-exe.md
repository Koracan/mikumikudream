# 14. 便携数据落在 exe 旁；不可写时落用户目录

**状态：** 已接受（2026-09-30）

（本文档刻意不写反引号：这是当场踩过的工具坑 —— 见 .scratch/portable-zip/issues/11 的 Comments。）

## 背景

便携包（.scratch/portable-zip/spec.md）要「解压即用、拔下 U 盘一切都在」，所以配置 / 工程 / 缓存
必须**跟着包走**。但同一个包也可能被解到**不可写**的地方（Program Files、只读介质、装成服务的
机器）—— 那时既不许崩，也不许把用户的工程写进某个「看起来成功了」的虚空里。

这件事在 ADR 里没有覆盖过（spec 把「便携数据」标成「ADR 未覆盖，本轮定」），所以在这里定下来。

## 决定

1. **先探测 exe 所在目录能不能写**，判据是**真的去写一次**（在 exe 旁建一个临时文件、随即删掉），
   不是看属性位。可写 ⇒ 数据根 = exe 所在目录，config/、projects/、cache/ 都在它下面。
2. 不可写 ⇒ 数据根 = %LOCALAPPDATA%\MikuMikuDream（拿不到 %LOCALAPPDATA% 就依次退
   %USERPROFILE%\AppData\Local、%TEMP%，并**把退到了哪一级写进提示**），并且打一条**可见**的
   [WARN] 说明数据落在哪里。**不崩**：降级不是异常。
3. **两个逃生口**（判据用得上、用户也用得上）：$MMDM_DATA_DIR（直接指定数据根，权威 ——
   指定了就不探测也不回退）与 $MMDM_DATA_MODE=portable|user（强制走某一条路）。
   认不出的 $MMDM_DATA_MODE **报错**（rc=2）而不是静默按自动判 —— 打错的意图不该悄悄落空。
4. 判据出口：mmdm --data-dir 打印模式、数据根、三个子目录与**为什么**，并且**真的把目录建出来**
   （「数据真的落在那儿」要能被判，而不是只看一行声明）。
5. 实现只有一处：src/runtime/data_dirs.{h,cpp}（与 CPython 的家目录解析同一个模块、同一条纪律）。
   将来 GUI 真要落盘时必须走这份 resolve_data_dirs()，不许自己拼一个 QStandardPaths 版本。

## 考虑过的其他选项

* **一律落 %APPDATA% / 一律落 exe 旁**：前者毁掉「拔下 U 盘一切都在」；后者在不可写位置会崩。
* **看目录属性位判可写**：实测不成立 —— 给目录加 icacls /deny 之后 FILE_ATTRIBUTE_READONLY
  一点没变，而 CreateFileW 已经用 ERROR_ACCESS_DENIED(5) 拒绝了。属性位回答的是「这个目录项是不是
  只读」，不是「我能不能在里面建文件」。
* **找不到写权限就静默用 cwd**：cwd 由调用者决定（双击时是 exe 目录，从别处调用时不是），
  会造出「数据同时住在两个地方」这种最难查的状态。
* **只在测试里用一个开关模拟不可写**：那会让「不可写」这条判据永远没被真判过。所以测试**两样都做**：
  真的 icacls /deny 一次（走真探针），再用 $MMDM_DATA_MODE 强制另一条路。

## 后果

* 便携包解到可写的位置（U 盘、桌面、D:\games\）⇒ 数据跟着包，拔下来一切都在。
* 解到不可写的位置 ⇒ 数据落用户目录，而且用户**看得见**这条降级（[WARN] + --data-dir）。
* 测试要动 ACL（icacls /deny … /remove:d），所以必须放在 try/finally 里撤掉 —— 撤不掉会把那台
  机器的那个目录留成不可写。
* --data-dir 会**建目录**（幂等），所以它不是纯查询命令；这一点写进了 --help 与 docs/build/portable.md。
