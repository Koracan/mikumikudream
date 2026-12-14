#pragma once

#include "session/edit_data.h"
#include "core/camera.h"
#include "core/edit_payloads.h"
#include "core/edit_values.h"
#include "core/key_types.h"
#include "eval/motion_edit.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/write_gates.h"
#include "session/view.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The write doors of this family and the arithmetic they share, declared once so the four files that carry them are
//   one family and not four: the keys, the recorded keys and the camera track, and the edit data's own two physics
//   cells.

constexpr FrameIndex kTheAbsurdFrameBound = 1000000;
constexpr FrameIndex kTheCameraFrameBound = 2147483647;
constexpr int kTheSubstepsWithoutPhysics = 2;
constexpr const char *kTheDefaultProfileName = "stable";
constexpr const char *kTheNoPhysicsSpelling = "none";

void write_bone_name_list(TextBuilder &out, const Skeleton &skeleton, std::size_t cap = 16);
void write_morph_name_list(TextBuilder &out, const ModelAsset *asset, std::size_t cap = 16);
//   Whether this model carries a morph of that name: a key nothing can reach is refused rather than written or read.
bool model_carries_morph(const ModelAsset &asset, const std::string &morph);
//   Whether two curves carry the same four numbers, and the sentence that refuses numbers a curve cannot carry: the VMD
//   format quantises a curve to whole numbers in kCurveByteMaximum, so a number that is not one of them is named with
//   the channel it was given for and the place it stands in.
bool same_curve(const InterpolationCurve &left, const InterpolationCurve &right);
std::string curve_problem(std::string_view channel, const std::array<double, kCurveNumbers> &numbers);
//   That range as the calls that take curves spell it in their help, so the two never say different bounds.
std::string curve_range_text();
std::string frame_refused(const std::string &op, FrameIndex frame);
Vec4 vec4(const Quat &rotation);

//   The answer of a call that wrote the edit data: the value and the one line it says.
AnswerWith<EditData> an_answer(EditData landing);
AnswerWith<EditData> an_answer(WrittenEdit written);
AnswerWith<EditData> an_answer_that_moved_nothing(const EditData &edit);
AnswerWith<EditData> a_refusal(const EditData &edit, const std::string &why);

struct ModelCells {
    std::size_t index = 0;
    const Model *model = nullptr;
    const MotionValue *motion = nullptr;
    const ModelAsset *asset = nullptr;
};
bool model_of_this_call(const Params &params, const EditData &edit, const session::View &view, ModelCells *cells,
                        std::string *refusal);
std::string model_refused(const std::string &op, const std::string &why);

//   Where one name stands in one model: the place locate_controller answers, which is the one judge of whether a name
//   is a bone of the model or a controller its chain plan names. A name that is neither is Missing here and refused
//   with both readings named wherever a key was to be read or written.
ControllerPlace place_of_a_name(const ModelAsset &asset, const std::string &name);
std::string name_refused(const std::string &op, const ModelAsset &asset, const std::string &name, const char *nothing);

struct BoneKeyOutcome {
    bool ok = false;
    std::string refusal;
    //   The value the write landed, and nothing at all before it lands: an EditData built to be overwritten is a whole
    //   project body allocated for no reader.
    std::optional<EditData> value;
    bool changed = false;
    bool inserted = false;
    bool removed = false;
    //   The key the call leaves standing, as it now reads: the answer hands these fields on, and a call that changed
    //   nothing hands on the key it found where it found it.
    BoneKeyframe key;
};
//   One key written or found: its own fields as they now read, and what the call did to it - the action that wrote it,
//   or that it wrote nothing because the key already read exactly these numbers and curves. A bone's key and a
//   controller's key are one record, so one function answers both. The declaring sink runs this same function.
void write_key_set_data(OperatorData &data, const std::string &name, const BoneKeyOutcome &outcome);
void declare_key_set_data(io::DataSink &sink);
//   The same answer for one camera key: its own fields as they now read, and the action that wrote it or that it already
//   read exactly these numbers and curves. One spelling, read by the answer and by the declaration.
void write_camera_key_set_data(OperatorData &data, const CameraKeyframe &key, bool changed, bool inserted);
void declare_camera_key_set_data(io::DataSink &sink);

