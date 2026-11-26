#include "operators/bytes_on_disk.h"

#include "core/file_ops.h"
#include "core/path_text.h"
#include "io/text_builder.h"
#include "io/text_encoding.h"

#include <filesystem>
#include <fstream>
#include <system_error>

namespace mmdm {
namespace operators {

namespace {

std::filesystem::path path_of(const std::string &path) { return from_utf8(path); }

}

bool write_bytes(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *error) {
    std::ofstream file(path_of(path), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (error != nullptr)
            *error = io::TextBuilder().literal("cannot open for writing: ").literal(path).take();
        return false;
    }
    if (!bytes.empty())
        file.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (error != nullptr)
            *error = io::TextBuilder().literal("the write failed: ").literal(path).take();
        return false;
    }
    return true;
}

bool install_bytes(const std::string &target, const std::vector<std::uint8_t> &bytes, std::string *problem) {
    const std::string part_path = io::TextBuilder().literal(target).literal(".").literal(unique_suffix("part")).take();
    std::string write_error;
    std::error_code error;
    if (!write_bytes(part_path, bytes, &write_error)) {
        std::filesystem::remove(path_of(part_path), error);
        if (problem != nullptr)
            *problem = io::TextBuilder()
                           .literal("writing the bytes to disk failed:")
                           .literal(write_error)
                           .literal(" (the part file has been deleted - no half product is left, and the file that was"
                                    " there is untouched)")
                           .take();
        return false;
    }
    std::filesystem::rename(path_of(part_path), path_of(target), error);
    if (error) {
        const std::string why = system_error_text(error);
        std::filesystem::remove(path_of(part_path), error);
        if (problem != nullptr)
            *problem = io::TextBuilder()
                           .literal("renaming the part file onto the product failed:")
                           .literal(why)
                           .literal(" (the part file has been deleted - no half product is left, and the file that was"
                                    " there is untouched)")
                           .take();
        return false;
    }
    return true;
}

}
}
