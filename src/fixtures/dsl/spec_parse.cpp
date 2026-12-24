import mmdm.pmx;
import mmdm.vmd;
import mmdm.text;
#include "fixtures/dsl/spec_language.h"

#include "fixtures/number_spelling.h"
#include "fixtures/probe.h"

#include <cmath>
#include <cstdlib>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

bool number_char(char c) { return (c >= '0' && c <= '9') || c == '+' || c == '-' || c == '.' || c == 'e' || c == 'E'; }

bool word_char(char c) { return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-'; }

bool parse_number(const std::string &text, double *out) {
    if (text.empty())
        return false;
    bool digit = false;
    for (char c : text) {
        if (!number_char(c))
            return false;
        if (c >= '0' && c <= '9')
            digit = true;
    }
    if (!digit)
        return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

bool parse_word(const std::string &text) {
    if (text.empty())
        return false;
    for (char c : text) {
        if (!word_char(c))
            return false;
    }
    return true;
}

std::string join_words(const std::vector<std::string> &words) {
    std::string out;
    for (const std::string &word : words)
        out = out.empty() ? word : out + ", " + word;
    return out;
}

std::string describe(const Value &value) {
    if (value.quoted)
        return "a quoted text";
    if (!value.numbers.empty())
        return json::integer(value.numbers.size()) + " number(s)";
    if (!value.words.empty())
        return "the word(s) " + join_words(value.words);
    if (value.tuple)
        return "an empty tuple";
    return "\"" + value.text + "\"";
}

// 行尾的 # 注释：引号里的 # 是正文。
void strip_comment(std::string &line) {
    bool quoted = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char c = line[i];
        if (c == '"') {
            quoted = !quoted;
        } else if (c == '#' && !quoted) {
            line.resize(i);
            return;
        }
    }
}

bool separator(char c) { return c == ' ' || c == '\t' || c == '\r'; }

// 一个元组是一个 token：括号里的空格是给人读的，不是分隔字段的。
std::vector<std::string> split_tokens(const std::string &line) {
    std::vector<std::string> out;
    std::size_t i = 0;
    while (i < line.size()) {
        while (i < line.size() && separator(line[i]))
            ++i;
        if (i >= line.size())
            break;
        const std::size_t start = i;
        bool quoted = false;
        int depth = 0;
        while (i < line.size()) {
            const char c = line[i];
            if (c == '"') {
                quoted = !quoted;
                ++i;
                continue;
            }
            if (!quoted && c == '(') {
                ++depth;
                ++i;
                continue;
            }
            if (!quoted && c == ')') {
                if (depth > 0)
                    --depth;
                ++i;
                continue;
            }
            if (!quoted && depth == 0 && separator(c))
                break;
            ++i;
        }
        out.push_back(line.substr(start, i - start));
    }
    return out;
}

std::string trimmed(const std::string &text) {
    std::size_t first = 0;
    std::size_t last = text.size();
    while (first < last && separator(text[first]))
        ++first;
    while (last > first && separator(text[last - 1]))
        --last;
    return text.substr(first, last - first);
}

bool field_name_char(char c) { return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_'; }

bool split_key_value(const std::string &token, std::string *key, std::string *raw, std::string *why) {
    const std::size_t at = token.find('=');
    if (at == std::string::npos || at == 0 || at + 1 >= token.size()) {
        *why = "expected field=<value>, got \"" + token + "\"";
        return false;
    }
    *key = token.substr(0, at);
    for (char c : *key) {
        if (!field_name_char(c)) {
            *why = "a field name is lower-case letters, digits and '_': got \"" + *key + "\"";
            return false;
        }
    }
    *raw = token.substr(at + 1);
    return true;
}

// 一个元组要么是一串数（位置、颜色、曲线），要么是一串符号词（flags）：两种混在一起没有落点。
bool parse_value(const std::string &raw, Value *value, std::string *why) {
    value->numbers.clear();
    value->words.clear();
    value->text.clear();
    value->quoted = false;
    value->tuple = false;
    if (raw[0] == '"') {
        if (raw.size() < 2 || raw.back() != '"') {
            *why = "a quoted text is closed by a quote on the same token";
            return false;
        }
        value->quoted = true;
        value->text = raw.substr(1, raw.size() - 2);
        return true;
    }
    if (raw[0] == '(') {
        if (raw.size() < 2 || raw.back() != ')') {
            *why = "a tuple is closed by ')' on the same token";
            return false;
        }
        value->tuple = true;
        const std::string inner = raw.substr(1, raw.size() - 2);
        if (inner.empty())
            return true;
        std::size_t start = 0;
        while (true) {
            const std::size_t comma = inner.find(',', start);
            const std::string part =
                trimmed(inner.substr(start, comma == std::string::npos ? std::string::npos : comma - start));
            double number = 0.0;
            if (parse_number(part, &number)) {
                value->numbers.push_back(number);
            } else if (parse_word(part)) {
                value->words.push_back(part);
            } else {
                *why = "a tuple holds numbers or symbol words separated by commas, got \"" + part + "\"";
                return false;
            }
            if (comma == std::string::npos)
                break;
            start = comma + 1;
        }
        if (!value->numbers.empty() && !value->words.empty()) {
            *why = "a tuple holds either numbers or symbol words, not both";
            return false;
        }
        return true;
    }
    value->text = raw;
    double number = 0.0;
    if (parse_number(raw, &number))
        value->numbers.push_back(number);
    return true;
}

std::string choice_words(const FieldRow &row) {
    std::string out;
    for (const Choice *choice = row.choices; choice != nullptr && choice->word != nullptr; ++choice)
        out = out.empty() ? std::string(choice->word) : out + ", " + choice->word;
    return out;
}

bool put_small(const FieldRow &row, void *slot, std::int32_t value, std::string *why) {
    switch (row.width) {
    case 1:
        *static_cast<std::uint8_t *>(slot) = static_cast<std::uint8_t>(value);
        return true;
    case 2:
        *static_cast<std::uint16_t *>(slot) = static_cast<std::uint16_t>(value);
        return true;
    case 4:
        *static_cast<std::int32_t *>(slot) = value;
        return true;
    default:
        break;
    }
    *why = "this field's table row names no width for its value";
    return false;
}

bool put_numbers(const FieldRow &row, const Value &value, void *slot, std::string *why) {
    if (value.quoted || value.numbers.size() != row.count) {
        *why = "takes " + json::integer(row.count) + " number(s), got " + describe(value);
        return false;
    }
    float *target = static_cast<float *>(slot);
    for (std::size_t i = 0; i < row.count; ++i)
        target[i] = static_cast<float>(value.numbers[i]);
    return true;
}

template <typename T>
bool put_integers(const FieldRow &row, const Value &value, void *slot, std::string *why, const char *what, double low,
                  double high) {
    if (value.quoted || value.numbers.size() != row.count) {
        *why = std::string("takes ") + what + ", got " + describe(value);
        return false;
    }
    for (double raw : value.numbers) {
        if (std::floor(raw) != raw) {
            *why = std::string("takes ") + what + ", got " + spelled_number(raw);
            return false;
        }
        if (raw < low || raw > high) {
            *why = std::string("is out of range for ") + what + ": " + spelled_number(raw);
            return false;
        }
    }
    T *target = static_cast<T *>(slot);
    for (std::size_t i = 0; i < row.count; ++i)
        target[i] = static_cast<T>(value.numbers[i]);
    return true;
}

// 一个符号名落到那串文本上：这份规格自己声明的名字先说，语言自己的标准名后说；两处都没有就是个错。
bool symbol_text(const SpecFile &spec, const Value &value, std::string *text, std::string *why) {
    if (!value.quoted) {
        *why = "a name is one quoted symbol, e.g. \"bone.center\" or a name this file declares";
        return false;
    }
    for (const SpecSymbol &declared : spec.symbols) {
        if (declared.symbol != value.text)
            continue;
        *text = declared.text;
        return true;
    }
    if (const char *standard = standard_name(value.text)) {
        *text = standard;
        return true;
    }
    const std::string declared = declared_symbols(spec);
    *why = "no such symbol: \"" + value.text + "\"" +
           (declared.empty() ? std::string(" (this file declares none)") : " (this file declares: " + declared + ")") +
           "; the language's standard names are: " + standard_names();
    return false;
}

// 一个下标字段指的那条记录必须已经在上面写过：声明顺序就是写出顺序，所以没有第二遍解析去补前向引用。
template <typename T>
bool find_index(const std::vector<T> &items, const std::string &name, std::int32_t *index, const char *what,
                std::string *why) {
    std::int32_t found = -1;
    for (std::size_t i = 0; i < items.size(); ++i) {
        if (items[i].name != name)
            continue;
        if (found >= 0) {
            *why = std::string("more than one ") + what +
                   " above this line carries that name: an index into a set of duplicates is not a fact";
            return false;
        }
        found = static_cast<std::int32_t>(i);
    }
    if (found < 0) {
        *why = std::string("no ") + what +
               " above this line carries that name (declaration order is write order, so that record comes first)";
        return false;
    }
    *index = found;
    return true;
}

bool resolve_ref(const SpecFile &spec, RefKind kind, const std::string &name, std::int32_t *index, std::string *why) {
    switch (kind) {
    case RefKind::kBone:
        return find_index(spec.pmx.bones, name, index, "bone", why);
    case RefKind::kMorph:
        return find_index(spec.pmx.morphs, name, index, "morph", why);
    case RefKind::kRigidBody:
        return find_index(spec.pmx.rigid_bodies, name, index, "rigid body", why);
    case RefKind::kMaterial:
        return find_index(spec.pmx.materials, name, index, "material", why);
    case RefKind::kFrame:
        return find_index(spec.pmx.frames, name, index, "display frame", why);
    case RefKind::kSoftBody:
        return find_index(spec.pmx.soft_bodies, name, index, "soft body", why);
    case RefKind::kNone:
        break;
    }
    *why = "this index field names no record kind in its table row";
    return false;
}

bool put_ref(const FieldRow &row, const Value &value, void *slot, const SpecFile &spec, std::string *why) {
    std::int32_t index = -1;
    if (value.quoted) {
        std::string name;
        if (!symbol_text(spec, value, &name, why))
            return false;
        if (!resolve_ref(spec, row.ref, name, &index, why))
            return false;
    } else if (!value.tuple && value.numbers.empty() && value.text == "none") {
        index = -1;
    } else {
        *why = "takes one quoted symbol (the record it points at: a name declared above or a standard name), or the "
               "word none for -1, got " +
               describe(value);
        return false;
    }
    *static_cast<std::int32_t *>(slot) = index;
    return true;
}

bool apply_field(const FieldRow &row, const Value &value, void *slot, SpecFile &spec, std::string *why) {
    switch (row.kind) {
    case FieldKind::kFloat:
        return put_numbers(row, value, slot, why);
    case FieldKind::kInt32: {
        // 一个多格的整数域（tri 的 indices 是这门语言里唯一一个）不能让「一个整数」把三格说成一格。
        const std::string what =
            row.count == 1 ? std::string("one 32-bit integer") : json::integer(row.count) + " 32-bit integers";
        return put_integers<std::int32_t>(row, value, slot, why, what.c_str(), -2147483648.0, 2147483647.0);
    }
    case FieldKind::kUInt32:
        return put_integers<std::uint32_t>(row, value, slot, why, "one 32-bit unsigned integer", 0.0, 4294967295.0);
    case FieldKind::kUInt16:
        return put_integers<std::uint16_t>(row, value, slot, why, "one 16-bit unsigned integer", 0.0, 65535.0);
    case FieldKind::kUInt8:
        return put_integers<std::uint8_t>(row, value, slot, why, "one byte", 0.0, 255.0);
    case FieldKind::kName: {
        std::string name;
        if (!symbol_text(spec, value, &name, why))
            return false;
        *static_cast<std::string *>(slot) = name;
        return true;
    }
    case FieldKind::kText: {
        if (!value.quoted) {
            *why = "a text value is quoted, e.g. \"one bone\"";
            return false;
        }
        *static_cast<std::string *>(slot) = value.text;
        return true;
    }
    case FieldKind::kChoice: {
        if (value.quoted || value.tuple || !value.numbers.empty() || value.text.empty() || row.choices == nullptr) {
            *why = "takes one word, got " + describe(value);
            return false;
        }
        for (const Choice *choice = row.choices; choice->word != nullptr; ++choice) {
            if (value.text == choice->word)
                return put_small(row, slot, choice->value, why);
        }
        *why = "no such word: \"" + value.text + "\" (this field takes: " + choice_words(row) + ")";
        return false;
    }
    case FieldKind::kFlags: {
        if (value.quoted || !value.numbers.empty() || row.choices == nullptr) {
            *why = "takes flag words, e.g. (rotatable, movable), got " + describe(value);
            return false;
        }
        std::vector<std::string> words = value.words;
        if (!value.tuple && !value.text.empty())
            words.push_back(value.text);
        std::int32_t bits = 0;
        for (const std::string &word : words) {
            bool found = false;
            for (const Choice *choice = row.choices; choice->word != nullptr; ++choice) {
                if (word != choice->word)
                    continue;
                bits |= choice->value;
                found = true;
                break;
            }
            if (!found) {
                *why = "no such flag: \"" + word + "\" (this field takes: " + choice_words(row) + ")";
                return false;
            }
        }
        return put_small(row, slot, bits, why);
    }
    case FieldKind::kBool: {
        if (value.quoted || value.tuple || !value.numbers.empty()) {
            *why = "takes true or false, got " + describe(value);
            return false;
        }
        if (value.text != "true" && value.text != "false") {
            *why = "takes true or false, got \"" + value.text + "\"";
            return false;
        }
        *static_cast<bool *>(slot) = value.text == "true";
        return true;
    }
    case FieldKind::kRef:
        return put_ref(row, value, slot, spec, why);
    case FieldKind::kWord: {
        // 一个词落进 std::string：这一格不是 POD 的字段，而是这份规格对自己的声明，词表就是它的值域。
        if (value.quoted || value.tuple || !value.numbers.empty() || value.text.empty() || row.choices == nullptr) {
            *why = "takes one word, got " + describe(value);
            return false;
        }
        for (const Choice *choice = row.choices; choice->word != nullptr; ++choice) {
            if (value.text == choice->word) {
                *static_cast<std::string *>(slot) = value.text;
                return true;
            }
        }
        *why = "no such word: \"" + value.text + "\" (this field takes: " + choice_words(row) + ")";
        return false;
    }
    case FieldKind::kBezier: {
        // 四个数就是 VmdBezier 自己那四格（x1 y1 x2 y2），打包成文件里的次序是写侧的事，规格不预先转置。
        if (value.quoted || value.numbers.size() != 4) {
            *why = "takes four whole numbers (x1, y1, x2, y2) in 0..255, got " + describe(value);
            return false;
        }
        for (double raw : value.numbers) {
            if (std::floor(raw) != raw || raw < 0.0 || raw > 255.0) {
                *why = "a curve control point is a whole number in 0..255, got " + spelled_number(raw);
                return false;
            }
        }
        io::VmdBezier *target = static_cast<io::VmdBezier *>(slot);
        target->x1 = static_cast<std::uint8_t>(value.numbers[0]);
        target->y1 = static_cast<std::uint8_t>(value.numbers[1]);
        target->x2 = static_cast<std::uint8_t>(value.numbers[2]);
        target->y2 = static_cast<std::uint8_t>(value.numbers[3]);
        return true;
    }
    }
    *why = "this field kind has no writer";
    return false;
}

bool valid_id(const std::string &id) {
    if (id.empty() || id[0] == '.')
        return false;
    for (char c : id) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_';
        if (!ok)
            return false;
    }
    return true;
}

bool fail(SpecDiagnostic *error, const std::string &path, int line, const std::string &text) {
    if (error != nullptr) {
        error->path = path;
        error->line = line;
        error->text = text;
    }
    return false;
}

}

