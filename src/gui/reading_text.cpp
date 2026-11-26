#include "gui/reading_text.h"

namespace mmdm {
namespace gui {

//   A text the reader refuses leaves every cell empty: an answer this layer cannot read is one that carries no cell, and
//   the panel says the same sentence for both.
Reading::Reading(const std::string &text) { json::parse(text, &value_, nullptr); }

const json::Value *Reading::cell(const char *name) const { return value_.find(name); }

Reading Reading::section(const char *name) const {
    Reading out;
    if (const json::Value *one = cell(name); one != nullptr && one->is_object())
        out.value_ = *one;
    return out;
}

std::string Reading::text_cell(const char *name) const {
    const json::Value *one = cell(name);
    return one != nullptr && one->is_string() ? one->text : std::string();
}

double Reading::number_cell(const char *name, double fallback) const {
    const json::Value *one = cell(name);
    return one != nullptr && one->is_number() ? one->number : fallback;
}

bool Reading::truth_cell(const char *name) const {
    const json::Value *one = cell(name);
    return one != nullptr && one->is_bool() && one->boolean;
}

std::vector<double> Reading::numbers_cell(const char *name) const {
    std::vector<double> out;
    const json::Value *one = cell(name);
    if (one == nullptr || !one->is_array())
        return out;
    out.reserve(one->array.size());
    for (const json::Value &each : one->array)
        out.push_back(each.is_number() ? each.number : 0.0);
    return out;
}

long long Reading::integer_cell(const char *name, long long fallback) const {
    const json::Value *one = cell(name);
    return one != nullptr && one->is_number() && one->integral ? one->integer : fallback;
}

}
}
