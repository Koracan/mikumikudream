#include "format/project_format.h"

#include "format/project_layout.h"
#include "io/json_writer.h"
#include "io/text_builder.h"

#include <charconv>
#include <cmath>
#include <cstddef>
#include <limits>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

namespace mmdm {
namespace format {

namespace {

constexpr const char *kDocumentDescription =
    "The document of one MikuMikuDream project. This schema describes the document, not the bytes of either"
    " encoding: the text encoding writes it as the project member of a wrapper that also holds format, the binary"
    " encoding writes the same format number in its header, and a string or byte run that is not valid UTF-8 is"
    " written in the text encoding as the same member name with the _hex suffix and lower case hex digits (that"
    " suffix is a mapping of the text encoding, not a member of this document). A member whose absent-member value in"
    " the binary encoding falls outside the values it allows carries no default: its description says what an absent"
    " member reads as and that a document must state a value. The reader"
    " enforces rules that no keyword here states: model identities are unique within scene.models; scene.timeline.fps"
    " must be 30; a model's reference must name a file that can be found from the project's directory; ik_graph does"
    " not exist in this format and is refused by name. Passing validation therefore does not mean a file opens.";

constexpr const char *kDocumentComment =
    "Unique model identities, fps 30, a reference that resolves on disk and the absence of ik_graph are enforced by"
    " the reader, not by this schema: a document that passes validation can still be refused, so passing validation"
    " does not mean a file opens.";

void indent(io::TextBuilder &out, int depth) {
    for (int i = 0; i < depth * 2; i++)
        out.push(' ');
}

void key_prefix(io::TextBuilder &out, int depth, bool &first, std::string_view name) {
    if (!first)
        out.literal(",\n");
    first = false;
    indent(out, depth);
    json::append_quoted(out, name);
    out.literal(": ");
}

void append_float(io::TextBuilder &out, float value) {
    if (!std::isfinite(value)) {
        out.push('0');
        return;
    }
    char buffer[64];
    const std::to_chars_result written = std::to_chars(buffer, buffer + sizeof(buffer), value);
    if (written.ec != std::errc()) {
        out.push('0');
        return;
    }
    out.append(buffer, static_cast<std::size_t>(written.ptr - buffer));
}

//   The range a decoder enforces for one integer: the row's own bounds inside the bounds the member's type has.
struct IntegerRange {
    long long minimum = 0;
    long long maximum = 0;
};

IntegerRange integer_range(const Rules &rules, long long low, long long high) {
    IntegerRange range;
    range.minimum = rules.bounded && rules.minimum > low ? rules.minimum : low;
    range.maximum = rules.bounded && rules.maximum < high ? rules.maximum : high;
    return range;
}

template <class M> IntegerRange integer_range_of(const Rules &rules) {
    if constexpr (std::is_same_v<M, std::size_t>)
        return integer_range(rules, 0, std::numeric_limits<long long>::max());
    else
        return integer_range(rules, std::numeric_limits<int>::min(), std::numeric_limits<int>::max());
}

template <class M> void append_shape_body(io::TextBuilder &out, int depth, const Rules &rules, bool &first);
template <class M> void append_schema(io::TextBuilder &out, int depth, const M &value, const Rules &rules);
template <class M> void append_item_schema(io::TextBuilder &out, int depth);
template <class M> void append_properties(io::TextBuilder &out, int depth, std::vector<const char *> *names);
template <class M> void append_instance(io::TextBuilder &out, const M &value, const Rules &rules, int depth);

//   Whether the value a decoder fills in for an absent member is itself a value this row allows. A default outside
//   the row's own bounds would be an annotation no validator can accept, so it is spelled as a description instead.
template <class M> bool default_allowed(const M &value, const Rules &rules) {
    constexpr Tag tag = TagOf<M>::tag;
    if constexpr (tag == Tag::Integer) {
        const IntegerRange range = integer_range_of<M>(rules);
        const long long number = static_cast<long long>(value);
        return number >= range.minimum && number <= range.maximum;
    } else if constexpr (tag == Tag::Real) {
        return !rules.positive || value > 0.0f;
    } else if constexpr (tag == Tag::Kind) {
        const int ordinal = static_cast<int>(value);
        return ordinal >= 0 && static_cast<std::size_t>(ordinal) < rules.closed.count;
    } else {
        return true;
    }
}

template <class M> std::string constraint_text(const Rules &rules) {
    io::TextBuilder text;
    constexpr Tag tag = TagOf<M>::tag;
    if constexpr (tag == Tag::Integer) {
        const IntegerRange range = integer_range_of<M>(rules);
        json::append_integer(text, range.minimum);
        text.literal("..");
        json::append_integer(text, range.maximum);
    } else if constexpr (tag == Tag::Real) {
        text.literal("greater than 0");
    } else if constexpr (tag == Tag::Kind) {
        text.literal("one of ");
        for (std::size_t i = 0; i < rules.closed.count; i++) {
            if (i != 0)
                text.literal(" / ");
            text.literal(rules.closed.names[i]);
        }
    } else {
        text.literal("the values its type allows");
    }
    return text.take();
}

template <class M> void append_default_note(io::TextBuilder &out, const M &value, const Rules &rules) {
    io::TextBuilder rendered;
    append_instance<M>(rendered, value, rules, 0);
    std::string note = "An absent member reads as ";
    note += rendered.take();
    note += " in the binary encoding, and that is outside the values this member allows (";
    note += constraint_text<M>(rules);
    note += "): a document must state a value.";
    json::append_quoted(out, note);
}

//   One member of a described object as a schema keyword group: its shape, then either the value a decoder fills in
//   when the member is absent or the reason that value cannot be written as a default.
template <class M> void append_schema(io::TextBuilder &out, int depth, const M &value, const Rules &rules) {
    out.literal("{\n");
    bool first = true;
    append_shape_body<M>(out, depth + 1, rules, first);
    if (default_allowed(value, rules)) {
        key_prefix(out, depth + 1, first, "default");
        append_instance<M>(out, value, rules, depth + 1);
    } else {
        key_prefix(out, depth + 1, first, "description");
        append_default_note<M>(out, value, rules);
    }
    out.push('\n');
    indent(out, depth);
    out.push('}');
}

template <class M> void append_item_schema(io::TextBuilder &out, int depth) {
    out.literal("{\n");
    bool first = true;
    append_shape_body<M>(out, depth + 1, Rules{}, first);
    out.push('\n');
    indent(out, depth);
    out.push('}');
}

template <class T> struct PropertyVisitor : RulesFor {
    PropertyVisitor(io::TextBuilder &out, const T &defaults, int depth, std::vector<const char *> *names)
        : out(out), defaults(defaults), depth(depth), names(names) {}

    io::TextBuilder &out;
    const T &defaults;
    int depth;
    std::vector<const char *> *names;
    bool first = true;

    template <class M> void field(const char *name, M T::*member, const Rules &rules = Rules{});
};

template <class M> void append_properties(io::TextBuilder &out, int depth, std::vector<const char *> *names) {
    out.literal("{\n");
    const M fresh{};
    PropertyVisitor<M> visitor{out, fresh, depth + 1, names};
    describe(fresh, visitor);
    out.push('\n');
    indent(out, depth);
    out.push('}');
}

void append_closed_set(io::TextBuilder &out, int depth, bool &first, const ClosedSet &names) {
    key_prefix(out, depth, first, "enum");
    out.push('[');
    for (std::size_t i = 0; i < names.count; i++) {
        if (i != 0)
            out.literal(", ");
        json::append_quoted(out, names.names[i]);
    }
    out.push(']');
}

template <class M> void append_shape_body(io::TextBuilder &out, int depth, const Rules &rules, bool &first) {
    constexpr Tag tag = TagOf<M>::tag;
    if constexpr (tag == Tag::Integer) {
        key_prefix(out, depth, first, "type");
        out.literal("\"integer\"");
        const IntegerRange range = integer_range_of<M>(rules);
        key_prefix(out, depth, first, "minimum");
        json::append_integer(out, range.minimum);
        key_prefix(out, depth, first, "maximum");
        json::append_integer(out, range.maximum);
    } else if constexpr (tag == Tag::Real) {
        key_prefix(out, depth, first, "type");
        out.literal("\"number\"");
        if (rules.positive) {
            key_prefix(out, depth, first, "exclusiveMinimum");
            out.push('0');
        }
    } else if constexpr (tag == Tag::Flag) {
        key_prefix(out, depth, first, "type");
        out.literal("\"boolean\"");
    } else if constexpr (tag == Tag::Text || tag == Tag::Bytes) {
        key_prefix(out, depth, first, "type");
        out.literal("\"string\"");
    } else if constexpr (tag == Tag::Kind) {
        key_prefix(out, depth, first, "type");
        out.literal("\"string\"");
        append_closed_set(out, depth, first, rules.closed);
    } else if constexpr (tag == Tag::Vec3 || tag == Tag::Vec4) {
        constexpr int count = tag == Tag::Vec3 ? 3 : 4;
        key_prefix(out, depth, first, "type");
        out.literal("\"array\"");
        key_prefix(out, depth, first, "items");
        out.literal("{\"type\": \"number\"}");
        key_prefix(out, depth, first, "minItems");
        json::append_integer(out, count);
        key_prefix(out, depth, first, "maxItems");
        json::append_integer(out, count);
    } else if constexpr (tag == Tag::Curve) {
        key_prefix(out, depth, first, "type");
        out.literal("\"array\"");
        key_prefix(out, depth, first, "items");
        out.literal("{\"type\": \"integer\", \"minimum\": ");
        json::append_integer(out, kCurveChannelMinimum);
        out.literal(", \"maximum\": ");
        json::append_integer(out, kCurveChannelMaximum);
        out.push('}');
        key_prefix(out, depth, first, "minItems");
        out.push('4');
        key_prefix(out, depth, first, "maxItems");
        out.push('4');
    } else if constexpr (tag == Tag::Array) {
        key_prefix(out, depth, first, "type");
        out.literal("\"array\"");
        key_prefix(out, depth, first, "items");
        append_item_schema<typename M::value_type>(out, depth);
        key_prefix(out, depth, first, "minItems");
        out.push('0');
    } else {
        key_prefix(out, depth, first, "type");
        out.literal("\"object\"");
        std::vector<const char *> names;
        key_prefix(out, depth, first, "properties");
        append_properties<M>(out, depth, &names);
        key_prefix(out, depth, first, "required");
        out.push('[');
        for (std::size_t i = 0; i < names.size(); i++) {
            if (i != 0)
                out.literal(", ");
            json::append_quoted(out, names[i]);
        }
        out.push(']');
        key_prefix(out, depth, first, "additionalProperties");
        out.literal("false");
    }
}

template <class T> struct InstanceVisitor : RulesFor {
    InstanceVisitor(io::TextBuilder &out, const T &value, int depth) : out(out), value(value), depth(depth) {}

    io::TextBuilder &out;
    const T &value;
    int depth;
    bool first = true;

    template <class M> void field(const char *name, M T::*member, const Rules &rules = Rules{});
};

template <class M> void append_instance(io::TextBuilder &out, const M &value, const Rules &rules, int depth) {
    constexpr Tag tag = TagOf<M>::tag;
    if constexpr (tag == Tag::Integer) {
        json::append_integer(out, static_cast<long long>(value));
    } else if constexpr (tag == Tag::Real) {
        append_float(out, value);
    } else if constexpr (tag == Tag::Flag) {
        out.literal(value ? "true" : "false");
    } else if constexpr (tag == Tag::Text) {
        json::append_quoted(out, value);
    } else if constexpr (tag == Tag::Bytes) {
        json::append_quoted(out, bytes_view(value));
    } else if constexpr (tag == Tag::Kind) {
        const int ordinal = static_cast<int>(value);
        if (ordinal >= 0 && static_cast<std::size_t>(ordinal) < rules.closed.count)
            json::append_quoted(out, rules.closed.names[ordinal]);
        else
            out.literal("null");
    } else if constexpr (tag == Tag::Vec3) {
        out.push('[');
        append_float(out, value.x);
        out.literal(", ");
        append_float(out, value.y);
        out.literal(", ");
        append_float(out, value.z);
        out.push(']');
    } else if constexpr (tag == Tag::Vec4) {
        out.push('[');
        append_float(out, value.x);
        out.literal(", ");
        append_float(out, value.y);
        out.literal(", ");
        append_float(out, value.z);
        out.literal(", ");
        append_float(out, value.w);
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
        out.literal("{\n");
        InstanceVisitor<M> visitor{out, value, depth + 1};
        describe(value, visitor);
        out.push('\n');
        indent(out, depth);
        out.push('}');
    } else {
        out.push('[');
        for (std::size_t i = 0; i < value.size(); i++) {
            if (i != 0)
                out.literal(", ");
            append_instance(out, value[i], Rules{}, depth);
        }
        out.push(']');
    }
}

template <class T>
template <class M>
void PropertyVisitor<T>::field(const char *name, M T::*member, const Rules &rules) {
    key_prefix(out, depth, first, name);
    names->push_back(name);
    append_schema<M>(out, depth, defaults.*member, rules);
}

template <class T>
template <class M>
void InstanceVisitor<T>::field(const char *name, M T::*member, const Rules &rules) {
    key_prefix(out, depth, first, name);
    append_instance<M>(out, value.*member, rules, depth);
}

}

bool project_schema(std::string *out, std::string *error) {
    if (out == nullptr) {
        if (error != nullptr)
            *error = "internal error: no receiving string";
        return false;
    }
    io::TextBuilder text;
    text.literal("{\n");
    bool first = true;
    key_prefix(text, 1, first, "$schema");
    text.literal("\"https://json-schema.org/draft/2020-12/schema\"");
    key_prefix(text, 1, first, "$id");
    json::append_quoted(text, std::string("urn:mmdm:project:") + std::string(format_number()));
    key_prefix(text, 1, first, "title");
    text.literal("\"MikuMikuDream project document\"");
    key_prefix(text, 1, first, "description");
    json::append_quoted(text, kDocumentDescription);
    key_prefix(text, 1, first, "$comment");
    json::append_quoted(text, kDocumentComment);
    append_shape_body<ProjectDocument>(text, 1, Rules{}, first);
    text.literal("\n}\n");
    *out = text.take();
    return true;
}

}
}
