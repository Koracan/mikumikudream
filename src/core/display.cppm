module;

#include <cstdint>

export module mmdm.display;

export namespace mmdm {
namespace cpu_render {

constexpr std::uint8_t kBackgroundRed = 63;
constexpr std::uint8_t kBackgroundGreen = 63;
constexpr std::uint8_t kBackgroundBlue = 63;

// 每一格多少单位、每一侧多少格主格。
constexpr float kGridMinorStep = 1.0f;
constexpr float kGridMajorStep = 10.0f;
constexpr int kGridMajorExtent = 50;

constexpr float kGridMinorLevel = 0.40f;
constexpr float kGridMajorLevel = 0.60f;

constexpr float kAxisXColour[3] = {0.86f, 0.18f, 0.18f};
constexpr float kAxisYColour[3] = {0.20f, 0.82f, 0.20f};
constexpr float kAxisZColour[3] = {0.22f, 0.42f, 0.95f};

struct DisplayOptions {
    bool gizmo = true;
    bool grid = true;
    bool axes = true;
};

} // namespace cpu_render
} // namespace mmdm
