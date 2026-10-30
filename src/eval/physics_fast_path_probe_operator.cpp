#include "core/scene.h"
#include "core/sha256.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"

#include <cstdint>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace {

const char *const kProbeName = "physics_fast_path_probe";

//   The digest of the products one evaluation produced: the world and the local matrix of every bone and
//   the morph weights of every model. The bytes go in field by field (never a raw struct), so the digest
//   stands for the same floats on every machine.
std::string digest_of_the_products(const std::vector<ModelEvaluation> &results) {
    Sha256 hash;
    const std::string scope = "mmdm.eval-products/1";
    hash.update(scope.data(), scope.size());
    const std::uint32_t model_count = static_cast<std::uint32_t>(results.size());
    hash.update(&model_count, sizeof(model_count));
    for (const ModelEvaluation &model : results) {
        const std::uint32_t bone_count = static_cast<std::uint32_t>(model.bones.size());
        hash.update(&bone_count, sizeof(bone_count));
        for (const BonePose &bone : model.bones) {
            float block[32];
            for (int k = 0; k < 16; k++) {
                block[k] = bone.world.m[k];
                block[16 + k] = bone.local.m[k];
            }
            hash.update(block, sizeof(block));
        }
        const std::uint32_t morph_count = static_cast<std::uint32_t>(model.morph_weights.size());
        hash.update(&morph_count, sizeof(morph_count));
        if (!model.morph_weights.empty())
            hash.update(model.morph_weights.data(), model.morph_weights.size() * sizeof(float));
    }
    return hash.hex_digest();
}

OperatorResult fail(const std::string &text) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, text));
    return result;
}

}

Operator make_physics_fast_path_probe_operator() {
    Operator op{kProbeName, {kWayExecute, false, true, OperatorVisibility::Internal, true}};
    op.summary = "self-check: walk the whole evaluation trip and the trip that runs after the physics write-back"
                 " on ONE state, and answer the two digests and whether they are equal";
    op.params = {
        {"model", true, "PMX model to read: the state the two arms walk is built from it", "", ParamType::Text},
        {"motion", true, "VMD motion for that model (read only): the same edit data on both arms", "", ParamType::Text},
        {"frame", true,
         "the frame the two arms walk: the world is replayed from frame 0 to it, that frame's evaluation leaves the"
         " state the fast arm walks on, and the physics then takes one more round of substeps on that frame (the beat)",
         "", ParamType::Integer},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        const auto wanted = [&params](const char *key) -> std::string {
            const auto found = params.find(key);
            return found == params.end() ? std::string() : found->second;
        };
        for (const char *key : {"model", "motion", "frame"}) {
            if (wanted(key).empty())
                return fail(std::string(kProbeName) + " requires --" + key);
        }
        const std::string model_path = wanted("model");
        const std::string motion_path = wanted("motion");
        const std::string frame_text = wanted("frame");
        char *end = nullptr;
        const long frame = std::strtol(frame_text.c_str(), &end, 10);
        if (end == nullptr || *end != '\0' || frame < 0) {
            return fail(std::string(kProbeName) + ": --frame must be a whole number of a frame (got '" + frame_text +
                        "'); nothing was computed");
        }

        ModelInstance model;
        Motion camera;
        std::string error;
        if (!load_model_file(model_path, model, error))
            return fail(std::string(kProbeName) + ": the model could not be read (" + error +
                        "); nothing was computed");
        if (!load_motion_file(motion_path, model, camera, error))
            return fail(std::string(kProbeName) + ": the motion could not be read (" + error +
                        "); nothing was computed");
        Scene scene;
        scene.timeline.start = 0;
        scene.timeline.end = model.motion.max_frame;
        scene.models.push_back(std::move(model));

        const PhysicsProfile profile = builtin_physics_profile();
        const int substeps = profile.substeps;
        std::unique_ptr<PhysicsStepper> stepper = make_bullet_physics_stepper(profile);
        SkeletonEvaluator evaluator(stepper.get(), substeps, profile.name, profile.step_seconds(substeps));

        for (FrameIndex walked = 0; walked < static_cast<FrameIndex>(frame); walked++)
            evaluator.evaluate(scene, walked);
        evaluator.evaluate(scene, static_cast<FrameIndex>(frame));
        stepper->continue_substeps(scene, substeps, profile.step_seconds(substeps));

        //   The fast arm walks first, on the state that frame's evaluation left: the whole trip below
        //   builds a fresh runtime of its own and replaces that state, so the other order would compare the
        //   fast arm against itself.
        if (!evaluator.republish_the_physics_pass(scene)) {
            OperatorResult refused = fail(std::string(kProbeName) +
                                          ": the trip after the physics write-back had no state of this scene to run"
                                          " on; nothing was compared");
            return refused;
        }
        const std::string fast = digest_of_the_products(evaluator.results());

        evaluator.republish_after_physics(scene, static_cast<FrameIndex>(frame),
                                          std::vector<char>(scene.models.size(), 1));
        const std::string whole = digest_of_the_products(evaluator.results());
        const bool equal = whole == fast;

        OperatorResult result;
        result.data_json = std::string("{\"operator\":") + json::quote(kProbeName) +
                           ",\"model\":" + json::quote(model_path) + ",\"motion\":" + json::quote(motion_path) +
                           ",\"frame\":" + json::integer(frame) + ",\"whole_digest\":" + json::quote(whole) +
                           ",\"fast_digest\":" + json::quote(fast) + ",\"equal\":" + (equal ? "true" : "false") + "}";
        const std::string state = "frame " + std::to_string(frame) + " of " + model_path + " with " + motion_path;
        if (equal) {
            result.log.push_back(
                log_line(LogLevel::Ok, std::string(kProbeName) + ": the two arms agree on one state (" + state +
                                           "): whole=" + whole + " fast=" + fast +
                                           " equal=yes (the whole evaluation trip and the trip after the"
                                           " physics write-back produced the same bytes)"));
        } else {
            result.ok = false;
            result.log.push_back(
                log_line(LogLevel::Fail, std::string(kProbeName) + ": the two arms differ on one state (" + state +
                                             "): the fast arm's digest " + fast +
                                             " is not the whole evaluation trip's digest " + whole +
                                             " equal=no (the trip after the physics write-back produced other bytes"
                                             " than the whole evaluation trip)"));
        }
        return result;
    };
    return op;
}

}
