#include "session/model_address.h"

#include <vector>

namespace mmdm {
namespace session {
namespace {

//   身份写下来的形状只有一种：一个 # 加一个正整数。位置不是身份，所以这里不当数字读它。
bool identity_shaped(const std::string &text) {
    if (text.size() < 2 || text[0] != '#')
        return false;
    long long value = 0;
    for (std::size_t at = 1; at < text.size(); at++) {
        const char digit = text[at];
        if (digit < '0' || digit > '9')
            return false;
        value = value * 10 + (digit - '0');
        if (value > 1000000000LL)
            return false;
    }
    return value > 0;
}

std::string the_identities_of(const std::vector<std::string> &order) {
    std::string out;
    for (const std::string &identity : order)
        out += (out.empty() ? "" : ",") + identity;
    return out.empty() ? std::string("(none)") : out;
}

}

bool ModelAddress::names_a_model() const { return written && text != "None"; }

bool resolve_model_address(const TimelineSession &session, const ModelAddress &address, std::size_t standing,
                           std::size_t *index, std::string *refusal) {
    if (index == nullptr || refusal == nullptr)
        return false;
    refusal->clear();
    const std::vector<std::string> order = session.model_order();
    if (!address.names_a_model()) {
        if (standing < order.size()) {
            *index = standing;
            return true;
        }
        *refusal = "nobody named a model and this scene has no current model (it holds " +
                   std::to_string(order.size()) + " model instance(s): " + the_identities_of(order) + ")";
        return false;
    }
    for (std::size_t at = 0; at < order.size(); at++) {
        if (order[at] == address.text) {
            *index = at;
            return true;
        }
    }
    if (!identity_shaped(address.text)) {
        *refusal = "'" + address.text +
                   "' is not a model identity: a model is named the way the readings write it down (#3), and a"
                   " position is not an identity (this scene holds " +
                   std::to_string(order.size()) + " model instance(s): " + the_identities_of(order) + ")";
        return false;
    }
    *refusal = "no model of this scene carries the identity " + address.text + " (the scene holds " +
               std::to_string(order.size()) + " model instance(s): " + the_identities_of(order) + ")";
    return false;
}

std::string model_cell(const TimelineSession &session, std::size_t index) {
    if (index >= session.scene().models.size())
        return std::string("no model");
    const ModelInstance &model = session.scene().models[index];
    return "model " + std::to_string(index) + " (identity " + session.model_identity_cell(index) + ", name " +
           (model.name.empty() ? std::string("(unnamed)") : ("'" + model.name + "'")) + ")";
}

}
}
