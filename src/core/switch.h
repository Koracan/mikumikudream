#pragma once

#include <cstddef>
#include <string>

namespace mmdm {

enum class Switch { On, Off };

struct SwitchSpelling {
    const char *text;
    Switch value;
};

extern const SwitchSpelling kSwitchSpellings[];
extern const std::size_t kSwitchSpellingCount;

bool parse_switch(const std::string &text, Switch *out);

const char *switch_canonical_text(Switch value);

const char *switch_type_name();

std::string switch_expectation();

const char *reserved_none_text();

bool parse_switch_or_default(const std::string &text, Switch fallback, Switch *out);

}
