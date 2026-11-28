#pragma once

#include "core/physics_report.h"
#include "eval/world_walk.h"
#include "session/edit_data.h"
#include "session/view.h"

#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The world's own account, read now: how many times it was built over the stepper's whole life, how many times a
//   snapshot put it back, how many frames such a tail replayed, whether the last read was a hit (the world took no
//   substep), how many substeps that read took, how many steps the world has taken over its whole life, and how long
//   the last read took. None of it is a cell of any of the three values.
struct WorldAccount {
    long long world_builds = 0;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    bool hit = false;
    long long substeps = 0;
    long long steps = 0;
    //   The substeps the world has taken plus the worlds it has built, over this store's whole life: it never goes back,
    //   so a reader asking "did the world move" can compare it across a build.
    long long moves = 0;
    double elapsed_ms = 0.0;
    //   What the pre-roll of the world in hand ran, and whether there was a world to ask: the two lengths it was seeded
    //   with, the dynamic bodies it moved, the steps it took and the residuals it settled to.
    bool has_preroll = false;
    PhysicsSettlingReport preroll;
};

//   What one read of the world did: whether it was a hit (the world took no substep), whether the world was built
//   again, the snapshot it was put back on (-1: it was not put back on one), the first frame it walked (-1: it walked
//   none) and how many of the frames it walked the snapshot's tail replayed.
struct WorldRead {
    bool hit = false;
    bool rebuilt = false;
    FrameIndex restored = -1;
    FrameIndex walked_from = -1;
    long long replayed = 0;
};

//   What one beat did to the world: whether the world had to be carried to the cursor first (that beat takes no
//   substep of its own) and whether it advanced a frame from there.
struct WorldBeat {
    bool carried = false;
    bool advanced = false;
};

//   One beat of the real-time preview: the world in hand takes one frame's worth of substeps where it stands. A document
//   whose physics cell is off, and a view that is not the real-time preview, advance nothing: the export preview walks
//   its world inside the read that needs it. The world is a cache here as everywhere, so no cell of the three values
//   moves; a world that is not on the cursor is carried there by the read door and this beat takes no substep.
WorldBeat world_advances_one_beat(const EditData &edit, const session::View &view);

//   Bring the world the store holds to this frame: the one place a frame moves the world. The real-time rule carries
//   the world it has to that frame and steps once there, however far the jump; the export rule replays the frames in
//   between from the snapshot it goes back on, or from the start frame when there is none. The world is a cache, so
//   this call is invisible to every answer of the three values - it changes what the next read costs and nothing that
//   any of them holds. A document whose physics cell is off runs no world; the frame's own pose is computed and nothing
//   is built. The frame is in the value's own [start, end] segment: the calls that move the cursor refuse the ones that
//   are not, so this door never has to clamp one.
WorldRead world_stands_on_frame(const EditData &edit, const session::View &view, FrameIndex frame);

//   What a walk hands over per settled frame: whether the world took a step there, and the rows that step's write-back
//   wrote. A frame it took no step on keeps the animated pose, and the rows are then the frame before it.
using FrameSettlement = std::function<void(FrameIndex, bool, const std::vector<WorldWrittenRow> &)>;

//   A run of frames walked by the read above, with every settled frame of the run handed to the caller: the world is
//   carried to the first frame and settled there, and then walked on to the last, so a caller that needs a thousand
//   frames pays one walk and not one per frame. The walk is the export rule's own - it continues where the world stands,
//   and only a world it cannot carry starts over from the start frame - because what this hands over has to be the pose
//   each of those reads hands out, byte for byte. The world it leaves stands on the last frame of the run.
WorldRead world_walked_over_a_run(const EditData &edit, const session::View &view, FrameIndex first, FrameIndex last,
                                  const FrameSettlement &settled);

//   The rows one frame's write-back wrote, folded into the pose this store hands out for that frame: the rows go into the
//   channel, the trip that runs after a write-back derives the pose from them, and the frame's own rows come back
//   afterwards. True when the fold ran; the pose it leaves is not solved, so the caller's next read of the pose runs the
//   controller half on it exactly as a reader of a walked frame does.
bool write_back_folded_into_the_pose(const EditData &edit, const session::View &view, FrameIndex frame,
                                     const std::vector<WorldWrittenRow> &rows);

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. False when the
//   store holds no world to throw away. The next read builds one again.
bool reset_world();

//   The world's account, read now. Parsing it fills nothing, drops nothing and moves no frame.
WorldAccount world_account();

}
}
