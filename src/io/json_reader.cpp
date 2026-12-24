module;

#include <cerrno>
#include <charconv>
#include <cstddef>
#include <cstdlib>
#include <cstring>
#include <string>
#include <string_view>
#include <utility>
#include <system_error>

module mmdm.json;

import mmdm.text;

namespace mmdm {
namespace json {
namespace {

constexpr int kMaxDepth = 64;

std::string positioned(const std::string &text, std::size_t offset, std::string_view clause) {
    std::size_t line = 1;
    std::size_t column = 1;
    for (std::size_t i = 0; i < offset && i < text.size(); ++i) {
        if (text[i] == '\n') {
            ++line;
            column = 1;
        } else {
            ++column;
        }
    }
    TextBuilder out;
    out.literal("line ")
        .integer(static_cast<long long>(line))
        .literal(" column ")
        .integer(static_cast<long long>(column))
        .literal(": ")
        .literal(clause);
    return out.take();
}

//   A byte is spelled in hex and never copied into the sentence: a text that begins with a byte order mark is refused here,
//   and a refusal that carried that byte would be a sentence no reader of this answer can decode.
std::string an_unexpected_character(unsigned char byte) {
    static constexpr char kDigits[] = "0123456789abcdef";
    TextBuilder out;
    out.literal("unexpected character 0x").push(kDigits[byte >> 4]).push(kDigits[byte & 0x0F]);
    return out.take();
}

struct NotUtf8 {
    std::size_t at = 0;
    std::string clause;
};

//   Every byte of the text is one UTF-8 sequence before any of it is read as JSON. A text whose bytes are not UTF-8 has a
//   reading only through the hex channel a text encoding offers, so taking those bytes here and normalizing them on the
//   way out would rewrite a file nobody asked this layer to change.
bool first_not_utf8(std::string_view text, NotUtf8 *out) {
    const std::size_t size = text.size();
    const auto *const bytes = reinterpret_cast<const unsigned char *>(text.data());
    std::size_t at = 0;
    while (at < size) {
        const unsigned char lead = bytes[at];
        if (lead < 0x80) {
            ++at;
            continue;
        }
        std::size_t extra = 0;
        unsigned int code = 0;
        unsigned int shortest = 0;
        if ((lead & 0xE0u) == 0xC0u) {
            extra = 1;
            code = lead & 0x1Fu;
            shortest = 0x80u;
        } else if ((lead & 0xF0u) == 0xE0u) {
            extra = 2;
            code = lead & 0x0Fu;
            shortest = 0x800u;
        } else if ((lead & 0xF8u) == 0xF0u) {
            extra = 3;
            code = lead & 0x07u;
            shortest = 0x10000u;
        } else {
            out->at = at;
            out->clause = "a byte that begins no UTF-8 sequence";
            return true;
        }
        for (std::size_t step = 1; step <= extra; ++step) {
            if (at + step >= size) {
                out->at = at;
                out->clause = "a sequence this text ends in the middle of";
                return true;
            }
            const unsigned char next = bytes[at + step];
            if ((next & 0xC0u) != 0x80u) {
                TextBuilder why;
                why.literal("a byte at offset ")
                    .integer(static_cast<long long>(at + step))
                    .literal(" that is not the continuation this sequence needs");
                out->at = at;
                out->clause = why.take();
                return true;
            }
            code = (code << 6) | (next & 0x3Fu);
        }
        if (code < shortest) {
            out->at = at;
            out->clause = "an overlong encoding, which a shorter form spells the same code point";
            return true;
        }
        if (code >= 0xD800u && code <= 0xDFFFu) {
            out->at = at;
            out->clause = "a surrogate code point, which no character is";
            return true;
        }
        if (code > 0x10FFFFu) {
            out->at = at;
            out->clause = "a code point past U+10FFFF, the last one a text holds";
            return true;
        }
        at += extra + 1;
    }
    return false;
}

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
        if (depth > kMaxDepth) {
            TextBuilder why;
            why.literal("the text nests deeper than ").integer(kMaxDepth).literal(" levels");
            return fail(err, why.take());
        }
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
        return fail(err, an_unexpected_character(static_cast<unsigned char>(text_[pos_])));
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
            if (out->find(key) != nullptr) {
                TextBuilder why;
                why.literal("duplicate key '").literal(key).literal("'");
                return fail(err, why.take());
            }
            skip_whitespace();
            if (pos_ >= text_.size() || text_[pos_] != ':') {
                TextBuilder why;
                why.literal("expected ':' after key '").literal(key).literal("'");
                return fail(err, why.take());
            }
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
            default: {
                TextBuilder why;
                why.literal("invalid escape '\\").push(escape).literal("'");
                return fail(err, why.take());
            }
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
                value |= static_cast<unsigned int>(c - 'a') + 10u;
            else if (c >= 'A' && c <= 'F')
                value |= static_cast<unsigned int>(c - 'A') + 10u;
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
        bool integer_literal = true;
        if (pos_ < text_.size() && text_[pos_] == '.') {
            integer_literal = false;
            ++pos_;
            if (pos_ >= text_.size() || text_[pos_] < '0' || text_[pos_] > '9')
                return fail(err, "invalid fraction");
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9')
                ++pos_;
        }
        if (pos_ < text_.size() && (text_[pos_] == 'e' || text_[pos_] == 'E')) {
            integer_literal = false;
            ++pos_;
            if (pos_ < text_.size() && (text_[pos_] == '+' || text_[pos_] == '-'))
                ++pos_;
            if (pos_ >= text_.size() || text_[pos_] < '0' || text_[pos_] > '9')
                return fail(err, "invalid exponent");
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9')
                ++pos_;
        }

