#pragma once

#include <span>
#include <string_view>
#include <vector>

namespace mmdm {
namespace io {

//   A sink an answer's typed values are written into. The consumer supplies it before the call and keeps the object it
//   built, so the answer path builds no text and a number never becomes digits that the other side has to read back.
//   One root value: a write with no key is that scalar or list, and writing nothing is None.
class DataSink {
  public:
    virtual ~DataSink() = default;

    virtual void key(std::string_view name) = 0;
    virtual void text(std::string_view value) = 0;
    virtual void integer(long long value) = 0;
    virtual void number(double value) = 0;
    virtual void truth(bool value) = 0;
    virtual void null() = 0;
    virtual void begin_object() = 0;
    virtual void end_object() = 0;
    virtual void begin_array() = 0;
    virtual void end_array() = 0;

    //   A declaration marker: the value at this position may also be None. Runtime sinks ignore it and write no event.
    virtual void nullable() {}

    //   Whether this sink keeps the names and kinds of what is written and nothing else, so a writer can tell a
    //   declaration from the answer it declares.
    virtual bool declaring() const { return false; }

    //   Whether this call wrote anything at all: an answer that carries no data writes nothing into any sink.
    bool wrote() const { return wrote_; }

  protected:
    void note_written() { wrote_ = true; }

  private:
    bool wrote_ = false;
};

//   The sink of a call whose answer nobody reads: the window reads the session and never the answer.
class NullSink : public DataSink {
  public:
    void key(std::string_view) override {}
    void text(std::string_view) override {}
    void integer(long long) override {}
    void number(double) override {}
    void truth(bool) override {}
    void null() override {}
    void begin_object() override {}
    void end_object() override {}
    void begin_array() override {}
    void end_array() override {}
};

inline NullSink &null_sink() {
    static NullSink sink;
    return sink;
}

//   The elements of a list an answer carries, as the writer that writes them walks them: the list the call gave, or
//   the one element a declaration stands on when the call left the list empty, so a list of objects declares its keys.
template <class Element> std::span<const Element> elements(const std::vector<Element> &given, bool declaring) {
    if (!given.empty() || !declaring)
        return given;
    static const Element one{};
    return std::span<const Element>(&one, 1);
}

}
}
