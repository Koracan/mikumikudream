#pragma once

#include "core/edit_values.h"
#include "core/physics_profile.h"
#include "core/switch.h"

#include <cstddef>
#include <optional>
#include <string>
#include <vector>

namespace mmdm {

//   One row of the slice a bake walks: a model of the scene as the world reads it - the file its bones, bodies and
//   joints come from, the action that drives it, and the number its document carries. The action travels by copy (a
//   motion value is a persistent one, so the session cannot move it under the worker), the asset by its path: a parsed
//   model is not a value the caller can hand over, so the worker parses every row on its own thread.
struct BakeWorldRow {
    std::string asset_path;
    MotionValue motion;
    int model_identity = 0;
};

struct BakeRequest {
    //   The whole world this bake walks: one row per model of the scene, in model order, and the row of it whose keys
    //   the product carries. The bake writes one model and collides all of them.
    std::vector<BakeWorldRow> world;
    std::size_t written_model = 0;
    std::string output_dir;
    //   The name the product takes on where the caller installs it; the manifest records the same name, so the two
    //   never disagree about which file the document describes. Empty means a name derived from the written model's.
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
    //   What the world this product was baked in carried: the models the bake could read out of the slice, and their
    //   rigid bodies. The product describes one model; these two say how wide the world around it was.
    long long world_models = 0;
    long long world_rigid_bodies = 0;
};

BakedProduct bake_model(const BakeRequest &request);

}
