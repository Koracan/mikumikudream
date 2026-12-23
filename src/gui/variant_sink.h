#pragma once

#include "io/data_sink.h"

#include <QtCore/QString>
#include <QtCore/QVariant>
#include <QtCore/QVariantList>
#include <QtCore/QVariantMap>

#include <string_view>
#include <vector>

namespace mmdm {
namespace gui {

class QtVariantSink : public io::DataSink {
  public:
    QtVariantSink() = default;
    QtVariantSink(const QtVariantSink &) = delete;
    QtVariantSink &operator=(const QtVariantSink &) = delete;

    QVariant take();

    void key(std::string_view name) override;
    void text(std::string_view value) override;
    void integer(long long value) override;
    void number(double value) override;
    void truth(bool value) override;
    void null() override;
    void begin_object() override;
    void end_object() override;
    void begin_array() override;
    void end_array() override;

  private:
    struct Frame {
        bool array = false;
        QVariantMap object;
        QVariantList list;
        QString pending_key;
        bool has_pending_key = false;
    };

    void put(QVariant value);
    void close(bool array);

    std::vector<Frame> frames_;
    QVariant root_;
    bool root_set_ = false;
    bool failed_ = false;
};

}
}
