// 开关那一类值：**两个取值**加**唯一一张** (文本, 值) 拼法表。
//
// 为什么是**一个类型**而不是又一条判据：判据能钉住"某几段文本收不收"，钉不住"以后新写的算子不会再抄
// 一份拼法表"。类型能 —— 编译器与解释器是最可靠的伙伴，而"这个参数收的是哪一类值"是**承诺的一部分**：
// 四条前端按声明那一格收或拒，帮助与机读出口报的是同一个名字。
//
// 为什么住在这里（src/core/）：它是**纯函数**那一层的最底下那个公共叶子（与 sha256.h 同一个理由）：
// 这里的三个问题 —— 一段文本是不是这一类值、一个值写回成哪段文本、这一类值收的写法怎么写进一句人话
// —— 一个都不依赖场景、会话或算子表。**依赖方向是算子表 -> 类型**：这个头文件一个算子层的头文件
// 都不 include（换一张表的写法只改这一个文件，而算子层不许反过来被它依赖）。
//
// 三样都由那张表产出：解析（一段文本 -> 值）、写回（值 -> 规范文本）与拒词里那句人话。人话由表
// **拼出来**，所以它不可能少报 —— 表里有的拼法一定在那句人话里，表里没有的拼法一定不在。
//
// 第四样不住在那张表里，但与它同住这个类型：「这一格没点名」（缺席 / 空串 / 保留字 "None"）只有
// 一种意思 —— 走调用点给的默认值。它也只有这一处实现（parse_switch_or_default）：读它的实现不必
// 各写一份"没点名怎么办"。
#pragma once

#include <cstddef>
#include <string>

namespace mmdm {

enum class Switch { On, Off };

//: 那张表的一行：(文本, 值)。
struct SwitchSpelling {
    const char* text;
    Switch value;
};

//: 全仓唯一的拼法表（行数由 kSwitchSpellingCount 说）。每个值的**第一行**是它的规范文本（写回用）。
extern const SwitchSpelling kSwitchSpellings[];
extern const std::size_t kSwitchSpellingCount;

// 一段文本 -> 一个开关值：收下的拼法就是那张表，大小写敏感（表里怎么写就怎么收）。
bool parse_switch(const std::string& text, Switch* out);

// 一个开关值 -> 它的**规范文本**（"on" / "off"）。写回只有这一处。
const char* switch_canonical_text(Switch value);

// 这一类值的**名字**：声明表里那一格与拒词里那句人话用的是同一个字（"switch"）。
const char* switch_type_name();

// 拒词里那句人话：由那张表拼出来（不是第二份手写清单），同一组的拼法写成 "a/b"。
std::string switch_expectation();

// 全仓「这一格没点名」的那一个字（"None"）：闸放行它（它不代表任何一类值），而**开关这一类值**把它
// 与"缺席 / 空串"归成同一条规矩（见 parse_switch_or_default）。这个字只有这一处 —— 闸读的也是它。
const char* reserved_none_text();

// 一段文本 -> 一个开关值：收下的拼法还是那张表（parse_switch 那一问），而"这一格没点名"（缺席 /
// 空串 / 保留字 None）给出调用点那一支默认值。读不出来的文本返回 false —— "没点名"与"点了名但读不
// 出来"是两件事：前者是默认值，后者由调用点自己具名拒绝（它点哪个名、报哪个码不改）。
//
// 四个算子实现读的是**这一处**：这条规矩只有一个出处，它们不各写一份。
bool parse_switch_or_default(const std::string& text, Switch fallback, Switch* out);

}  // namespace mmdm
