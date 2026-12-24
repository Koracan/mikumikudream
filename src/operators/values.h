#pragma once

import mmdm.types;
#include "session/edit_data.h"
#include "core/model_asset.h"
#include "core/project_value.h"
#include "operators/scene_camera.h"
#include "session/session_state.h"
#include "session/view.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct IkChain;
struct IkChainList;

namespace operators {

//   The arithmetic the three values carry and the readouts read the same way: where the keys reach, which frame the
//   session stands on, which model is current, and the names a selection or a candidate holds.
//   The last frame the camera track and every motion carry, and never earlier than the start frame: it is derived
//   from the keys and remembered per leaf, so reading it costs one comparison per model and one last-frame query per
//   track it recomputes.
//   The pre-roll this value stands on: the edit data's own four cells when it declares them, and the profile's segment
//   otherwise. The resolution happens here and nowhere else; the source it answers with is what the readings and the
//   manifest record.
ResolvedPreroll resolved_preroll(const EditData &edit);
//   The pre-roll the world is seeded with: the resolved value, with the curve a gesture holds in the place of the one it
//   resolved. A draft curve changes what the seed is and nothing else, so the digest and the key are taken from this
//   same value - a candidate that slipped past them would leave a world addressed as the one without it.
PhysicsPrerollSettings preroll_in_effect(const EditData &edit, const session::View &view);
FrameIndex max_key_frame(const EditData &edit);
//   The camera track's span: how many keys it holds, and the frame its last one stands on (0 for a track that holds
//   none).
std::size_t camera_keys(const EditData &edit);
FrameIndex camera_track_end(const EditData &edit);
int display_frame(const EditData &edit, const session::View &view);
//   One beat of the playback: the cursor walks one frame on, and a playback that has reached the last frame the keys
//   reach stops there instead of wrapping to the start. The command that starts the playback and the window's beat
//   share this one rule.
session::View playback_beat(const EditData &edit, const session::View &view);
//   The scene camera's framing at one frame: the camera track, with the candidate a gesture is holding laid over it.
//   The handles reading, the picture and the assembly are all laid out by this one camera, so the frame that is drawn,
//   the frame that is picked and the frame that is assembled cannot part company over a camera gesture in flight.
values::SceneCamera scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame);
//   The camera this viewport looks through: the scene camera while the view is attached to it or while the editor
//   camera is not the one in use, the editor camera otherwise. Three cells - the track, the attachment and the editor
//   camera - which are the same three the view writes read.
values::SceneCamera camera_viewport_looks_through(const EditData &edit, const session::View &view, FrameIndex frame);
//   The frame this session stands on: the cursor pulled into the timeline's own range, or the start frame when there is
//   no frame to stand on at all.
FrameIndex frame_this_session_stands_on(const EditData &edit, const session::View &view);
std::size_t index_of_model(const EditData &edit, int identity);
//   The identity the model at one position carries - the number the readings write down as #3 - and 0 for a position
//   the scene does not hold.
int model_identity_at(const EditData &edit, std::size_t index);
std::string model_identity_cell(const EditData &edit, std::size_t index);
std::string model_reference(const EditData &edit, std::size_t index);
std::vector<std::string> model_order(const EditData &edit);
//   The scene's models as the state carries them: one row per instance, in the order the scene stands in, with the
//   position it stands at, the identity the readings write down and the name its asset carries.
std::vector<session::ModelRow> model_rows(const EditData &edit);
//   The model the selection stands on: the identity in the view, resolved against this value's own order.
session::CurrentModel current_model(const EditData &edit, const session::View &view);
//   The view an edit-data write hands back: while the edit data still carries the model the selection stands on, the view
//   is the one it was handed, because that model is still there. When it does not, the selection stands on the
//   edit data's first model with none of the marks that belonged to the model it left, and edit data that carries no
//   model leaves a selection that names none. A scene that holds a model always stands on one, and this is the one
//   place a write that can land a different set of models puts the selection back on one.
session::View view_on_the_edit_data(const EditData &edit, const session::View &view);

//   The names a selection holds. The asset is the one the standing model's record names; a session that stands on no
//   model holds no selection, and a bone index the skeleton does not carry is not a name.
//   Which model a call names: named says whether it named one at all, and text is then the identity written the way
//   the readings write it down (#3); a call that named none stands on the model the selection stands on. A position is
//   not an identity, so nothing here reads one as another.
bool model_a_call_names(const EditData &edit, const session::View &view, bool named, std::string_view text,
                        std::size_t *index, std::string *refusal);
//   The number an identity is written as ('#3'): a bare number is a position, and a position is not an identity, so it
//   reads as no number here.
bool model_identity_in_text(std::string_view text, int *identity);
//   The sentence a text that names no model identity is refused with, this scene's identities spelled inside it: the one
//   place that sentence is written, so every cell that names a model refuses a bad one the same way.
std::string not_a_model_identity(const EditData &edit, std::string_view text);
//   The answer's cell for "which model this is": the position, the identity and the name, all of one model.
std::string model_cell(const EditData &edit, const ModelAsset *asset, std::size_t index);

std::string main_bone_name(const session::View &view, const ModelAsset *standing);
std::vector<std::string> selected_bone_names(const session::View &view, const ModelAsset *standing);
std::vector<int> selected_morph_indices(const session::View &view, const ModelAsset *standing);
std::vector<std::string> morph_names_of(const std::vector<int> &indices, const ModelAsset *standing);
//   The candidate a gesture is holding: it belongs to one model, so another model's candidate is not this model's.
std::vector<std::string> candidate_bone_names(const session::View &view, const ModelAsset *standing);
std::vector<std::string> candidate_morph_names(const session::View &view);

//   The chain one selection carries the IK switch cell of: the chain whose goal the selection names, and no other
//   chain. A bone is its own controller, so a chain the model derives answers to the IK bone itself and a chain this
//   tool planned answers to its goal controller. A pole and the bone a chain's switch record lives on are not goals,
//   so a cell standing there would be the same fact in a second place.
const IkChain *chain_of_the_switch_cell(const session::View &view, const ModelAsset &asset, const IkChainList &chains);

}
}
