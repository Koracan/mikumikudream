#pragma once

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace format {

struct ProjectDocument;

constexpr char kHexDigits[] = "0123456789abcdef";

//   The names a closed set spells, in the order its ordinals run.
struct ClosedSet {
    const char *const *names = nullptr;
    std::size_t count = 0;
};

//   What a row says beyond its member pointer: the values it holds, and the names a closed set spells. A row with
//   nothing to say holds every value its type holds, so the default one is the common case.
struct Rules {
    bool bounded = false;
    long long minimum = 0;
    long long maximum = 0;
    bool positive = false;
    ClosedSet closed;
};

//   A place in a document: a member and the member above it, or one element of an array and the array above it. It is
//   a chain of pointers turned into text only when a rejection names it, so walking a document spells no path.
class Path {
  public:
    explicit Path(std::string_view name) : name_(name) {}

    Path member(std::string_view name) const { return Path(this, name); }
    Path element(std::size_t index) const { return Path(this, index); }

    std::string_view name() const { return name_; }
    bool is_element() const { return is_element_; }
    std::size_t index() const { return index_; }

    std::string text() const;

  private:
    Path(const Path *parent, std::string_view name) : parent_(parent), name_(name) {}
    Path(const Path *parent, std::size_t index)
        : parent_(parent), name_(parent->name_), index_(index), is_element_(true) {}

    void append_to(std::string *out) const;

    const Path *parent_ = nullptr;
    std::string_view name_;
    std::size_t index_ = 0;
    bool is_element_ = false;
};

//   The writing side of one encoding: the traversal says what a document holds, an encoder says what those bytes look
//   like. There is one seam per type a table can name, so a member whose type has no seam does not compile.
class Encoder {
  public:
    virtual ~Encoder() = default;

    virtual bool begin_document() = 0;
    virtual bool end_document() = 0;

    virtual bool begin_object(const Path &at) = 0;
    virtual bool end_object() = 0;
    virtual bool begin_array(const Path &at, std::size_t count) = 0;
    virtual bool end_array() = 0;
    virtual bool begin_inline_array(const Path &at, std::size_t count) = 0;
    virtual bool end_inline_array() = 0;

    virtual bool integer(const Path &at, long long value) = 0;
    virtual bool real(const Path &at, float value) = 0;
    virtual bool flag(const Path &at, bool value) = 0;
    virtual bool text(const Path &at, const std::string &bytes) = 0;
    virtual bool bytes(const Path &at, std::string_view bytes) = 0;
    virtual bool named(const Path &at, const ClosedSet &names, int ordinal) = 0;

    virtual const std::string &error() const = 0;
};

//   The reading side of one encoding, the mirror of an Encoder seam for seam. What a member may hold comes back in
//   the Rules its row carries, so the decoder refuses an out of range value at the same place it reads it.
class Decoder {
  public:
    virtual ~Decoder() = default;

    virtual bool begin_document() = 0;
    virtual bool end_document() = 0;

    virtual bool begin_object(const Path &at) = 0;
    virtual bool end_object(const Path &at) = 0;
    virtual bool begin_array(const Path &at, std::size_t *count) = 0;
    virtual bool end_array() = 0;
    virtual bool begin_inline_array(const Path &at, std::size_t count) = 0;
    virtual bool end_inline_array() = 0;

    virtual bool integer(const Path &at, const Rules &rules, long long *out) = 0;
    virtual bool real(const Path &at, const Rules &rules, float *out) = 0;
    virtual bool flag(const Path &at, bool *out) = 0;
    virtual bool text(const Path &at, std::string *out) = 0;
    virtual bool bytes(const Path &at, std::string *out) = 0;
    virtual bool named(const Path &at, const ClosedSet &names, int *ordinal) = 0;

    virtual const std::string &error() const = 0;
};

//   The one walk of the table: every encoding reads and writes a document through these two and nothing else.
bool write_document(Encoder &out, const ProjectDocument &doc);
bool read_document(Decoder &in, ProjectDocument *doc);

//   The text encoding: two spaces of indent, LF, one member per line in table order, and a wrapper that says which
//   format the file is before the document starts.
bool write_text(const ProjectDocument &doc, std::string *out, std::string *error);
bool read_text(const std::string &text, ProjectDocument *out, std::string *error);

}
}
