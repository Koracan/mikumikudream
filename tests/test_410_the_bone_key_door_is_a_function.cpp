// Machine-readable lines: one line per case, one fact per cell. The judge reads these lines only.
//
// One bone key written through the value: the same old value and the same edit give the same value (same identity),
// the old value keeps every byte it had, a frame a file repeated comes back as that frame's one record, and a write
// that cannot land says why in the same words it says today. The door is the only road: these cases call it.
#include "session/edit_data.h"
#include "session/edit_data_write.h"

#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>

namespace {

using namespace mmdm;
using namespace mmdm::session;

std::vector<std::string> g_lines;

//   The canonical order of one track's records: frame ascending, and two records at one frame decided by the record
//   they came from (a key an edit wrote carries none and comes after the ones a file carried).
template <class Key> bool by_frame(const Key &a, const Key &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.file_record >= 0;
    const bool b_from_a_file = b.file_record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.file_record < b.file_record;
}

BoneKeyframe a_key(FrameIndex frame, int record, float rotation_y) {
    BoneKeyframe key;
    key.frame = frame;
    key.file_record = record;
    key.rotation = Vec4{0.0f, rotation_y, 0.0f, 1.0f};
    return key;
}

//   Two bone tracks: "center" carries a frame a file repeated three times, "hip" carries one key. One morph track and
//   one controller track are there so a write is proved to leave its neighbours alone.
MotionValue a_motion() {
    std::vector<BoneKeyframe> center{a_key(0, -1, 0.0f), a_key(10, 1, 0.1f), a_key(10, 2, 0.2f), a_key(10, 3, 0.3f),
                                     a_key(20, -1, 0.4f)};
    std::vector<BoneKeyframe> hip{a_key(5, -1, 0.5f)};
    std::vector<BoneTrackValue> bone_tracks{
        BoneTrackValue{"center", PersistentKeyMap<BoneKeyframe>::from_a_sequence(center, by_frame<BoneKeyframe>)},
        BoneTrackValue{"hip", PersistentKeyMap<BoneKeyframe>::from_a_sequence(hip, by_frame<BoneKeyframe>)}};
    MorphKeyframe morph;
    morph.frame = 3;
    morph.weight = 0.5f;
    std::vector<MorphKeyframe> morph_keys{morph};
    std::vector<MorphTrackValue> morph_tracks{
        MorphTrackValue{"smile", PersistentKeyMap<MorphKeyframe>::from_a_sequence(morph_keys, by_frame<MorphKeyframe>)}};
    return MotionValue("model", 30.0f, {}, PersistentVector<BoneTrackValue>::from_a_sequence(bone_tracks),
                       PersistentVector<MorphTrackValue>::from_a_sequence(morph_tracks), PersistentVector<IkTrackValue>(),
                       PersistentVector<ControllerTrackValue>());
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

std::size_t the_keys_of(const EditData &edit, const std::string &bone) {
    const ModelValue *model = edit.model_at(0);
    if (model == nullptr)
        return 0;
    const BoneTrackValue *track = the_bone_track_named(model->motion(), bone);
    return track == nullptr ? 0 : track->keyframes.size();
}

std::string the_frames_of(const EditData &edit, const std::string &bone) {
    const ModelValue *model = edit.model_at(0);
    if (model == nullptr)
        return "none";
    const BoneTrackValue *track = the_bone_track_named(model->motion(), bone);
    if (track == nullptr)
        return "none";
    std::string out;
    for (const BoneKeyframe &key : track->keyframes.to_a_sequence()) {
        if (!out.empty())
            out += ",";
        out += std::to_string(key.frame);
    }
    return out.empty() ? std::string("none") : out;
}

std::size_t the_records_at(const EditData &edit, const std::string &bone, FrameIndex frame) {
    const ModelValue *model = edit.model_at(0);
    if (model == nullptr)
        return 0;
    const BoneTrackValue *track = the_bone_track_named(model->motion(), bone);
    return track == nullptr ? 0 : track->keyframes.count_at(frame);
}

struct Case {
    std::string name;
    std::string identity;
    std::string old_identity;
    std::string again_identity;
    long long unchanged = 0;
    std::size_t removed = 0;
    std::size_t tracks = 0;
    std::size_t keys = 0;
    std::size_t at_records = 0;
    std::string frames;
    std::string problem;
};

void keep(const Case &one) {
    char line[1024];
    std::snprintf(line, sizeof(line),
                  "BONEKEY case=%s identity=%s old_identity=%s again_identity=%s unchanged=%lld removed=%zu"
                  " tracks=%zu keys=%zu at_records=%zu key_frames=%s problem=%s cells=11",
                  one.name.c_str(), one.identity.c_str(), one.old_identity.c_str(), one.again_identity.c_str(),
                  one.unchanged, one.removed, one.tracks, one.keys, one.at_records, one.frames.c_str(),
                  one.problem.c_str());
    g_lines.push_back(line);
}

//   One case: the door's answer over the same old value, run twice so "the same edit twice" is a reading and not a
//   claim. The old value's identity is taken before and after both calls.
Case the_door(const std::string &name, const EditData &old, const BoneKeyWrite &write, const std::string &bone,
              FrameIndex frame) {
    const std::string before = old.identity().hex();
    Case one;
    one.name = name;
    one.old_identity = before;
    std::size_t removed = 0;
    std::string problem;
    const EditData first = write_a_bone_key(old, write, nullptr, &removed, &problem);
    one.removed = removed;
    one.problem = spaced(problem);
    one.identity = first.identity().hex();
    std::string again_problem;
    const EditData second = write_a_bone_key(old, write, nullptr, nullptr, &again_problem);
    one.again_identity = second.identity().hex();
    const std::string now = old.identity().hex();
    one.unchanged = now == before ? 1 : 0;
    one.tracks = first.model_at(0) != nullptr ? first.model_at(0)->motion().bone_tracks().size() : 0;
    one.keys = the_keys_of(first, bone);
    one.at_records = the_records_at(first, bone, frame);
    one.frames = the_frames_of(first, bone);
    return one;
}

void the_cases() {
    const MotionValue motion = a_motion();
    const EditData edit = an_edit(motion);
    keep(the_door("write-a-new-key", edit,
                  BoneKeyWrite{0, "center", 30, true, a_key(30, -1, 0.9f)}, "center", 30));
    keep(the_door("write-a-key-the-frame-already-had", edit,
                  BoneKeyWrite{0, "center", 10, true, a_key(10, -1, 0.7f)}, "center", 10));
    keep(the_door("write-on-a-track-that-is-not-there", edit,
                  BoneKeyWrite{0, "arm", 4, true, a_key(4, -1, 0.25f)}, "arm", 4));
    keep(the_door("delete-a-frame-that-carries-three-records", edit,
                  BoneKeyWrite{0, "center", 10, false, BoneKeyframe{}}, "center", 10));
    keep(the_door("delete-a-frame-that-carries-one-record", edit,
                  BoneKeyWrite{0, "hip", 5, false, BoneKeyframe{}}, "hip", 5));
    keep(the_door("delete-a-frame-that-carries-nothing", edit,
                  BoneKeyWrite{0, "center", 33, false, BoneKeyframe{}}, "center", 33));
    keep(the_door("no-such-model", edit, BoneKeyWrite{9, "center", 1, true, a_key(1, -1, 0.0f)}, "center", 1));
}

}

int main() {
    the_cases();
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", g_lines.size());
    for (const std::string &line : g_lines)
        std::printf("%s\n", line.c_str());
    return 0;
}
