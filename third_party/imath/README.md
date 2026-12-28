# vendored Imath 3.2.1

| 项 | 值 |
|---|---|
| 上游 | https://github.com/AcademySoftwareFoundation/Imath |
| tag | `v3.2.1` |
| commit | `fbcfb9833fe78277299080e8700fcf749a468bb0` |
| 许可 | BSD-3-Clause（`LICENSE.md`） |
| 源码 | 根 `CMakeLists.txt`、`config/`、`cmake/`、`src/Imath/` |

排除：`src/ImathTest`、`src/python`、`src/pybind11`、`website/`、`share/ci/`、`.github/`。

由 `src/io/CMakeLists.txt` 以 `add_subdirectory` 静态接入（`BUILD_SHARED_LIBS=OFF`、`IMATH_INSTALL=ON`），
并补一个 INTERFACE 头根 `third_party/imath/src` 供 Alembic 的 `<Imath/...>` 包含。
