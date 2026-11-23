# 03: 二进制编码与它的头部，save_project 多一个 encoding

**What to build:** 二进制编码按表序定位、不写成员名；可选成员用前导存在位集；整数用 zigzag varint；浮点按原宽度写；字符串与任意字节用长度前缀；数组是计数加元素；与默认值相等的成员不写。正文整段压缩，算法名写在头部。头部是魔数、格式号与压缩算法标识。

`save_project` 多一个 `encoding` 参数，闭集 `binary,text`，缺省 `binary`；`open_project` 参数不变，凭文件头选解码器。两侧都不追加扩展名、不读扩展名。`save_project` 的答复格子与落盘的"部件文件 + 改名"语义不变。算子表版本换到 29。

**Blocked by:** 02

**Status:** done

- [x] 同一份会话存成二进制再打开，读数与存成文本再打开相同
- [x] 文件头能区分两种编码；把文本文件改成 `.mmdm`、把二进制文件改成 `.json`，两边都照样打开
- [x] `encoding` 给了闭集之外的值被拒绝，且一个字节都没写
- [x] 与默认值相等的成员不占字节：同一份会话的二进制明显小于它的文本
- [x] 二进制里的浮点读回后与写出前逐位相同
- [x] 保存仍然全有或全无，打开失败仍然保留当前打开的工程
- [x] 算子表版本是 29，`--api-json` 里能读到 `encoding` 的闭集

## Report

- 落地：`src/format/project_binary.cpp`。头部 8 字节魔数 `4D 4D 44 4D 50 52 4A 00`、4 字节大端格式号、1 字节压缩号（0 不压 / 1 zlib），其后整段压缩的正文；正文按表序定位、不写成员名，每个结构体一层前导存在位，整数 zigzag varint，浮点 4 字节小端原宽度，字符串与字节串 varint 长度，数组 varint 计数，与既定值相等的成员不写。两条编码共用同一个遍历器与同一份表。
- `save_project(path, encoding)`：闭集 `binary,text`，缺省二进制，闭集之外在写任何字节之前点名拒绝；`open_project` 凭头部选解码器；`MMDM_API_VERSION` 28 → 29。zlib 1.3.1 vendored 在 `third_party/zlib`（提交 `4e4cbd77`，逐文件 sha256 在 PROVENANCE；它只做熵编码，不落在写侧自研那条界上）。
- 读数（我自己复核过）：同会话文本 2383 B / 二进制 145 B，四路 `digest(edit_data)` 相同；头部 `4d4d444d50524a00 fe8a4731 01`；文本存成 `.mmdm`、二进制存成 `.json` 都照样打开；`encoding="yaml"` 被拒绝且目标文件没被创建；存进不存在的目录被拒绝且没有建目录；`--api-json` 是 `mmdm.api/29` 且 `encoding` 的闭集是 `["binary","text"]`。
- 收尾修的一处：非有限浮点原先只在文本一侧拒绝。`e483fd22` 把规则搬到 `project_layout.cpp` 六个浮点漏斗共用的 `finite_real` 上，两条编码、两个方向同一句话：会话里有 `float` 装不下的数（如 `1e40`）两条编码都拒绝且不落盘；把二进制正文里的浮点改成 NaN 位型，读入点名拒绝、会话不动。
- 提交 `75fe4c1a`、`e483fd22`。