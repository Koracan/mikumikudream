# 编译缓存跨树共享，运行期与数据相对 exe 定位

构建入口接一层按内容的编译缓存：就是 ccache 本体，接在编译器的 launcher 变量上，开关一格 `MMDM_COMPILER_CACHE` = `off` / `auto` / `ccache`，默认 `auto`，命中率是读数不是判据。跨树命中靠两条成对成立：键里不带构建目录（`CCACHE_NOHASHDIR`），树内绝对路径先抹成相对 cwd（`CCACHE_BASEDIR`）。便携构建不吃缓存，发布字节不该取决于谁先编过。

运行期先找 exe 旁的 `python/`，找到就用；`MMDM_PYTHON_HOME` 只作可见的回退（落空时点名它），两条都不行才带着候选清单报错，不静默挑一个。`python3XX.dll` 放在 exe 旁，标准库与 `._pth` 留在 `python/` 里。数据根默认取 exe 旁目录，可写性靠真写一次判断，不看属性位；不可写时可见地退到用户目录、打一条 `[WARN]` 且不崩。两个逃生口：`MMDM_DATA_DIR` 权威，`MMDM_DATA_MODE=portable|user` 强制走某一条，认不出的值 rc=2 拒绝。解析只有一处，界面层要落盘也走它。

被否掉的替代：把运行时平铺在 exe 旁（与 Qt 的 DLL、许可文本混在一起）；看目录属性位判可写（它一点都不随 ACL 变）；找不到写权限就静默用 cwd（数据同时住在两个地方）；sccache（basedirs 住在服务端）；把命中率做成门禁（一次机器上的缓存状态会判红一次改动）。
