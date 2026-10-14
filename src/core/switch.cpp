#include "core/switch.h"

namespace mmdm {

//   唯一那张拼法表。一行就是"收"：删掉一行，解析、写回与那句人话一起跟着变（没有第二份清单可以漂）。
//   每个值的第一行是它的**规范文本**（写回读的那一行，见 switch_canonical_text）：所以这里写的顺序
//   只影响那句人话里两组的先后，不影响"收什么"。
const SwitchSpelling kSwitchSpellings[] = {
    {"on", Switch::On},
    {"off", Switch::Off},
    {"1", Switch::On},
    {"0", Switch::Off},
    {"true", Switch::On},
    {"false", Switch::Off},
    {"yes", Switch::On},
    {"no", Switch::Off},
};

const std::size_t kSwitchSpellingCount = sizeof(kSwitchSpellings) / sizeof(kSwitchSpellings[0]);

bool parse_switch(const std::string& text, Switch* out) {
    for (std::size_t i = 0; i < kSwitchSpellingCount; ++i) {
        if (text == kSwitchSpellings[i].text) {
            if (out != nullptr) *out = kSwitchSpellings[i].value;
            return true;
        }
    }
    return false;
}

const char* switch_canonical_text(Switch value) {
    for (std::size_t i = 0; i < kSwitchSpellingCount; ++i) {
        if (kSwitchSpellings[i].value == value) return kSwitchSpellings[i].text;
    }
    return "off";  // 不可达：表里两个值各至少有一行（写回要的正是"表里第一个属于它的行"）。
}

const char* switch_type_name() { return "switch"; }

std::string switch_expectation() {
    //   同一组（同一个值）的拼法写成 "a/b"，两组之间是 ", or "。组序 = 那个值在表里第一次出现的
    //   次序，所以这句人话是**表的函数**：删掉一个拼法，它跟着少一个；不可能少报。
    std::string text = "a ";
    text += switch_type_name();
    text += " (";
    std::size_t groups = 0;
    for (std::size_t i = 0; i < kSwitchSpellingCount; ++i) {
        const Switch value = kSwitchSpellings[i].value;
        bool seen = false;
        for (std::size_t j = 0; j < i; ++j) seen = seen || kSwitchSpellings[j].value == value;
        if (seen) continue;
        if (groups++ != 0) text += ", or ";
        bool first_of_group = true;
        for (std::size_t j = i; j < kSwitchSpellingCount; ++j) {
            if (kSwitchSpellings[j].value != value) continue;
            if (!first_of_group) text += "/";
            first_of_group = false;
            text += kSwitchSpellings[j].text;
        }
    }
    return text + ")";
}

const char* reserved_none_text() { return "None"; }

bool parse_switch_or_default(const std::string& text, Switch fallback, Switch* out) {
    //   缺席 / 空串与那个保留字是**同一条规矩**：这一格没点名 -> 调用点给的那一支默认值。
    if (text.empty() || text == reserved_none_text()) {
        if (out != nullptr) *out = fallback;
        return true;
    }
    return parse_switch(text, out);
}

}  // namespace mmdm
