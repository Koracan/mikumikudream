# 04: 导出这份格式的 JSON Schema

**What to build:** 可执行文件按需导出这份格式的 JSON Schema，draft 2020-12，`$id` 就是文件头里那个格式号。标准关键字能表达的约束写进去——类型、必填、闭集、上下界、数组最小长度；表达不了的（身份在数组内唯一、跨字段关系）由代码里带路径的具名拒绝兜底，Schema 里明说这一点。导出物不进仓库。

**Blocked by:** 02

**Status:** done

- [x] 导出的是合法的 draft 2020-12 Schema，`$id` 与二进制头部、文本包装层里那个格式号是同一个
- [x] 同一份构建导出两次，内容逐字节相同
- [x] Schema 里的成员集、顺序、必填与默认值与布局表一致，没有第二份描述
- [x] Schema 明确写出它保证不了的那些规则
- [x] 仓库里没有提交的 Schema 副本

## Report

- 落地：`src/format/project_schema.cpp` 是布局表的第四个读者；`mmdm.exe --project-schema` 把 draft 2020-12 的 Schema 打到 stdout，`$id` 是 `urn:mmdm:project:<8 位格式号>`。导出物不进仓库。
- 读数（我自己复核过）：25065 字节，连续两次导出逐字节相同；`$id` 的 `fe8a4731` 与同一份构建写出的文本工程里的 `format` 相同；84 个属性条目里 83 个带 `default`，只有 `scene.models[].identity` 不带——它的既定值 0 落在自己声明的 1..2147483647 之外，于是按行说明"二进制里缺席读作 0，而 0 不是这份文档允许的值"，不再写一个自己禁止的默认值。
- `description` 与 `$comment` 明说代码兜底的那几条：身份在数组内唯一、fps 必须 30、reference 要能在盘上找到、`ik_graph` 不存在、以及 `_hex` 是文本编码的映射而非 Schema 成员；并明说"过了校验不等于打得开"。
- 提交 `cb0a2984`、`36beacfe`。