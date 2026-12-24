module;

#include <cstddef>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

export module mmdm.json;

export namespace mmdm {
namespace json {

struct Value {
    Value() noexcept;

    enum class Kind { Null, Bool, Number, String, Array, Object };

    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    bool integral = false;
    long long integer = 0;
    std::string text;
    std::vector<Value> array;
    std::vector<std::pair<std::string, Value>> object;

    bool is_object() const { return kind == Kind::Object; }
    bool is_array() const { return kind == Kind::Array; }
    bool is_string() const { return kind == Kind::String; }
    bool is_number() const { return kind == Kind::Number; }
    bool is_bool() const { return kind == Kind::Bool; }
    bool is_null() const { return kind == Kind::Null; }

    const Value *find(const std::string &key) const;
    std::size_t size() const { return kind == Kind::Array ? array.size() : object.size(); }
    const Value *at(std::size_t index) const;
};

inline Value::Value() noexcept = default;

bool parse(const std::string &text, Value *out, std::string *err);

//   Whether these bytes are one UTF-8 text: the write side picks a channel by the judgement a reading applies, so a
//   text no reader would take is not written as though it were one.
bool text_is_utf8(std::string_view bytes);

}
}
