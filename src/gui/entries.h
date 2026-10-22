#pragma once

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

struct EntryParam {
    std::string name;
    bool required = false;
    bool takes_value = true;
    std::string help;
    bool repeatable = false;
};

enum class EntryVisibility { Visible, Internal };

struct EntryLegacyFlag {
    std::string flag;
    std::string parameter;
    std::string short_flag;
};

//  一个输入被退役了：名字连同它自己那句拒绝留下，于是拿旧语法来的调用被具名拒绝，而不是被当成拼错的参数。
struct EntryRetiredParam {
    std::string name;
    std::string why;
};

struct Entry {
    std::string name;
    EntryVisibility visibility = EntryVisibility::Visible;
    std::string summary;
    std::vector<EntryParam> params;
    std::vector<EntryLegacyFlag> legacy;
    std::vector<EntryRetiredParam> retired;
};

const std::vector<Entry> &entries();

const Entry *find_entry(const std::string &name);

bool is_entry_name(const std::string &name);

const Entry *find_legacy_flag(const std::string &flag, const EntryLegacyFlag **legacy);

struct EntryArgs {
    bool refused = false;
    int exit_code = 0;
    std::string message;
    bool help = false;
    std::vector<std::pair<std::string, std::string>> params;

    bool has(const std::string &name) const;
    std::string value(const std::string &name) const;
    std::vector<std::string> values(const std::string &name) const;
};

EntryArgs parse_entry_args(const Entry &entry, const std::vector<std::string> &argv, std::size_t from);

EntryArgs refuse_entry(const Entry &entry, const std::string &detail, const std::string &because);

std::string help_header_text();
std::string entry_list_text();
std::string entry_help_text(const Entry &entry);

}
}
