// 票 03：大纲面板的实现（纪律写在 gui/outliner.h 的文件头）。
#include "gui/outliner.h"

#include "gui/app_session.h"   // 行的名字与骨数**现读**会话（state() / timeline_session()）

#include "core/scene.h"        // DeformSkeleton / Bone（行是从会话那份 Scene 现读的）

#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtWidgets/QTreeWidgetItem>

namespace mmdm {
namespace gui {

namespace {

std::string bone_kind_text(const Bone &bone) {
    // 类型那一列：如实说这根骨是不是模型自带 IK 的骨（BoneIk::enabled）—— 别的地方会用到它
    //（票 40 的"抓 IK 骨 = 接管一帧"），所以大纲里看得见是好事。
    return bone.ik.enabled ? std::string("骨（IK）") : std::string("骨");
}

}  // namespace

OutlinerPanel::OutlinerPanel(QTreeWidget *tree) : tree_(tree) {
    if (tree_ == nullptr) return;
    // 控件这条线：当前行变了 -> 回调（**只有用户/探针改的那一次**才触发；refresh() 里程序化的那一次
    // 由 updating_ 挡住 —— 否则"刷新 -> 命令 -> 又刷新"会成环）。
    QObject::connect(tree_, &QTreeWidget::currentItemChanged, tree_,
                     [this](QTreeWidgetItem *current, QTreeWidgetItem *) {
                         if (updating_ || current == nullptr) return;
                         notify_row(row_of_item(current));
                     });
}

std::vector<OutlinerPanel::Row> OutlinerPanel::list_rows(AppSession &session) {
    std::vector<Row> rows;
    const AppState state = session.state();
    if (!state.has_model) return rows;   // 没有模型 ⇒ 没有行（"空大纲"是事实，不是缺陷）
    Row model;
    model.row = 0;
    model.bone = -1;
    model.name = state.model_name;
    model.kind = "PMX 模型";
    rows.push_back(model);
    TimelineSession *live = session.timeline_session();
    if (live == nullptr) return rows;
    const Scene &scene = live->scene();
    if (scene.models.empty()) return rows;
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        Row row;
        row.row = static_cast<int>(i) + 1;
        row.bone = static_cast<int>(i);
        row.name = skeleton.bones[i].name;
        row.kind = bone_kind_text(skeleton.bones[i]);
        rows.push_back(std::move(row));
    }
    return rows;
}

void OutlinerPanel::refresh(AppSession &session) {
    if (tree_ == nullptr) return;
    const std::vector<Row> rows = list_rows(session);
    const int wanted = session.state().selected_bone >= 0 ? session.state().selected_bone + 1 : 0;
    // 程序化改动：**不**触发回调（见 ctor 的说明）。
    const bool previous = updating_;
    updating_ = true;
    tree_->clear();
    QTreeWidgetItem *model_item = nullptr;
    for (const Row &row : rows) {
        QTreeWidgetItem *item = nullptr;
        if (row.bone < 0) {
            item = new QTreeWidgetItem(tree_);
            model_item = item;
        } else {
            // 骨挂在模型那一行底下（模型 -> 骨骼两级）。
            item = model_item != nullptr ? new QTreeWidgetItem(model_item) : new QTreeWidgetItem(tree_);
        }
        item->setText(0, QString::fromStdString(row.name));
        item->setText(1, QString::fromUtf8(row.kind.c_str()));
        item->setData(0, Qt::UserRole, row.bone);
    }
    tree_->expandAll();
    // ★ 选中行**跟着会话**（视口拾取 ⇒ 大纲那一行也亮）：这是"双向同步"的控件那一半。★
    //   会话没有选中骨时：模型那一行亮着（selected_bone = -1）。
    if (model_item != nullptr) {
        QTreeWidgetItem *target = nullptr;
        if (wanted > 0) {
            if (model_item->childCount() >= wanted) target = model_item->child(wanted - 1);
        } else {
            target = model_item;
        }
        tree_->setCurrentItem(target);
    }
    updating_ = previous;
}

int OutlinerPanel::row_of_item(const QTreeWidgetItem *item) const {
    if (tree_ == nullptr || item == nullptr) return -1;
    const QTreeWidgetItem *parent = item->parent();
    if (parent == nullptr) return tree_->indexOfTopLevelItem(const_cast<QTreeWidgetItem *>(item));
    const int parent_row = tree_->indexOfTopLevelItem(const_cast<QTreeWidgetItem *>(parent));
    if (parent_row < 0) return -1;
    return parent_row + parent->indexOfChild(const_cast<QTreeWidgetItem *>(item)) + 1;
}

void OutlinerPanel::notify_row(int row) {
    if (callback_) callback_(bone_for_row(row));
}

bool OutlinerPanel::activate_row(int row) {
    if (tree_ == nullptr || !row_matches(row)) return false;
    QTreeWidgetItem *item = nullptr;
    if (row == 0) {
        item = tree_->topLevelItem(0);
    } else {
        QTreeWidgetItem *model_item = tree_->topLevelItem(0);
        if (model_item == nullptr || model_item->childCount() <= row - 1) return false;
        item = model_item->child(row - 1);
    }
    if (item == nullptr) return false;
    updating_ = false;
    if (tree_->currentItem() == item) {
        // 这一行**已经**是当前行 ⇒ Qt 不会为"点了当前行"发 currentItemChanged（真人点一下也不会）——
        // 于是把这一下直接交给**同一条**线（回调 -> 一条命令），不许静默什么都不做。
        notify_row(row);
    } else {
        // **真的**改控件的当前行 ⇒ 控件自己的信号 ⇒ 回调 ⇒ 一条命令（与 QAction::trigger() 同一个形状）。
        tree_->setCurrentItem(item);
    }
    return true;
}

int OutlinerPanel::rows_in_widget() const {
    if (tree_ == nullptr) return 0;
    QTreeWidgetItem *model_item = tree_->topLevelItem(0);
    if (model_item == nullptr) return tree_->topLevelItemCount();
    return model_item->childCount() + 1;
}

bool OutlinerPanel::row_matches(int row) const { return row >= 0 && row < rows_in_widget(); }

int OutlinerPanel::selected_row() const {
    if (tree_ == nullptr) return -1;
    QTreeWidgetItem *item = tree_->currentItem();
    if (item == nullptr) return -1;
    QTreeWidgetItem *parent = item->parent();
    if (parent == nullptr) return tree_->indexOfTopLevelItem(item);
    return tree_->indexOfTopLevelItem(parent) + parent->indexOfChild(item) + 1;
}

int OutlinerPanel::selected_bone() const { return bone_for_row(selected_row()); }

std::string OutlinerPanel::selected_name() const {
    if (tree_ == nullptr) return std::string();
    QTreeWidgetItem *item = tree_->currentItem();
    return item == nullptr ? std::string() : item->text(0).toStdString();
}

}  // namespace gui
}  // namespace mmdm
