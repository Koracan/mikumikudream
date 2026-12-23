#pragma once

#include "operators/answer.h"

#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   One product a batch landed: the file, the manifest beside it, and the model it carries.
struct ExportProduct {
    std::string path;
    std::string manifest;
    long long bytes = 0;
    std::string sha256;
    std::string model_identity;
    std::string model_name;
    void write(OperatorData data) const;
};

//   What an export answers: the flight this run holds (the one in flight, or the one it ran last), folded into one
//   record by its worker and read here on every call. Nothing in it is a snapshot of the three values.
struct ExportProgress {
    bool started = false;
    bool finished = false;
    bool ok = false;
    bool cancelled = false;
    long long frames = 0;
    long long frame_first = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    bool per_frame = true;
    bool monotone = true;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long cancel_frame = 0;
    //   The products this flight was asked for, and the ones that landed: one call bakes as many models as it names,
    //   so the products are a list and the two counts are what a reader compares against it.
    long long products_wanted = 0;
    long long products_landed = 0;
    std::vector<ExportProduct> products;
    //   The models the call asked for, by the identities the readings write down.
    std::vector<std::string> models;
    std::string scratch;
    std::string problem;
    //   How wide the world this flight was walked in is: the models and the rigid bodies the bake's slice carried.
    long long world_models = 0;
    long long world_rigid_bodies = 0;

    //   A flight that has not finished may still be winding down after a cancel: this is the one place "is a bake
    //   running right now" is computed, and it is not the same question as "was it cancelled".
    bool running() const { return started && !finished; }
    void write(OperatorData data) const;
};

}
}
