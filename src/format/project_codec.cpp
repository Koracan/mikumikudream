module;

#include <cstddef>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

module mmdm.format;

import mmdm.text;

namespace mmdm {
namespace format {

namespace {

//   Spells an integer through the one spelling the repository has for one.
struct StringSink {
    std::string *out;

    void push(char one) { out->push_back(one); }
    void append(const char *bytes, std::size_t count) { out->append(bytes, count); }
};

}

void Path::append_to(std::string *out) const {
    if (is_element_) {
        parent_->append_to(out);
        out->push_back('[');
        StringSink sink{out};
        json::append_integer(sink, static_cast<long long>(index_));
        out->push_back(']');
        return;
    }
    if (parent_ != nullptr) {
        parent_->append_to(out);
        out->push_back('.');
    }
    out->append(name_);
}

std::string Path::text() const {
    std::string out;
    append_to(&out);
    return out;
}

bool write_document(Encoder &out, const ProjectDocument &doc) {
    if (!out.begin_document())
        return false;
    const Path at("project");
    if (!encode_value(out, at, doc, Rules{}))
        return false;
    return out.end_document();
}

bool read_document(Decoder &in, ProjectDocument *doc) {
    if (!in.begin_document())
        return false;
    ProjectDocument value;
    const Path at("project");
    if (!decode_value(in, at, &value, Rules{}))
        return false;
    if (!in.end_document())
        return false;
    *doc = std::move(value);
    return true;
}

}
}
