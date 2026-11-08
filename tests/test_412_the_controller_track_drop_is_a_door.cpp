// Machine-readable lines: one line per case, one fact per cell. The judge reads these lines only.
//
// One controller track dropped out of the value because a bone key took its name: the same old value and the same
// drop give the same value (same identity), the old value keeps every byte it had, the track under that name is the
// one that leaves and its neighbours and the bone tracks stay, and a drop that cannot land says why in one sentence.
#include "core/edit_data.h"
#include "core/edit_data_write.h"

#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>

namespace {

using namespace mmdm;

std::vector<std::string> g_lines;

template <class Key> bool by_frame(const Key &a, const Key &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.file_record >= 0;
    const bool b_from_a_file = b.file_record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.file_record < b.file_record;
}

template <class Key> bool by_frame_only(const Key &a, const Key &b) { return a.frame < b.frame; }

BoneKeyframe a_bone_key(FrameIndex frame) {
    BoneKeyframe key;
    key.frame = frame;
    key.file_record = -1;
    return key;
}

ControllerKeyframe a_controller_key(FrameIndex frame, float x) {
    ControllerKeyframe key;
    key.frame = frame;
    key.position = Vec3{x, 0.0f, 0.0f};
    return key;
}

//   One bone track named "hip" and one named "center"; three controller tracks, one of them carrying the name a bone
//   also carries ("hip"), one carrying a name no bone has ("arm"), and one with no key at all ("leg").
MotionValue a_motion() {
    std::vector<BoneTrackValue> bone_tracks{
        BoneTrackValue{"hip", PersistentKeyMap<BoneKeyframe>::from_a_sequence({a_bone_key(0), a_bone_key(10)},
                                                                              by_frame<BoneKeyframe>)},
        BoneTrackValue{"center", PersistentKeyMap<BoneKeyframe>::from_a_sequence({a_bone_key(5)},
                                                                                 by_frame<BoneKeyframe>)}};
    std::vector<ControllerTrackValue> controller_tracks{
        ControllerTrackValue{"hip", "center", Vec3{0.0f, 1.0f, 0.0f},
                             PersistentKeyMap<ControllerKeyframe>::from_a_sequence(
                                 {a_controller_key(0, 0.5f), a_controller_key(10, 1.5f)}, by_frame_only<ControllerKeyframe>)},
        ControllerTrackValue{"arm", "center", Vec3{0.0f, 1.0f, 0.0f},
                             PersistentKeyMap<ControllerKeyframe>::from_a_sequence({a_controller_key(5, 0.25f)},
                                                                                   by_frame_only<ControllerKeyframe>)},
        ControllerTrackValue{"leg", std::string(), Vec3{}, PersistentKeyMap<ControllerKeyframe>()}};
    return MotionValue("model", 30.0f, {}, PersistentVector<BoneTrackValue>::from_a_sequence(bone_tracks),
                       PersistentVector<MorphTrackValue>(), PersistentVector<IkTrackValue>(),
                       PersistentVector<ControllerTrackValue>::from_a_sequence(controller_tracks));
}

EditData an_edit(const MotionValue &motion) {
    const ModelValue model(7, StaticValue(), motion, GraphValue(), ModelRecord());
    const std::vector<ModelValue> models{model};
    const std::vector<int> order{0};
    return EditData(PersistentVector<ModelValue>::from_a_sequence(models), PersistentVector<int>::from_a_sequence(order),
                    CameraTrackValue(), builtin_physics_profile(), ProjectValue());
}

std::string spaced(const std::string &text) {
    std::string out = text;
    for (char &c : out) {
        if (c == ' ')
            c = '~';
    }
    return out.empty() ? std::string("none") : out;
}

const MotionValue *the_motion_of(const EditData &edit) {
    const ModelValue *model = edit.model_at(0);
    return model == nullptr ? nullptr : &model->motion();
}

std::string the_names_of(const EditData &edit) {
    const MotionValue *motion = the_motion_of(edit);
    if (motion == nullptr)
        return "none";
    std::string out;
    motion->controller_tracks().for_each([&out](const ControllerTrackValue &track) {
        if (!out.empty())
            out += ",";
        out += track.name;
    });
    return out.empty() ? std::string("none") : out;
}

std::size_t the_controller_tracks_of(const EditData &edit) {
    const MotionValue *motion = the_motion_of(edit);
    return motion == nullptr ? 0 : motion->controller_tracks().size();
}

std::size_t the_bone_tracks_of(const EditData &edit) {
    const MotionValue *motion = the_motion_of(edit);
    return motion == nullptr ? 0 : motion->bone_tracks().size();
}

struct Case {
    std::string name;
    std::string identity;
    std::string old_identity;
    std::string again_identity;
    long long unchanged = 0;
    std::size_t tracks = 0;
    std::size_t bone_tracks = 0;
    std::string names;
    long long had_track = 0;
    long long has_track = 0;
    std::size_t keys_before = 0;
    std::string problem;
};

void keep(const Case &one) {
    char line[2048];
    std::snprintf(line, sizeof(line),
                  "CTRLDROP case=%s identity=%s old_identity=%s again_identity=%s unchanged=%lld tracks=%zu"
                  " bone_tracks=%zu names=%s had_track=%lld has_track=%lld keys_before=%zu problem=%s cells=12",
                  one.name.c_str(), one.identity.c_str(), one.old_identity.c_str(), one.again_identity.c_str(),
                  one.unchanged, one.tracks, one.bone_tracks, one.names.c_str(), one.had_track, one.has_track,
                  one.keys_before, one.problem.c_str());
    g_lines.push_back(line);
}

//   One case: the door's answer over the same old value, run twice so "the same drop twice" is a reading and not a
//   claim. The old value's identity is read before and after both calls.
Case the_door(const std::string &name, const EditData &old, const ControllerTrackDrop &write) {
    const std::string before = old.identity().hex();
    Case one;
    one.name = name;
    one.old_identity = before;
    EditDelta first;
    std::string first_problem;
    const EditData once = drop_the_controller_track_named(old, write, &first, &first_problem);
    EditDelta second;
    std::string second_problem;
    const EditData twice = drop_the_controller_track_named(old, write, &second, &second_problem);
    one.identity = once.identity().hex();
    one.again_identity = twice.identity().hex();
    one.unchanged = old.identity().hex() == before ? 1 : 0;
    one.tracks = the_controller_tracks_of(once);
    one.bone_tracks = the_bone_tracks_of(once);
    one.names = the_names_of(once);
    one.had_track = first.controller.had_track ? 1 : 0;
    one.has_track = first.controller.has_track ? 1 : 0;
    one.keys_before = first.controller.keys_before.size();
    one.problem = spaced(first_problem);
    return one;
}

void the_cases() {
    const EditData edit = an_edit(a_motion());
    keep(the_door("drop-a-track-a-bone-also-names", edit, ControllerTrackDrop{0, "hip"}));
    keep(the_door("drop-a-track-no-bone-names", edit, ControllerTrackDrop{0, "arm"}));
    keep(the_door("drop-a-track-with-no-key", edit, ControllerTrackDrop{0, "leg"}));
    keep(the_door("drop-a-track-that-is-not-there", edit, ControllerTrackDrop{0, "tail"}));
    keep(the_door("no-such-model", edit, ControllerTrackDrop{9, "hip"}));
}

}

int main() {
    the_cases();
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", g_lines.size());
    for (const std::string &line : g_lines)
        std::printf("%s\n", line.c_str());
    return 0;
}
