#include "session/readings.h"

#include "session/app_session.h"
#include "session/derived_store.h"
#include "session/phase_ledger.h"

#include <string>
#include <utility>

namespace mmdm {
namespace session {

CurrentModel the_current_model(const TimelineSession &live) {
    //  会话里"现在没有当前模型"只有这一处说：选择里那个身份在场景里认不出一个下标时 present=false
    //  （0 份模型的会话正是它）。0 不冒充"没有"。
    const std::size_t index = live.index_of_the_model(live.view().selection().model_identity);
    CurrentModel cell;
    cell.present = index < live.models();
    cell.index = index;
    return cell;
}

const RowModel &the_row_model(const AppSession &session) {
    const TimelineSession &live = session.timeline_session();
    DerivedStore::RowModelSlot &slot = session.derived_.row_model;
    const Identity edit_version = live.edit().identity();
    //  拼它的是这份编辑数据与这一份会话解析过的资产：两格都还在原处，这一份行模型才算答案。
    if (!slot.holds || slot.edit_version != edit_version || slot.value_sequence != live.the_value_sequence()) {
        slot.rows = build_row_model(live.edit(), live.assets());
        slot.holds = true;
        slot.edit_version = edit_version;
        slot.value_sequence = live.the_value_sequence();
        slot.cursor += 1;
    }
    return slot.rows;
}

AppStateStamp the_state_stamp(const AppSession &session) {
    const TimelineSession &live = session.timeline_session();
    AppStateStamp stamp;
    stamp.session_generation = session.session_generation();
    stamp.save_point = session.the_project_->save_point();
    stamp.models = live.models();
    stamp.edit_version = live.edit().identity();
    stamp.the_value_sequence = live.the_value_sequence();
    stamp.view = live.view().identity();
    stamp.undo_depth = live.undo_depth();
    stamp.undo_cursor = live.undo_cursor();
    stamp.pose_serial = live.evaluator().pose_serial();
    stamp.world_steps = live.world_steps();
    stamp.render_device = session.the_render_device();
    stamp.project_path = session.project_path();
    stamp.load_end = live.meta().end_frame;
    stamp.project_format = live.project_format();
    //   The reference is the answer's cell for the model the selection stands on, so the key names the same model:
    //   the selection itself is already keyed, but a document that spells its reference another way is another key
    //   even when every edit of it is the same.
    const CurrentModel standing = the_current_model(live);
    stamp.model_reference = standing.present ? live.model_reference(standing.index) : std::string();
    stamp.history_cell = live.undo_stack().history_cell_identity();
    return stamp;
}

AppState the_state(const AppSession &session) {
    const DerivedStore &derived = session.derived_;
    const TimelineSession &live = session.timeline_session();
    const AppStateStamp now = the_state_stamp(session);
    if (derived.the_state_still_answers(now))
        return derived.the_held_state();
    AppState state;
    {
        PhaseTimer timer(Phase::State);
        state.selected_bone = session.selected_bone_index();
        state.selected_bone_name = session.selected_bone_name();
        state.selected_bones = session.selected_bone_names();
        state.selected_bone_indices = session.selected_bone_indices();
        state.selected_morph_indices = session.selected_morph_indices();
        state.selected_morphs = session.the_morph_names_of(state.selected_morph_indices);
        state.selected_morph = state.selected_morphs.empty() ? std::string() : state.selected_morphs.back();
        state.selected_controller = session.gizmo().selection().controller;
        state.selected_camera = session.gizmo().selection().on_the_scene_camera;
        state.view_attached = session.view_attached();
        state.preview = live.view().preview();
        state.current_model = the_current_model(live);
        //  它与"装载过什么"无关：一份 0 份模型的会话照样答它。
        state.render_device = session.the_render_device();

        const TimelineRun &meta = live.meta();
        const EditData &edit = live.edit();
        state.instances = edit.models();
        state.from_project = live.from_project();
        state.project_path = session.project_path();
        //  顺序与"这第几份是谁"读的是会话的同一处：模型的向量只有一处，身份那一格只有一种拼法。
        state.model_order = live.model_order();
        //  有模型没有 / 有动作没有 / 模型路径 / 动作路径 / 模型名这五格说的是当前那一份模型：它们读的是
        //  实例自己身上的来源与动作，会话不替任何一份说话，所以换一份当前模型它们就跟着换。
        const CurrentModel &standing = state.current_model;
        state.has_model = standing.present;
        if (standing.present) {
            const ModelValue *held_model = edit.model_at(standing.index);
            const ModelAsset *held_asset = live.asset_of(standing.index);
            state.has_motion = !held_model->record().motion_source().empty() || !held_model->motion().empty();
            state.model_path = held_model->record().source_path();
            state.motion_path = held_model->record().motion_source();
            state.model_name = held_asset->name;
            state.model_identity = live.model_identity_cell(standing.index);
            state.model_reference = live.model_reference(standing.index);
            state.bones = held_asset->skeleton.bones.size();
        }
        state.start_frame = meta.start_frame;
        state.end_frame = static_cast<int>(live.timeline_end());
        state.load_end_frame = meta.end_frame;
        state.frame = live.display_frame();
        //  游标问的那一帧与它站着的那一帧：范围缩小时这两格不同，读到它们的人看得见"夹过"。
        state.cursor = live.view().cursor();

        state.gesture_bones = session.candidate_bone_names();
        state.candidate_poses = static_cast<int>(state.gesture_bones.size());
        state.gesture_morphs = session.candidate_morph_names();
        state.candidate_morphs = static_cast<int>(state.gesture_morphs.size());
        state.undo_depth = live.undo_depth();
        state.undo_cursor = live.undo_cursor();
        state.edit_identity = live.edit_identity().hex();
        state.history_cell_identity = live.undo_stack().history_cell_identity().hex();
        state.profile = edit.project().session().profile;
        state.substeps = edit.project().session().substeps;
        state.profile_origin =
            state.profile == "none" ? std::string("null-stepper") : live.the_resolved_profile().origin_name();
        state.step_seconds = meta.step_seconds;
        state.gravity = edit.project().gravity();
        state.physics = edit.project().session().physics;
        //  这一帧世界做了什么与它的姿态水印：没有这一帧时两格都是"没有"（空串与假），不拿上一帧的顶。
        if (state.frame >= 0) {
            const TimelineFrameState reached = live.frame_state(static_cast<FrameIndex>(state.frame));
            if (reached.present) {
                state.physics_advanced = reached.physics_advanced;
                state.pose_sha256 = reached.pose_sha256;
            }
        }
        state.dirty = edit.identity() != session.the_project_->save_point();
        derived.hold_the_state(now, std::move(state));
    }
    return derived.the_held_state();
}

}
}
