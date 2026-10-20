#include "report/json_reader.h"

#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace json {
namespace {

constexpr int kMaxDepth = 64;

class Parser {
  public:
    explicit Parser(const std::string &text) : text_(text) {}

    bool parse_document(Value *out, std::string *err) {
        if (!parse_value(out, 0, err))
            return false;
        skip_whitespace();
        if (pos_ != text_.size())
            return fail(err, "trailing characters after the top-level value");
        return true;
    }

  private:
    bool parse_value(Value *out, int depth, std::string *err) {
        if (depth > kMaxDepth)
            return fail(err, "nesting too deep");
        skip_whitespace();
        if (pos_ >= text_.size())
            return fail(err, "unexpected end of input");
        switch (text_[pos_]) {
        case '{':
            return parse_object(out, depth, err);
        case '[':
            return parse_array(out, depth, err);
        case '"':
            out->kind = Value::Kind::String;
            return parse_string(&out->text, err);
        case 't':
            return parse_literal("true", out, true, Value::Kind::Bool, err);
        case 'f':
            return parse_literal("false", out, false, Value::Kind::Bool, err);
        case 'n':
            return parse_null(out, err);
        default:
            break;
        }
        if (text_[pos_] == '-' || (text_[pos_] >= '0' && text_[pos_] <= '9'))
            return parse_number(out, err);
        return fail(err, std::string("unexpected character '") + text_[pos_] + "'");
    }

    bool parse_object(Value *out, int depth, std::string *err) {
        out->kind = Value::Kind::Object;
        ++pos_;
        skip_whitespace();
        if (pos_ < text_.size() && text_[pos_] == '}') {
            ++pos_;
            return true;
        }
        while (true) {
            skip_whitespace();
            if (pos_ >= text_.size() || text_[pos_] != '"')
                return fail(err, "expected a string key");
            std::string key;
            if (!parse_string(&key, err))
                return false;
            if (out->find(key) != nullptr)
                return fail(err, "duplicate key '" + key + "'");
            skip_whitespace();
            if (pos_ >= text_.size() || text_[pos_] != ':')
                return fail(err, "expected ':' after key '" + key + "'");
            ++pos_;
            Value child;
            if (!parse_value(&child, depth + 1, err))
                return false;
            out->object.emplace_back(key, std::move(child));
            skip_whitespace();
            if (pos_ >= text_.size())
                return fail(err, "unexpected end of input inside an object");
            if (text_[pos_] == ',') {
                ++pos_;
                continue;
            }
            if (text_[pos_] == '}') {
                ++pos_;
                return true;
            }
            return fail(err, "expected ',' or '}' in an object");
        }
    }

    bool parse_array(Value *out, int depth, std::string *err) {
        out->kind = Value::Kind::Array;
        ++pos_;
        skip_whitespace();
        if (pos_ < text_.size() && text_[pos_] == ']') {
            ++pos_;
            return true;
        }
        while (true) {
            Value child;
            if (!parse_value(&child, depth + 1, err))
                return false;
            out->array.push_back(std::move(child));
            skip_whitespace();
            if (pos_ >= text_.size())
                return fail(err, "unexpected end of input inside an array");
            if (text_[pos_] == ',') {
                ++pos_;
                continue;
            }
            if (text_[pos_] == ']') {
                ++pos_;
                return true;
            }
            return fail(err, "expected ',' or ']' in an array");
        }
    }

    bool parse_string(std::string *out, std::string *err) {
        out->clear();
        ++pos_;
        while (true) {
            if (pos_ >= text_.size())
                return fail(err, "unexpected end of input inside a string");
            const unsigned char c = static_cast<unsigned char>(text_[pos_]);
            if (c == '"') {
                ++pos_;
                return true;
            }
            if (c < 0x20)
                return fail(err, "raw control character inside a string");
            if (c != '\\') {
                out->push_back(static_cast<char>(c));
                ++pos_;
                continue;
            }
            ++pos_;
            if (pos_ >= text_.size())
                return fail(err, "unexpected end of input inside an escape");
            const char escape = text_[pos_++];
            switch (escape) {
            case '"':
                out->push_back('"');
                break;
            case '\\':
                out->push_back('\\');
                break;
            case '/':
                out->push_back('/');
                break;
            case 'b':
                out->push_back('\b');
                break;
            case 'f':
                out->push_back('\f');
                break;
            case 'n':
                out->push_back('\n');
                break;
            case 'r':
                out->push_back('\r');
                break;
            case 't':
                out->push_back('\t');
                break;
            case 'u': {
                unsigned int code = 0;
                if (!parse_hex4(&code, err))
                    return false;
                if (code >= 0xD800 && code <= 0xDBFF) {
                    if (pos_ + 1 >= text_.size() || text_[pos_] != '\\' || text_[pos_ + 1] != 'u')
                        return fail(err, "lone high surrogate in \\u escape");
                    pos_ += 2;
                    unsigned int low = 0;
                    if (!parse_hex4(&low, err))
                        return false;
                    if (low < 0xDC00 || low > 0xDFFF)
                        return fail(err, "invalid low surrogate in \\u escape");
                    code = 0x10000u + ((code - 0xD800u) << 10) + (low - 0xDC00u);
                } else if (code >= 0xDC00 && code <= 0xDFFF) {
                    return fail(err, "lone low surrogate in \\u escape");
                }
                append_utf8(out, code);
                break;
            }
            default:
                return fail(err, std::string("invalid escape '\\") + escape + "'");
            }
        }
    }

