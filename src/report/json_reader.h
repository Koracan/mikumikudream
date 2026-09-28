// 极小的 JSON **读**入器（票 08 拥有 src/report/）。
//
// 为什么需要：manifest 是**我们自己写出去**的 JSON（src/io/json_writer.h 只有写出侧），
// 而 report --verify / report --manifest 必须把它读回来逐字段校验。用一个只读的树 + 明确
// 的「第几行第几列」报错，比按行扫文本可靠得多（字段顺序、转义、嵌套数组都不会被误解）。
//
// 纪律（与 plan §13 的教训同源）：
//   * 严格按 JSON 语法解析，遇到任何不合法输入**失败**，绝不猜；
//   * 重复 key 判为错误（manifest 里出现重复字段说明写入侧坏了，读侧不能挑一个用）；
//   * 未知字段**放过**（向前兼容：票 09 可能会给 manifest 加字段），缺必需字段由调用方逐条报。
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
    // 整数形式（无 '.' / 指数）且落在 long long 内时为 true；用于 bytes / frames / substeps 这类字段的精确比较。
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

    // Object 里按名字取值（重复 key 在解析期已被拒）；不是 Object 或找不到返回 nullptr。
    const Value* find(const std::string& key) const;
    // Array / Object 的元素个数。
    std::size_t size() const { return kind == Kind::Array ? array.size() : object.size(); }
    // Array 下标访问；越界或不是 Array 返回 nullptr。
    const Value* at(std::size_t index) const;
};

// 解析一个完整的 JSON 文档。失败返回 false 并把「第几行第几列 + 原因」写进 err。
bool parse(const std::string& text, Value* out, std::string* err);

}  // namespace json
}  // namespace mmdm
