#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace session {

constexpr const char *kContentDigestOperatorName = "content_digest";

constexpr const char *kDigestScopeEditData = "edit_data";
constexpr const char *kDigestScopeViewportBatch = "viewport_batch";
constexpr const char *kDigestScopeFrame = "frame";

struct DigestScopeDecl {
    const char *name;
    const char *help;
};

const std::vector<DigestScopeDecl> &digest_scope_decls();

int digest_scope_slot(const std::string &name);

std::vector<std::string> digest_scope_names();

std::string digest_scope_names_text(const char *separator);

std::string digest_scope_help_text();

} // namespace session
}