//   The fields of one key, and of one camera key, written once for every answer that carries them: the readings declare
//   and answer them with this function, and the writes that carry them name the same fields through it.
void write_key_facts(OperatorData &data, const std::string &name, const BoneKeyframe &key);
void write_camera_key_facts(OperatorData &data, const CameraKeyframe &key);

//   The numbers one call gives one bone key: the halves it names. A half it does not name keeps what the key already
//   reads, and a frame with no key reads the motion's own sampling there.
struct BoneKeyNumbers {
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Vec4 rotation;
    ChannelCurves curves;
};

//   One key of one name: the bone's own key, or the controller track's. The one judge is locate_controller, so a name
//   that is a bone is written as a bone key and a name the plan names is written as that controller's own key, and the
//   caller says one name and no kind. The fixed axes, the movable slots and the IK chain's protection are the bone
//   branch's own; only this layer knows which of the two branches the name landed on.
BoneKeyOutcome motion_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                  BoneKeyEditKind kind, const std::string &name, FrameIndex frame,
                                  const BoneKeyNumbers &numbers);
BoneKeyOutcome bone_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                const std::string &bone, FrameIndex frame, const BoneKeyNumbers &numbers);
//   A run of one track's keys gone in one write: every frame is judged first, and the value is what the same deletions one
//   key at a time would leave. A key deleted on its own is a run of one.
BoneKeyOutcome motion_keys_deleted(const EditData &edit, const ModelCells &cells, const std::string &op,
                                   const std::string &name, std::vector<FrameIndex> frames);
//   A track that loses its last key leaves the action: this makes that write when there is one. A controller track is
//   the plan's name for a value, so dropping an empty one takes nothing away.
EditData morph_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &morph);
EditData controller_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &name);
//   The one morph-key deletion, and the only thing the door and _delete_key's morph row both call: the key at that frame
//   goes, a track that loses its last key goes with it, and the refusal is answered as a sentence.
std::string morph_key_taken_away(const EditData &edit, std::size_t model, const std::string &morph, FrameIndex frame,
                                 EditData *landing);
//   The same deletion for a run of one morph's keys: a track that keeps no key goes with the last one, and the refusal is
//   answered as a sentence, or empty when it landed.
std::string morph_keys_taken_away(const EditData &edit, std::size_t model, const std::string &morph,
                                  std::vector<FrameIndex> frames, EditData *landing);

std::size_t camera_keys_at(const EditData &edit, FrameIndex frame);
//   One framing written as the six numbers of a camera key, one spelling: the calls that hand a framing to the
//   camera-key writer agree on it.
Params framing_as_a_key(const CameraParameters &framing);

//   One call's numbers landed on the framing of one frame: the five it names in the place of the ones it leaves out.
//   The key writer and the call that seats the viewport's camera read them through here, so a script hands both the same
//   numbers.
bool camera_framing_of_a_call(const std::string &op, const Params &, const CameraParameters &base,
                              CameraParameters *framing, std::string *refusal);

//   One camera key written into the scene's own track: only the frame is required, and every other field the call names
//   is the one this write replaces. The caller names itself, because the refusal it can get back is read by whoever
//   called it and must not name another operator.
AnswerWith<EditData> camera_key_written(const std::string &op, const Params &, OperatorData, const EditData &,
                                        const session::EditStack &);

struct MorphKeyOutcome {
    bool ok = false;
    std::string refusal;
    std::optional<EditData> value;
    bool changed = false;
    bool inserted = false;
    float weight = 0;
};
MorphKeyOutcome morph_key_written(const EditData &edit, const ModelCells &cells, const std::string &morph,
                                  long long frame, double weight);

//   The eleven doors, one per name they are registered under. Each takes the sink the front end supplied and writes
//   the facts of its answer into it: no door builds a sentence.
AnswerWith<EditData> named_key_set(const Params &, OperatorData, const EditData &, const session::View &,
                                   const session::EditStack &);
