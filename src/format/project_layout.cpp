#include "format/project_layout.h"

#include "format/project_format.h"
#include "core/json_writer.h"
#include "core/text_builder.h"

#include <cstring>
#include <utility>

namespace mmdm {
namespace format {

namespace {

//   A value the decoder hands to a seam meets the row's own bounds and the bounds of the type the member has, so one
//   seam refuses everything the file may not say about it.
Rules within(const Rules &rules, long long low, long long high) {
    Rules out = rules;
    out.minimum = out.bounded ? (rules.minimum > low ? rules.minimum : low) : low;
    out.maximum = out.bounded ? (rules.maximum < high ? rules.maximum : high) : high;
    out.bounded = true;
    return out;
}

void append_float_bits(TextBuilder &out, float value) {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    for (int shift = 28; shift >= 0; shift -= 4)
        out.push(kHexDigits[(bits >> shift) & 0xF]);
}

void append_rules(TextBuilder &out, const Rules &rules) {
    if (rules.closed.names != nullptr) {
        out.literal("one of ");
        for (std::size_t i = 0; i < rules.closed.count; i++) {
            if (i != 0)
                out.push('|');
            out.literal(rules.closed.names[i]);
        }
        return;
    }
    if (rules.bounded) {
        out.literal("in ");
        json::append_integer(out, rules.minimum);
        out.literal("..");
        json::append_integer(out, rules.maximum);
        return;
    }
    if (rules.positive) {
        out.literal("gt 0");
        return;
    }
    out.push('-');
}

template <class M> void append_default(TextBuilder &out, const M &value, const Rules &rules) {
    constexpr Tag tag = TagOf<M>::tag;
    if constexpr (tag == Tag::Integer) {
        json::append_integer(out, static_cast<long long>(value));
    } else if constexpr (tag == Tag::Real) {
        append_float_bits(out, value);
    } else if constexpr (tag == Tag::Flag) {
        out.literal(value ? "true" : "false");
    } else if constexpr (tag == Tag::Text) {
        json::append_quoted(out, value);
    } else if constexpr (tag == Tag::Bytes) {
        json::append_quoted(out, bytes_view(value));
    } else if constexpr (tag == Tag::Kind) {
        const int ordinal = static_cast<int>(value);
        if (ordinal >= 0 && static_cast<std::size_t>(ordinal) < rules.closed.count)
            out.literal(rules.closed.names[ordinal]);
        else
            out.literal("?");
    } else if constexpr (tag == Tag::Vec3) {
        out.push('[');
        append_float_bits(out, value.x);
        out.literal(", ");
        append_float_bits(out, value.y);
        out.literal(", ");
        append_float_bits(out, value.z);
        out.push(']');
    } else if constexpr (tag == Tag::Vec4) {
        out.push('[');
        append_float_bits(out, value.x);
        out.literal(", ");
        append_float_bits(out, value.y);
        out.literal(", ");
        append_float_bits(out, value.z);
        out.literal(", ");
        append_float_bits(out, value.w);
        out.push(']');
    } else if constexpr (tag == Tag::Curve) {
        out.push('[');
        json::append_integer(out, value.x1);
        out.literal(", ");
        json::append_integer(out, value.y1);
        out.literal(", ");
        json::append_integer(out, value.x2);
        out.literal(", ");
        json::append_integer(out, value.y2);
        out.push(']');
    } else if constexpr (tag == Tag::Object) {
        out.literal("{}");
    } else {
        out.literal("[]");
    }
}

template <class M> void append_tag(TextBuilder &out) {
    constexpr Tag tag = TagOf<M>::tag;
    if constexpr (tag == Tag::Object) {
        out.literal("object(");
        out.literal(TagOf<M>::name);
        out.push(')');
    } else if constexpr (tag == Tag::Array) {
        out.literal("array(");
        out.literal(TagOf<typename M::value_type>::name);
        out.push(')');
    } else {
        out.literal(TagOf<M>::name);
    }
}

template <class T> void canonical_rows(TextBuilder &out);

template <class T> struct FieldDumper : RulesFor {
    FieldDumper(TextBuilder &out, const T &defaults) : out(out), defaults(defaults) {}

    TextBuilder &out;
    const T &defaults;

    template <class M> void field(const char *name, M T::*member, const Rules &rules = Rules{}) {
        out.literal(TagOf<T>::name);
        out.push('.');
        out.literal(name);
        out.push(' ');
        append_tag<M>(out);
        out.literal(" [");
        append_default(out, defaults.*member, rules);
        out.literal("] ");
        append_rules(out, rules);
        out.push('\n');
        if constexpr (TagOf<M>::tag == Tag::Object) {
            canonical_rows<M>(out);
        } else if constexpr (TagOf<M>::tag == Tag::Array) {
            canonical_rows<typename M::value_type>(out);
        }
    }
};

template <class T> void canonical_rows(TextBuilder &out) {
    const T fresh{};
    FieldDumper<T> dumper{out, fresh};
    describe(fresh, dumper);
}

}

//   The defaults an encoding that leaves them out compares against, and the bounds both decoders refuse by: one
//   sentence per value, so a file that says an impossible number is refused the same way whichever encoding it is in.
bool holds_default(float value, float def) {
    std::uint32_t mine = 0;
    std::uint32_t theirs = 0;
    std::memcpy(&mine, &value, sizeof(mine));
    std::memcpy(&theirs, &def, sizeof(theirs));
    return mine == theirs;
}

bool holds_default(int value, int def) { return value == def; }
bool holds_default(std::size_t value, std::size_t def) { return value == def; }
bool holds_default(bool value, bool def) { return value == def; }
bool holds_default(const std::string &value, const std::string &def) { return value == def; }
bool holds_default(const RawRun &value, const RawRun &def) { return bytes_view(value) == bytes_view(def); }

bool holds_default(const std::vector<std::uint8_t> &value, const std::vector<std::uint8_t> &def) {
    return bytes_view(value) == bytes_view(def);
}

bool holds_default(const Vec3 &value, const Vec3 &def) {
    return holds_default(value.x, def.x) && holds_default(value.y, def.y) && holds_default(value.z, def.z);
}

bool holds_default(const Vec4 &value, const Vec4 &def) {
    return holds_default(value.x, def.x) && holds_default(value.y, def.y) && holds_default(value.z, def.z) &&
           holds_default(value.w, def.w);
}

bool holds_default(const InterpolationCurve &value, const InterpolationCurve &def) {
    return value.x1 == def.x1 && value.y1 == def.y1 && value.x2 == def.x2 && value.y2 == def.y2;
}

bool holds_default(SceneObject::Kind value, SceneObject::Kind def) { return value == def; }

bool holds_default(PrerollSeed value, PrerollSeed def) { return value == def; }

bool check_integer(const Path &at, long long value, const Rules &rules, std::string *error) {
    if (rules.bounded && (value < rules.minimum || value > rules.maximum)) {
        *error = TextBuilder()
                     .literal("the field '")
                     .literal(at.text())
                     .literal("' is ")
                     .integer(value)
                     .literal(", and this format allows ")
                     .integer(rules.minimum)
                     .literal("..")
                     .integer(rules.maximum)
                     .take();
        return false;
    }
    if (rules.positive && !(value > 0)) {
        *error = TextBuilder()
                     .literal("the field '")
                     .literal(at.text())
                     .literal("' is ")
                     .integer(value)
                     .literal(", and it must be greater than 0")
                     .take();
        return false;
    }
    return true;
}

//   The one answer both encodings give to a float: a value a float can hold. It sits on the funnels every float row
//   passes, so neither encoding can write what the other refuses to read.
bool finite_real(const Path &at, float value, std::string *error) {
    if (std::isfinite(value))
        return true;
    *error = TextBuilder()
                 .literal("the field '")
                 .literal(at.text())
                 .literal("' is not a finite float (NaN or infinity): a number no float can hold is neither written "
                          "nor read")
                 .take();
    return false;
}

bool check_real(const Path &at, float value, const Rules &rules, std::string *error) {
    if (rules.positive && !(value > 0.0f)) {
        *error = TextBuilder()
                     .literal("the field '")
                     .literal(at.text())
                     .literal("' is ")
                     .number(value)
                     .literal(", and it must be greater than 0")
                     .take();
        return false;
    }
    return true;
}

bool encode_value(Encoder &out, const Path &at, int value, const Rules &) { return out.integer(at, value); }

bool encode_value(Encoder &out, const Path &at, std::size_t value, const Rules &) {
    return out.integer(at, static_cast<long long>(value));
}

bool encode_value(Encoder &out, const Path &at, float value, const Rules &) {
    std::string why;
    if (!finite_real(at, value, &why)) {
        out.refuse(std::move(why));
        return false;
    }
    return out.real(at, value);
}

bool encode_value(Encoder &out, const Path &at, bool value, const Rules &) { return out.flag(at, value); }

bool encode_value(Encoder &out, const Path &at, const std::string &value, const Rules &) { return out.text(at, value); }

bool encode_value(Encoder &out, const Path &at, const RawRun &value, const Rules &) {
    return out.bytes(at, bytes_view(value));
}

bool encode_value(Encoder &out, const Path &at, const std::vector<std::uint8_t> &value, const Rules &) {
    return out.bytes(at, bytes_view(value));
}

bool encode_value(Encoder &out, const Path &at, SceneObject::Kind value, const Rules &rules) {
    return out.named(at, rules.closed, static_cast<int>(value));
}

bool encode_value(Encoder &out, const Path &at, PrerollSeed value, const Rules &rules) {
    return out.named(at, rules.closed, static_cast<int>(value));
}

bool encode_value(Encoder &out, const Path &at, const Vec3 &value, const Rules &) {
    if (!out.begin_inline_array(at, 3))
        return false;
    const float parts[3] = {value.x, value.y, value.z};
    for (std::size_t i = 0; i < 3; i++) {
        const Path element = at.element(i);
        std::string why;
        if (!finite_real(element, parts[i], &why)) {
            out.refuse(std::move(why));
            return false;
        }
        if (!out.real(element, parts[i]))
            return false;
    }
    return out.end_inline_array();
}

bool encode_value(Encoder &out, const Path &at, const Vec4 &value, const Rules &) {
    if (!out.begin_inline_array(at, 4))
        return false;
    const float parts[4] = {value.x, value.y, value.z, value.w};
    for (std::size_t i = 0; i < 4; i++) {
        const Path element = at.element(i);
        std::string why;
        if (!finite_real(element, parts[i], &why)) {
            out.refuse(std::move(why));
            return false;
        }
        if (!out.real(element, parts[i]))
            return false;
    }
    return out.end_inline_array();
}

bool encode_value(Encoder &out, const Path &at, const InterpolationCurve &value, const Rules &) {
    if (!out.begin_inline_array(at, 4))
        return false;
    const std::uint8_t parts[4] = {value.x1, value.y1, value.x2, value.y2};
    for (std::size_t i = 0; i < 4; i++) {
        const Path element = at.element(i);
        if (!out.integer(element, parts[i]))
            return false;
    }
    return out.end_inline_array();
}

bool decode_value(Decoder &in, const Path &at, int *out, const Rules &rules) {
    long long number = 0;
    if (!in.integer(at, within(rules, std::numeric_limits<int>::min(), std::numeric_limits<int>::max()), &number))
        return false;
    *out = static_cast<int>(number);
    return true;
}

bool decode_value(Decoder &in, const Path &at, std::size_t *out, const Rules &rules) {
    long long number = 0;
    if (!in.integer(at, within(rules, 0, std::numeric_limits<long long>::max()), &number))
        return false;
    *out = static_cast<std::size_t>(number);
    return true;
}

bool decode_value(Decoder &in, const Path &at, float *out, const Rules &rules) {
    float value = 0.0f;
    if (!in.real(at, rules, &value))
        return false;
    std::string why;
    if (!finite_real(at, value, &why)) {
        in.refuse(std::move(why));
        return false;
    }
    *out = value;
    return true;
}

bool decode_value(Decoder &in, const Path &at, bool *out, const Rules &) { return in.flag(at, out); }

bool decode_value(Decoder &in, const Path &at, std::string *out, const Rules &) { return in.text(at, out); }

bool decode_value(Decoder &in, const Path &at, RawRun *out, const Rules &) {
    std::string bytes;
    if (!in.bytes(at, &bytes))
        return false;
    const auto *data = reinterpret_cast<const std::uint8_t *>(bytes.data());
    out->assign(std::span<const std::uint8_t>(data, bytes.size()));
    return true;
}

bool decode_value(Decoder &in, const Path &at, std::vector<std::uint8_t> *out, const Rules &) {
    std::string bytes;
    if (!in.bytes(at, &bytes))
        return false;
    out->assign(bytes.begin(), bytes.end());
    return true;
}

bool decode_value(Decoder &in, const Path &at, SceneObject::Kind *out, const Rules &rules) {
    int ordinal = 0;
    if (!in.named(at, rules.closed, &ordinal))
        return false;
    *out = static_cast<SceneObject::Kind>(ordinal);
    return true;
}

bool decode_value(Decoder &in, const Path &at, PrerollSeed *out, const Rules &rules) {
    int ordinal = 0;
    if (!in.named(at, rules.closed, &ordinal))
        return false;
    *out = static_cast<PrerollSeed>(ordinal);
    return true;
}

bool decode_value(Decoder &in, const Path &at, Vec3 *out, const Rules &) {
    if (!in.begin_inline_array(at, 3))
        return false;
    float *const parts[3] = {&out->x, &out->y, &out->z};
    for (std::size_t i = 0; i < 3; i++) {
        const Path element = at.element(i);
        float value = 0.0f;
        if (!in.real(element, Rules{}, &value))
            return false;
        std::string why;
        if (!finite_real(element, value, &why)) {
            in.refuse(std::move(why));
            return false;
        }
        *parts[i] = value;
    }
    return in.end_inline_array();
}

bool decode_value(Decoder &in, const Path &at, Vec4 *out, const Rules &) {
    if (!in.begin_inline_array(at, 4))
        return false;
    float *const parts[4] = {&out->x, &out->y, &out->z, &out->w};
    for (std::size_t i = 0; i < 4; i++) {
        const Path element = at.element(i);
        float value = 0.0f;
        if (!in.real(element, Rules{}, &value))
            return false;
        std::string why;
        if (!finite_real(element, value, &why)) {
            in.refuse(std::move(why));
            return false;
        }
        *parts[i] = value;
    }
    return in.end_inline_array();
}

bool decode_value(Decoder &in, const Path &at, InterpolationCurve *out, const Rules &) {
    if (!in.begin_inline_array(at, 4))
        return false;
    std::uint8_t *const parts[4] = {&out->x1, &out->y1, &out->x2, &out->y2};
    for (std::size_t i = 0; i < 4; i++) {
        const Path element = at.element(i);
        long long number = 0;
        if (!in.integer(element, within(Rules{}, kCurveChannelMinimum, kCurveChannelMaximum), &number))
            return false;
        *parts[i] = static_cast<std::uint8_t>(number);
    }
    return in.end_inline_array();
}

std::string canonical_text() {
    TextBuilder out;
    canonical_rows<ProjectDocument>(out);
    return out.take();
}

}
}
