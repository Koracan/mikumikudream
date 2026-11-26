# 07: gui 与 cpu_render 迁干净

**What to build:** 界面层与 CPU 渲染器迁移并加进目录表；界面层拼的多是读数与提示的正文，迁移后仍由同一处构建器写。

**Blocked by:** 02, one-json-reader/03

**Status:** resolved

- [x] 两片里没有加号拼文本；进 lint 的目录表且规则绿
- [x] 窗口里的读数、提示与面板句子逐字不变
- [x] 与"谁交句子谁译好"那条既有决定不冲突：目录 key 仍只在界面层声明
- [x] 没有把诊断文本塞进目录

## Comments

- s r
- 2bf1bc2c src/gui and src/cpu_render are clean (214 sites) and entered the table; 39 operator answers over the window are byte-identical (sha256 and cmp), and no catalogue key moved or was added.
