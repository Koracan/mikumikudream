#pragma once

#include "core/edit_data.h"
#include "core/model_asset.h"
#include "core/project_value.h"
#include "operators_next/scene_camera.h"
#include "session_next/session_state.h"
#include "session_next/view.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The arithmetic the three values carry and the readouts read the same way: where the timeline ends, which frame
//   the session stands on, which model is current, and the names a selection or a candidate holds.
FrameIndex the_timeline_end(const EditData &edit);
//   The project cell with the document's end put in: the end it stands on, the end its keys reach, and the timeline's
//   own end cell are one fact, so they are written together. A write that can move where the keys end lands through
//   this, and the file a save writes says the same numbers this value holds.
ProjectValue the_project_with_its_ends(const ProjectValue &project, FrameIndex end_record, FrameIndex end_live);
//   The value a write hands back once it may have moved where the keys end: the same value with its project cell
//   settled to the ends its keys now give. Every writer that can move a key goes through this, so a save writes the
//   numbers the value holds; a value whose ends already say this comes back with the identity it had.
EditData the_value_with_its_ends_settled(const EditData &edit);
//   The end the keys alone reach: the last key of the camera track and of every motion, and never earlier than the
//   start frame. A timeline that pinned its end stands on the pinned frame instead, so this is the other half of the
//   document's own two end numbers.
FrameIndex the_live_end_of(const EditData &edit);
//   The camera track's span: how many keys it holds, and the frame its last one stands on (0 for a track that holds
//   none). The track is one of the two things the timeline's end is derived from.
std::size_t the_camera_keys(const EditData &edit);
FrameIndex the_camera_track_end(const EditData &edit);
int the_display_frame(const EditData &edit, const session::View &view);
//   The scene camera's framing at one frame: the camera track, with the candidate a gesture is holding laid over it.
//   The handles reading, the picture and the assembly are all laid out by this one camera, so the frame that is drawn,
//   the frame that is picked and the frame that is assembled cannot part company over a camera gesture in flight.
values::SceneCamera the_scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame);
//   The camera this viewport looks through: the scene camera while the view is attached to it or while the editor
//   camera is not the one in use, the editor camera otherwise. Three cells - the track, the attachment and the editor
//   camera - which are the same three the view writes read.
values::SceneCamera the_camera_the_viewport_looks_through(const EditData &edit, const session::View &view,
                                                          FrameIndex frame);
//   The frame this session stands on: the cursor pulled into the timeline's own range, or the start frame when there is
//   no frame to stand on at all.
FrameIndex the_frame_this_session_stands_on(const EditData &edit, const session::View &view);
std::size_t the_index_of_the_model(const EditData &edit, int identity);
std::string the_model_identity_cell(const EditData &edit, std::size_t index);
std::string the_model_reference(const EditData &edit, std::size_t index);
std::vector<std::string> the_model_order(const EditData &edit);
//   The model the selection stands on: the identity in the view, resolved against this value's own order.
session::CurrentModel the_current_model(const EditData &edit, const session::View &view);

//   The names a selection holds. The asset is the one the standing model's record names; a session that stands on no
//   model holds no selection, and a bone index the skeleton does not carry is not a name.
//   Which model a call names: written the way the readings write it down (#3), or nothing for the model the selection
//   stands on. A position is not an identity, so nothing here reads one as another.
bool the_model_a_call_names(const EditData &edit, const session::View &view, bool written, const std::string &text,
                            std::size_t *index, std::string *refusal);
//   The answer's cell for "which model this is": the position, the identity and the name, all of one model.
std::string the_model_cell(const EditData &edit, const ModelAsset *asset, std::size_t index);

std::string the_main_bone_name(const session::View &view, const ModelAsset *standing);
std::vector<std::string> the_selected_bone_names(const session::View &view, const ModelAsset *standing);
std::vector<int> the_selected_morph_indices(const session::View &view, const ModelAsset *standing);
std::vector<std::string> the_morph_names_of(const std::vector<int> &indices, const ModelAsset *standing);
//   The candidate a gesture is holding: it belongs to one model, so another model's candidate is not this model's.
std::vector<std::string> the_candidate_bone_names(const session::View &view, const ModelAsset *standing);
std::vector<std::string> the_candidate_morph_names(const session::View &view);

}
}
