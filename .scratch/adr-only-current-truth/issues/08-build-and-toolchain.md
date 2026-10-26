Status: resolved

# 构建与工具链（新 0025）

0025 ← 0049 0050 0057 0058 0059：ccache 内容哈希跨树共享、发布构建不吃它；configure 该跑才跑；编译器由 mise 装；依赖行由 `/showIncludes`；编译器环境当场解析。

判据：删 `toolchain-env/`、判据名 `toolchain-environment`、实测命中率与墙钟；不超 40 行。

## Answer

0025（15）、0026（9）、0027（9）、0028（8）；删 0049/0050/0057/0058/0059/0051/0053/0054。tools/ccache_deps.py 与 toolchain-env/ 不再出现。
