# 01: CLI 骨架、构建系统与 Bullet 2.76 烟雾测试

**What to build:** 仓库能构建出一个可执行的 CLI，且它已经是「算子」的前端——脚本与界面将来调用的是同一批算子。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 干净检出后在 Windows 上一条命令完成构建（VS 18 / MSVC 14.51 / 仓库自带构建文件）
- [ ] mmdm --version 退出码 0，并报告链接进来的 Bullet 版本
- [ ] mmdm -b --python script.py 能驱动算子；脚本中一个失败的断言让进程以非零码退出
- [ ] 算子注册表存在，至少含 version 与 physics_selftest 两个算子；每个算子有稳定名称
- [ ] physics_selftest：单刚体在 MMD 重力约定下下落并静止于地面（y ≈ 半高），断言全绿
- [ ] physics_selftest 含「越界阻尼被夹取到 1.0」这条实测断言
- [ ] Bullet 以 vendored 源码编入：不使用它自带的构建脚本，也不修改它的源码
- [ ] 编译自身与 Bullet 时显式指定同一个运行时库选项，不依赖编译器默认值
- [ ] 测试在 CLI 缝上运行：断言只看退出码与标准输出
