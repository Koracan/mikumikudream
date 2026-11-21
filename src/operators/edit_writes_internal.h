#pragma once

#include "session/edit_data.h"
#include "core/camera.h"
#include "core/edit_payloads.h"
#include "core/edit_values.h"
#include "core/key_types.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/write_gates.h"
#include "session/view.h"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The thirteen write doors of this family and the arithmetic they share, declared once so the four files that carry
//   them are one family and not four: the keys, the recorded keys and the camera track, the controller value, and the
//   document's own two physics cells.

constexpr FrameIndex kTheAbsurdFrameBound = 1000000;
constexpr FrameIndex kTheCameraFrameBound = 2147483647;
constexpr int kTheSubstepsWithoutPhysics = 2;
constexpr const char *kTheDefaultProfileName = "stable";
constexpr const char *kTheNoPhysicsSpelling = "none";

std::string joined(const std::vector<std::string> &lines);
std::string bone_name_list(const DeformSkeleton &skeleton, std::size_t cap = 16);
std::string morph_name_list(const ModelAsset *asset, std::size_t cap = 16);
std::string controller_name_list(const MotionValue &motion, std::size_t cap = 16);
std::string key_frames_text(const PersistentKeyMap<BoneKeyframe> &keys, std::size_t cap = 8);
std::string curve_text(const InterpolationCurve &curve);
std::string frame_refused(const std::string &op, FrameIndex frame);
Vec4 vec4(const Quat &rotation);

//   The answer of a call that wrote the edit data: the value and the one line it says.
AnswerWith<EditData> an_answer(EditData landing);
AnswerWith<EditData> an_answer(WrittenEdit written);
AnswerWith<EditData> an_answer_that_moved_nothing(const EditData &edit);
AnswerWith<EditData> a_refusal(const EditData &edit, const std::string &why);

struct ModelCells {
    std::size_t index = 0;
    const ModelValue *model = nullptr;
    const MotionValue *motion = nullptr;
    const ModelAsset *asset = nullptr;
};
bool model_of_this_call(const Params &params, const EditData &edit, const session::View &view, ModelCells *cells,
                        std::string *refusal);
std::string model_refused(const std::string &op, const std::string &why);

struct BoneKeyOutcome {
    bool ok = false;
    std::string refusal;
    //   The value the write landed, and nothing at all before it lands: an EditData built to be overwritten is a whole
    //   project body allocated for no reader.
    std::optional<EditData> value;
    bool changed = false;
    bool inserted = false;
    bool removed = false;
    bool replaced = false;
    bool had_key = false;
    //   What the call wrote, as the names and numbers the answer hands on: no sentence is made of them here.
    Vec3 translation;
    Vec4 rotation;
    bool wrote_translation = false;
    bool wrote_rotation = false;
    //   The model's own IK produces this bone's rotation at this frame, so a rotation key here could not carry the pose
    //   and the write is translation-only: the bone whose IK drives it is the reason.
    bool ik_link_translation_only = false;
    std::string ik_driver;
    //   The norm of the rotation the call wrote, and 0 when it wrote none.
    double rotation_norm = 0.0;
};
//   The typed answer of one bone key: which bone at which frame, whether the call moved anything, the numbers it
//   wrote, and the two facts that used to be warnings. The declaring sink runs this same function.
void write_key_data(io::DataSink &sink, const std::string &bone, FrameIndex frame, const BoneKeyOutcome &outcome);

BoneKeyOutcome bone_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                BoneKeyEditKind kind, const std::string &bone, FrameIndex frame, bool has_translation,
                                const Vec3 &translation, bool has_rotation, const Vec4 &rotation);
//   A track that loses its last key leaves the action: these two make that write when there is one.
EditData morph_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &morph);
EditData bone_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &bone);
//   The one morph-key deletion, and the only thing the door and delete_key's morph row both call: the key at that frame
//   goes, a track that loses its last key goes with it, and the refusal is answered as a sentence.
std::string morph_key_taken_away(const EditData &edit, std::size_t model, const std::string &morph, FrameIndex frame,
                                 EditData *landing);

std::size_t camera_keys_at(const EditData &edit, FrameIndex frame);
//   The six numbers of one camera key, off the framing a call read or edited: a key carries the whole framing, so the
//   numbers a call did not name are the ones the frame already reads. One spelling, because the calls that hand a framing
//   to the camera-key writer agree on it.
Params framing_as_a_key(const CameraParameters &framing);
bool same_camera_key(const CameraKeyframe &left, const CameraKeyframe &right);

