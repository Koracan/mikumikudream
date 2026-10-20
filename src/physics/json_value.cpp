#include "physics/json_value.h"

#include <cstdlib>

namespace mmdm {
namespace pjson {

const Value *Value::find(const std::string &key) const {
    for (const auto &member : members) {
        if (member.first == key)
            return &member.second;
    }
    return nullptr;
}

const char *Value::kind_name() const {
    switch (kind) {
    case Kind::Null:
        return "null";
    case Kind::Bool:
        return "bool";
    case Kind::Number:
        return "number";
    case Kind::String:
        return "string";
    case Kind::Array:
        return "array";
    case Kind::Object:
        return "object";
    }
    return "?";
}

namespace {

class Parser {
  public:
    explicit Parser(const std::string &text) : text_(text) {}

    bool run(Value &out, std::string &error) {
        skip_space();
        if (!parse_value(out, 0)) {
            error = error_;
            return false;
        }
        skip_space();
        if (pos_ != text_.size()) {
            error = where() + ": unexpected trailing bytes after the top-level value";
            return false;
        }
        return true;
    }

  private:
    static constexpr int kMaxDepth = 32;

    const std::string &text_;
    std::size_t pos_ = 0;
    std::string error_;

    std::string where() const {
        std::size_t line = 1, column = 1;
        for (std::size_t i = 0; i < pos_ && i < text_.size(); ++i) {
            if (text_[i] == '\n') {
                ++line;
                column = 1;
            } else {
                ++column;
            }
        }
        return "line " + std::to_string(line) + " column " + std::to_string(column);
    }

    bool fail(const std::string &what) {
        error_ = where() + ": " + what;
        return false;
    }

    bool eof() const { return pos_ >= text_.size(); }
    char peek() const { return eof() ? '\0' : text_[pos_]; }

    void skip_space() {
        while (!eof()) {
            const char c = text_[pos_];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') {
                ++pos_;
            } else {
                break;
            }
        }
    }

    bool literal(const char *word) {
        const std::size_t n = std::char_traits<char>::length(word);
        if (text_.compare(pos_, n, word) != 0)
            return false;
        pos_ += n;
        return true;
    }

    bool parse_value(Value &out, int depth) {
        if (depth > kMaxDepth)
            return fail("nesting is too deep");
        skip_space();
        if (eof())
            return fail("expected a value, got end of file");
        switch (peek()) {
        case '{':
            return parse_object(out, depth);
        case '[':
            return parse_array(out, depth);
        case '"': {
            out.kind = Value::Kind::String;
            return parse_string(out.text);
        }
        case 't':
            if (!literal("true"))
                return fail("expected true");
            out.kind = Value::Kind::Bool;
            out.boolean = true;
            return true;
        case 'f':
            if (!literal("false"))
                return fail("expected false");
            out.kind = Value::Kind::Bool;
            out.boolean = false;
            return true;
        case 'n':
            if (!literal("null"))
                return fail("expected null");
            out.kind = Value::Kind::Null;
            return true;
        default:
            return parse_number(out);
        }
    }

    bool parse_object(Value &out, int depth) {
        out.kind = Value::Kind::Object;
        ++pos_;
        skip_space();
        if (peek() == '}') {
            ++pos_;
            return true;
        }
        for (;;) {
            skip_space();
            if (peek() != '"')
                return fail("expected a \"key\" in the object");
            std::string key;
            if (!parse_string(key))
                return false;
            skip_space();
            if (peek() != ':')
                return fail("expected ':' after the object key");
            ++pos_;
            Value member;
            if (!parse_value(member, depth + 1))
                return false;
            out.members.emplace_back(std::move(key), std::move(member));
            skip_space();
            if (peek() == ',') {
                ++pos_;
                continue;
            }
            if (peek() == '}') {
                ++pos_;
                return true;
            }
            return fail("expected ',' or '}' in the object");
        }
    }

    bool parse_array(Value &out, int depth) {
        out.kind = Value::Kind::Array;
        ++pos_;
        skip_space();
        if (peek() == ']') {
            ++pos_;
            return true;
        }
        for (;;) {
            Value item;
            if (!parse_value(item, depth + 1))
                return false;
            out.array.push_back(std::move(item));
            skip_space();
            if (peek() == ',') {
                ++pos_;
                continue;
            }
            if (peek() == ']') {
                ++pos_;
                return true;
            }
            return fail("expected ',' or ']' in the array");
        }
    }

    bool parse_string(std::string &out) {
        ++pos_;
        out.clear();
        while (!eof()) {
            const char c = text_[pos_++];
            if (c == '"')
                return true;
            if (c != '\\') {
                out.push_back(c);
                continue;
            }
            if (eof())
                return fail("unterminated escape in the string");
            const char esc = text_[pos_++];
            switch (esc) {
            case '"':
                out.push_back('"');
                break;
            case '\\':
                out.push_back('\\');
                break;
            case '/':
                out.push_back('/');
                break;
            case 'b':
                out.push_back('\b');
                break;
            case 'f':
                out.push_back('\f');
                break;
            case 'n':
                out.push_back('\n');
                break;
            case 'r':
                out.push_back('\r');
                break;
            case 't':
                out.push_back('\t');
                break;
            case 'u': {
                unsigned code = 0;
                for (int i = 0; i < 4; ++i) {
                    if (eof())
                        return fail("truncated \\u escape");
                    const char h = text_[pos_++];
                    code <<= 4;
                    if (h >= '0' && h <= '9')
                        code |= static_cast<unsigned>(h - '0');
                    else if (h >= 'a' && h <= 'f')
                        code |= static_cast<unsigned>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F')
                        code |= static_cast<unsigned>(h - 'A' + 10);
                    else
                        return fail("bad hex digit in a \\u escape");
                }
                append_utf8(out, code);
                break;
            }
            default:
                return fail("unknown escape in the string");
            }
        }
        return fail("unterminated string");
    }

    static void append_utf8(std::string &out, unsigned code) {
        if (code <= 0x7F) {
            out.push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
    }

    bool parse_number(Value &out) {
        const std::size_t begin = pos_;
        if (peek() == '-')
            ++pos_;
        if (eof())
            return fail("expected a number");
        if (peek() == '0') {
            ++pos_;
        } else if (peek() >= '1' && peek() <= '9') {
            while (!eof() && peek() >= '0' && peek() <= '9')
                ++pos_;
        } else {
            return fail("expected a number");
        }
        if (peek() == '.') {
            ++pos_;
            if (eof() || peek() < '0' || peek() > '9')
                return fail("expected digits after '.'");
            while (!eof() && peek() >= '0' && peek() <= '9')
                ++pos_;
        }
        if (peek() == 'e' || peek() == 'E') {
            ++pos_;
            if (peek() == '+' || peek() == '-')
                ++pos_;
            if (eof() || peek() < '0' || peek() > '9')
                return fail("expected digits in the exponent");
            while (!eof() && peek() >= '0' && peek() <= '9')
                ++pos_;
        }
        const std::string token = text_.substr(begin, pos_ - begin);
        out.kind = Value::Kind::Number;
        out.number = std::strtod(token.c_str(), nullptr);
        return true;
    }
};

}

bool parse(const std::string &text, Value &out, std::string &error) {
    std::string body = text;
    if (body.size() >= 3 && static_cast<unsigned char>(body[0]) == 0xEF &&
        static_cast<unsigned char>(body[1]) == 0xBB && static_cast<unsigned char>(body[2]) == 0xBF) {
        body.erase(0, 3);
    }
    Parser parser(body);
    out = Value{};
    return parser.run(out, error);
}

}
}
