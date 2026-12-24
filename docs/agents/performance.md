# 性能数据结构

场景适合时优先用这里的结构，不要另写一份；它们的存在理由就是每次调用都要付的那部分开销。

## PersistentVector

`src/core/persistent.cppm`（`mmdm.persistent`）。不可变、结构共享的有序容器：一次改动只重建从根到该元素的路径，其余节点与旧值共用。读是 O(log n)，改也是 O(log n)，旧值永远还可用。

适合：会话的值（编辑数据、动作、行表、键帧）、任何“新值 = 旧值改一处”的地方、需要同时持有旧值做撤销或比较的地方。

不适合：一次要整体重写的短命缓冲、边算边追加的构建过程（那里用普通 vector 或 TextBuilder）。

判据：如果你在写“拷一份、改一个元素、返回”，这里已经有 O(log n) 的改法。

## TextBuilder

`src/core/text.cppm`（`mmdm.text`）。把文本写进自己的缓冲：起步是 256 字节内联空间，一次搬到按需倍增的堆块，写入是 memcpy 级，只有 `take()` 那一刻才产生 `std::string`。

适合：答案、读数、日志这类结构已知的文本；循环里累积的文本；任何“先拼成 string 再交出去”的地方。

配套：JSON 的引号转义、整数与数的拼法都在 `src/core/text.cppm`，只认 sink，TextBuilder 就是 sink。数的拼法只有那一处，不要另写。

## 算子调用链路上的拼串纪律

算子调用链路上（参数解析到答案交出之间）不许用 `+` 拼字符串，不许用 `snprintf` / `sprintf` / `std::format` 把数变成文本。一律走 TextBuilder，或走它在 `mmdm.text` 里的读法（`json::number` / `io::number_text`）。

理由不是风格：每一次 `+` 都是一次分配加一次全量拷贝，每一次 `snprintf` 都是一次格式化器调用；两件在慢档里都被放大三倍以上，而它们拼出来的往往只是几十个字符。
