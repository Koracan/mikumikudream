#pragma once

import mmdm.types;
#include "core/physics_report.h"
#include "eval/world_walk.h"
#include "session/edit_data.h"
#include "session/view.h"

#include <functional>
#include <span>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The world's own account, read now: builds over this slot's life, retained-state restarts and the frames replayed
//   after one on the export rule, whether the last read was a hit and the substeps it took, the steps and pre-roll of
//   the world that answered it, moves (substeps plus builds) over the slot's life, and how long the last read took.
//   None of it is a cell of any of the three values.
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

//   What one read of the world did: whether it was a hit (the world took no substep) and the first frame it walked
//   (-1: it walked none).
struct WorldRead {
    bool hit = false;
    FrameIndex walked_from = -1;
};

//   What one beat did to the world: whether the world had to be carried to the cursor first (that beat takes no
//   substep of its own) and whether it advanced a frame from there.
struct WorldBeat {
    bool carried = false;
    bool advanced = false;
};

//   One beat of the real-time preview: the world in hand takes one frame's worth of substeps where it stands. Edit data
//   whose physics cell is off, and a view that is not the real-time preview, advance nothing: the export preview walks
//   its world inside the read that needs it. The world is a cache here as everywhere, so no cell of the three values
//   moves; a world that is not on the cursor is carried there by the read door and this beat takes no substep.
WorldBeat world_advances_one_beat(const EditData &edit, const session::View &view);

//   Bring the world the store holds to this frame: the one place a frame moves the world. The real-time rule carries
//   the world it has to that frame and steps once there, however far the jump; the export rule answers from the
//   shared history, stepping from the nearest retained state or from a fresh seed. The world is a cache, so
//   this call is invisible to every answer of the three values - it changes what the next read costs and nothing that
//   any of them holds. Edit data whose physics cell is off runs no world; the frame's own pose is computed and nothing
//   is built. The frame is in the value's own [start, end] segment: the calls that move the cursor refuse the ones that
//   are not, so this door never has to clamp one.
WorldRead world_stands_on_frame(const EditData &edit, const session::View &view, FrameIndex frame);

//   The rows one frame's write-back wrote, folded into the pose this store hands out for that frame: the rows go into the
//   channel, the trip that runs after a write-back derives the pose from them, and the frame's own rows come back
//   afterwards. True when the fold ran; the pose it leaves is not solved, so the caller's next read of the pose runs the
//   controller half on it exactly as a reader of a walked frame does.
bool write_back_folded_into_the_pose(const EditData &edit, const session::View &view, FrameIndex frame,
                                     std::span<const WorldWrittenRow> rows);

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. False when the
//   store holds no world to throw away. The next read builds one again.
bool reset_world();

//   The world's account, read now. Parsing it fills nothing, drops nothing and moves no frame.
WorldAccount world_account();
WorldAccount world_account_for_view(const session::View &view);

}
}
