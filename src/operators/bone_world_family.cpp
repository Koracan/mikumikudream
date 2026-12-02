#include "operators/bone_world_family.h"

#include "core/edit_values.h"
#include "core/math.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/pose_table.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/model_assets.h"
#include "session/view.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   One bone this reading answers: the name the address resolved to, whether the document carries a key there, and the
//   world matrix of the settled pose. The matrix is written in the 16-number layout dump_bones writes, so a reader of
//   either reads the same slots.
struct BoneWorldRow {
    std::string bone;
    bool keyed = false;
    Mat4 world;
};

struct BoneWorldReading {
    FrameIndex frame = 0;
    std::string model;
    std::string preview;
    std::vector<BoneWorldRow> rows;
};

//   The names, the matrices and the key facts are parallel lists: one name per matrix, one key fact per name. A map
//   keyed by bone name is not a shape this layer can declare - the declaration names every key - and a row per bone
//   would put a dict between a caller and every matrix.
void write_bone_world_data(OperatorData data, const BoneWorldReading &reading) {
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("model").text(reading.model);
    data.key("preview").text(reading.preview);
    data.key("bones").begin_array();
    for (const BoneWorldRow &row : reading.rows)
        data.text(row.bone);
    data.end_array();
    data.key("world").begin_array();
    for (const BoneWorldRow &row : reading.rows) {
        data.begin_array();
        for (const float number : row.world.m)
            data.number(static_cast<double>(number));
        data.end_array();
    }
    data.end_array();
    data.key("keyed").begin_array();
    for (const BoneWorldRow &row : reading.rows)
        data.truth(row.keyed);
    data.end_array();
}

//   The names this call could not resolve, all of them at once: a typo is refused before the world is walked, and the
//   refusal says which names were wrong instead of answering zero for them.
std::string names_refused(const char *op, const ModelAsset &asset, const std::vector<std::string> &missing) {
    TextBuilder why;
    why.literal(op)
        .literal(": refusing: the bones this call names include names that model '")
        .literal(asset.name)
        .literal("' does not carry (")
        .integer(static_cast<long long>(asset.skeleton.bones.size()))
        .literal(" bones): ");
    for (std::size_t at = 0; at < missing.size(); at++) {
        if (at != 0)
            why.literal(", ");
        why.literal("'").literal(missing[at]).literal("'");
    }
    return why
        .literal(". A controller this model's chain plan names has a value but no world matrix, so it is not a"
                 " bone this call reads; nothing was read")
        .take();
}

Answer bone_worlds_at_one_frame(const Params &params, OperatorData data, const EditData &edit,
                                const session::View &view, const session::EditStack &) {
    const char *op = "bone_world_matrices";
    Answer answer;
    if (const std::string preview_refusal = the_export_rule_refusal(op, view); !preview_refusal.empty()) {
        answer.refuse(preview_refusal);
        return answer;
    }
    const long long asked = param_integer(params, "frame");
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why)) {
        answer.refuse(
            TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was read").take());
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: the model this call names has no skeleton this session parsed, so there"
                                   " is no bone matrix to read; nothing was read")
                          .take());
        return answer;
    }
    const TextsView named = param_texts(params, "bones");
    if (named.empty()) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: bones names no bone, and this reading answers one world matrix per name"
                                   " it is given; nothing was read")
                          .take());
        return answer;
    }
    std::vector<BoneIndex> bones;
    bones.reserve(named.size());
    std::vector<std::string> missing;
    for (std::size_t at = 0; at < named.size(); at++) {
        const std::string name(named[at]);
        const BoneIndex bone = asset->skeleton.find(name);
        if (bone < 0)
            missing.push_back(name);
        else
            bones.push_back(bone);
    }
    if (!missing.empty()) {
        answer.refuse(names_refused(op, *asset, missing));
        return answer;
    }
    //   The one expensive step: the frame's settled pose, read through the table crossings reads, so the first call
    //   per value pays the world walk once and every later call reads the frame it names.
    const SettledFramePose settled = the_settled_pose_of_a_frame(edit, view, asked);
    if (settled.poses == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: ")
                          .literal(settled.refusal)
                          .literal("; nothing was read")
                          .take());
        return answer;
    }
    if (model >= settled.poses->size()) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: the settled pose of this frame carries ")
                          .integer(static_cast<long long>(settled.poses->size()))
                          .literal(" model(s), and the model this call names is #")
                          .integer(static_cast<long long>(model))
                          .literal(" - that is a defect, not a missing model; nothing was read")
                          .take());
        return answer;
    }
    const std::vector<BonePose> &posed = (*settled.poses)[model].bones;
    if (posed.size() != asset->skeleton.bones.size()) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: the settled pose of model '")
                          .literal(asset->name)
                          .literal("' carries ")
                          .integer(static_cast<long long>(posed.size()))
                          .literal(" bone(s) against a skeleton of ")
                          .integer(static_cast<long long>(asset->skeleton.bones.size()))
                          .literal(" - that is a defect, not a missing bone; nothing was read")
                          .take());
        return answer;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const MotionValue *motion = edit.motion_of(model);
    BoneWorldReading reading;
    reading.frame = frame;
    reading.model = model_identity_cell(edit, model);
    reading.preview = view.preview();
    reading.rows.reserve(bones.size());
    for (const BoneIndex bone : bones) {
        const std::size_t at = static_cast<std::size_t>(bone);
        BoneWorldRow row;
        row.bone = asset->skeleton.bones[at].name;
        row.world = posed[at].world;
        if (motion != nullptr) {
            const BoneTrackValue *track = bone_track_named(*motion, row.bone);
            row.keyed = track != nullptr && track->keyframes.count_at(frame) != 0;
        }
        reading.rows.push_back(std::move(row));
    }
    write_bone_world_data(data, reading);
    return answer;
}

using BoneWorldsCall = decltype(&bone_worlds_at_one_frame);

//   The face and the purity are read off the implementation, never written in a declaration: this reading writes none
//   of the three values and touches no cell of this layer's state.
static_assert(writes_of_implementation<BoneWorldsCall>.empty());
static_assert(!touches_state_of_implementation<BoneWorldsCall>);

}

void register_bone_world_family() {
    Operator worlds{"bone_world_matrices", OperatorVisibility::Visible};
    worlds.set_implementation(bone_worlds_at_one_frame);
    worlds.summary =
        "the world matrix of each named bone in the pose the export preview's world has settled at one frame: the"
        " frame's own motion, with the world's write-back folded in and the controller half run, which is the pose"
        " crossings reads. Every row is 16 numbers in the row-major layout dump_bones writes, translation at 3, 7 and"
        " 11. keyed says the document's motion carries a key on that bone at that frame, not"
        " that the value holds: a key the world or a chain overwrites is what crossings' overwritten answers. A name"
        " that is not a bone of the model, a frame outside the keys' range, and a session not in the export preview"
        " are refused by name. It writes nothing; the first call per value walks the preview's world once.";
    worlds.params = {
        OperatorParam{"frame", true, "the frame to answer: any frame the value's keys cover, else refused by name.", "",
                      ParamType::Integer},
        OperatorParam{
            "bones", true,
            "the bones this call reads, by the names the model carries, in the order the answer keeps: at most"
            " 32. A name the model does not carry is refused and named, not answered as zero; a controller this"
            " model's chains name has a value, not a world matrix",
            "", ParamType::Texts},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text},
    };
    worlds.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        BoneWorldReading shape;
        shape.preview = session::kPreviewExport;
        shape.rows.push_back(BoneWorldRow{});
        write_bone_world_data(data, shape);
    };
    add_operator(worlds);
}

}
}
