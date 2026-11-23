#pragma once

#include "gui/curve_reading.h"

#include <QtCore/QObject>

#include <string>

namespace mmdm {
namespace gui {

//   The curve the properties panel shows: the reading of the main selected key, the channel it is being looked at, and
//   the frame the window stands on, which is what the reading line of that segment is measured from. It holds no key of
//   its own: everything it says is the reading and the cursor, read again when either moves.
class CurveSection : public QObject {
    Q_OBJECT
  public:
    explicit CurveSection(QObject *parent = nullptr);

    void show_reading(const CurveReading &reading);
    void show_cursor(int frame);
    //   The channel the four numbers belong to, by the name a key read answers with. A name this reading does not carry
    //   leaves the channel where it stands.
    void choose_channel(const std::string &name);

    const CurveReading &reading() const { return reading_; }
    int frame() const { return frame_; }
    int active_channel() const { return active_; }
    const CurveChannel *active() const;

    //   The sentence under the plot: what the curve does between the two keys at the frame the window stands on, or why
    //   there is no such number (the first key has no interval, and a frame outside the segment is outside it).
    std::string reading_line() const;
    //   The line the panel shows instead of a curve: the row carries none, the frame carries two records, or the key read
    //   refused. Empty when the curve is a curve.
    std::string note() const;

  signals:
    void changed();

  private:
    CurveReading reading_;
    int frame_ = 0;
    int active_ = 0;
};

}
}
