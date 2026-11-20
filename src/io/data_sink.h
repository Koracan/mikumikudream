#pragma once

#include <string_view>

namespace mmdm {
namespace io {

//   A sink an answer's typed values are written into. The consumer supplies it before the call and keeps the object it
//   built, so the answer path builds no text and a number never becomes digits that the other side has to read back.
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

}
}
