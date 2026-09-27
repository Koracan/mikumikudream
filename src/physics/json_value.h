// 极小的 JSON 解析器（票 05）：只用来读物理 profile 文件。
//
// 为什么自己写：profile 是**要被人手改的数据**，所以格式必须严格校验（缺字段、类型写错、
// schema 不认识都要报错并指出位置），而为了几个字段引第三方 JSON 依赖不值（ADR-0002 只加了 protobuf-c 且关掉了）。
// 只读、不做 DOM 写回：对象成员**保序**，这样「未知键」的 [WARN] 能按文件顺序报告。
#pragma once

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace pjson {

struct Value {
    enum class Kind { Null, Bool, Number, String, Array, Object };

    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    std::string text;                                     // String 的值（原样字节）
    std::vector<Value> array;                             // Array
    std::vector<std::pair<std::string, Value>> members;   // Object

    bool is_null() const { return kind == Kind::Null; }
    bool is_bool() const { return kind == Kind::Bool; }
    bool is_number() const { return kind == Kind::Number; }
    bool is_string() const { return kind == Kind::String; }
    bool is_array() const { return kind == Kind::Array; }
    bool is_object() const { return kind == Kind::Object; }

    // 对象成员查找（不存在返回 nullptr）
    const Value* find(const std::string& key) const;
    const char* kind_name() const;
};

// 解析失败返回 false，error 写明「第几行第几列：期望什么」。允许多余的空白。
bool parse(const std::string& text, Value& out, std::string& error);

}  // namespace pjson
}  // namespace mmdm
