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
//   joints come from, the action that drives it, and the number the edit data carries. The action travels by copy (a
//   motion value is a persistent one, so the session cannot move it under the worker), the asset by its path: a parsed
//   model is not a value the caller can hand over, so the worker parses every row on its own thread.
struct BakeWorldRow {
    std::string asset_path;
    MotionValue motion;
    int model_identity = 0;
};

struct BakeRequest {
    //   The whole world this bake walks: one row per model of the scene, in model order. The bake writes the rows
    //   written_models names and collides all of them.
    std::vector<BakeWorldRow> world;
    //   The rows this batch writes, in product order: one product per entry, and the one walk carries all of them.
    std::vector<std::size_t> written_models;
    std::string output_dir;
    //   The name each product takes on where the caller installs it, one per written model in the same order; the
    //   manifest records the same name, so the two never disagree about which file the edit data describes. An empty
    //   entry means a name derived from that written model's own file.
    std::vector<std::string> product_names;
    std::string profile;
    std::string profile_sha256;
    std::optional<int> substeps;
    //   Three frames, never one: the seed is where the world is built and the walk begins, from/to are the window every
    //   product keeps, and the walk ends at to.
    std::optional<long long> seed;
    std::optional<long long> from;
    std::optional<long long> to;
    std::optional<Vec3> gravity;
    //   The pre-roll the world is seeded with and where those four cells came from, resolved by the caller that has both
    //   the edit data and the profile in hand: the bake reads them, it never resolves a second time.
    std::optional<ResolvedPreroll> preroll;
    std::string ground_truth;
    Switch physics = Switch::On;
    bool include_physics = true;
    bool stamp = false;
};

//   What one written model's product owns: the VMD that landed for it and the manifest beside that file.
struct BakedProduct {
    std::string vmd_path;
    long long vmd_bytes = 0;
    std::string vmd_sha256;
    std::string manifest_path;
};

struct BakedBatch {
    bool ok = false;
    std::string problem;
    std::vector<std::string> log;
    //   One product per written model, in the same order, and only when the batch is ok: a batch is all or nothing.
    std::vector<BakedProduct> products;
    //   What the world this batch was walked in carried: the models the bake could read out of the slice, and their
    //   rigid bodies. One walk, so these two belong to the batch and not to any one product.
    long long world_models = 0;
    long long world_rigid_bodies = 0;
};

BakedBatch bake_models(const BakeRequest &request);

}
