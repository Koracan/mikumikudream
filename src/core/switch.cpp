#include "core/switch.h"

namespace mmdm {

const SwitchSpelling kSwitchSpellings[] = {
    {"on", Switch::On},   {"off", Switch::Off},   {"1", Switch::On},   {"0", Switch::Off},
    {"true", Switch::On}, {"false", Switch::Off}, {"yes", Switch::On}, {"no", Switch::Off},
};

const std::size_t kSwitchSpellingCount = sizeof(kSwitchSpellings) / sizeof(kSwitchSpellings[0]);

bool parse_switch(const std::string &text, Switch *out) {
    for (std::size_t i = 0; i < kSwitchSpellingCount; ++i) {
        if (text == kSwitchSpellings[i].text) {
            if (out != nullptr)
                *out = kSwitchSpellings[i].value;
            return true;
        }
    }
    return false;
}

const char *switch_canonical_text(Switch value) {
    for (std::size_t i = 0; i < kSwitchSpellingCount; ++i) {
        if (kSwitchSpellings[i].value == value)
            return kSwitchSpellings[i].text;
    }
    return "off";
}

const char *switch_type_name() { return "switch"; }

std::string switch_expectation() {
    std::string text = "a ";
    text += switch_type_name();
    text += " (";
    std::size_t groups = 0;
    for (std::size_t i = 0; i < kSwitchSpellingCount; ++i) {
        const Switch value = kSwitchSpellings[i].value;
        bool seen = false;
        for (std::size_t j = 0; j < i; ++j)
            seen = seen || kSwitchSpellings[j].value == value;
        if (seen)
            continue;
        if (groups++ != 0)
            text += ", or ";
        bool first_of_group = true;
        for (std::size_t j = i; j < kSwitchSpellingCount; ++j) {
            if (kSwitchSpellings[j].value != value)
                continue;
            if (!first_of_group)
                text += "/";
            first_of_group = false;
            text += kSwitchSpellings[j].text;
        }
    }
    return text + ")";
}

const char *reserved_none_text() { return "None"; }

bool parse_switch_or_default(const std::string &text, Switch fallback, Switch *out) {
    if (text.empty() || text == reserved_none_text()) {
        if (out != nullptr)
            *out = fallback;
        return true;
    }
    return parse_switch(text, out);
}

}
