# 同一件事写了两处：本批各代理报上来、决定不在本批处理的重复

前面几批（读法、行身份、剩下的加号、一次走世界）没有处理下面这些。它们都不是加号问题，也不是读法或身份问题，而是同一句判断、同一段转换在仓库里各写了一份。记在这里，免得只留在某次会话的对话里。

## 同一件判断两份以上

- 路径拼接三份：`src/bake/engine.cpp`、`src/runtime/data_dirs.cpp`、`src/runtime/runtime_home.cpp`。runtime 那两份逐字节同义（空目录给出空串）；bake 那一份在两条边上都不同（空目录给出名字本身、空名字给出 `dir/`）。空目录到底是什么意思，三处给了两个答案。
- UTF-8 与 UTF-16 互转两份：`src/runtime/data_dirs.cpp`、`src/runtime/runtime_home.cpp`，两份逐字节同义。
- 「若干行拼成一段文本」两份：`src/host/python_host.cpp` 的 `u8()` 与 `src/runtime/runtime_home.cpp` 的 `join_lines()`，逐字节同义。
- 十六进制解码两份：`src/format/project_text.cpp` 的 `hex_value()`（校验大小写、坏对按名拒绝）与 `src/format/project_binary.cpp` 的内联算术（什么都不校验，只因为输入永远是八个小写十六进制位才安全）。后者遇到非小写输入会静默算错。
- 字节变十六进制六份（外加三处一字节/一整数的小渲染）：`src/fixtures/probe.cpp`、`src/operators/json_echo.cpp`、`src/core/sha256.cpp`、`src/core/merkle.cpp`、`src/format/project_text.cpp`、`src/format/project_binary.cpp`。六份输出一致，只有汇与缓冲策略不同。
- 烘焙的 manifest 两处说同一件事：旧的 physics 块与 physics_inputs 都记 profile 名与摘要、子步、重力、起始帧，取值一致，仓库里没有读者。本批新增的世界组成因此只写新东西（模型行），没有把同一份事实抄第三遍；删掉旧的那块是另一件事，manifest 不是承诺。

## 声明了却没有任何读者

- `src/mmd/names.h` 里 44 个 `kSample*` 常量没有读者（该文件另有 65 处活的引用）。它们是场景名目录，删不删是夹具词汇表的决定，不是死代码问题。
- `src/host/control_port_declaration.h` 的 `kControlPortSurface` 没有读者。
- `src/io/json_reader.h` 的 `is_null()`；`src/io/pmx_reader.h` 与 `src/io/vmd_reader.h` 各一个 `total_ms()`；`src/io/pmx_reader.cpp` 的 `model_parses()`；`src/io/vmd_file.cpp` 的 `vmd_bone_name_bytes()`；`src/io/nanoem_support.cpp` 的 `kStatusNames`。

## 一个有读者但参数没用的位置

- `GizmoMachine::gesture_ends` 的 `request` 参数没被读。删它会打破 `gesture_starts / moves / ends` 的对称，并牵动两处界面调用，所以它是一次设计决定，不是机械删除。

## 处置方式

一处事实一处来源：找到重复的那一份，删掉它，不要维持同步。上面每一条的处置都是「选一个家、删掉其余」，而不是加一条「记得同步」的判据。界面上那几条要取真实读数时按既有接缝跑一遍。
