#include "operators/pose_table.h"

#include "core/text_builder.h"
#include "operators/derived_store.h"
#include "operators/values.h"
#include "operators/world.h"
#include "session/view_write.h"

namespace mmdm {
namespace operators {

namespace {

//   The export preview with no gesture candidate in flight. A candidate is a drag's answer for the one frame the pointer
//   stands on, so a cell that answers a whole range cannot carry one: a table walked under a drag would answer for the
//   frames after it.
session::View the_export_rule(const session::View &view) {
    return session::write_candidate(session::write_preview(view, session::kPreviewExport), GestureOverride{});
}

//   One frame's settlement taken into the table. A frame the world took no step on keeps the animated pose, and so does
//   one it stepped and wrote nothing back at: both answer no rows, because the rows the walk hands over are then the
//   frame before's.
void take_the_write_back(PoseTableSlot &slot, FrameIndex frame, bool advanced,
                         const std::vector<WorldWrittenRow> &rows) {
    if (!advanced)
        return;
    const long long at = static_cast<long long>(frame) - static_cast<long long>(slot.first);
    if (at < 0 || at >= static_cast<long long>(slot.frames.size()))
        return;
    slot.frames[static_cast<std::size_t>(at)].written_back = rows;
}

//   The table's one walk: the export rule's world carried over the whole range, every settled frame's write-back going
//   straight into its own row. The world is left standing on the last frame of the run, which is a world a later read of
//   that frame is a hit on.
void walk_the_table(PoseTableSlot &slot, const EditData &edit, const session::View &view) {
    world_walked_over_a_run(edit, view, slot.first, slot.last,
                            [&slot](FrameIndex frame, bool advanced, const std::vector<WorldWrittenRow> &rows) {
                                take_the_write_back(slot, frame, advanced, rows);
                            });
    slot.edit_version = edit.identity();
    slot.preview = view.preview();
    slot.holds = true;
    slot.builds += 1;
}

}

PoseTableRange the_frames_a_pose_table_covers(const EditData &edit) {
    PoseTableRange range;
    range.first = edit.start_frame();
    range.last = max_key_frame(edit);
    return range;
}

std::string the_export_rule_refusal(std::string_view op, const session::View &view) {
    if (view.preview() == session::kPreviewExport)
        return {};
    return TextBuilder()
        .literal(op)
        .literal(": refusing: this reading answers the pose the export preview has already simulated at this frame,"
                 " and this session is in the '")
        .literal(view.preview())
        .literal("' preview (set_preview('")
        .literal(session::kPreviewExport)
        .literal("') puts it in the one this call answers); nothing was done")
        .take();
}

SettledFramePose the_settled_pose_of_a_frame(const EditData &edit, const session::View &view, long long asked) {
    SettledFramePose out;
    const PoseTableRange range = the_frames_a_pose_table_covers(edit);
    if (asked < static_cast<long long>(range.first) || asked > static_cast<long long>(range.last)) {
        out.refusal = TextBuilder()
                          .literal("the frame this call names (")
                          .integer(asked)
                          .literal(") is outside the range the poses of this value cover (")
                          .integer(static_cast<long long>(range.first))
                          .literal(" to ")
                          .integer(static_cast<long long>(range.last))
                          .literal(")")
                          .take();
        return out;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const session::View export_rule = the_export_rule(view);
    DerivedStore &store = derived_store();
    PoseTableSlot &slot = store.pose_table;
    if (!slot.answers(edit.identity(), export_rule.preview(), range)) {
        slot.let_it_go();
        slot.first = range.first;
        slot.last = range.last;
        slot.frames.assign(static_cast<std::size_t>(static_cast<long long>(range.last) - range.first + 1),
                           PoseTableRow{});
        walk_the_table(slot, edit, export_rule);
    }
    const PoseTableRow *row = slot.row_at(frame);
    //   The pose in hand goes first, so the evaluation below derives this frame from the motion and the fold lands on it
    //   once: a pose another reader left for this frame may be one the fold already ran on, and folding it again would
    //   apply the same write-back twice.
    store.the_pose_no_longer_stands();
    store.pose_at(edit, export_rule, frame);
    if (row != nullptr && !row->written_back.empty())
        write_back_folded_into_the_pose(edit, export_rule, frame, row->written_back);
    //   The fold left the pose unsolved, so this read is where the controller half runs on it - the same order a reader of
    //   a frame the world walked gets.
    out.poses = &store.pose_at(edit, export_rule, frame);
    return out;
}

}
}
