#include "operators_next/the_bytes_on_disk.h"

#include "core/file_ops.h"
#include "io/text_encoding.h"

#include <filesystem>
#include <fstream>
#include <system_error>

namespace mmdm {
namespace operators {

namespace {

std::filesystem::path the_path_of(const std::string &path) { return std::filesystem::path(io::utf8_to_wide(path)); }

}

bool write_the_bytes(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *error) {
    std::ofstream file(the_path_of(path), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (error != nullptr)
            *error = "cannot open for writing: " + path;
        return false;
    }
    if (!bytes.empty())
        file.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (error != nullptr)
            *error = "the write failed: " + path;
        return false;
    }
    return true;
}

bool install_the_bytes(const std::string &target, const std::vector<std::uint8_t> &bytes, std::string *problem) {
    const std::string part_path = target + "." + unique_suffix("part");
    std::string write_error;
    std::error_code error;
    if (!write_the_bytes(part_path, bytes, &write_error)) {
        std::filesystem::remove(the_path_of(part_path), error);
        if (problem != nullptr)
            *problem = "writing the bytes to disk failed:" + write_error +
                       " (the part file has been deleted - no half product is left, and the file that was there is"
                       " untouched)";
        return false;
    }
    std::filesystem::rename(the_path_of(part_path), the_path_of(target), error);
    if (error) {
        const std::string why = system_error_text(error);
        std::filesystem::remove(the_path_of(part_path), error);
        if (problem != nullptr)
            *problem = "renaming the part file onto the product failed:" + why +
                       " (the part file has been deleted - no half product is left, and the file that was there is"
                       " untouched)";
        return false;
    }
    return true;
}

}
}
