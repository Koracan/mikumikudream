#include "operators/frame_cells.h"

#include "io/text_builder.h"

#include <string>

namespace mmdm {
namespace values {

std::string TimelineFrameIdentity::text() const {
    return io::TextBuilder()
        .literal("frame:")
        .integer(frame)
        .literal("/start:")
        .integer(start_frame)
        .literal("/preview:")
        .literal(preview)
        .literal("/view:")
        .literal(view.hex())
        .literal("/open:")
        .integer(sequence)
        .literal("/edit:")
        .literal(edit_version.hex())
        .literal("/bones:")
        .integer(static_cast<long long>(bones))
        .literal("/vertices:")
        .integer(static_cast<long long>(vertices))
        .take();
}

} // namespace values
}
