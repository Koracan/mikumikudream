#pragma once

#include "gui/entries.h"

#include <initializer_list>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

const std::vector<EntryParam>& session_source_params();
const std::vector<EntryParam>& session_range_params();
const std::vector<EntryParam>& session_load_params();
const std::vector<EntryParam>& scrub_params();
const std::vector<EntryParam>& viewport_params();

EntryParam member_param(const std::string& tier, const std::string& member);

template <typename... Rest>
std::vector<EntryParam> entry_params(std::initializer_list<EntryParam> own, Rest... groups)
{
    std::vector<EntryParam> all(own);
    (all.insert(all.end(), groups.begin(), groups.end()), ...);
    return all;
}

}
}
