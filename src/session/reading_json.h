#pragma once

#include <string>

namespace mmdm {
namespace session {

struct AppExportProgressReport;
struct AppProperties;
struct AppStatus;
struct AppTimeline;
struct GizmoHandleDrawing;

//  这一族读数的文本出口：同一个形状的答案由它序列化一次，谁都读的是这一份（要文本的人才付它的字节）。
std::string timeline_json(const std::string &surface, const AppTimeline &timeline);
std::string properties_json(const std::string &surface, const AppProperties &properties);
std::string status_json(const std::string &surface, const AppStatus &status);
std::string handles_json(const std::string &surface, const GizmoHandleDrawing &handles);
std::string export_progress_json(const std::string &surface, const AppExportProgressReport &progress);

}
}
