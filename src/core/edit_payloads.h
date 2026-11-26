#pragma once

#include "core/key_types.h"

#include <cstddef>
#include <string>

namespace mmdm {

enum class BoneKeyEditKind { Set, Delete };

// 一个形态键的一笔：这一次写下去的是哪一个形态、哪一帧，以及这一帧原来有没有键、值是多少。
struct MorphKeyEdit {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    float weight = 0.0f;
};

struct MorphKeyRestore {
    std::size_t model = 0;
    std::string morph;
    FrameIndex frame = 0;
    bool record_present = false;
    MorphKeyframe record;
    bool drop_track_if_empty = false;
};

}
