#pragma once

#include "core/edit_data.h"
#include "session_next/view.h"

#include <string>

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
    double elapsed_ms = 0.0;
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

//   Bring the world the store holds to this frame, walking every frame in between: the one place a frame moves the
//   world. The world is a cache, so this call is invisible to every answer of the three values - it changes what the
//   next read costs and nothing that any of them holds. A document whose physics cell is off runs no world; the frame's
//   own pose is computed and nothing is built. The frame is in the value's own [start, end] segment: the calls that
//   move the cursor refuse the ones that are not, so this door never has to clamp one.
WorldRead the_world_stands_on_the_frame(const EditData &edit, const session::View &view, FrameIndex frame);

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. False when the
//   store holds no world to throw away. The next read builds one again.
bool reset_the_world();

//   The world's account, read now. Parsing it fills nothing, drops nothing and moves no frame.
WorldAccount the_world_account();

}
}
