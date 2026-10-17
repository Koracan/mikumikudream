// 「摘要算子叫什么」与「它接受哪几个作用域」这两件事**只有这一份**。
//
// 上面坐着的都是这一份的读者，各人取自己那一格：
//   * 算子自己的声明（src/session/content_digest_operator.cpp）：名字、scope 的**合法取值**
//     与判词 —— 都从这张表拼出来；
//   * 会话上那些动作的声明表（src/session/session_decls.cpp 的 digest）：scope 那一格的闭集就是
//     这几个名字（digest_scope_names_text(",")）；
//   * 实现里认作用域：先 `digest_scope_slot()` 取槽位，再按槽位分派，不再抄一份名字 if/else。
//
// 为什么住在这里：读它的两份东西都在这一层 —— 摘要算子的声明与实现
// （content_digest_operator.cpp，它要的宿主视图 DigestSources 的实现也在这一层）与会话上那些
// 动作的声明表（session_decls.cpp 的 digest 那一格）。算子 API 那一层不认识作用域，名单住在那里
// 就只能被两边各抄一份（抄出来的两处一定会漂）。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

//   摘要算子的稳定名：注册表里的名字，也就是会话上那些动作打出去的那个操作数。
constexpr const char* kContentDigestOperatorName = "content_digest";

//   三个作用域。取值是**闭集**：不认识的名字一律具名拒绝，不许静默当成某一个作用域。
constexpr const char* kDigestScopeEditData = "edit_data";
constexpr const char* kDigestScopeViewportBatch = "viewport_batch";
constexpr const char* kDigestScopeFrame = "frame";

struct DigestScopeDecl {
    const char* name;   // "edit_data" / "viewport_batch" / "frame"
    const char* help;   // 一句英文：这一格摘要的是**哪几个字节**（声明与拒绝文本读同一份）
};

// 三个作用域，按声明序。
const std::vector<DigestScopeDecl>& digest_scope_decls();

// 名字 -> 槽位；-1 = 这个名字不认识（调用方据此具名拒绝）。
int digest_scope_slot(const std::string& name);

// 名字本身（表序）。
std::vector<std::string> digest_scope_names();

// 名字拼成一行（声明表那一格与拒绝文本用）；separator 由调用方给（" / " 或 ","）。
std::string digest_scope_names_text(const char* separator);

// 逐个点名的一句英文帮助（算子的 --scope 那一格：一个参数要同时说清三个作用域）。
std::string digest_scope_help_text();

}  // namespace mmdm