    bool parse_hex4(unsigned int *out, std::string *err) {
        if (pos_ + 4 > text_.size())
            return fail(err, "truncated \\u escape");
        unsigned int value = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = text_[pos_++];
            value <<= 4;
            if (c >= '0' && c <= '9')
                value |= static_cast<unsigned int>(c - '0');
            else if (c >= 'a' && c <= 'f')
                value |= static_cast<unsigned int>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F')
                value |= static_cast<unsigned int>(c - 'A' + 10);
            else
                return fail(err, "invalid hex digit in \\u escape");
        }
        *out = value;
        return true;
    }

    static void append_utf8(std::string *out, unsigned int code) {
        if (code <= 0x7Fu) {
            out->push_back(static_cast<char>(code));
        } else if (code <= 0x7FFu) {
            out->push_back(static_cast<char>(0xC0u | (code >> 6)));
            out->push_back(static_cast<char>(0x80u | (code & 0x3Fu)));
        } else if (code <= 0xFFFFu) {
            out->push_back(static_cast<char>(0xE0u | (code >> 12)));
            out->push_back(static_cast<char>(0x80u | ((code >> 6) & 0x3Fu)));
            out->push_back(static_cast<char>(0x80u | (code & 0x3Fu)));
        } else {
            out->push_back(static_cast<char>(0xF0u | (code >> 18)));
            out->push_back(static_cast<char>(0x80u | ((code >> 12) & 0x3Fu)));
            out->push_back(static_cast<char>(0x80u | ((code >> 6) & 0x3Fu)));
            out->push_back(static_cast<char>(0x80u | (code & 0x3Fu)));
        }
    }

    bool parse_number(Value *out, std::string *err) {
        const std::size_t start = pos_;
        if (pos_ < text_.size() && text_[pos_] == '-')
            ++pos_;
        if (pos_ >= text_.size() || text_[pos_] < '0' || text_[pos_] > '9')
            return fail(err, "invalid number");
        if (text_[pos_] == '0') {
            ++pos_;
        } else {
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9')
                ++pos_;
        }
        bool integral = true;
        if (pos_ < text_.size() && text_[pos_] == '.') {
            integral = false;
            ++pos_;
            if (pos_ >= text_.size() || text_[pos_] < '0' || text_[pos_] > '9')
                return fail(err, "invalid fraction");
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9')
                ++pos_;
        }
        if (pos_ < text_.size() && (text_[pos_] == 'e' || text_[pos_] == 'E')) {
            integral = false;
            ++pos_;
            if (pos_ < text_.size() && (text_[pos_] == '+' || text_[pos_] == '-'))
                ++pos_;
            if (pos_ >= text_.size() || text_[pos_] < '0' || text_[pos_] > '9')
                return fail(err, "invalid exponent");
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9')
                ++pos_;
        }

        const std::string token = text_.substr(start, pos_ - start);
        errno = 0;
        char *end = nullptr;
        const double value = std::strtod(token.c_str(), &end);
        if (end == nullptr || *end != '\0' || errno == ERANGE)
            return fail(err, "invalid number '" + token + "'");
        out->kind = Value::Kind::Number;
        out->number = value;
        out->integral = false;
        out->integer = 0;
        if (integral) {
            errno = 0;
            char *int_end = nullptr;
            const long long as_int = std::strtoll(token.c_str(), &int_end, 10);
            if (errno != ERANGE && int_end != nullptr && *int_end == '\0') {
                out->integral = true;
                out->integer = as_int;
            }
        }
        return true;
    }

    bool parse_literal(const char *literal, Value *out, bool boolean, Value::Kind kind, std::string *err) {
        const std::size_t length = std::strlen(literal);
        if (pos_ + length > text_.size() || text_.compare(pos_, length, literal) != 0)
            return fail(err, std::string("invalid literal, expected '") + literal + "'");
        pos_ += length;
        out->kind = kind;
        out->boolean = boolean;
        return true;
    }

    bool parse_null(Value *out, std::string *err) {
        if (pos_ + 4 > text_.size() || text_.compare(pos_, 4, "null") != 0)
            return fail(err, "invalid literal, expected 'null'");
        pos_ += 4;
        out->kind = Value::Kind::Null;
        return true;
    }

    void skip_whitespace() {
        while (pos_ < text_.size()) {
            const char c = text_[pos_];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') {
                ++pos_;
            } else {
                break;
            }
        }
    }

    bool fail(std::string *err, const std::string &message) {
        if (err != nullptr) {
            int line = 1;
            int column = 1;
            for (std::size_t i = 0; i < pos_ && i < text_.size(); ++i) {
                if (text_[i] == '\n') {
                    ++line;
                    column = 1;
                } else {
                    ++column;
                }
            }
            char buffer[64];
            std::snprintf(buffer, sizeof(buffer), "line %d column %d: ", line, column);
            *err = std::string(buffer) + message;
        }
        return false;
    }

    const std::string &text_;
    std::size_t pos_ = 0;
};

}

const Value *Value::find(const std::string &key) const {
    if (kind != Kind::Object)
        return nullptr;
    for (const auto &kv : object) {
        if (kv.first == key)
            return &kv.second;
    }
    return nullptr;
}

const Value *Value::at(std::size_t index) const {
    if (kind != Kind::Array || index >= array.size())
        return nullptr;
    return &array[index];
}

bool parse(const std::string &text, Value *out, std::string *err) {
    if (out == nullptr)
        return false;
    Parser parser(text);
    return parser.parse_document(out, err);
}

}
}
