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
struct RecordRow;

// 一个值的落点：今天只有字面量往里写。表达式接进来时换的是这一格的生产者，解析器与写侧不动。
// 元组里要么全是数（位置、颜色、曲线），要么全是符号词（flags 的那一串）；两种混在一个元组里没有落点。
struct Value {
    std::vector<double> numbers;
    std::vector<std::string> words;
    std::string text;
    bool quoted = false;
    bool tuple = false;
};

// 值的值域：kind 说的是怎么写进 POD 的那一格，不是哪个字段。
enum class FieldKind : std::uint8_t {
    kFloat,
    kInt32,
    kUInt32,
    kUInt16,
    kUInt8,
    kName,
    kText,
    kChoice,
    kFlags,
    kBool,
    kRef,
    kBezier,
    // 一个词落进 std::string，不是 POD 的一格：规格对动作的声明（哪一类、测哪一段）没有对应的 io 字段。
    kWord,
};

struct Choice {
    const char *word;
    std::int32_t value;
};

// 一个下标字段指向哪一类记录：符号名先落到一串文本，再在那类记录里按名字找下标。
enum class RefKind : std::uint8_t { kNone, kBone, kMorph, kRigidBody, kMaterial, kFrame, kSoftBody };

using SlotAccessor = void *(*)(void *base);

struct FieldRow {
    const char *name;
    FieldKind kind;
    SlotAccessor slot;
    std::uint8_t count;
    const Choice *choices;
    // kChoice / kFlags 落进 POD 的那一格占几个字节：枚举有自己的宽度，一个分支照 width 写，不按字段写。
    std::uint8_t width = 0;
    // kRef 指向哪一类记录。
    RefKind ref = RefKind::kNone;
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

// tri 原语只追加三个已经存在的顶点下标：它不长生顶点，所以它指的那几行必须在它上面。
struct TriParams {
    std::int32_t indices[3] = {-1, -1, -1};
};

struct RecordElement {
    io::PmxBone bone;
    io::PmxMaterial material;
    io::PmxIkLink ik_link;
    io::PmxMorph morph;
    io::PmxMorphGroupOffset morph_group;
    io::PmxMorphVertexOffset morph_vertex;
    io::PmxMorphUvOffset morph_uv;
    io::PmxMorphBoneOffset morph_bone;
    io::PmxMorphMaterialOffset morph_material;
    io::PmxMorphFlipOffset morph_flip;
    io::PmxMorphImpulseOffset morph_impulse;
    io::PmxFrame frame;
    io::PmxFrameElement frame_element;
    io::PmxRigidBody rigid_body;
    io::PmxJoint joint;
    io::PmxSoftBody soft_body;
    io::PmxSoftBodyAnchor soft_body_anchor;
    std::int32_t pinned_vertex = -1;
    io::VmdBoneKey bone_key;
    io::VmdMorphKey morph_key;
    io::VmdCameraKey camera_key;
    io::VmdLightKey light_key;
    io::VmdIkKey ik_key;
    io::VmdIkEnable ik_enable;
    QuadParams quad;
    TriParams tri;
};

struct RecordLine;

struct RecordRow {
    const char *keyword;
    FieldTable fields;
    void *(*open)(SpecFile &spec, RecordElement &element);
    bool (*close)(SpecFile &spec, const RecordLine &line, RecordElement &element, std::string *why);
    // 一行的每一格都必须被写出来：相机键的六组曲线不是由 POD 的默认值兜底的，缺一组就是一行说不全的记录。
    bool complete;
    // 这一行装的是这份规格对动作的声明（哪一类动作、测哪一段）：通道纪律的读数指向这一行的行号。
    bool declaration = false;
};

// 解析一行时它写了哪几格（按字段表下标）：close 里「bone= 与 morph= 只写一个」这类判断靠它，不靠哨兵值。
struct RecordLine {
    const RecordRow &row;
    const std::vector<std::uint8_t> &named;
};

// 一份规格自己拥有的名字：左边是它在文本里的符号名，右边是它写进字节的那串文本。
// MMD 标准骨架与形变的名字不在这里：那些名字是语言自己的，一份规格用它们不必声明。
struct SpecSymbol {
    std::string symbol;
    std::string text;
    // 声明所在的行号：同一个符号名第二次出现时，读数指向第一次。
    int line = 0;
};

struct SpecFile {
    std::string id;
    io::PmxFile pmx;
    io::VmdFile vmd;
    bool has_pmx = false;
    bool has_vmd = false;
    // 这份文本声明的名字，按声明顺序：解析时只认它，以及语言自己的那些标准名。
    std::vector<SpecSymbol> symbols;
    // vmd 那一行的两条声明：词与 io/manifest 同源（model_motion/camera_motion，以及 bone/morph/camera/light/ik）。
    // 它们不是 POD 字段：一份规格是什么动作、它要测哪一段，只在这份文本里有。
    std::string motion_kind;
    std::string motion_measures;
    // 声明所在的行号：声明与内容不符时读数指向它，而不是指向文件头。
    int declaration_line = 0;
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
bool named_field(const RecordRow &row, const std::vector<std::uint8_t> &named, const char *field);
const RecordRow *find_record(const std::string &keyword);
std::string record_keywords();

// 语言自己持有的名字：MMD 标准骨架、IK 骨与形变的那一套词。值只来自 mmd::names，
// 一份规格用它们只写左边那个 ASCII 词；样机自己的名字由规格自己声明。
const char *standard_name(const std::string &symbol);
std::string standard_names();
std::string declared_symbols(const SpecFile &spec);

// 通道纪律：声明的类与段必须与写出来的内容相符。空串是干净，非空是那句理由（判定发生在解析之后、写第一份字节之前）。
std::string channel_discipline_problem(const SpecFile &spec);

void emit_quad(SpecFile &spec, const QuadParams &params);
void emit_tri(SpecFile &spec, const TriParams &params);

bool parse_spec_text(const std::string &path, const std::string &text, SpecFile &out, SpecDiagnostic *error);
bool parse_spec_file(const std::string &path, SpecFile &out, SpecDiagnostic *error);

}
}
}
