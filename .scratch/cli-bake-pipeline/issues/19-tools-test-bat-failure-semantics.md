# 19: `tools/test.bat` 在 build 失败时的行为（与 E5 配套）

**What to build:** 确认「构建失败」绝不会被读成「测试通过」：rc=2、一行测试都不跑、stderr 写清原因。

**Blocked by:** 无

**Status:** resolved（E10，分支 chores-bd）

## 实测（真仓库，独占锁 exe 制造真 LNK1104）

```
tools\test.bat -> rc=2
  输出里没有 Ran 行、没有 [OK] tests
  stderr: [FAIL] build failed (rc=-1); <...>\build\mmdm.exe was NOT rebuilt, do not trust a stale exe
          [FAIL] build failed (rc=-1), tests were not run
```

（E5 之前那次之所以会被读成成功，是 `build.bat` 自己报了 OK；`test.bat` 这一步本来就拦得住。）

## 改动

* `tools/test.bat`：`call build.bat` 之后改成 `set "BRC=%ERRORLEVEL%"` + `if not "%BRC%"=="0"`，
  不用裸 `if errorlevel 1`（cmd 里 build 失败时给的可能就是 -1，而它是「>= 1」）；失败行带上真实退出码。
  退出码仍是 2（`no_python`=1 / `build_failed`=2 / `tests_failed`=3）。
* 能红的用例：`tests/test_tools_test_bat.py`（4 例，自带假仓库：真 `test.bat` + 假 `build.bat` + 会写 marker 的 `run_all.py` 替身）：
  rc=1 -> rc=2 且**不跑测试**；`exit /b -1` -> 仍然 rc=2 且不跑；rc=3 -> 消息里带 rc=3；rc=0 -> 跑测试且 `[OK] tests`（正控）。

## Comments

* 反证：把判据退回 `if errorlevel 1` 后重跑 -> `exit /b -1` 那条当场红（rc=0 且测试跑了）；还原后 4/4 绿。