struct CameraNumbers {
    Vec3 look_at;
    Vec3 angle;
    double distance = 0.0;
    double fov = 0.0;
    bool perspective = true;
};
void camera_numbers_read(const Params &params, CameraNumbers *numbers);

struct RecordedKey {
    bool present = false;
    BoneKeyframe bone;
    MorphKeyframe morph;
};
std::string recorded_value_refused(const std::string &op, std::size_t model, const EditData &recorded);
//   One camera key written into the scene's own track: the caller names itself, because the refusal it can get back is
//   read by whoever called it and must not name another operator.
AnswerWith<EditData> camera_key_written(const std::string &op, const Params &, OperatorData, const EditData &,
                                        const session::EditStack &);

//   The thirteen doors, one per name they are registered under. Each takes the sink the front end supplied and writes
//   the facts of its answer into it: no door builds a sentence.
AnswerWith<EditData> bone_key_set(const Params &, OperatorData, const EditData &, const session::View &,
                                  const session::EditStack &);
AnswerWith<EditData> bone_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                      const session::EditStack &);
AnswerWith<EditData, session::View> pose_pinned(const Params &, OperatorData, const EditData &, const session::View &,
                                                const session::EditStack &);
AnswerWith<EditData> selected_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                          const session::EditStack &);
AnswerWith<EditData> key_curve_rewritten(const Params &, OperatorData, const EditData &, const session::View &,
                                         const session::EditStack &);
AnswerWith<EditData> morph_key_set(const Params &, OperatorData, const EditData &, const session::View &,
                                   const session::EditStack &);
AnswerWith<EditData> morph_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                       const session::EditStack &);
AnswerWith<EditData> record_put_back(const Params &, OperatorData, const EditData &, const session::View &,
                                     const session::EditStack &);
AnswerWith<EditData> morph_record_put_back(const Params &, OperatorData, const EditData &, const session::View &,
                                           const session::EditStack &);
AnswerWith<EditData> camera_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                        const session::EditStack &);
AnswerWith<EditData> controller_value_written(const Params &, OperatorData, const EditData &, const session::View &,
                                              const session::EditStack &);
AnswerWith<EditData> profile_put(const Params &, OperatorData, const EditData &, const session::View &,
                                 const session::EditStack &);
AnswerWith<EditData> physics_switched(const Params &, OperatorData, const EditData &, const session::View &,
                                      const session::EditStack &);

//   One row of a call that writes a set of rows: which subject it is (a bone, a morph or the scene camera), its name,
//   the frame, and whether the numbers it landed were the ones the gesture held. A call that writes a set answers with an
//   array of them, so the facts are the rows and not a sentence about them.
struct RowWritten {
    std::string kind;
    std::string name;
    FrameIndex frame = -1;
    bool held = false;
};

//   The writers of the facts of the twelve answers registered beside motion_set_key: the answers call them, and so does
//   each operator's declaring sink, so what a caller is told the answer carries is what the answer writes.
void write_deleted_bone_key_data(OperatorData &data, const std::string &bone, FrameIndex frame, std::size_t keys_left);
void write_deleted_morph_key_data(OperatorData &data, const std::string &morph, FrameIndex frame,
                                  std::size_t keys_left);
void write_pinned_rows_data(OperatorData &data, const std::vector<RowWritten> &rows, bool changed);
void write_deleted_rows_data(OperatorData &data, const std::vector<RowWritten> &rows);
void write_curve_data(OperatorData &data, const std::string &bone, FrameIndex frame, const std::string &channel,
                      const InterpolationCurve &curve, bool dropped_block);
void write_morph_key_data(OperatorData &data, const std::string &morph, FrameIndex frame, double weight, bool changed,
                          bool inserted);
void write_restored_bone_data(OperatorData &data, const std::string &bone, FrameIndex frame, const RecordedKey &record);
void write_restored_morph_data(OperatorData &data, const std::string &morph, FrameIndex frame,
                               const RecordedKey &record);
void write_camera_key_data(OperatorData &data, const CameraKeyframe &key, bool changed, bool inserted);
void write_deleted_camera_key_data(OperatorData &data, FrameIndex frame, std::size_t keys_left);
void write_controller_value_data(OperatorData &data, const std::string &name, FrameIndex frame, const Vec3 *position,
                                 const Vec4 *rotation, bool dropped_track, bool changed);
void write_profile_data(OperatorData &data, const std::string &profile, bool stepper, int substeps, bool changed);
void write_physics_data(OperatorData &data, bool on, const std::string &profile, int substeps, bool changed);

}
}