void emit_quad(SpecFile &spec, const QuadParams &params) {
    const float corners[4][2] = {{-1.0f, -1.0f}, {1.0f, -1.0f}, {1.0f, 1.0f}, {-1.0f, 1.0f}};
    const float uvs[4][2] = {{0.0f, 1.0f}, {1.0f, 1.0f}, {1.0f, 0.0f}, {0.0f, 0.0f}};
    const std::size_t first = spec.pmx.vertices.size();
    for (int i = 0; i < 4; ++i) {
        io::PmxVertex vertex;
        for (int axis = 0; axis < 3; ++axis) {
            vertex.position[axis] = params.center[axis] + params.right[axis] * corners[i][0] * params.half[0] +
                                    params.up[axis] * corners[i][1] * params.half[1];
            vertex.normal[axis] = params.normal[axis];
        }
        vertex.uv[0] = uvs[i][0];
        vertex.uv[1] = uvs[i][1];
        vertex.skinning.type = io::PmxSkinningType::BDef1;
        vertex.skinning.bone_index[0] = params.bone;
        vertex.skinning.bone_weight[0] = 1.0f;
        spec.pmx.vertices.push_back(vertex);
    }
    const std::int32_t a = static_cast<std::int32_t>(first);
    if (params.winding == 0) {
        spec.pmx.indices.insert(spec.pmx.indices.end(), {a + 0, a + 1, a + 2, a + 0, a + 2, a + 3});
    } else {
        spec.pmx.indices.insert(spec.pmx.indices.end(), {a + 2, a + 1, a + 0, a + 3, a + 2, a + 0});
    }
}