AnswerWith<EditData> named_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                       const session::EditStack &);
AnswerWith<EditData, session::View> pose_pinned(const Params &, OperatorData, const EditData &, const session::View &,
                                                const session::EditStack &);
AnswerWith<EditData> selected_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                          const session::EditStack &);
AnswerWith<EditData> morph_key_set(const Params &, OperatorData, const EditData &, const session::View &,
                                   const session::EditStack &);
AnswerWith<EditData> morph_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                       const session::EditStack &);
AnswerWith<EditData> camera_key_deleted(const Params &, OperatorData, const EditData &, const session::View &,
                                        const session::EditStack &);
//   The one door a chain's cells are written through: its switch and its goal. A row of the row model that stands for
//   one of those cells calls this door with the row's chain, so a row write and a direct call write the same value.
AnswerWith<EditData> ik_key_written(const Params &, OperatorData, const EditData &, const session::View &,
                                    const session::EditStack &);
AnswerWith<EditData> profile_put(const Params &, OperatorData, const EditData &, const session::View &,
                                 const session::EditStack &);
AnswerWith<EditData> physics_switched(const Params &, OperatorData, const EditData &, const session::View &,
                                      const session::EditStack &);
AnswerWith<EditData> preroll_written(const Params &, OperatorData, const EditData &, const session::View &,
                                     const session::EditStack &);
AnswerWith<EditData> preroll_reset(const Params &, OperatorData, const EditData &, const session::View &,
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
void write_deleted_key_data(OperatorData &data, const std::string &name, FrameIndex frame, std::size_t keys_left);
void write_deleted_morph_key_data(OperatorData &data, const std::string &morph, FrameIndex frame,
                                  std::size_t keys_left);
void write_pinned_rows_data(OperatorData &data, const std::vector<RowWritten> &rows, bool changed);
//   The answer of a delete over a whole set: one number, how many keys it took away.
void write_deleted_keys_data(OperatorData &data, std::size_t keys);
void write_morph_key_data(OperatorData &data, const std::string &morph, FrameIndex frame, double weight, bool changed,
                          bool inserted);
void write_deleted_camera_key_data(OperatorData &data, FrameIndex frame, std::size_t keys_left);
void declare_deleted_key_data(io::DataSink &sink);
void declare_deleted_morph_key_data(io::DataSink &sink);
void declare_pinned_rows_data(io::DataSink &sink);
void declare_deleted_keys_data(io::DataSink &sink);
void declare_morph_key_data(io::DataSink &sink);
void declare_deleted_camera_key_data(io::DataSink &sink);
void write_profile_data(OperatorData &data, const std::string &profile, bool stepper, int substeps, bool changed);
void write_physics_data(OperatorData &data, bool on, const std::string &profile, int substeps, bool changed);
void write_preroll_data(OperatorData &data, const ResolvedPreroll &preroll, bool changed);
void declare_profile_data(io::DataSink &sink);
void declare_physics_data(io::DataSink &sink);
void declare_preroll_data(io::DataSink &sink);

//   What one fold of repeated records wrote: how many frames each of the five lists folded, and how many records went.
struct FoldCounts {
    std::size_t bone_frames = 0;
    std::size_t morph_frames = 0;
    std::size_t ik_frames = 0;
    std::size_t controller_frames = 0;
    std::size_t camera_frames = 0;
    std::size_t records_removed = 0;

    bool folded() const { return bone_frames + morph_frames + ik_frames + controller_frames + camera_frames != 0; }
};

void write_folded_records_data(OperatorData &data, const FoldCounts &counts);
void declare_folded_records_data(io::DataSink &sink);

//   Every frame of this session's action and camera track that carries more than one record folded onto its first
//   record, which is the one the evaluator reads there, so no frame evaluates any differently.
AnswerWith<EditData> fold_records(const Params &, OperatorData, const EditData &, const session::View &,
                                  const session::EditStack &);

}
}
