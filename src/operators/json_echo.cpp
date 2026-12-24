module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "io/json_reader.h"
#include <cstddef>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

bool a_hex_value(char digit, unsigned int *out) {
    if (digit >= '0' && digit <= '9') {
        *out = static_cast<unsigned int>(digit - '0');
        return true;
    }
    if (digit >= 'a' && digit <= 'f') {
        *out = static_cast<unsigned int>(digit - 'a') + 10u;
        return true;
    }
    if (digit >= 'A' && digit <= 'F') {
        *out = static_cast<unsigned int>(digit - 'A') + 10u;
        return true;
    }
    return false;
}

bool bytes_of_hex(std::string_view hex, std::string *out) {
    if (hex.size() % 2 != 0)
        return false;
    out->clear();
    out->reserve(hex.size() / 2);
    for (std::size_t at = 0; at < hex.size(); at += 2) {
        unsigned int high = 0;
        unsigned int low = 0;
        if (!a_hex_value(hex[at], &high) || !a_hex_value(hex[at + 1], &low))
            return false;
        out->push_back(static_cast<char>((high << 4) | low));
    }
    return true;
}

std::string hex_of_bytes(std::string_view bytes) {
    static constexpr char kDigits[] = "0123456789abcdef";
    std::string out;
    out.reserve(bytes.size() * 2);
    for (const char one : bytes) {
        const unsigned int value = static_cast<unsigned char>(one);
        out.push_back(kDigits[value >> 4]);
        out.push_back(kDigits[value & 0x0Fu]);
    }
    return out;
}

void write_a_node(OperatorData data, const json::Value &node) {
    data.begin_object();
    switch (node.kind) {
    case json::Value::Kind::Null:
        break;
    case json::Value::Kind::Bool:
        data.key("truth").truth(node.boolean);
        break;
    case json::Value::Kind::Number:
        if (node.integral)
            data.key("integer").integer(node.integer);
        else
            data.key("number").number(node.number);
        break;
    case json::Value::Kind::String:
        data.key("bytes").text(hex_of_bytes(node.text));
        break;
    case json::Value::Kind::Array:
        data.key("elements").begin_array();
        for (const json::Value &one : node.array)
            write_a_node(data, one);
        data.end_array();
        break;
    case json::Value::Kind::Object:
        data.key("members").begin_array();
        for (const auto &member : node.object) {
            data.begin_object();
            data.key("key").text(hex_of_bytes(member.first));
            data.key("value");
            write_a_node(data, member.second);
            data.end_object();
        }
        data.end_array();
        break;
    }
    data.end_object();
}

json::Value a_value(json::Value::Kind kind) {
    json::Value one;
    one.kind = kind;
    return one;
}

void add_member(json::Value *object, const char *key, json::Value member) {
    object->object.emplace_back(key, std::move(member));
}

json::Value a_truth_node(bool truth) {
    json::Value node = a_value(json::Value::Kind::Bool);
    node.boolean = truth;
    return node;
}

json::Value an_integral_node() {
    json::Value node = a_value(json::Value::Kind::Number);
    node.integral = true;
    return node;
}

json::Value a_text_node() {
    json::Value node = a_value(json::Value::Kind::String);
    node.text = "00";
    return node;
}

//   The sample the declared shape is read from: one node of every kind, here and inside the one array, so every cell
//   an answer can carry at these two depths is named in the table.
json::Value a_node_of_every_kind() {
    json::Value node = a_value(json::Value::Kind::Object);
    add_member(&node, "null", a_value(json::Value::Kind::Null));
    add_member(&node, "truth", a_truth_node(true));
    add_member(&node, "integer", an_integral_node());
    add_member(&node, "number", a_value(json::Value::Kind::Number));
    add_member(&node, "bytes", a_text_node());

    json::Value elements = a_value(json::Value::Kind::Array);
    elements.array.push_back(a_value(json::Value::Kind::Null));
    elements.array.push_back(a_truth_node(true));
    elements.array.push_back(an_integral_node());
    elements.array.push_back(a_value(json::Value::Kind::Number));
    elements.array.push_back(a_text_node());
    elements.array.push_back(a_value(json::Value::Kind::Array));
    elements.array.push_back(a_value(json::Value::Kind::Object));
    add_member(&node, "elements", std::move(elements));

    json::Value members = a_value(json::Value::Kind::Object);
    add_member(&members, "member", a_value(json::Value::Kind::Null));
    add_member(&node, "members", std::move(members));

    return node;
}

void write_document(OperatorData data, const json::Value &document) { write_a_node(data.key("document"), document); }

void declare_a_node(io::DataSink &sink) { write_document(OperatorData(sink), a_node_of_every_kind()); }

Verdict json_echo(const op::_json_echo &params, OperatorData data, const EditData &, const session::View &,
                  const session::EditStack &) {
    std::string bytes;
    Verdict answer;
    if (!bytes_of_hex(*params.hex, &bytes)) {
        answer.refuse(TextBuilder()
                          .literal(name_of(params.operator_id))
                          .literal(": refusing: hex must be the text's bytes spelled as an even run of"
                                   " hex digits, two per byte and no separators; nothing was read")
                          .take());
        return answer;
    }
    json::Value document;
    std::string why;
    if (!json::parse(bytes, &document, &why)) {
        answer.refuse(why);
        return answer;
    }
    write_document(data, document);
    return answer;
}

}

MMDM_BIND(_json_echo, json_echo, nullptr, declare_a_node,
          "the document one text holds, parsed and answered node by node: a node is one JSON value, with "
          "bytes as hex digits and object members in document order; a text the reader will not take is "
          "refused with the reader's own sentence naming the line and column")

}
}
