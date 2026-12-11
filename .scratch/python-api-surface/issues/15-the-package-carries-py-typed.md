# 15: 包里带上 py.typed

Parent: ../spec.md

**What to build:** 随包 `python_scripts/mmdm/` 里补一个 `py.typed` 标记文件（空文件，LF），与 `ops.pyi` 同一趟、同一处常量写出，并进清单与判据的白名单。PEP 561 要它，检查器才会无条件把那份 stub 当真；不加，用户把它当依赖装进 site-packages 时整份类型信息会被静默忽略。

**Blocked by:** 13（stub 已由生成器写出）

**Status:** ready-for-agent

- [ ] 包里 `python_scripts/mmdm/py.typed` 存在、是空文件、行尾无 CR，写在 `ops.pyi` 旁边（路径常量同一处）
- [ ] 它进清单（`text_files` 一条，带 why）与 `check_portable_docs` 的白名单，判据读得出它
- [ ] `src/` 一个字节不动，`--api-json` 逐字节不变
- [ ] 三档全绿；打包那一趟（portable-build + pack --stage-only + check_portable --root）绿
