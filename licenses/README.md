# licenses/

发布二进制时随包附上的第三方许可证全文。MikuMikuDream 自身的 MIT 许可在仓库根 LICENSE。

| 文件 | 内容 | 来源 |
|---|---|---|
| Qt-LGPL-3.0.txt | GNU Lesser General Public License v3 | https://raw.githubusercontent.com/qt/qtbase/v6.11.2/LICENSES/LGPL-3.0-only.txt |
| Qt-GPL-3.0.txt | GNU General Public License v3 | https://raw.githubusercontent.com/qt/qtbase/v6.11.2/LICENSES/GPL-3.0-only.txt |
| PySide6-LicenseRef-Qt-Commercial.txt | PySide6 wheel 元数据附的 Qt 商业许可指引 | PySide6_Essentials 6.11.2 wheel 的 dist-info/licenses/ |
| shiboken6-LicenseRef-Qt-Commercial.txt | shiboken6 wheel 元数据附的 Qt 商业许可指引 | shiboken6 6.11.2 wheel 的 dist-info/licenses/ |

Qt 那两份是 qtbase v6.11.2 自带的未改动正文，sha256 分别为
da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768（LGPL）与
8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903（GPL），
同时由 tools/runtime/verify_qt.py 钉住。后两份是两份 wheel 元数据里带的同一段商业许可指引，打包时
从已装的 wheel 取（tools/portable/portable_common.py 的 LICENSE_ENTRIES），PySide6 与 shiboken6 的
LGPL-3.0-only 正文本就是上面那份 Qt-LGPL-3.0.txt。
