# 03: 文本构建器可链式，一处拒绝走完新形状

**What to build:** 文本构建器的写方法返回自身，使一处拼装是一行；给答案与写门接受它的入口（拒绝那一格）。拿会话写门那一整片的拒绝做第一个走完的样例：这批拒绝只经构建器写，数字用 JSON 那一支的整数写入，不再出现加号，也不再出现"先把一个数变成字符串再交给另一段字符串"这种中间步。

**Blocked by:** 01

**Status:** resolved

- [x] 一处拒绝可以一行写清，且不再是加号拼接
- [x] 写门那一整片拒绝里不再有把一个数变成字符串再拼的写法
- [x] 同一批调用的前后答案说的是同一件事（人工比对，不落成快照）
- [x] 拒绝的条件与退出码不变；答复形状自检仍然干净
- [x] 不新增注释

## Comments

- 732bec56 the refusal entry is io::refuse(std::string*, const io::TextBuilder&) in src/io/text_builder.h, with matching overloads on the answer side. All fifteen refusals of src/session/edit_data_write.cpp go through it; the pre-change binary and the new one answered nineteen probe calls byte for byte the same.
