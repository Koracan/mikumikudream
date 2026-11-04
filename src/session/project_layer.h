#pragma once

#include <memory>

namespace mmdm {
namespace session {

class TimelineSession;

//  项目层：会随项目一起消失的东西都住在这里，层由会话持有，于是换一个项目就是换掉整层。机器层（宿主事实、
//  看的方式、跑的方式、手里那张画面、手势层数）不在里面；层本身永远在，它此刻有没有项目由时间线会话回答。
class ProjectLayer {
  public:
    ProjectLayer();
    explicit ProjectLayer(std::unique_ptr<TimelineSession> timeline);
    ~ProjectLayer();
    ProjectLayer(const ProjectLayer &) = delete;
    ProjectLayer &operator=(const ProjectLayer &) = delete;

    TimelineSession *timeline() { return timeline_.get(); }

  private:
    std::unique_ptr<TimelineSession> timeline_;
};

}
}
