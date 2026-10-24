#pragma once

#include <QtWidgets/QTreeWidget>

#include <cstddef>
#include <functional>
#include <string>
#include <utility>
#include <vector>

class QKeyEvent;
class QTreeWidgetItem;

namespace mmdm {
namespace gui {

class AppSession;

class StructureTree : public QTreeWidget {
  public:
    explicit StructureTree(QWidget *parent = nullptr);

    long long delete_keys_ignored() const { return delete_keys_ignored_; }

  protected:
    void keyPressEvent(QKeyEvent *event) override;

  private:
    long long delete_keys_ignored_ = 0;
};

class StructureView {
  public:
    enum class Activation { Unknown, Selected, Folded };

    explicit StructureView(StructureTree *tree);

    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    void refresh(AppSession &session);

    Activation activate(const std::string &identity);

    bool send_key(int key);

    struct LiveReading {
        std::size_t rows = 0;
        std::size_t visible_rows = 0;
        std::vector<std::string> identities;
        std::vector<std::string> folded;
        bool has_selection = false;
        std::string selected_identity;
        std::string session_selected_identity;
        bool selection_matches_the_session = false;
        std::size_t row_model_rows = 0;
        bool identities_match_the_row_model = false;
        long long delete_keys_ignored = 0;
    };
    LiveReading live_reading(AppSession &session);

    void set_row_clicked(std::function<void(const std::string &identity)> callback) { callback_ = std::move(callback); }
    bool wired() const { return static_cast<bool>(callback_); }

  private:
    QTreeWidgetItem *item_of(const std::string &identity) const;
    std::vector<QTreeWidgetItem *> all_items() const;
    void notify(const std::string &identity);
    void sync_selection(AppSession &session);

    StructureTree *tree_ = nullptr;
    bool updating_ = false;
    std::function<void(const std::string &)> callback_;
};

//   一条读数里那几格：活控件自己的行序 / 可见行 / 折叠了哪几组 / 当前行 / 与会话选中的那一行是不是同一行。
std::string structure_reading_json(const std::string &surface, const StructureView::LiveReading &reading);

}
}
