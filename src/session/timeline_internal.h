#if !defined(MMDM_SESSION_LIBRARY)
#error "session/timeline_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_TIMELINE_INTERNAL_H
#define MMDM_SESSION_TIMELINE_INTERNAL_H

#include "session/timeline.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace session {

namespace timeline_detail {

bool write_binary_file(const std::string &path, const void *data, std::size_t size, std::string *error);

FrameIndex max_motion_key_frame(const Motion &motion);

}
}
}

#endif
