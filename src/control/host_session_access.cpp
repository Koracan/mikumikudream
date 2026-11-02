#include "control/host_session_access.h"

namespace mmdm {
namespace {

mmdm::UiAskAnswer no_view_layer(const char *entry) {
    mmdm::UiAskAnswer out;
    out.refused = true;
    out.refusal = mmdm::missing_interface_layer_reason(entry);
    return out;
}

}

mmdm::InteractionContext &HostSessionAccess::borrow_interaction_context(const std::string &operator_name) {
    return session_.borrow_interaction_context(operator_name, view_ != nullptr ? view_->the_viewport_site() : canvas_);
}

mmdm::UiAskAnswer HostSessionAccess::ask_choice(const std::string &question, const std::vector<std::string> &options) {
    if (view_ == nullptr)
        return no_view_layer("mmdm_gui.ask_choice");
    mmdm::UiAskAnswer out;
    view_->ask_choice(question, options, &out);
    return out;
}

mmdm::UiAskAnswer HostSessionAccess::ask_path(const std::string &kind) {
    if (view_ == nullptr)
        return no_view_layer("mmdm_gui.ask_path");
    mmdm::UiAskAnswer out;
    view_->ask_path(kind, &out);
    return out;
}

}
