// 的「第几行第几列」报错，比按行扫文本可靠得多（字段顺序、转义、嵌套数组都不会被误解）。
//   * 严格按 JSON 语法解析，遇到任何不合法输入**失败**，绝不猜；
//   * 重复 key 判为错误（manifest 里出现重复字段说明写入侧坏了，读侧不能挑一个用）；
#pragma once

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace json {

struct Value {
    enum class Kind { Null, Bool, Number, String, Array, Object };

    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    bool integral = false;
    long long integer = 0;
    std::string text;                                   // String
    std::vector<Value> array;                           // Array
    std::vector<std::pair<std::string, Value>> object;  // Object（保持文件里的顺序）

    bool is_object() const { return kind == Kind::Object; }
    bool is_array() const { return kind == Kind::Array; }
    bool is_string() const { return kind == Kind::String; }
    bool is_number() const { return kind == Kind::Number; }
    bool is_bool() const { return kind == Kind::Bool; }
    bool is_null() const { return kind == Kind::Null; }

    const Value* find(const std::string& key) const;
    std::size_t size() const { return kind == Kind::Array ? array.size() : object.size(); }
    const Value* at(std::size_t index) const;
};

bool parse(const std::string& text, Value* out, std::string* err);

}  // namespace json
}  // namespace mmdm
