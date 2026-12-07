"""MarkItDown Studio 진입점.

GUI 로 실행하거나, 빌드된 exe 에서 워커 모드로 실행한다.
"""

from __future__ import annotations

import multiprocessing
import os
import sys


def _ensure_local_import() -> None:
    root = os.path.dirname(os.path.abspath(__file__))
    if root not in sys.path:
        sys.path.insert(0, root)


def main() -> int:
    _ensure_local_import()

    # PyInstaller onedir 빌드에서 워커 모드
    if len(sys.argv) >= 4 and sys.argv[1] == "--worker":
        from mdstudio import worker

        return worker.main(["worker"] + sys.argv[2:])

    from mdstudio.app import App

    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
