#include "operators/content_digest.h"

namespace mmdm {

const std::vector<DigestScopeDecl>& digest_scope_decls() {
    //   这一行就是「摘要算子接受哪几个作用域」的唯一来源，住在这里的理由是结构上的：
    //   会话上那些动作的声明表与摘要的实现那一半分住算子层与 gui 两层，而算子层读不到 gui 的头文件。
    static const std::vector<DigestScopeDecl> table = {
        {kDigestScopeEditData,
         "the whole edit data of the session (the source bytes, the vertices and the motion keys are all"
         " inside it)"
         " (every model's source bytes, vertices, indices, morphs, bones, motion keys, the scene camera"
         " keys and the IK constraint graph slot) - the digest of 11.0 MB on the real asset"},
        {kDigestScopeViewportBatch,
         "the batch of bytes the viewport would upload: the assembled vertex stream followed by the index"
         " stream of every instance, exactly the bytes behind viewport_scene_digest()"},
        {kDigestScopeFrame,
         "one frame: the value digest_frame() hands to the panel and to the frame cache for that"
         " frame (skinned bones, skinned vertices and normals, the pose channel, and the frame digest"
         " those six are combined into)"},
    };
    return table;
}

int digest_scope_slot(const std::string& name) {
    const std::vector<DigestScopeDecl>& table = digest_scope_decls();
    for (std::size_t i = 0; i < table.size(); ++i) {
        if (name == table[i].name) return static_cast<int>(i);
    }
    return -1;
}

std::vector<std::string> digest_scope_names() {
    std::vector<std::string> names;
    for (const DigestScopeDecl& scope : digest_scope_decls()) names.push_back(scope.name);
    return names;
}

std::string digest_scope_names_text(const char* separator) {
    std::string out;
    for (const DigestScopeDecl& scope : digest_scope_decls()) {
        if (!out.empty()) out += (separator == nullptr ? "" : separator);
        out += scope.name;
    }
    return out;
}

std::string digest_scope_help_text() {
    //   一个参数要同时说清三个作用域：声明里那一格与「不认识这个名字」那句拒绝读的是同一份文本。
    std::string out = "which bytes to digest (the values are a closed set: ";
    out += digest_scope_names_text(" / ");
    out += "). ";
    for (const DigestScopeDecl& scope : digest_scope_decls()) {
        out += std::string(scope.name) + " = " + scope.help + ". ";
    }
    out += "A name that is not one of those three is refused by name rather than guessed";
    return out;
}

}  // namespace mmdm
