#pragma once

#include "core/edit_values.h"
#include "core/physics_profile.h"
#include "core/switch.h"

#include <optional>
#include <string>
#include <vector>

namespace mmdm {

struct BakeRequest {
    std::string model;
    //   The action this product collapses, taken from the session's own value: the bake samples this memory and never
    //   a motion file it wrote first. An empty one is the rest pose.
    MotionValue motion;
    std::string output_dir;
    //   The name the product takes on where the caller installs it; the manifest records the same name, so the two
    //   never disagree about which file the document describes. Empty means a name derived from the model's.
    std::string product_name;
    std::string profile;
    std::string profile_sha256;
    std::optional<int> substeps;
    //   Three frames, never one: the seed is where the world is built and the walk begins, from/to are the window the
    //   product keeps, and the walk ends at to.
    std::optional<long long> seed;
    std::optional<long long> from;
    std::optional<long long> to;
    std::optional<Vec3> gravity;
    std::optional<PhysicsPrerollSettings> preroll;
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

BakedProduct bake_model(const BakeRequest &request);

}
