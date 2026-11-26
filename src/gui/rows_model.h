#pragma once

#include "session/row_model.h"
#include "session/view.h"

#include <QtCore/QAbstractListModel>
#include <QtCore/QString>
#include <QtCore/QVariant>

#include <set>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The rows this session stands on, as the one table both panels read: the structure view draws them all and the time
//   view reads the same rows through its own filter. A refresh compares identities first, so a frame that moved one
//   row's keys tells the readers about that row and leaves the others alone.
class RowsModel : public QAbstractListModel {
    Q_OBJECT
  public:
    enum Role {
        IdentityRole = Qt::UserRole + 1,
        NameRole,
        KindTextRole,
        IndentRole,
        ExpandedRole,
        MarkedRole,
        MainRole,
        HasChildrenRole,
        KeyFramesRole,
        SelectedKeyFramesRole,
        AggregateRole,
        MainKeyFrameRole,
    };

    explicit RowsModel(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;

    void show_rows(const values::RowModel &rows, const std::vector<std::string> &marked, const std::string &main,
                   const session::KeySelection &keys);
    void retranslate();

    long long rebuilds() const { return rebuilds_; }
    int rows() const { return static_cast<int>(cells_.size()); }
    const std::string &identity_of(int row) const;
    const std::string &parent_of(int row) const;
    const std::vector<int> &key_frames_of(int row) const;
    //   The frame of the key the last click landed on, on the row it stands on: -1 on every other row, and on all of them
    //   while that key is no longer in the set.
    int main_key_frame_of(int row) const;
    bool row_is_aggregate(int row) const;
    bool row_is_marked(int row) const;
    bool row_is_main(int row) const;
    bool row_is_expanded(int row) const;
    void set_expanded(const std::string &identity, bool on);

  signals:
    void changed();

  private:
    struct Cell {
        std::string identity;
        std::string name;
        std::string parent;
        values::RowClass kind = values::RowClass::Model;
        //   The category a morph category group stands for, and Unknown on every other row: the row model names that
        //   group by the category's number alone, so the word it is drawn with is this window's to find.
        MorphCategory category = MorphCategory::Unknown;
        std::string kind_text;
        int indent = 0;
        bool has_children = false;
        bool expanded = true;
        bool aggregate = false;
        bool marked = false;
        bool main = false;
        std::vector<int> key_frames;
        std::vector<int> selected_key_frames;
        int main_key_frame = -1;
    };

    std::vector<Cell> cells_;
    //   The rows a reader opened or closed against what their own level says by default.
    std::set<std::string> flipped_;
    long long rebuilds_ = 0;
};

}
}
