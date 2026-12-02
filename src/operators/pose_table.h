#pragma once

#include "core/merkle.h"
#include "eval/skeleton_evaluator.h"
#include "eval/world_walk.h"
#include "session/edit_data.h"
#include "session/view.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The frames a table of poses covers: the frame this value's timeline starts on and the last frame a key of it stands
//   on. Both come off cells this layer already holds, so the range is derived and never stored a second time.
struct PoseTableRange {
    FrameIndex first = 0;
    FrameIndex last = -1;

    bool holds(FrameIndex frame) const { return frame >= first && frame <= last; }
};

PoseTableRange the_frames_a_pose_table_covers(const EditData &edit);

//   The sentence a reading of the settled world refuses a session in the other preview with: the export preview is the
//   reproducible world, and a reading taken under the other one would answer a world the picture is not showing. Empty
//   when this session stands in the export preview, which is the rule both readings answer under.
std::string the_export_rule_refusal(std::string_view op, const session::View &view);

//   One frame of the table: the rows the world's write-back wrote there. That write-back is the whole of what the settled
//   pose of a frame carries beyond the pose the frame's own motion gives it, so a row of no rows is a frame the world
//   left standing at its animated pose.
struct PoseTableRow {
    std::vector<WorldWrittenRow> written_back;
};

//   The settled pose of every frame of the range, one row a frame, walked once from the start frame. Its key is the
//   value, the preview it was walked under and the two ends of that range, so a call that writes a key leaves it
//   answering nothing and the next reader pays the walk again: the walk is the only expensive thing here, and an answer
//   taken out of this cell is the byte for byte answer the walk itself gives.
struct PoseTableSlot {
    Identity edit_version;
    std::string preview;
    FrameIndex first = 0;
    FrameIndex last = -1;
    bool holds = false;
    //   How many times this cell walked the world: a hit does not move it.
    long long builds = 0;
    std::vector<PoseTableRow> frames;

    bool answers(const Identity &value, const std::string &preview, const PoseTableRange &range) const;
    const PoseTableRow *row_at(FrameIndex frame) const;
    long long bytes() const;
    bool let_it_go();
};

//   The pose one frame of the export preview stands at, read through this layer's table: the pose the frame's own motion
//   gives it, with the rows the world wrote back there folded in, which is the pose the read that walks the world hands
//   out. A frame the range does not cover is refused by name and nothing is computed for it; the frame arrives as the
//   call spells it, so a frame a timeline cannot hold is outside the range like any other.
struct SettledFramePose {
    const std::vector<ModelEvaluation> *poses = nullptr;
    std::string refusal;
};

SettledFramePose the_settled_pose_of_a_frame(const EditData &edit, const session::View &view, long long asked);

inline bool PoseTableSlot::answers(const Identity &value, const std::string &a_preview,
                                   const PoseTableRange &range) const {
    return holds && edit_version == value && preview == a_preview && first == range.first && last == range.last;
}

inline const PoseTableRow *PoseTableSlot::row_at(FrameIndex frame) const {
    const long long at = static_cast<long long>(frame) - static_cast<long long>(first);
    if (at < 0 || at >= static_cast<long long>(frames.size()))
        return nullptr;
    return &frames[static_cast<std::size_t>(at)];
}

inline long long PoseTableSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this) + preview.size() + frames.size() * sizeof(PoseTableRow));
    for (const PoseTableRow &row : frames)
        bytes += static_cast<long long>(row.written_back.size() * sizeof(WorldWrittenRow));
    return bytes;
}

inline bool PoseTableSlot::let_it_go() {
    if (!holds)
        return false;
    *this = PoseTableSlot{};
    return true;
}

}
}
