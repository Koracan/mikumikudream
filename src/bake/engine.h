#pragma once

#include "core/switch.h"

#include <string>
#include <vector>

namespace mmdm {

struct BakeRequest {
    std::string model;
    std::string motion;
    std::string output_dir;
    std::string profile;
    std::string profile_sha256;
    std::string substeps;
    std::string start;
    std::string end;
    std::string gravity;
    std::string preroll;
    std::string ground_truth;
    Switch physics = Switch::On;
    bool stamp = false;
};

struct BakedProduct {
    bool ok = false;
    std::string problem;
    std::vector<std::string> log;
    std::string vmd_path;
    long long vmd_bytes = 0;
    std::string vmd_sha256;
    std::string manifest_path;
};

BakedProduct bake_the_model(const BakeRequest &request);

}
