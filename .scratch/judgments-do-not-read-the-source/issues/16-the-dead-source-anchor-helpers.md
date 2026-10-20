# 16: 四族已无人调用的源码锚点 helper

**What to build:** `test_111`、`test_116`、`test_117`、`test_130` 里还留着 ADR-0045 说的那种"源码锚点" helper（`source_files`、`lex_lines`、`load_pairs` 等）。12 号票把它们的所有调用点删掉之后，运行期已经没有人调用它们，但函数还在文件里。删掉它们并留一条说明：原来拦什么都已由器械自报或链接期形状接住。

**Blocked by:** 12

**Status:** ready-for-agent

- [ ] 四个模块里那几族 helper 删除，没有留下悬空 import
- [ ] 快档与自检档仍绿（这两条判据不再存在，删的是死代码）
- [ ] 每族一句"原来拦什么 / 现在由谁拦"
