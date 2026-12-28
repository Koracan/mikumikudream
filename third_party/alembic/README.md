# vendored Alembic 1.8.12

| 项 | 值 |
|---|---|
| 上游 | https://github.com/alembic/alembic |
| tag | `1.8.12` |
| commit | `6f59e4d0c9012c67e242da510b31d96504db8e01` |
| 许可 | BSD-3-Clause（`LICENSE.txt`），附加条款见 `THIRD-PARTY.txt` |
| 源码 | `lib/Alembic/{Util,AbcCoreAbstract,AbcCoreOgawa,Abc,AbcCoreFactory,AbcCoreLayer,AbcGeom,AbcCollection,AbcMaterial,Ogawa}` 与各层 `CMakeLists.txt` |

排除：各子目录 `Tests/`、`lib/Alembic/AbcCoreHDF5`、`lib/python`、`python/`、`arnold/`、`maya/`、`prman/`、`houdini/`、`bin/`、`examples/`、`cmake/`、
`setup.py`、`NEWS.txt`、`FEEDBACK.txt`、`README.txt`、`ACKNOWLEDGEMENTS.txt`。

构建开关在 `src/io/CMakeLists.txt`：`USE_HDF5=OFF`、`ALEMBIC_SHARED_LIBS=OFF`、`USE_TESTS=OFF` 等；只取内建 Ogawa 后端，静态链接。
`.gitattributes` 是 `* -text`，避免换行归一化改写 vendored 字节。
