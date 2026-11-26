# 07: gui 与 cpu_render 迁干净

**What to build:** 界面层与 CPU 渲染器迁移并加进目录表；界面层拼的多是读数与提示的正文，迁移后仍由同一处构建器写。

**Blocked by:** 02, one-json-reader/03

**Status:** ready-for-agent

- [ ] 两片里没有加号拼文本；进 lint 的目录表且规则绿
- [ ] 窗口里的读数、提示与面板句子逐字不变
- [ ] 与"谁交句子谁译好"那条既有决定不冲突：目录 key 仍只在界面层声明
- [ ] 没有把诊断文本塞进目录
