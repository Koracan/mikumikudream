# 58. 依赖行由编译器的 /showIncludes 给出，注入挂在 project() 的末尾

**状态：** 已接受（2026-10-25）。它**取代** [ADR-0056](0056-the-dependency-lines-cross-trees-with-the-cache.md)：
后者在启动器链上加一段改写器，把命中回放里的外来路径搬回本树；换成 clang-cl 并把依赖通道定成
`/showIncludes` 之后，依赖行记的是拼法，改写器整个删掉。

## 决定

依赖通道由 ninja 的 `deps = msvc` 承担：编译命令带 `/showIncludes`，ninja 自己读那些行，源与
头的依赖进 `.ninja_deps`。落点是 CMake 的 `CMAKE_PROJECT_INCLUDE` 钩子：`project()` 的最后一步
把它包含进来，平台模块已经跑完，而 ninja 生成器读的就是下面这两个变量。注入只碰两个未文档化的
变量：

```
CMAKE_<LANG>_DEPFILE_FORMAT=msvc
CMAKE_DEPFILE_FLAGS_<LANG>=/showIncludes
```

在 `project()` 之前 set 会被平台模块覆盖回 depfile 通道，configure 一句都不说。

注入带一条 configure 期的断言：格式必须是 `msvc`、flags 必须含 `showIncludes`，否则
`FATAL_ERROR`。理由是唯一的风险形态是「CMake 改了这两个变量 → 静默退回 depfile 通道 → 缓存
归零」，它不会让构建失败；断言让这件事在 configure 就响。

依赖行在 clang 里记的是**拼法**：ccache 的 base_dir 把命令行里的 `-I` 与源文件抹成相对 cwd，
编译器照着改后的拼法印，于是两棵树的依赖行字面相同，命中回放天然落回本树。

## 已知的边界

`CMAKE_PROJECT_INCLUDE` 只在顶层 `project()` 的末尾被包含（按子项目名挂钩的是另一个变量
`CMAKE_PROJECT_<name>_INCLUDE`）。一门语言若在子目录自己的 `project()` 里第一次 enable，会在那个
作用域里被平台模块写成 depfile 通道，没有钩子回来改它：产物里只剩那一条规则是 `deps = gcc`，
configure 一句都不说。票 04 实测：nanoem 的 C 是这么漏的。修法是顶层 `project()` 把 C 与 CXX
一起声明出来（`project(... LANGUAGES C CXX)`）；新加一门语言时照做，不要留给子目录去第一次 enable。

## 为什么禁用 CCACHE_IGNOREOPTIONS

`CCACHE_IGNOREOPTIONS` 能让 depfile 通道的原规则变得可缓存，但命中时不产 depfile：改一个头文件
不会重建那条边，构建静默陈旧。依赖正确性优先于命中率，所以这条路禁用。

## 读数

- 跨树命中：新工作树第一次构建 465 请求 464 命中（99.8%）；1 个 miss 是
  `third_party/alembic/…/Foundation.cpp` 的 `__TIME__`。
- `ninja -t deps`：落在本树之外的仓库路径 0 条。
- 第二次构建：`ninja: no work to do.`。
- 30/30 条规则的 deps 是 `msvc`（票 04 的读数）。
