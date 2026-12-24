module;

#include <filesystem>
#include <string>

module mmdm.operator_base;

namespace mmdm {
namespace values {

std::string project_relative_reference(const std::string &from_file, const std::string &target) {
    const std::filesystem::path from_dir = std::filesystem::absolute(from_file).lexically_normal().parent_path();
    const std::filesystem::path absolute = std::filesystem::absolute(target).lexically_normal();
    const std::filesystem::path relative = absolute.lexically_relative(from_dir);
    return (relative.empty() ? absolute : relative).generic_string();
}

std::string project_resolve_reference(const std::string &from_file, const std::string &reference) {
    std::filesystem::path text = std::filesystem::path(reference).lexically_normal();
    if (text.is_absolute())
        return text.make_preferred().string();
    const std::filesystem::path from_dir = std::filesystem::absolute(from_file).lexically_normal().parent_path();
    std::filesystem::path resolved = (from_dir / text).lexically_normal();
    return resolved.make_preferred().string();
}

}
}
