#   cpu_render：渲染器那一侧的声明（ADR-0044）。这一版只有交错顶点格式那一处声明：位置、法线、
#   材质色的九个 float 与那一句格式文本。它不链 Qt、不依赖会话（方向是 render → session），
#   而装配（src/session）与两个渲染器读的是同一份 —— 所以它挂在模块库列表上，两个程序都链它。
add_library(mmdm_cpu_render STATIC vertex_format.cpp)

mmdm_apply_common_settings(mmdm_cpu_render)

target_include_directories(mmdm_cpu_render PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(cpu_render)
