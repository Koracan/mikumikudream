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

//   What every answer of this family says about the two cells it did not write.
constexpr const char *kTheCellsThisCallLeftAlone =
    "; this call wrote the edit data and nothing else: the view, which is where the selection stands, and the undo"
    " history are the ones this session already had";

std::string joined(const std::vector<std::string> &lines);
std::string bone_name_list(const DeformSkeleton &skeleton, std::size_t cap = 16);
std::string morph_name_list(const ModelAsset *asset, std::size_t cap = 16);
std::string controller_name_list(const MotionValue &motion, std::size_t cap = 16);
std::string key_frames_text(const PersistentKeyMap<BoneKeyframe> &keys, std::size_t cap = 8);
std::string curve_text(const InterpolationCurve &curve);
std::string frame_refused(const std::string &op, FrameIndex frame);
Vec4 vec4(const Quat &rotation);

//   The answer of a call that wrote the edit data: the value and the one line it says.
AnswerWith<EditData> an_answer(EditData landing, std::string text);
AnswerWith<EditData> an_answer(WrittenEdit written, std::string text);
AnswerWith<EditData> an_answer_that_moved_nothing(const EditData &edit, const std::string &text);
//   A call that wrote the edit data and says nothing: what it did is in the data of the answer.
AnswerWith<EditData> an_answer_with_no_text(EditData landing);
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
    std::string note;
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
BoneKeyOutcome bone_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                BoneKeyEditKind kind, const std::string &bone, FrameIndex frame, bool has_translation,
                                const Vec3 &translation, bool has_rotation, const Vec4 &rotation);
AnswerWith<EditData> bone_key_answer(const EditData &edit, BoneKeyOutcome outcome, const ModelCells &cells,
                                     const std::string &op);
//   The typed answer of one bone key: the bone and the frame it stands on, whether the call moved anything, and the
//   numbers it wrote. The declaring sink runs this same function, so what a caller is told the answer carries is what
//   the answer writes.
void write_the_key_data(io::DataSink &sink, const std::string &bone, FrameIndex frame, const BoneKeyOutcome &outcome);

//   A track that loses its last key leaves the action: these two make that write when there is one.
EditData morph_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &morph);
EditData bone_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &bone);

std::size_t camera_keys_at(const EditData &edit, FrameIndex frame);
//   The six numbers of one camera key, off the framing a call read or edited: a key carries the whole framing, so the
//   numbers a call did not name are the ones the frame already reads. One spelling, because three doors hand a framing
//   to the one camera-key writer.
Params framing_as_a_key(const CameraParameters &framing);
std::string camera_key_text(const CameraKeyframe &key);
std::string camera_frames_text(const EditData &edit, std::size_t cap = 16);
std::string camera_neighbours_text(const EditData &edit, FrameIndex frame);
bool same_camera_key(const CameraKeyframe &left, const CameraKeyframe &right);

struct CameraNumbers {
    Vec3 look_at;
    Vec3 angle;
    double distance = 0.0;
    double fov = 0.0;
};
std::string camera_numbers_read(const Params &params, CameraNumbers *numbers);

struct RecordedKey {
    bool present = false;
    BoneKeyframe bone;
    MorphKeyframe morph;
};
std::string recorded_value_refused(const std::string &op, std::size_t model, const EditData &recorded);

//   The thirteen doors, one per name they are registered under.
AnswerWith<EditData> bone_key_set(const Params &, OperatorData, const EditData &, const session::View &,
                                  const session::EditStack &);
AnswerWith<EditData> bone_key_deleted(const Params &, const EditData &, const session::View &,
                                      const session::EditStack &);
AnswerWith<EditData, session::View> pose_pinned(const Params &, const EditData &, const session::View &,
                                                const session::EditStack &);
AnswerWith<EditData> selected_key_deleted(const Params &, const EditData &, const session::View &,
                                          const session::EditStack &);
AnswerWith<EditData> key_curve_rewritten(const Params &, const EditData &, const session::View &,
                                         const session::EditStack &);
AnswerWith<EditData> morph_key_set(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerWith<EditData> record_put_back(const Params &, const EditData &, const session::View &,
                                     const session::EditStack &);
AnswerWith<EditData> morph_record_put_back(const Params &, const EditData &, const session::View &,
                                           const session::EditStack &);
AnswerWith<EditData> camera_key_written(const Params &, const EditData &, const session::View &,
                                        const session::EditStack &);
AnswerWith<EditData> camera_key_deleted(const Params &, const EditData &, const session::View &,
                                        const session::EditStack &);
AnswerWith<EditData> controller_value_written(const Params &, const EditData &, const session::View &,
                                              const session::EditStack &);
AnswerWith<EditData> profile_put(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerWith<EditData> physics_switched(const Params &, const EditData &, const session::View &,
                                      const session::EditStack &);

}
}
