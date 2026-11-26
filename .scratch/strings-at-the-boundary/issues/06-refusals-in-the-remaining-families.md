# 06: 算子其余族的拒绝与取值清单文本

**What to build:** 剩下的算子族（导入导出、选路、拾取、手势、帧与游标、历史、算子口自己的类型说明）按同一形状迁移。迁移里遇到"某句拒绝其实在描述一个闭集的取值范围"的地方，把取值清单改成由闭集的名字表生成，句子本身仍经构建器写。

**Blocked by:** 03

**Status:** resolved

- [x] 算子层不再有加号拼拒绝文本
- [x] 描述闭集取值范围的句子与声明里的取值清单说同一件事，且清单只有一处来源
- [x] 拒绝条件与退出码不变；答复形状自检干净

## Comments

- first half c7e0792a (rig, writing, loader, camera), second half 9ddc8c99 (the remaining families). The name-list join lives once in src/operators/text_lists.h, the switch value list is one constant there, format::Encoding got its kCount and names table, and the two string bridges bone_name_list and morph_name_list are gone. The 25 declaration value cells of the built binary are byte-identical to the pre-change binary; one help sentence changed because it now reads the name table. The operator door own type descriptions in registry.cpp stayed out of reach and went to ticket 14.
