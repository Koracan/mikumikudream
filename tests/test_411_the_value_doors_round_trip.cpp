// Machine-readable lines: one line per case, one fact per cell. The judge reads these lines only.
//
// The two roads between a file's shape and the value: loading then writing must come back field for field, and writing
// then loading must come back as the same value (which is what says the canonical order is applied exactly once).
#include "core/value_doors.h"

#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>

namespace {

using namespace mmdm;

std::vector<std::string> g_lines;

BoneKeyframe a_bone_key(FrameIndex frame, int record, float y) {
    BoneKeyframe key;
    key.frame = frame;
    key.file_record = record;
    key.translation = Vec3{0.1f * static_cast<float>(frame), y, 0.0f};
    key.rotation = Vec4{0.0f, y, 0.0f, 1.0f};
    key.raw_name_field = {static_cast<std::uint8_t>(frame & 0xff), 7};
    key.raw_interpolation = {1, 2, 3, 4, 5, 6, 7, 8};
    return key;
}

//   A motion as a file hands it over: two bone tracks (one frame the file repeated three times, its records written in
//   the file's own order), a morph track, an IK track and a controller track with a rest position.
Motion a_loaded_motion() {
    Motion motion;
    motion.target_model_name = "model";
    motion.preferred_fps = 30.0f;
    motion.raw_model_name_field = {9, 8, 7};
    motion.max_frame = 20;
    BoneTrack center;
    center.bone_name = "center";
    center.keyframes = {a_bone_key(20, -1, 0.4f), a_bone_key(10, 3, 0.3f), a_bone_key(0, -1, 0.0f),
                        a_bone_key(10, 1, 0.1f)};
    BoneTrack hip;
    hip.bone_name = "hip";
    hip.keyframes = {a_bone_key(5, -1, 0.5f)};
    motion.bone_tracks = {center, hip};
    MorphKeyframe morph;
    morph.frame = 3;
    morph.weight = 0.25f;
    morph.file_record = 2;
    morph.raw_name_field = {4};
    MorphTrack smile;
    smile.morph_name = "smile";
    smile.keyframes = {morph};
    motion.morph_tracks = {smile};
    IkKeyframe ik;
    ik.frame = 7;
    ik.enabled = false;
    IkTrack ik_track;
    ik_track.bone_name = "leg";
    ik_track.keyframes = {ik};
    motion.ik_tracks = {ik_track};
    ControllerKeyframe controller_key;
    controller_key.frame = 11;
    controller_key.position = Vec3{0.2f, 0.3f, 0.4f};
    ControllerTrack arm;
    arm.name = "arm";
    arm.parent_bone = "shoulder";
    arm.rest = Vec3{1.0f, 2.0f, 3.0f};
    arm.keyframes = {controller_key};
    motion.controller_tracks = {arm};
    return motion;
}

long long bone_keys_differ(const BoneTrack &a, const BoneTrack &b) {
    if (a.bone_name != b.bone_name || a.keyframes.size() != b.keyframes.size())
        return 1;
    long long bad = 0;
    for (std::size_t i = 0; i < a.keyframes.size(); i++) {
        const BoneKeyframe &x = a.keyframes[i];
        const BoneKeyframe &y = b.keyframes[i];
        if (x.frame != y.frame || x.file_record != y.file_record)
            bad++;
        if (x.translation.x != y.translation.x || x.translation.y != y.translation.y || x.translation.z != y.translation.z)
            bad++;
        if (x.rotation.x != y.rotation.x || x.rotation.y != y.rotation.y || x.rotation.z != y.rotation.z ||
            x.rotation.w != y.rotation.w)
            bad++;
        if (x.ix.x1 != y.ix.x1 || x.iy.y1 != y.iy.y1 || x.iz.x2 != y.iz.x2 || x.irotation.y2 != y.irotation.y2)
            bad++;
        if (x.raw_name_field != y.raw_name_field || x.raw_interpolation != y.raw_interpolation)
            bad++;
        if (x.physics_simulation_enabled != y.physics_simulation_enabled)
            bad++;
    }
    return bad;
}

//   The canonical order, spelled out here and not read from the implementation: a judge that borrows the comparator
//   it is judging moves with it.
bool by_frame(const BoneKeyframe &a, const BoneKeyframe &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.file_record >= 0;
    const bool b_from_a_file = b.file_record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.file_record < b.file_record;
}

long long the_fields_that_differ(const Motion &want, const Motion &got) {
    long long bad = 0;
    if (want.target_model_name != got.target_model_name)
        bad++;
    if (want.preferred_fps != got.preferred_fps)
        bad++;
    if (want.raw_model_name_field != got.raw_model_name_field)
        bad++;
    if (want.bone_tracks.size() != got.bone_tracks.size())
        return bad + 1;
    for (std::size_t i = 0; i < want.bone_tracks.size(); i++)
        bad += bone_keys_differ(want.bone_tracks[i], got.bone_tracks[i]);
    if (want.morph_tracks.size() != got.morph_tracks.size())
        return bad + 1;
    for (std::size_t i = 0; i < want.morph_tracks.size(); i++) {
        if (want.morph_tracks[i].morph_name != got.morph_tracks[i].morph_name)
            bad++;
        if (want.morph_tracks[i].keyframes.size() != got.morph_tracks[i].keyframes.size()) {
            bad++;
            continue;
        }
        for (std::size_t k = 0; k < want.morph_tracks[i].keyframes.size(); k++) {
            const MorphKeyframe &x = want.morph_tracks[i].keyframes[k];
            const MorphKeyframe &y = got.morph_tracks[i].keyframes[k];
            if (x.frame != y.frame || x.weight != y.weight || x.file_record != y.file_record ||
                x.raw_name_field != y.raw_name_field)
                bad++;
        }
    }
    if (want.ik_tracks.size() != got.ik_tracks.size())
        return bad + 1;
    for (std::size_t i = 0; i < want.ik_tracks.size(); i++) {
        if (want.ik_tracks[i].bone_name != got.ik_tracks[i].bone_name)
            bad++;
        if (want.ik_tracks[i].keyframes.size() != got.ik_tracks[i].keyframes.size()) {
            bad++;
            continue;
        }
        for (std::size_t k = 0; k < want.ik_tracks[i].keyframes.size(); k++) {
            if (want.ik_tracks[i].keyframes[k].frame != got.ik_tracks[i].keyframes[k].frame ||
                want.ik_tracks[i].keyframes[k].enabled != got.ik_tracks[i].keyframes[k].enabled)
                bad++;
        }
    }
    if (want.controller_tracks.size() != got.controller_tracks.size())
        return bad + 1;
    for (std::size_t i = 0; i < want.controller_tracks.size(); i++) {
        const ControllerTrack &x = want.controller_tracks[i];
        const ControllerTrack &y = got.controller_tracks[i];
        if (x.name != y.name || x.parent_bone != y.parent_bone)
            bad++;
        if (x.rest.x != y.rest.x || x.rest.y != y.rest.y || x.rest.z != y.rest.z)
            bad++;
        if (x.keyframes.size() != y.keyframes.size()) {
            bad++;
            continue;
        }
        for (std::size_t k = 0; k < x.keyframes.size(); k++) {
            if (x.keyframes[k].frame != y.keyframes[k].frame)
                bad++;
            if (x.keyframes[k].position.x != y.keyframes[k].position.x ||
                x.keyframes[k].position.y != y.keyframes[k].position.y ||
                x.keyframes[k].position.z != y.keyframes[k].position.z)
                bad++;
        }
    }
    return bad;
}

void keep(const std::string &name, long long mismatches, const std::string &identity, const std::string &again) {
    char line[512];
    std::snprintf(line, sizeof(line), "VALUEDOOR case=%s mismatches=%lld identity=%s again_identity=%s cells=4",
                  name.c_str(), mismatches, identity.c_str(), again.c_str());
    g_lines.push_back(line);
}

//   The same key set through two edit histories: the record stream is a function of the content, so both write one
//   stream. The order a writer emits is the value's canonical order, never the order the keys were inserted in.
void the_two_edit_histories() {
    BoneKeyframe ten = a_bone_key(10, -1, 0.1f);
    BoneKeyframe fifteen = a_bone_key(15, -1, 0.2f);
    const MotionValue nothing;
    MotionValue ten_then_fifteen = the_motion_with_a_bone_key(nothing, "center", 10, ten, true, nullptr);
    ten_then_fifteen = the_motion_with_a_bone_key(ten_then_fifteen, "center", 15, fifteen, true, nullptr);
    MotionValue fifteen_then_ten = the_motion_with_a_bone_key(nothing, "center", 15, fifteen, true, nullptr);
    fifteen_then_ten = the_motion_with_a_bone_key(fifteen_then_ten, "center", 10, ten, true, nullptr);
    const Motion written_one = the_motion_a_draft_writes(ten_then_fifteen);
    const Motion written_two = the_motion_a_draft_writes(fifteen_then_ten);
    keep("two-edit-histories-one-record-stream", the_fields_that_differ(written_one, written_two),
         ten_then_fifteen.identity().hex(), fifteen_then_ten.identity().hex());
}

void the_round_trips() {
    const Motion loaded = a_loaded_motion();
    const MotionValue value = the_value_of_a_loaded_motion(loaded);
    const Motion written = the_motion_a_draft_writes(value);
    //  The order a writer produces is the canonical one: the file's own record order for a repeated frame is not it.
    Motion expected = loaded;
    for (BoneTrack &track : expected.bone_tracks)
        std::stable_sort(track.keyframes.begin(), track.keyframes.end(), by_frame);
    keep("loaded-to-value-to-written", the_fields_that_differ(expected, written), value.identity().hex(), "-");

    const MotionValue again = the_value_of_a_loaded_motion(written);
    keep("value-to-written-to-value", again.identity() == value.identity() ? 0 : 1, value.identity().hex(),
         again.identity().hex());

    const MotionValue from_the_unordered = the_value_of_a_loaded_motion(loaded);
    keep("the-order-a-file-wrote-does-not-reach-the-value",
         from_the_unordered.identity() == again.identity() ? 0 : 1, from_the_unordered.identity().hex(),
         again.identity().hex());
}

}

int main() {
    the_round_trips();
    the_two_edit_histories();
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", g_lines.size());
    for (const std::string &line : g_lines)
        std::printf("%s\n", line.c_str());
    return 0;
}
