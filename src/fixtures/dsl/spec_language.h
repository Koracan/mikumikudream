#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace dsl {

struct SpecFile;

// 一个值的落点：今天只有字面量往里写。表达式接进来时换的是这一格的生产者，解析器与写侧不动。
struct Value {
    std::vector<double> numbers;
    std::string text;
    bool quoted = false;
};

// 字段的值域就是它落进 POD 的那一格：kind 说的是怎么写，不是哪个字段。
enum class FieldKind : std::uint8_t {
    kFloat,
    kInt32,
    kUInt32,
    kUInt16,
    kUInt8,
    kName,
    kText,
    kChoice,
    kBone,
    kBezier,
};

struct Choice {
    const char *word;
    std::int32_t value;
};

using SlotAccessor = void *(*)(void *base);

struct FieldRow {
    const char *name;
    FieldKind kind;
    SlotAccessor slot;
    std::uint8_t count;
    const Choice *choices;
};

struct FieldTable {
    const FieldRow *rows;
    std::size_t count;
};

// 这一行的字段落点：槽里装着这一行元素的默认值，close 把它交给 POD（向量记录 push，quad 长出顶点与索引）。
struct RecordElement;

// quad 原语的参数：它们不是 POD 的字段，而是长出顶点与索引的那几格输入。
struct QuadParams {
    std::int32_t bone = -1;
    float center[3] = {0.0f, 0.0f, 0.0f};
    float right[3] = {1.0f, 0.0f, 0.0f};
    float up[3] = {0.0f, 1.0f, 0.0f};
    float half[2] = {1.0f, 1.0f};
    float normal[3] = {0.0f, 0.0f, -1.0f};
    std::int32_t winding = 0;
};

struct RecordElement {
    io::PmxBone bone;
    io::PmxMaterial material;
    io::VmdBoneKey bone_key;
    io::VmdCameraKey camera_key;
    QuadParams quad;
};

struct RecordRow {
    const char *keyword;
    FieldTable fields;
    void *(*open)(SpecFile &spec, RecordElement &element);
    bool (*close)(SpecFile &spec, RecordElement &element, std::string *why);
    // 一行的每一格都必须被写出来：相机键的六组曲线不是由 POD 的默认值兜底的，缺一组就是一行说不全的记录。
    bool complete;
};

struct SpecFile {
    std::string id;
    io::PmxFile pmx;
    io::VmdFile vmd;
    bool has_pmx = false;
    bool has_vmd = false;
};

struct SpecDiagnostic {
    std::string path;
    int line = 0;
    std::string text;
};

std::string diagnostic_line(const SpecDiagnostic &diagnostic);

template <typename Member> struct MemberOwner;

template <typename Owner, typename Value> struct MemberOwner<Value Owner::*> {
    using owner = Owner;
};

template <auto Member> void *slot_of(void *base) {
    using Owner = typename MemberOwner<decltype(Member)>::owner;
    return static_cast<void *>(&(static_cast<Owner *>(base)->*Member));
}

const FieldRow *find_field(const FieldTable &table, const std::string &name);
std::string field_names(const FieldTable &table);
const RecordRow *find_record(const std::string &keyword);
std::string record_keywords();

// 符号名的唯一一张表：值只来自 mmd::names，规格里出现的永远是这一格左边的那个 ASCII 词。
const char *lookup_symbol(const std::string &symbol);
std::string symbol_names();

void emit_quad(SpecFile &spec, const QuadParams &params);

bool parse_spec_text(const std::string &path, const std::string &text, SpecFile &out, SpecDiagnostic *error);
bool parse_spec_file(const std::string &path, SpecFile &out, SpecDiagnostic *error);

}
}
}