void emit_tri(SpecFile &spec, const TriParams &params) {
    spec.pmx.indices.insert(spec.pmx.indices.end(), {params.indices[0], params.indices[1], params.indices[2]});
}

bool parse_spec_text(const std::string &path, const std::string &text, SpecFile &out, SpecDiagnostic *error) {
    out = SpecFile{};
    int fixture_line = 0;
    int line_number = 0;
    std::size_t at = 0;
    while (at <= text.size()) {
        std::size_t end = text.find('\n', at);
        if (end == std::string::npos)
            end = text.size();
        std::string line = text.substr(at, end - at);
        at = end + 1;
        ++line_number;
        strip_comment(line);
        const std::vector<std::string> tokens = split_tokens(line);
        if (tokens.empty())
            continue;
        const std::string &head = tokens[0];
        if (head.find('=') != std::string::npos)
            return fail(error, path, line_number,
                        "the first token of a line is a record keyword (" + record_keywords() + "), got \"" + head +
                            "\"");
        if (head == "fixture") {
            if (fixture_line != 0)
                return fail(error, path, line_number,
                            "the fixture line comes once (the first one was line " + json::integer(fixture_line) + ")");
            if (tokens.size() != 2)
                return fail(error, path, line_number, "fixture takes one id, e.g. fixture one-bone-block");
            if (!valid_id(tokens[1]))
                return fail(error, path, line_number,
                            "a fixture id is lower-case letters, digits, '.' and '-', and it names <id>.pmx and "
                            "<id>.vmd: got \"" +
                                tokens[1] + "\"");
            fixture_line = line_number;
            out.id = tokens[1];
            continue;
        }
        if (head == "symbol") {
            if (tokens.size() != 4 || tokens[2] != "=")
                return fail(error, path, line_number,
                            "a symbol line names one alias and one text: symbol \"bone.block\" = \"block\"");
            std::string why;
            Value alias;
            Value text;
            if (!parse_value(tokens[1], &alias, &why) || !alias.quoted)
                return fail(error, path, line_number, "symbol: the alias is one quoted symbol, e.g. \"bone.block\"");
            if (!parse_value(tokens[3], &text, &why) || !text.quoted || text.text.empty())
                return fail(error, path, line_number,
                            "symbol: the text is one quoted and non-empty text, e.g. \"block\"");
            if (standard_name(alias.text) != nullptr)
                return fail(error, path, line_number,
                            "the symbol \"" + alias.text +
                                "\" is one of the language's standard names: that name has its text there, and a "
                                "fixture declaring it again would give it two sources");
            for (const SpecSymbol &declared : out.symbols) {
                if (declared.symbol != alias.text)
                    continue;
                return fail(error, path, line_number,
                            "the symbol \"" + alias.text + "\" is declared twice (the first one is line " +
                                json::integer(declared.line) + ")");
            }
            out.symbols.push_back(SpecSymbol{alias.text, text.text, line_number});
            continue;
        }
        const RecordRow *record = find_record(head);
        if (record == nullptr)
            return fail(error, path, line_number,
                        "unknown record \"" + head + "\" (the language has: " + record_keywords() + ")");
        if (record->declaration)
            out.declaration_line = line_number;
        RecordElement element;
        std::vector<std::uint8_t> named(record->fields.count, 0);
        void *base = record->open(out, element);
        for (std::size_t i = 1; i < tokens.size(); ++i) {
            std::string key;
            std::string raw;
            std::string why;
            if (!split_key_value(tokens[i], &key, &raw, &why))
                return fail(error, path, line_number, head + ": " + why);
            const FieldRow *row = find_field(record->fields, key);
            if (row == nullptr)
                return fail(error, path, line_number,
                            head + ": unknown field \"" + key + "\" (a " + head +
                                " record takes: " + field_names(record->fields) + ")");
            Value value;
            if (!parse_value(raw, &value, &why))
                return fail(error, path, line_number, head + ": " + key + ": " + why);
            if (!apply_field(*row, value, row->slot(base), out, &why))
                return fail(error, path, line_number, head + ": " + key + ": " + why);
            named[static_cast<std::size_t>(row - record->fields.rows)] = 1;
        }
        if (record->complete) {
            std::string missing;
            for (std::size_t i = 0; i < record->fields.count; ++i)
                if (named[i] == 0)
                    missing =
                        missing.empty() ? record->fields.rows[i].name : missing + ", " + record->fields.rows[i].name;
            if (!missing.empty())
                return fail(
                    error, path, line_number,
                    head + ": this record names every field of its table (nothing is defaulted), missing: " + missing);
        }
        std::string why;
        const RecordLine named_line{*record, named};
        if (!record->close(out, named_line, element, &why))
            return fail(error, path, line_number, head + ": " + why);
    }
    if (out.id.empty())
        return fail(error, path, 1, "no fixture line: the first line names the fixture, e.g. fixture one-bone-block");
    if (!out.has_pmx)
        return fail(error, path, fixture_line, "declares no pmx record: a fixture is a model and a motion");
    if (!out.has_vmd)
        return fail(error, path, fixture_line, "declares no vmd record: a fixture is a model and a motion");
    // 通道纪律在解析之后、写第一个字节之前判：声明与内容不符的规格一份产物都不留。
    const std::string problem = channel_discipline_problem(out);
    if (!problem.empty())
        return fail(error, path, out.declaration_line, "vmd: " + problem);
    return true;
}

bool parse_spec_file(const std::string &path, SpecFile &out, SpecDiagnostic *error) {
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!read_file_bytes(path, bytes, &read_error)) {
        if (error != nullptr) {
            error->path = path;
            error->line = 0;
            error->text = read_error;
        }
        return false;
    }
    return parse_spec_text(path, std::string(bytes.begin(), bytes.end()), out, error);
}

}
}
}
