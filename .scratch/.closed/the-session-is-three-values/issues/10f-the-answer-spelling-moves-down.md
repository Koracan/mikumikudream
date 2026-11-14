# 10f: 答案的拼法搬到更低一层（数字、向量、引号）

**What to build:** `src/session/the_answer.h` 里除了旧层的答案类型，还住着三个**纯格式化**函数：`number_text`、`vec3_text`、`quote`。新算子层有 **13 个文件**只为了这三个函数去 include 那个旧头（`git grep -l 'session/the_answer.h' -- src/operators_next`）。票 11 删旧层时它们全都会断。这一票把三个函数搬到更低一层，让旧头与新层都从那一层取——**一处拼法**不变，新层到旧层的这条 include 边消失。

**Blocked by:** 无

**Status:** ready-for-agent

- [ ] 三个函数搬到一个低层头（`src/io/` 或 `src/report/` 里合适的那一份；选哪一份要说明理由）：接口与实现逐字不变（`%.9g`、向量的括号与逗号、名字的引号）
- [ ] `src/session/the_answer.h` 只留旧层的答案类型，并从低层头取那三个函数（旧层行为一字不改）
- [ ] 新层那 13 个文件改指低层头；`git grep -l 'session/the_answer.h' -- src/operators_next` **为空**
- [ ] 判据：**同一枚可执行文件、同一输入，答案文本逐字不变**（改前改后各跑一次 `--api-json` 与器械，正文逐字相同；这是字节一致承诺本身，不是与旧版本比）
- [ ] 器械 `failures=0`、fast 134、full 196 绿；产品 `--api-json` 仍 72、GUI 111 条名字集合不变

## Comments

为什么这条不是"顺手"：`src/session/the_answer.h` 里那三个函数带着一句注释——"答案文本是输出的一部分，所以这一处是全树唯一的拼法"。也就是说它们**不是旧层的东西**，只是当年放在那里。新层借用是对的，借错了门牌。

这条是票 11 的前置：那 13 个 include 不解决，删旧层就编不过。
