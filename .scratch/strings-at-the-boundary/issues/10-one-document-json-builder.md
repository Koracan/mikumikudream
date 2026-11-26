# 10: 文档与线路的 JSON 一份构建器

**What to build:** 随包清单、算子表文档、控制端口的信封与声明、窗口公告的那几行 JSON，都改成同一个构建器写；数的拼法只经由 JSON 那一支的写入函数，不再有"先要一个字符串再拼"的中间步。这些都是一次性的（启动、导出、一次公告），收益在字数与可读性，不在每拍。

**Blocked by:** 03

**Status:** resolved

- [x] 这些文档与线路消息都由同一个构建器写，不再有加号拼 JSON
- [x] 算子表文档仍是同一份声明渲染出来的，编辑与包内文档都不手写字段
- [x] 端口消息的字段集与改前一致

## Comments

- 852419aa one builder per document and per wire message; the manifest, the operator table document, the port declaration, the envelope and the port own lines all write into one buffer. Proof that the rewrite changed no shape: the api document is byte-identical, seven control port envelopes are byte-identical, and a real bake manifest is byte-identical.
