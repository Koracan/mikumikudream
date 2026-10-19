#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct PoseComponentDecl {
    const char* name;
    bool rotation;
};

const std::vector<PoseComponentDecl>& pose_component_decls();

int pose_component_slot(const std::string& name);

int pose_translation_component_count();

std::vector<std::string> pose_component_names();

std::string pose_component_names_text(const char* separator);

}
