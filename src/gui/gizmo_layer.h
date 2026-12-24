#pragma once

import mmdm.types;
#include "operators/reading_text.h"
#include <QtQuick/QQuickPaintedItem>
#include <optional>

namespace mmdm::gui {

class GizmoLayer : public QQuickPaintedItem {
  public:
    explicit GizmoLayer(QQuickItem *parent) : QQuickPaintedItem(parent) {}
    void show_handles(operators::HandleOverlay handles);
    void hover(std::optional<Vec2> point);
    void paint(QPainter *painter) override;

  private:
    operators::HandleOverlay handles_;
    std::optional<Vec2> pointer_;
    std::optional<values::GizmoHandle> active_;
};

}
