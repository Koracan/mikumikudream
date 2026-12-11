# 15: 包里带上 py.typed

Parent: ../spec.md

**What to build:** 随包 `python_scripts/mmdm/` 里补一个 `py.typed` 标记文件（空文件，LF），与 `ops.pyi` 同一趟、同一处常量写出，并进清单与判据的白名单。PEP 561 要它，检查器才会无条件把那份 stub 当真；不加，用户把它当依赖装进 site-packages 时整份类型信息会被静默忽略。

**Blocked by:** 13（stub 已由生成器写出）

**Status:** resolved

- [x] 包里 `python_scripts/mmdm/py.typed` 存在、是空文件、行尾无 CR，写在 `ops.pyi` 旁边（路径常量同一处）
- [x] 它进清单（`text_files` 一条，带 why）与 `check_portable_docs` 的白名单，判据读得出它
- [x] `src/` 一个字节不动，`--api-json` 逐字节不变
- [x] 三档全绿；打包那一趟（portable-build + pack --stage-only + check_portable --root）绿

## Comments

分支 pas-15，提交 `640eb99f tools: the package carries a py.typed marker`。改的四处：`portable_common.py`（`OPS_STUB_DIR` 一处目录字面量，两个文件名各一条常量，另加 `PY_TYPED_WHY`）、`pack_portable.py`（写 stub 的同一次调用里写 `py.typed` 并进 `text_files` 记录）、`check_portable_docs.py`（白名单集合并进它，`check_ops_stub` 旁边加 `check_py_typed`）、`docs/build/portable.md` 第 2 节一句。`src/` 与 `tests/` 一个字节没动。

读数：`mise run build` 绿；`./build/mmdm.exe --api-json | sha256sum` = 672bbc9e9d2083380f05d02763c19a52c4362a8ab539b30b19e7c64f5ae149ff（与基线同）；fast 730/730、self-test 392/392、full 799/799；`portable-build` 绿，`pack_portable.py --stage-only` rc=0（400 条），`check_portable.py --root build/dist/stage/MikuMikuDream-0.1.0-win64-portable` rc=0，145 条 `[OK]`、0 条 `[FAIL]`，其中两条是它：

    [OK] the text shipped with the package and the deployment whitelist agree **both ways**: 67 entries -- ...
    [OK] python_scripts/mmdm/py.typed is there and is an empty file (0 bytes, so no CR either): the marker that makes a type checker read python_scripts/mmdm/ops.pyi

包内那份 `od -c` 是空的、`wc -c` 为 0、sha256 是全零串 e3b0c442…b855；归档里有 `MikuMikuDream-0.1.0-win64-portable/python_scripts/mmdm/py.typed`。清单那一条：

    {"component": "app", "origin": "generated:py-typed", "path": "python_scripts/mmdm/py.typed",
     "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "size": 0,
     "why": "the PEP 561 marker in the directory the stub lives in: an empty file that tells a type checker the
     signatures beside it are to be believed, so a user who installs the package keeps them instead of having them
     silently ignored"}

判据读得出它，两个反证各红一次：把包内那份移走 => 点名缺 `python_scripts/mmdm/py.typed`；写进一个字节 => 点名它不是空文件。

与票的出入：没有进 `portable_common.py` 的 `PACKAGE_TEXT_FILES`。那张表的每条都带一个 `origin`，摆放那趟按它分派；stub 当初就不在那张表里（同一次出口、同一趟写出，名字只留一条常量），标记照它的形状住在旁边，白名单用同一个常量把它收回集合。`check_required` 读的是那张表，所以它也不在必给清单里 —— 与 stub 一致。

另记一次与本次改动无关的红：full 档第一次跑在 `mise run portable-build` 上断了（`ninja: build stopped: subcommand failed`，报错行被尾巴截掉），单独重跑 `mise run portable-build` 绿，随后整档重跑 799/799 绿。
