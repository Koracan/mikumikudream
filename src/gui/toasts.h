#pragma once

#include <QtCore/QHash>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QRectF>
#include <QtCore/QVariantList>
#include <QtCore/QString>
#include <QtGui/QFont>

#include <cstddef>
#include <deque>
#include <string>
#include <vector>

class QQuickItem;
class QTimer;

namespace mmdm {
namespace gui {

//   The two things this window can have to say, and the one name a script says each of them by.
enum class ToastKind { Info, Failure };
const char *toast_kind_name(ToastKind kind);
ToastKind toast_kind_named(const std::string &name);

//   What this window has to say right now. It stands on the window and not on the interpreter, because the run whose
//   window scripts or plugins did not arrive is exactly the run that most needs to say so. A row carries its
//   stable number, its text and its kind; an informational row also carries a clock that fades it out, and a failure
//   stays until a person closes it. Only kOnScreen rows are on the screen; the rest wait in the order they came.
class ToastStack : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList items READ items NOTIFY items_changed)
    //   The font the rows are measured with is the font the scene draws them with: one source, so a row is elided
    //   exactly when the text really does not fit. The kind's word stands a size below the sentence, and its font is
    //   measured in the same place it is drawn.
    Q_PROPERTY(QFont font READ font CONSTANT)
    Q_PROPERTY(QFont kindFont READ kind_font CONSTANT)

  public:
    explicit ToastStack(QObject *parent = nullptr);

    //   The item the rows are drawn in: it is the one place the geometry below is read from, and the scene hands it
    //   over once.
    void settle_on(QQuickItem *layer);

    int raise(const std::string &text, ToastKind kind);
    Q_INVOKABLE void dismiss(int id);
    Q_INVOKABLE void toggle_expanded(int id);

    //   The rows as the scene draws them (a row on its way out is still one), and the reading a script gets, which
    //   lists only the rows that are on the screen now, never a row still waiting for a place.
    QVariantList items() const;
    QVariantList reading() const;

    QFont font() const { return font_; }
    QFont kind_font() const { return kind_font_; }

    //   The kind's word is read from the catalog when the rows are laid out, so a language switch only has to ask for
    //   the rows again.
    void retranslate();

    static constexpr int kInfoMilliseconds = 4000;
    static constexpr int kOnScreen = 3;

  signals:
    void items_changed();
    void toast_raised(const QString &text, bool failure);

  private:
    struct Row {
        int id = 0;
        std::string text;
        ToastKind kind = ToastKind::Info;
        bool leaving = false;
        bool expanded = false;
        double y = 0.0;
        double height = 0.0;
    };

    QRectF frame() const;
    double width_of(const Row &row) const;
    double height_of(const Row &row) const;
    bool elided(const Row &row) const;
    QString kind_word(ToastKind kind) const;
    double kind_width_of(const Row &row) const;
    double place_of(std::size_t at) const;
    int index_of(int id) const;
    int live_rows() const;
    void fill_a_slot();
    void arm_clock(int id);
    void stop_clock(int id);
    void forget(int id);
    QVariantList listed(bool for_the_scene) const;

    std::vector<Row> rows_;
    std::deque<Row> waiting_;
    QHash<int, QTimer *> clocks_;
    QPointer<QQuickItem> layer_;
    QFont font_;
    QFont kind_font_;
    int last_id_ = 0;
};

}
}
