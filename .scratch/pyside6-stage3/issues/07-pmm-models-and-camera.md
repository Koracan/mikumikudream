# 07: MMD 工程的模型与相机进来

**What to build:** 第一个随包插件 `mmd_pmm`：File 菜单里一行（Import Motion 之后、隔一条分隔线），选 `.pmm`，读它的模型实例、相机轨与物理开关，用 `new_project` / `add_model` / `open_camera` / `switch_physics` 建成当前会话。导入后工程是未保存的、路径为空。缺的模型跳过并点名，`.pmd` 点名跳过。ADR 0005 里"只作未来的只读导入候选"改成现在时。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 真夹具 `.dsh/lamb/miku-lamb.pmm` 打开后实例数是 1，路径是它引用的那份 `miku.pmx`
- [ ] 相机键数与首末帧跟文件里一致，物理开关一致
- [ ] 导入后 `project_path` 为空、会话是脏的
- [ ] 手拼的两模型 `.pmm` 得到两个实例，顺序与文件一致
- [ ] 找不到的模型被跳过并点名；`.pmd` 被点名跳过而不是当成 PMX 读
- [ ] 行文字由插件自己的 catalog 给出，objectName 按约定
- [ ] ADR 0005 的那句更新
