#include "core/flag_scope.h"

#include "core/switch.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace {

bool has_value(const Params &params, const char *key) {
    const auto it = params.find(key);
    return it != params.end() && !it->second.empty();
}

bool is_explicitly_off(const std::string &text) {
    Switch value = Switch::On;
    return parse_switch(text, &value) && value == Switch::Off;
}

std::string scope_refusal(const std::string &invocation, const std::vector<std::string> &ignored,
                          const std::string &advice) {
    if (ignored.empty())
        return {};
    std::string message = invocation +
                          ": refusing to run because these flags would have no effect here, and the green exit "
                          "code would then be read as a verdict that was never judged: ";
    for (std::size_t i = 0; i < ignored.size(); ++i) {
        if (i != 0)
            message += "; ";
        message += ignored[i];
    }
    message += ". " + advice + " The CLI exits 2: rc is the judgement, not 'the run finished'.";
    return message;
}

}

std::string physics_probe_flag_scope_error(const Params &params, const Way) {
    std::vector<std::string> ignored;
    if (has_value(params, "synthetic")) {
        for (const char *flag : {"model", "model2", "model2_offset"}) {
            if (!has_value(params, flag))
                continue;
            ignored.push_back("--" + std::string(flag) +
                              " (--synthetic <scene> builds a built-in scene, so no PMX file is opened at all and "
                              "this flag is dropped)");
        }
    } else if (has_value(params, "instances")) {
        ignored.push_back("--instances (synthetic scenes only: with --model/--model2 every PMX is exactly one "
                          "instance, so K cannot change anything)");
    }
    return scope_refusal(
        "physics_probe", ignored,
        "Use the combination that honors the flag(s), or drop them: --synthetic <scene> [--instances K]"
        " on one side, --model/--model2/--model2_offset on the other.");
}

std::string physics_selftest_profile_warning(const Params &params) {
    const auto it = params.find("profile");
    if (it == params.end())
        return {};
    const std::string &requested = it->second;
    if (requested.empty()) {
        return "--profile was given with an empty value, so it has NO effect on physics_selftest: this operator "
               "always runs the compiled-in builtin-mmd recipe";
    }
    std::string text = "--profile '" + requested +
                       "' has NO effect on physics_selftest: this operator always runs the compiled-in "
                       "builtin-mmd recipe (it never loads a profile file), so the result is the same as without "
                       "the flag";
    if (requested != "builtin-mmd" && requested != "builtin" && requested != "stable") {
        text += "; unknown profile '" + requested +
                "': falling back to the builtin default "
                "(named profiles arrive with ticket 05)";
    }
    return text;
}

}
