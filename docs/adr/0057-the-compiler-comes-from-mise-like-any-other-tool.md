# 57. 编译器由 mise 装上并从 PATH 上来，构建不再捕捉一份 .bat 的环境

**状态：** 已接受（2026-10-25）

## 换掉的到底是什么

换掉的是两件绑在一起的东西：一段 .bat 与它那份机器级快照。cl 不由 mise 提供，构建入口于是每次
跑 `cmd /c call vcvars64.bat`，把它 set 出来的整套环境（本机约 150 个变量）按那个 .bat 的路径、
mtime、大小与一个形状版本为键，缓存进 `%LOCALAPPDATA%\mikumikudream\toolchain-env\`。编译器
本身、以及 `INCLUDE` / `LIB` 指向哪一版 MSVC 与 SDK，都不在仓库里，而在那份快照里。

现在编译器是 mise 装的 clang-cl，与 ccache、python 一样从 PATH 上来。工具链的五个值（MSVC 工具
目录、`link.exe`、`lib.exe`、`rc.exe`、`mt.exe`）每次 configure 之前由 `vswhere` 与一条
注册表查询当场解析，不落缓存（ADR-0059）。仓库里不再有 vcvars 这一步，也没有那份快照。

## 三条理由

- 编译器与 ccache、python 是同一条来源。版本只在 `mise.toml` 的 `[tools]` 声明一处，升级它跟
  升级别的工具一样，不用去开一个开发人员命令提示符。
- 构建不再读一份没人守的副本。快照读错的时候构建照样能开始，只是 `INCLUDE` / `LIB` 指向别处；
  当场解析的五个值里缺一个，就在 configure 之前点名失败。
- 工具链升级不需要记得删任何缓存。键与快照都不存在了：升级 VS 或 SDK 之后下一次 configure
  重新解析，没有一份旧副本要作废。

## 代价与边界

- 这台机器上仍然需要 VS 与 Windows SDK：`link.exe`、`rc.exe`、`mt.exe`、`dumpbin.exe` 与
  CRT redist 仍由它们提供。换掉的只是「每次构建要一个 .bat 与它的快照」，不是「机器上要有 VS」。
- 这次迁移不承诺墙钟与命中率。收益是删掉两段自造件；那两个数仍然只是读数，不进任何一档的红。
- cl 在迁移结束时停止可构建，不留 `MMDM_COMPILER=cl` 之类的旋钮（那会是一条没人跑的回退）。
  逃生门是 `git revert`。
- 全仓编译选项因此多了一条：clang 系带 `-Xclang -ffp-contract=off`。clang 默认把 `a * b + c` 合成
  一条 FMA，MSVC 的 `/fp:precise` 不会，同一份源码于是可能算出差一个 ULP 的数 —— 实测
  `assets/fixtures` 里 31 份被记账字节就是这么变的（`0x3DCCCCCC` 变 `0x3DCCCCCD`）。本仓的契约是
  可复现的字节，不是最快，所以让编译器不收缩（重生成样机会连带改掉冻结的 sha256，那是改行为）。
  拼法用 `-Xclang` 而不是 `-clang:`：后者会让 ccache 判成 unsupported_compiler_option，缓存静默归零。
