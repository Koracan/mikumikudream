D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\13-one-format-only-commit.md
(End of file - total 20 lines)


## Comments

落地记录（main `b431cd42`）。

- `.clang-format` 在测量那 220 条红之后又多了三条关闭，理由同一条：一笔只含格式化的提交里，每一处差异都必须是排版。`BreakStringLiterals`（不劈字符串字面量）、`SortUsingDeclarations`（using 的先后常常是有意排的）、`ReflowComments`（注释重排会改分行与 `//` 的位置，那是改写散文）。第三条是验收时补的：只关前两条时全树跑完还有 4 份文件出现"排版之外"的差异，其中一份的 `#error` 被折成两行、另一份注释里被插了 `//`。
- 格式化那一笔：`3b611625`，`src/` 下 **277 份文件**、+16732/−13599。证明方法是逐份比对"去掉空白与行拼接后的 token 流"：0 份有排版之外的差异。预提交钩子照常跑过（没有 `--no-verify`）。
- 读数：提交前快档 2975/2975、自检档 433/433；提交后同一棵树重建再跑，仍是 **2975/2975** 与 **433/433**，逐项相同。
