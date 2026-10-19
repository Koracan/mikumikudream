#pragma once

#include "report/manifest.h"

#include <string>
#include <vector>

namespace mmdm {

struct ComposeOptions {
    std::string output_path;
    std::vector<std::string> sources;
    std::vector<ManifestEntry> extra_inputs;
    std::vector<ManifestEntry> extra_outputs;
    std::vector<std::string> extra_operators;
    bool stamp = false;
};

bool compose_manifest(const ComposeOptions& options, std::string* err, std::string* info);

}
