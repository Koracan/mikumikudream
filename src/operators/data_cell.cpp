#include "operators/data_cell.h"

#include "core/env.h"
#include "io/json_reader.h"

#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {
namespace {

const char kNothingWritten[] = "the answer wrote no data cell at all";

void note_the_paths(const std::vector<DataField> &fields, const std::string &prefix, std::vector<DataPath> *out) {
    for (const DataField &field : fields) {
        const std::string path = prefix.empty() ? std::string(field.name) : prefix + "." + field.name;
        out->push_back(DataPath{path, field.type, field.optional});
        //   The fields of an object are its own keys; the fields of a list are the keys of the object each element of
        //   it carries, so they sit one step deeper and under no key of their own.
        note_the_paths(field.fields, field.type == DataType::List ? path + "[]" : path, out);
    }
}

//   Every value the answer stands under one path: a list of objects writes one value per path per element, so the
//   kinds are weighed on all of them and not on whichever one came last.
using TheWritten = std::map<std::string, std::vector<const json::Value *>>;

void note_the_written_paths(const json::Value &value, const std::string &path, TheWritten *out) {
    if (value.is_object()) {
        for (const std::pair<std::string, json::Value> &entry : value.object) {
            const std::string child = path.empty() ? entry.first : path + "." + entry.first;
            (*out)[child].push_back(&entry.second);
            note_the_written_paths(entry.second, child, out);
        }
        return;
    }
    if (value.is_array()) {
        for (const json::Value &element : value.array)
            note_the_written_paths(element, path + "[]", out);
    }
}

//   The path of the innermost list a declared element path hangs under, element step included: 'a[].b' -> 'a[]',
//   'a[].b[].c' -> 'a[].b[]'. A path that names no element carries nothing to look for.
std::string the_element_prefix_of_a_path(const std::string &path) {
    const std::size_t at = path.rfind("[]");
    return at == std::string::npos ? std::string() : path.substr(0, at + 2);
}

//   Whether the answer wrote at least one element of that list: an empty list writes no element key, so the fields of
//   the elements cannot be missing from an answer that wrote none of them.
bool an_element_was_written(const std::string &element, const TheWritten &written) {
    for (const std::pair<const std::string, std::vector<const json::Value *>> &one : written) {
        if (one.first.compare(0, element.size(), element) == 0)
            return true;
    }
    return false;
}

//   A key the answer holds with nothing in it is still that key: what it will hold is not this answer's business.
bool the_kind_fits(DataType type, const json::Value &value) {
    if (value.is_null())
        return true;
    switch (type) {
    case DataType::Integer:
        return value.is_number() && value.integral;
    case DataType::Number:
        return value.is_number();
    case DataType::Boolean:
        return value.is_bool();
    case DataType::Text:
        return value.is_string();
    case DataType::List:
        return value.is_array();
    case DataType::Object:
        return value.is_object();
    }
    return false;
}

std::string the_kind_written(const json::Value &value) {
    switch (value.kind) {
    case json::Value::Kind::Null:
        return "nothing";
    case json::Value::Kind::Bool:
        return "bool";
    case json::Value::Kind::Number:
        return value.integral ? "int" : "number";
    case json::Value::Kind::String:
        return "string";
    case json::Value::Kind::Array:
        return "list";
    case json::Value::Kind::Object:
        return "object";
    }
    return "nothing";
}

}

std::vector<DataPath> the_paths_of_the_declaration(const AnswerData &data) {
    std::vector<DataPath> out;
    note_the_paths(data.fields, std::string(), &out);
    return out;
}

bool the_data_cell_is_reconciled() {
    static const bool the_switch = [] {
        const char *const value = environment("MMDM_DATA_CHECK");
        return value != nullptr && value[0] != '\0' && std::string(value) != "0";
    }();
    return the_switch;
}

std::string data_cell_problem(const Operator &op, const std::string &reading_text, bool refused) {
    if (op.answer_data.shapeless[0] != '\0')
        return std::string();
    //   A refused answer says why and writes no cell of its own, so the sentence it answers with is not a data cell.
    if (refused)
        return std::string();
    //   An operator that declares no field and whose answer is a sentence agrees with itself: only a declaration with
    //   keys behind it has anything to miss.
    if (op.answer_data.fields.empty() && reading_text.empty())
        return std::string();
    json::Value root;
    std::string error;
    if (!json::parse(reading_text, &root, &error) || !root.is_object()) {
        if (op.answer_data.fields.empty())
            return std::string();
        return "operator '" + op.name + "': data-drift: the declaration names " +
               std::to_string(op.answer_data.fields.size()) + " key(s) of the data cell and " + kNothingWritten +
               " (the reading is not one JSON object: " + (error.empty() ? std::string("it is not an object") : error) +
               ")";
    }
    TheWritten written;
    note_the_written_paths(root, std::string(), &written);
    std::vector<std::string> said;
    const bool checked_kinds = op.answer_data.one_key_two_kinds[0] == '\0';
    std::map<std::string, DataType> declared_types;
    for (const DataPath &one : the_paths_of_the_declaration(op.answer_data)) {
        declared_types[one.path] = one.type;
        if (written.count(one.path) != 0)
            continue;
        if (one.optional)
            continue;
        const std::string element = the_element_prefix_of_a_path(one.path);
        if (!element.empty() && !an_element_was_written(element, written))
            continue;
        said.push_back("the declaration names '" + one.path + "' and the answer did not write it");
    }
    for (const std::pair<const std::string, std::vector<const json::Value *>> &one : written) {
        const auto declared = declared_types.find(one.first);
        if (declared == declared_types.end()) {
            said.push_back("the answer wrote '" + one.first + "' and the declaration does not name it");
            continue;
        }
        if (!checked_kinds)
            continue;
        for (const json::Value *value : one.second) {
            if (the_kind_fits(declared->second, *value))
                continue;
            said.push_back("the answer wrote '" + one.first + "' as " + the_kind_written(*value) +
                           " and the declaration names " + data_type_name(declared->second));
            break;
        }
    }
    if (said.empty())
        return std::string();
    std::string out = "operator '" + op.name + "': data-drift: ";
    for (std::size_t at = 0; at < said.size(); ++at)
        out += (at == 0 ? "" : "; ") + said[at];
    return out;
}

}
}