        const std::string token = text_.substr(start, pos_ - start);
        out->kind = Value::Kind::Number;
        out->integral = false;
        out->integer = 0;
        if (integer_literal) {
            long long as_integer = 0;
            const std::from_chars_result read = std::from_chars(token.data(), token.data() + token.size(), as_integer);
            if (read.ec != std::errc() || read.ptr != token.data() + token.size()) {
                TextBuilder why;
                why.literal("the integer ").literal(token).literal(" does not fit in 64 bits");
                return fail(err, why.take());
            }
            out->integral = true;
            out->integer = as_integer;
        }
        errno = 0;
        char *end = nullptr;
        const double value = std::strtod(token.c_str(), &end);
        if (end == nullptr || *end != '\0' || errno == ERANGE) {
            TextBuilder why;
            why.literal("invalid number '").literal(token).literal("'");
            return fail(err, why.take());
        }
        out->number = value;
        return true;
    }

    bool parse_literal(const char *literal, Value *out, bool boolean, Value::Kind kind, std::string *err) {
        const std::size_t length = std::strlen(literal);
        if (pos_ + length > text_.size() || text_.compare(pos_, length, literal) != 0) {
            TextBuilder why;
            why.literal("invalid literal, expected '").literal(literal).literal("'");
            return fail(err, why.take());
        }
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
        if (err != nullptr)
            *err = positioned(text_, pos_, message);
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

bool text_is_utf8(std::string_view bytes) {
    NotUtf8 broken;
    return !first_not_utf8(bytes, &broken);
}

bool parse(const std::string &text, Value *out, std::string *err) {
    if (out == nullptr)
        return false;
    NotUtf8 broken;
    if (first_not_utf8(text, &broken)) {
        if (err != nullptr) {
            TextBuilder why;
            why.literal("the text stops being UTF-8 at byte offset ")
                .integer(static_cast<long long>(broken.at))
                .literal(": ")
                .literal(broken.clause);
            *err = positioned(text, broken.at, why.value());
        }
        return false;
    }
    Parser parser(text);
    return parser.parse_document(out, err);
}

}
}
