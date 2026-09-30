# 08: 逐字节可复现的 zip

**What to build:** 同一份源码、同一套工具链 ⇒ 同一个 zip。

**Blocked by:** 06

**Status:** 已实施（落地记录见 Comments）

- [x] 固定文件顺序、固定 mtime（钉一个常量或取自源码提交时间）、固定压缩级别与 zip 元数据
- [x] 生成时间等**不参与可复现性**的字段只进清单、不进被哈希的内容（或明确排除在比较之外）
- [x] 断言：连续两次打包 ⇒ zip 的 sha256 **相同**
- [x] 反证：改动包内任意一个文件的一个字节 ⇒ sha256 必须**不同**
- [x] 断言：把包解压后逐文件 sha256 与清单一致

## Comments

**落地**：tools/portable_common.py 的 write_zip（唯一的写法）+ tests/test_06_portable_package.py 的
TheZipIsByteReproducibleTest。

**四件事全钉死**：文件顺序（按路径排序）、mtime（常量 1980-01-01 00:00:00 = zip 格式能表示的最小时间）、
压缩级别（deflate 9）、zip 元数据（create_system=0、external_attr=0、不写目录条目、不加 extra field）。

**生成时间的处置**（票面说"不参与可复现性"）：清单里的任何字段都会改变 zip 的字节 ⇒ generated_at
住在**包外**的 <name>.build-info.json 里，包内 manifest.json 里一个字都不许有。这条有判据：
清单文本里搜不到 generated_at / build_time / timestamp / "2026-"。

**会红的路径**（四条都在用例里真的跑）：
1. 连打两次 ⇒ sha256 必须相同（实测 af9ce0906044169d468e165da19d3eb1e1f487e3e1402923951b6719acb0eb53）；
2. 改一个字节（Qt6Core.dll 偏移 2048 取反一个位）⇒ sha256 必须不同，而且清单的 sha256 判据也要红；
3. 解压后逐文件 sha256 与清单一致；
4. ★ 反向的对照 ★ 把每个文件的 mtime 都推后 ⇒ **必须仍然同哈希** —— 这条证明"固定 mtime"真的生效，
   而不是"碰巧这台机器上两次一样"。少了它，"可复现"很容易变成一句口号。
