"""MarkItDown Studio — Tkinter GUI."""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__, diagnostics, engine, formats, settings

PAD = 8
MONO = ("Consolas", 9)
BODY = ("Malgun Gothic", 9) if os.name == "nt" else ("Helvetica", 10)


def _mono() -> tuple:
    return MONO


class ScrollFrame(ttk.Frame):
    """세로(옵션: 가로) 스크롤이 되는 컨테이너.

    내용이 넘치면 스크롤바가 나타나고, 다 들어가면 스크롤바가 사라진다.
    """

    def __init__(self, master, *, horizontal: bool = False, **kw):
        super().__init__(master, **kw)
        self.horizontal = horizontal

        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, height=120)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_yscroll)

        self.hsb = None
        if horizontal:
            self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
            self.canvas.configure(xscrollcommand=self._on_xscroll)
            self.hsb.grid(row=1, column=0, sticky="ew")
            self.hsb.grid_remove()

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)

        # 마우스 휠: 포인터가 이 영역 안에 있을 때만 스크롤한다.
        self.winfo_toplevel().bind_all("<MouseWheel>", self._on_wheel, add="+")

    # ---- 크기 계산 -------------------------------------------------------
    def _on_inner(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, event):
        if self.horizontal:
            # 내용이 캔버스보다 좁으면 폭을 채우고, 넓으면 그대로 두어 가로 스크롤한다.
            need = max(event.width, self.inner.winfo_reqwidth())
            self.canvas.itemconfigure(self.inner_id, width=need)
        else:
            self.canvas.itemconfigure(self.inner_id, width=event.width)

    def _on_yscroll(self, first, last):
        # 스크롤이 필요 없으면 스크롤바를 숨겨 공간을 아낀다.
        need = not (float(first) <= 0.0 and float(last) >= 1.0)
        if need and not self.vsb.winfo_ismapped():
            self.vsb.grid(row=0, column=1, sticky="ns")
        elif not need and self.vsb.winfo_ismapped():
            self.vsb.grid_remove()
        self.vsb.set(first, last)

    def _on_xscroll(self, first, last):
        if self.hsb is None:
            return
        need = not (float(first) <= 0.0 and float(last) >= 1.0)
        if need and not self.hsb.winfo_ismapped():
            self.hsb.grid()
        elif not need and self.hsb.winfo_ismapped():
            self.hsb.grid_remove()
        self.hsb.set(first, last)

    # ---- 휠 --------------------------------------------------------------
    def _inside(self, x_root, y_root) -> bool:
        if not self.winfo_ismapped():
            return False
        x, y = self.winfo_rootx(), self.winfo_rooty()
        return (x <= x_root <= x + self.winfo_width()
                and y <= y_root <= y + self.winfo_height())

    def _child_scrolls(self, widget) -> bool:
        """Text/Listbox/Treeview 등 자체 스크롤 위젯 위에서는 개입하지 않는다."""
        while widget is not None:
            if isinstance(widget, (tk.Text, tk.Listbox, ttk.Treeview)):
                return True
            if widget is self or widget is self.inner:
                return False
            try:
                widget = widget.master
            except AttributeError:
                return False
        return False

    def _on_wheel(self, event):
        if not self._inside(event.x_root, event.y_root):
            return
        under = self.winfo_containing(event.x_root, event.y_root)
        if self._child_scrolls(under):
            return
        # Shift+휠 = 가로 스크롤
        if (event.state & 0x0001) and self.hsb is not None:
            self.canvas.xview_scroll(int(-event.delta / 120), "units")
            return
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:
            return
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


class FlowFrame(ttk.Frame):
    """자식 위젯을 가로로 배치하다가 폭이 모자라면 다음 줄로 넘기는 컨테이너."""

    def __init__(self, master, gap: int = 10, **kw):
        super().__init__(master, **kw)
        self.gap = gap
        self._items: list[tk.Widget] = []
        self.bind("<Configure>", self._relayout)

    def add(self, widget: tk.Widget) -> tk.Widget:
        self._items.append(widget)
        return widget

    def relayout(self):
        self._relayout()

    def _relayout(self, _event=None):
        width = self.winfo_width()
        if width <= 1:
            # 아직 배치 전이면 요청 폭 기준으로 계산해 둔다.
            width = self.winfo_reqwidth() or 600
        x = y = 0
        row_h = 0
        for w in self._items:
            ww = max(w.winfo_reqwidth(), 1)
            wh = max(w.winfo_reqheight(), 1)
            if x and x + ww > width:
                x = 0
                y += row_h + 2
                row_h = 0
            w.place(x=x, y=y, width=ww, height=wh)
            x += ww + self.gap
            row_h = max(row_h, wh)
        total = y + row_h
        if int(self.cget("height") or 0) != total:
            self.configure(height=total)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = settings.load()

        self.title(f"{APP_NAME} {__version__}")
        try:
            self.geometry(self.cfg.get("window_geometry") or "1180x820")
            # 창을 줄여도 모든 버튼에 접근할 수 있도록 최소 크기를 낮게 둔다.
            self.minsize(760, 520)
        except tk.TclError:
            pass

        self._font_setup()

        self.queue: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker_thread: threading.Thread | None = None
        self.batch_total = 0
        self.batch_done = 0
        self.batch_failed: list[tuple[str, str]] = []
        self.batch_skipped = 0
        self.batch_empty = 0
        self.batch_started = 0.0
        self.current_file = ""

        self.output_mode = tk.StringVar(value=self.cfg.get("output_mode", "same"))
        self.output_dir = tk.StringVar(value=self.cfg.get("output_dir", ""))
        self.conflict_mode = tk.StringVar(value=self.cfg.get("conflict_mode", "skip"))
        self.recursive = tk.BooleanVar(value=bool(self.cfg.get("recursive", False)))
        self.keep_data_uris = tk.BooleanVar(value=bool(self.cfg.get("keep_data_uris", False)))
        self.use_plugins = tk.BooleanVar(value=bool(self.cfg.get("use_plugins", False)))
        self.timeout_var = tk.StringVar(value=str(self.cfg.get("per_file_timeout", 300)))
        self.hint_ext = tk.StringVar(value=self.cfg.get("hint_extension", ""))
        self.hint_mime = tk.StringVar(value=self.cfg.get("hint_mime", ""))
        self.hint_charset = tk.StringVar(value=self.cfg.get("hint_charset", ""))
        self.exiftool_path = tk.StringVar(value=self.cfg.get("exiftool_path", ""))
        self.audio_language = tk.StringVar(value=self.cfg.get("audio_language", "ko-KR"))

        # 온라인 — 저장하지 않음
        self.docintel_endpoint = tk.StringVar()
        self.docintel_key = tk.StringVar()
        self.docintel_types = tk.StringVar(value="pdf,docx,pptx,xlsx,html,jpeg,png,bmp,tiff")
        self.cu_endpoint = tk.StringVar()
        self.cu_key = tk.StringVar()
        self.cu_analyzer = tk.StringVar()
        self.cu_types = tk.StringVar()
        self.llm_model = tk.StringVar()
        self.llm_key = tk.StringVar()
        self.llm_base = tk.StringVar()
        self.llm_prompt = tk.StringVar()

        self.ext_vars: dict[str, tk.BooleanVar] = {}
        saved_ext = self.cfg.get("extensions", ["*"])
        all_mode = "*" in saved_ext if isinstance(saved_ext, list) else True
        for ext in formats.ALL_EXTENSIONS:
            self.ext_vars[ext] = tk.BooleanVar(
                value=True if all_mode else ext in (saved_ext or [])
            )

        self.single_path = tk.StringVar()
        self.folder_path = tk.StringVar(value=self.cfg.get("last_input_dir", ""))
        self.status = tk.StringVar(value="준비됨")

        self._build()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(80, self._pump)

    # ------------------------------------------------------------------ setup
    def _font_setup(self):
        try:
            from tkinter import font

            for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
                font.nametofont(name).configure(family=BODY[0], size=BODY[1])
            font.nametofont("TkFixedFont").configure(family=MONO[0], size=MONO[1])
        except Exception:  # noqa: BLE001
            pass

    def _build(self):
        root = ttk.Frame(self, padding=PAD)
        root.pack(fill="both", expand=True)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)

        self.nb = ttk.Notebook(root)
        self.nb.grid(row=0, column=0, sticky="nsew")

        self.tab_single = ttk.Frame(self.nb, padding=PAD)
        self.tab_batch = ttk.Frame(self.nb, padding=PAD)
        self.tab_advanced = ttk.Frame(self.nb, padding=PAD)
        self.tab_env = ttk.Frame(self.nb, padding=PAD)

        self.nb.add(self.tab_single, text="  ① 파일 변환 (Convert)  ")
        self.nb.add(self.tab_batch, text="  ② 폴더 일괄 (Batch)  ")
        self.nb.add(self.tab_advanced, text="  ③ 고급 옵션 (Advanced)  ")
        self.nb.add(self.tab_env, text="  ④ 환경 점검 (Environment)  ")

        self._build_single(self.tab_single)
        self._build_batch(self.tab_batch)
        self._build_advanced(self.tab_advanced)
        self._build_env(self.tab_env)
        self._build_footer(root)

    # ---------------------------------------------------------- ① 단일 파일
    def _build_single(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(3, weight=1)

        top = ttk.LabelFrame(parent, text="대상 파일", padding=PAD)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)

        entry = ttk.Entry(top, textvariable=self.single_path)
        entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(top, text="파일 선택…", command=self.pick_single).grid(row=0, column=1)
        ttk.Button(top, text="폴더에서 찾기…", command=self.pick_single_from_folder).grid(row=0, column=2, padx=(6, 0))

        self.single_info = ttk.Label(
            top,
            text="지원 형식: PDF, DOCX, XLSX, PPTX, HTML, CSV, EPUB, MSG, ZIP, 이미지, 오디오 등 28종",
            foreground="#555",
        )
        self.single_info.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        outbox = ttk.LabelFrame(parent, text="출력 (-o)", padding=PAD)
        outbox.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        self._build_output_controls(outbox, single=True)

        actions = ttk.Frame(parent)
        actions.grid(row=2, column=0, sticky="ew", pady=(PAD, 0))
        actions.columnconfigure(0, weight=1)
        flow = FlowFrame(actions, gap=6)
        flow.grid(row=0, column=0, sticky="ew")
        self.btn_convert = ttk.Button(flow, text="변환하기 (Convert)", command=self.do_single)
        flow.add(self.btn_convert)
        flow.add(ttk.Button(flow, text="결과 복사", command=self.copy_preview))
        flow.add(ttk.Button(flow, text="다른 이름으로 저장…", command=self.save_preview))
        flow.add(ttk.Button(flow, text="출력 폴더 열기", command=lambda: self.open_folder(self.output_dir.get())))
        self._single_flow = flow

        prev = ttk.LabelFrame(parent, text="미리보기 (Markdown)", padding=4)
        prev.grid(row=3, column=0, sticky="nsew", pady=(PAD, 0))
        prev.rowconfigure(0, weight=1)
        prev.columnconfigure(0, weight=1)
        self.preview = tk.Text(prev, wrap="none", font=MONO, undo=False, height=5)
        self.preview.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(prev, orient="vertical", command=self.preview.yview)
        ysb.grid(row=0, column=1, sticky="ns")
        xsb = ttk.Scrollbar(prev, orient="horizontal", command=self.preview.xview)
        xsb.grid(row=1, column=0, sticky="ew")
        self.preview.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)

    def _build_output_controls(self, parent, single: bool):
        parent.columnconfigure(3, weight=1)

        ttk.Radiobutton(
            parent, text="원본과 같은 폴더", value="same", variable=self.output_mode,
            command=self.refresh_preview_cmd,
        ).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(
            parent, text="지정 폴더", value="folder", variable=self.output_mode,
            command=self.refresh_preview_cmd,
        ).grid(row=0, column=1, sticky="w", padx=(12, 6))

        entry = ttk.Entry(parent, textvariable=self.output_dir)
        entry.grid(row=0, column=2, columnspan=2, sticky="ew", padx=(0, 6))
        ttk.Button(parent, text="선택…", command=self.pick_output_dir).grid(row=0, column=4)

        ttk.Label(parent, text="충돌 시:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        cf = ttk.Frame(parent)
        cf.grid(row=1, column=1, columnspan=4, sticky="w", pady=(6, 0))
        for text, value in (("건너뛰기", "skip"), ("덮어쓰기", "overwrite"), ("이름 자동 변경", "rename")):
            ttk.Radiobutton(cf, text=text, value=value, variable=self.conflict_mode).pack(side="left", padx=(0, 12))

    # ---------------------------------------------------------- ② 폴더 일괄
    def _build_batch(self, parent):
        parent.columnconfigure(0, weight=1)
        # 창을 줄여도 [시작]/[취소] 줄이 사라지지 않도록 위쪽 설정만 스크롤한다.
        parent.rowconfigure(0, weight=1)
        parent.rowconfigure(2, weight=0)

        upper_scroll = ScrollFrame(parent, horizontal=True)
        upper_scroll.grid(row=0, column=0, sticky="nsew")
        upper = upper_scroll.inner
        upper.columnconfigure(0, weight=1)
        self.batch_scroll = upper_scroll

        folder = ttk.LabelFrame(upper, text="대상 폴더", padding=PAD)
        folder.grid(row=0, column=0, sticky="ew")
        folder.columnconfigure(0, weight=1)
        ttk.Entry(folder, textvariable=self.folder_path).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(folder, text="폴더 선택…", command=self.pick_folder).grid(row=0, column=1)
        ttk.Button(folder, text="대상 미리보기", command=self.preview_batch_list).grid(row=0, column=2, padx=(6, 0))
        ttk.Checkbutton(
            folder, text="하위 폴더 포함 (recursive)", variable=self.recursive,
            command=self.refresh_preview_cmd,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        opts = ttk.LabelFrame(upper, text="출력", padding=PAD)
        opts.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        opts.columnconfigure(0, weight=1)
        self._build_output_controls(opts, single=False)

        filt = ttk.LabelFrame(upper, text="형식 필터", padding=6)
        filt.grid(row=2, column=0, sticky="ew", pady=(PAD, 0))
        filt.columnconfigure(0, weight=1)
        self.ext_container = ttk.Frame(filt)
        self.ext_container.grid(row=0, column=0, sticky="ew")
        self._build_ext_filters(self.ext_container)

        bar = ttk.Frame(filt)
        bar.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(bar, text="전체 선택", command=lambda: self.set_all_exts(True)).pack(side="left")
        ttk.Button(bar, text="전체 해제", command=lambda: self.set_all_exts(False)).pack(side="left", padx=(6, 0))
        self.ext_summary = ttk.Label(bar, text="", foreground="#555")
        self.ext_summary.pack(side="left", padx=(12, 0))
        self._update_ext_summary()

        # 실행 줄 — 항상 보이는 위치
        run = ttk.Frame(parent)
        run.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        run.columnconfigure(0, weight=1)

        flow = FlowFrame(run, gap=6)
        flow.grid(row=0, column=0, sticky="ew")
        self.btn_start = ttk.Button(flow, text="일괄 변환 시작 (Start)", command=self.do_batch)
        flow.add(self.btn_start)
        self.btn_cancel = ttk.Button(flow, text="취소 (Cancel)", command=self.cancel_batch, state="disabled")
        flow.add(self.btn_cancel)
        flow.add(ttk.Button(flow, text="출력 폴더 열기", command=lambda: self.open_folder(self.output_dir.get())))
        self.progress = ttk.Progressbar(flow, mode="determinate", length=180)
        flow.add(self.progress)
        self._run_flow = flow

        ttk.Label(run, textvariable=self.status, anchor="w").grid(row=1, column=0, sticky="ew", pady=(4, 0))

        logframe = ttk.LabelFrame(parent, text="로그", padding=4)
        logframe.grid(row=2, column=0, sticky="nsew", pady=(PAD, 0))
        parent.rowconfigure(2, weight=1, minsize=64)
        logframe.rowconfigure(0, weight=1)
        logframe.columnconfigure(0, weight=1)
        self.log = tk.Text(logframe, wrap="word", font=MONO, height=4)
        self.log.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(logframe, orient="vertical", command=self.log.yview)
        ysb.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=ysb.set)
        self._log("준비되었습니다. 폴더를 선택하고 [일괄 변환 시작]을 누르세요.")
        # 창 크기가 바뀌면 스크롤 영역이 내용에 맞춰 다시 계산되도록 한다.
        self.bind("<Configure>", self._relayout_batch, add="+")

    def _build_ext_filters(self, parent):
        self._ext_parent = parent
        self._ext_boxes = []
        for idx, (name, desc, exts) in enumerate(formats.GROUPS):
            box = ttk.LabelFrame(parent, text=name, padding=6)
            ttk.Label(box, text=desc, foreground="#666", wraplength=200).pack(anchor="w")
            for ext in exts:
                ttk.Checkbutton(
                    box, text=ext, variable=self.ext_vars[ext],
                    command=self._update_ext_summary,
                ).pack(anchor="w")
            self._ext_boxes.append(box)
        self._ext_cols = 0
        self._reflow_ext_filters()
        parent.bind("<Configure>", lambda _e: self._reflow_ext_filters(), add="+")

    def _reflow_ext_filters(self):
        """폭에 맞춰 형식 필터의 열 수를 바꾼다 (가로 스크롤이 필요 없도록)."""
        parent = getattr(self, "_ext_parent", None)
        if parent is None or not self._ext_boxes:
            return
        width = parent.winfo_width()
        if width <= 1:
            width = 700
        box_w = max(b.winfo_reqwidth() for b in self._ext_boxes)
        gap = 6
        cols = max(1, min(3, width // max(box_w + gap, 1)))
        # 실제로 들어가는지 한 번 더 확인하고 줄인다.
        while cols > 1 and cols * (box_w + gap) > width:
            cols -= 1
        if cols == self._ext_cols:
            return
        self._ext_cols = cols
        for i, box in enumerate(self._ext_boxes):
            box.grid(row=i // cols, column=i % cols, sticky="nsew", padx=(0, gap), pady=(0, 6))
        for c in range(3):
            parent.columnconfigure(c, weight=1 if c < cols else 0)

    def _update_ext_summary(self):
        if not hasattr(self, "ext_summary"):
            return
        chosen = [e for e, v in self.ext_vars.items() if v.get()]
        if not chosen:
            self.ext_summary.configure(text="선택된 형식 없음 — 시작할 수 없습니다", foreground="#b00020")
        elif len(chosen) == len(formats.ALL_EXTENSIONS):
            self.ext_summary.configure(text=f"전체 {len(chosen)}개 형식", foreground="#555")
        else:
            self.ext_summary.configure(text=f"{len(chosen)}개 형식 선택됨", foreground="#555")

    def set_all_exts(self, value: bool):
        for var in self.ext_vars.values():
            var.set(value)
        self._update_ext_summary()

    def _relayout_batch(self, _event=None):
        """창 크기 변경 시 flow 줄바꿈을 갱신한다."""
        for name in ("_single_flow", "_run_flow", "_stream_flow", "_deleg_flow"):
            flow = getattr(self, name, None)
            if flow is not None:
                flow.relayout()

    # -------------------------------------------------------------- ③ 고급
    def _build_advanced(self, parent):
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        scroll = ScrollFrame(parent, horizontal=True)
        scroll.grid(row=0, column=0, sticky="nsew")
        body = scroll.inner
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=0)

        row = 0

        # --- 힌트
        hints = ttk.LabelFrame(body, text="파일 힌트 (CLI 의 -x / -m / -c)", padding=PAD)
        hints.grid(row=row, column=0, sticky="ew", pady=(0, PAD))
        hints.columnconfigure(1, weight=1)
        ttk.Label(hints, text="확장자 (-x)").grid(row=0, column=0, sticky="w")
        ttk.Entry(hints, textvariable=self.hint_ext, width=14).grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(hints, text="예: .pdf  ·  확장자가 없거나 잘못된 파일에만 사용", foreground="#666", wraplength=520).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=(0, 0))
        ttk.Label(hints, text="MIME (-m)").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(hints, textvariable=self.hint_mime, width=28).grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
        ttk.Label(hints, text="예: application/pdf", foreground="#666", wraplength=520).grid(
            row=3, column=0, columnspan=2, sticky="w")
        ttk.Label(hints, text="문자셋 (-c)").grid(row=4, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(hints, textvariable=self.hint_charset, width=14).grid(row=4, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
        ttk.Label(hints, text="예: utf-8, cp949", foreground="#666", wraplength=520).grid(
            row=5, column=0, columnspan=2, sticky="w")
        row += 1

        # --- 오프라인 옵션
        off = ttk.LabelFrame(body, text="오프라인 옵션", padding=PAD)
        off.grid(row=row, column=0, sticky="ew", pady=(0, PAD))
        off.columnconfigure(1, weight=1)
        ttk.Checkbutton(
            off, text="data URI 유지 (--keep-data-uris) — 기본은 base64 이미지 잘라냄",
            variable=self.keep_data_uris,
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(
            off, text="3rd-party 플러그인 사용 (-p / --use-plugins)",
            variable=self.use_plugins,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Button(off, text="설치된 플러그인 보기 (--list-plugins)", command=self.show_plugins).grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Label(off, text="exiftool 경로 (이미지·오디오 메타데이터)").grid(row=3, column=0, sticky="w", pady=(8, 0))
        ex = ttk.Frame(off)
        ex.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(8, 0))
        ex.columnconfigure(0, weight=1)
        ttk.Entry(ex, textvariable=self.exiftool_path).grid(row=0, column=0, sticky="ew")
        ttk.Button(ex, text="찾기…", command=self.pick_exiftool).grid(row=0, column=1, padx=(6, 0))
        row += 1

        # --- 온라인
        online = ttk.LabelFrame(body, text="온라인 기능 (기본 꺼짐 · 네트워크 사용)", padding=PAD)
        online.grid(row=row, column=0, sticky="ew", pady=(0, PAD))
        online.columnconfigure(1, weight=1)
        ttk.Label(
            online,
            text="아래 항목을 채우면 해당 파일은 Azure/LLM 으로 전송됩니다. 비워 두면 완전 오프라인으로 동작합니다.",
            foreground="#b00020",
            wraplength=520,
            justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w")

        # 라벨이 길어 가로로 밀리지 않도록 라벨/입력을 2단으로 쌓는다.
        seq = [
            ("Document Intelligence (-d, -e)", self.docintel_endpoint, False, None),
            ("API 키 (비우면 DefaultAzureCredential)", self.docintel_key, True, None),
            ("라우팅 형식 (docintel_file_types)", self.docintel_types, False, None),
        ]
        r = 1
        for label, var, secret, _ in seq:
            ttk.Label(online, text=label, wraplength=520).grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Entry(online, textvariable=var, show="•" if secret else "").grid(
                row=r + 1, column=0, columnspan=3, sticky="ew", pady=(2, 0))
            r += 2

        ttk.Separator(online, orient="horizontal").grid(row=r, column=0, columnspan=3, sticky="ew", pady=PAD)
        r += 1
        seq2 = [
            ("Content Understanding (--use-cu)", self.cu_endpoint, False),
            ("API 키", self.cu_key, True),
            ("--cu-analyzer", self.cu_analyzer, False),
            ("--cu-file-types", self.cu_types, False),
        ]
        for label, var, secret in seq2:
            ttk.Label(online, text=label).grid(row=r, column=0, sticky="w", pady=(6, 0))
            ttk.Entry(online, textvariable=var, show="•" if secret else "").grid(
                row=r + 1, column=0, columnspan=3, sticky="ew", pady=(2, 0))
            r += 2

        ttk.Separator(online, orient="horizontal").grid(row=r, column=0, columnspan=3, sticky="ew", pady=PAD)
        r += 1
        ttk.Label(online, text="이미지 캡션 LLM (OpenAI 호환) — 모델명").grid(row=r, column=0, sticky="w")
        ttk.Entry(online, textvariable=self.llm_model).grid(row=r + 1, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        r += 2
        ttk.Label(online, text="API 키 / base URL").grid(row=r, column=0, sticky="w", pady=(6, 0))
        llm_row = ttk.Frame(online)
        llm_row.grid(row=r + 1, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        llm_row.columnconfigure(1, weight=1)
        ttk.Entry(llm_row, textvariable=self.llm_key, show="•", width=22).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Entry(llm_row, textvariable=self.llm_base).grid(row=0, column=1, sticky="ew")
        r += 2
        ttk.Label(online, text="프롬프트").grid(row=r, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(online, textvariable=self.llm_prompt).grid(row=r + 1, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        r += 2
        ttk.Label(online, text="키·엔드포인트는 저장되지 않습니다.", foreground="#666").grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(8, 0))
        row += 1

        # --- 스트림 (stdin 대체)
        stream = ttk.LabelFrame(body, text="스트림 변환 (CLI 의 stdin 대체)", padding=PAD)
        stream.grid(row=row, column=0, sticky="ew", pady=(0, PAD))
        stream.columnconfigure(0, weight=1)
        ttk.Label(
            stream,
            text="파일 없이 텍스트/바이너리를 붙여넣어 변환합니다. `cat x.html | markitdown -x .html` 과 동일합니다.",
            foreground="#666",
            wraplength=520,
            justify="left",
        ).grid(row=0, column=0, sticky="w")
        self.stream_text = tk.Text(stream, height=6, font=MONO, wrap="word")
        self.stream_text.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        srow = FlowFrame(stream, gap=6)
        srow.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        for lbl, var, width in (("-x", self.hint_ext, 10), ("-m", self.hint_mime, 22), ("-c", self.hint_charset, 10)):
            srow.add(ttk.Label(srow, text=lbl))
            srow.add(ttk.Entry(srow, textvariable=var, width=width))
        srow.add(ttk.Button(srow, text="스트림 변환", command=self.do_stream))
        srow.add(ttk.Button(srow, text="파일에서 불러오기…", command=self.load_stream_from_file))
        self._stream_flow = srow
        row += 1

        # --- 외부 도구 위임
        deleg = ttk.LabelFrame(body, text="구형 오피스 문서 (.doc/.rtf/.odt) 처리", padding=PAD)
        deleg.grid(row=row, column=0, sticky="ew")
        deleg.columnconfigure(0, weight=1)
        ttk.Label(
            deleg,
            text="markitdown 은 이 형식을 지원하지 않습니다. LibreOffice(soffice) 또는 pandoc 이 설치되어 있으면 변환을 위임합니다.",
            foreground="#666",
            wraplength=520,
            justify="left",
        ).grid(row=0, column=0, sticky="w")
        drow = FlowFrame(deleg, gap=8)
        drow.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        drow.add(ttk.Button(drow, text="위임 변환…", command=self.do_delegate))
        self.deleg_status = ttk.Label(drow, text=self._delegate_status_text(), foreground="#555", wraplength=520)
        drow.add(self.deleg_status)
        self._deleg_flow = drow

    def _delegate_status_text(self) -> str:
        import shutil

        found = [n for n in ("soffice", "pandoc") if shutil.which(n)]
        return "사용 가능: " + ", ".join(found) if found else "soffice/pandoc 없음 — 설치 후 사용 가능"

    # ------------------------------------------------------------ ④ 환경
    def _build_env(self, parent):
        parent.rowconfigure(1, weight=1)
        parent.columnconfigure(0, weight=1)

        bar = ttk.Frame(parent)
        bar.grid(row=0, column=0, sticky="ew")
        ttk.Button(bar, text="다시 점검", command=self.refresh_env).pack(side="left")
        ttk.Button(bar, text="결과 복사", command=self.copy_env).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="로그 파일 열기", command=lambda: self.open_path(str(settings.log_path()))).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="설정 파일 위치", command=lambda: self.open_folder(str(settings.app_dir()))).pack(side="left", padx=(6, 0))

        frame = ttk.LabelFrame(parent, text="점검 결과", padding=4)
        frame.grid(row=1, column=0, sticky="nsew", pady=(PAD, 0))
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.env_text = tk.Text(frame, wrap="word", font=MONO)
        self.env_text.grid(row=0, column=0, sticky="nsew")
        ysb = ttk.Scrollbar(frame, orient="vertical", command=self.env_text.yview)
        ysb.grid(row=0, column=1, sticky="ns")
        self.env_text.configure(yscrollcommand=ysb.set)
        self.refresh_env()

    def refresh_env(self):
        lines = [f"{APP_NAME} {__version__}", ""] + diagnostics.summary_lines()
        self.env_text.delete("1.0", "end")
        self.env_text.insert("1.0", "\n".join(lines))

    def copy_env(self):
        self.clipboard_clear()
        self.clipboard_append(self.env_text.get("1.0", "end").strip())
        self.status.set("환경 점검 결과를 복사했습니다.")

    # --------------------------------------------------------------- footer
    def _build_footer(self, root):
        footer = ttk.LabelFrame(root, text="실행될 markitdown 명령 (CLI 미리보기)", padding=6)
        footer.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        footer.columnconfigure(0, weight=1)

        self.cmd_var = tk.StringVar()
        lbl = ttk.Entry(footer, textvariable=self.cmd_var, state="readonly", font=MONO)
        lbl.grid(row=0, column=0, sticky="ew")
        ttk.Button(footer, text="복사", command=self.copy_cmd).grid(row=0, column=1, padx=(6, 0))
        self.refresh_preview_cmd()

    def copy_cmd(self):
        self.clipboard_clear()
        self.clipboard_append(self.cmd_var.get())
        self.status.set("명령을 복사했습니다.")

    # ------------------------------------------------------------ options
    def options(self) -> engine.ConvertOptions:
        return engine.ConvertOptions(
            extension=self.hint_ext.get(),
            mime=self.hint_mime.get(),
            charset=self.hint_charset.get(),
            keep_data_uris=self.keep_data_uris.get(),
            use_plugins=self.use_plugins.get(),
            exiftool_path=self.exiftool_path.get(),
            audio_language=self.audio_language.get(),
            docintel_endpoint=self.docintel_endpoint.get(),
            docintel_key=self.docintel_key.get(),
            docintel_types=[t.strip() for t in self.docintel_types.get().split(",") if t.strip()],
            cu_endpoint=self.cu_endpoint.get(),
            cu_key=self.cu_key.get(),
            cu_analyzer=self.cu_analyzer.get(),
            cu_types=[t.strip() for t in self.cu_types.get().split(",") if t.strip()],
            llm_model=self.llm_model.get(),
            llm_api_key=self.llm_key.get(),
            llm_base_url=self.llm_base.get(),
            llm_prompt=self.llm_prompt.get(),
        )

    def refresh_preview_cmd(self):
        src = self.single_path.get().strip() or None
        target = None
        if src:
            target = engine.resolve_output(
                src, self.output_mode.get(), self.output_dir.get(), None, self.conflict_mode.get()
            )
        self.cmd_var.set(self.options().cli_preview(src, target))

    def timeout_seconds(self) -> float:
        try:
            return max(5.0, float(self.timeout_var.get()))
        except ValueError:
            return 300.0

    # ------------------------------------------------------------- pickers
    def pick_single(self):
        path = filedialog.askopenfilename(
            title="변환할 파일 선택",
            initialdir=self.cfg.get("last_input_dir") or os.getcwd(),
            filetypes=formats.filetypes_for_dialog(),
        )
        if path:
            self.single_path.set(path)
            self.cfg["last_input_dir"] = os.path.dirname(path)
            self.refresh_preview_cmd()

    def pick_single_from_folder(self):
        folder = filedialog.askdirectory(title="폴더 선택")
        if not folder:
            return
        files = engine.collect_files(folder, ["*"], False)
        if not files:
            messagebox.showinfo(APP_NAME, "폴더에 파일이 없습니다.")
            return
        self._choose_from_list(folder, files)

    def _choose_from_list(self, folder, files):
        win = tk.Toplevel(self)
        win.title(f"파일 선택 — {folder}")
        win.geometry("720x420")
        win.transient(self)
        win.grab_set()
        frame = ttk.Frame(win, padding=PAD)
        frame.pack(fill="both", expand=True)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        lb = tk.Listbox(frame, font=MONO)
        lb.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(frame, orient="vertical", command=lb.yview)
        sb.grid(row=0, column=1, sticky="ns")
        lb.configure(yscrollcommand=sb.set)
        for path in files:
            lb.insert("end", os.path.basename(path))

        def choose():
            sel = lb.curselection()
            if not sel:
                return
            pick = files[sel[0]]
            self.single_path.set(pick)
            self.refresh_preview_cmd()
            win.destroy()

        lb.bind("<Double-Button-1>", lambda _e: choose())
        ttk.Button(frame, text="선택", command=choose).grid(row=1, column=0, pady=(8, 0), sticky="e")

    def pick_output_dir(self):
        folder = filedialog.askdirectory(
            title="출력 폴더 선택",
            initialdir=self.output_dir.get() or self.cfg.get("last_output_dir") or os.getcwd(),
        )
        if folder:
            self.output_dir.set(folder)
            self.cfg["last_output_dir"] = folder
            self.output_mode.set("folder")
            self.refresh_preview_cmd()

    def pick_folder(self):
        folder = filedialog.askdirectory(
            title="일괄 변환할 폴더", initialdir=self.cfg.get("last_input_dir") or os.getcwd()
        )
        if folder:
            self.folder_path.set(folder)
            self.cfg["last_input_dir"] = folder

    def pick_exiftool(self):
        path = filedialog.askopenfilename(title="exiftool 실행 파일", filetypes=[("실행 파일", "*.exe"), ("모든 파일", "*.*")])
        if path:
            self.exiftool_path.set(path)

    # -------------------------------------------------------------- actions
    def open_folder(self, path: str):
        if not path or not os.path.isdir(path):
            messagebox.showinfo(APP_NAME, "폴더를 먼저 선택하세요.")
            return
        self.open_path(path)

    def open_path(self, path: str):
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"열 수 없습니다: {exc}")

    def copy_preview(self):
        text = self.preview.get("1.0", "end").strip()
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set("미리보기를 복사했습니다.")

    def save_preview(self):
        text = self.preview.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo(APP_NAME, "먼저 변환하세요.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".md", filetypes=[("Markdown", "*.md")])
        if path:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text + "\n")
            self.status.set(f"저장했습니다: {path}")

    def show_plugins(self):
        found = diagnostics.plugins()
        if not found:
            messagebox.showinfo(
                APP_NAME,
                "설치된 3rd-party 플러그인이 없습니다.\n\n"
                "markitdown.plugin 엔트리포인트를 제공하는 패키지를 설치하면\n"
                "이 목록에 나타나고, [플러그인 사용] 체크 시 활성화됩니다.",
            )
            return
        lines = [f"{name}\n    {value}" for name, value in found]
        messagebox.showinfo("설치된 플러그인", "\n\n".join(lines))

    # --------------------------------------------------------- single file
    def do_single(self):
        src = self.single_path.get().strip()
        if not src:
            messagebox.showinfo(APP_NAME, "변환할 파일을 선택하세요.")
            return
        if not os.path.isfile(src):
            messagebox.showerror(APP_NAME, "파일을 찾을 수 없습니다.")
            return

        ext = formats.ext_of(src)
        if ext in formats.KNOWN_UNSUPPORTED:
            if not messagebox.askyesno(APP_NAME, formats.KNOWN_UNSUPPORTED[ext] + "\n\n그래도 시도할까요?"):
                return

        target = engine.resolve_output(
            src, self.output_mode.get(), self.output_dir.get(), None, self.conflict_mode.get()
        )
        if self.conflict_mode.get() == "skip" and os.path.exists(target):
            skip = messagebox.askyesno(
                APP_NAME, f"이미 존재합니다:\n{target}\n\n건너뛸까요? [아니오]를 누르면 덮어씁니다."
            )
            if skip:
                self.status.set("건너뛰었습니다 (이미 존재).")
                self.preview.delete("1.0", "end")
                self.preview.insert("1.0", f"[건너뜀] 이미 존재: {target}")
                return

        self.btn_convert.configure(state="disabled")
        self.status.set("변환 중…")
        opts = self.options()
        timeout = self.timeout_seconds()

        def work():
            result = engine.convert_one(src, target, opts, timeout=timeout, return_markdown=True)
            self.queue.put(("single", result))

        threading.Thread(target=work, daemon=True).start()

    # --------------------------------------------------------------- stream
    def load_stream_from_file(self):
        path = filedialog.askopenfilename(
            title="스트림으로 읽을 파일", filetypes=formats.filetypes_for_dialog()
        )
        if not path:
            return
        self.single_path.set(path)
        ext = formats.ext_of(path)
        if ext and not self.hint_ext.get().strip():
            self.hint_ext.set(ext)
        self.refresh_preview_cmd()
        self.status.set(f"힌트를 {ext} 로 설정했습니다. [스트림 변환]은 붙여넣은 내용을 사용합니다.")

    def do_stream(self):
        text = self.stream_text.get("1.0", "end-1c")
        if not text.strip():
            messagebox.showinfo(APP_NAME, "변환할 내용을 붙여넣으세요.")
            return
        opts = self.options()
        data = text.encode("utf-8")
        self.status.set("스트림 변환 중…")

        def work():
            result = engine.convert_stream(data, opts, timeout=self.timeout_seconds())
            self.queue.put(("stream", result))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- delegate
    def do_delegate(self):
        import shutil
        import subprocess

        src = self.single_path.get().strip() or filedialog.askopenfilename(title="변환할 문서")
        if not src:
            return
        out = engine.resolve_output(
            src, self.output_mode.get(), self.output_dir.get(), None, "rename"
        )
        tmp_docx = os.path.join(os.path.dirname(out), os.path.basename(out) + ".tmp.docx")

        soffice = shutil.which("soffice")
        pandoc = shutil.which("pandoc")
        try:
            if soffice:
                subprocess.run([soffice, "--headless", "--convert-to", "docx", "--outdir",
                                os.path.dirname(tmp_docx), src], check=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                produced = os.path.join(
                    os.path.dirname(tmp_docx),
                    os.path.splitext(os.path.basename(src))[0] + ".docx",
                )
                if os.path.exists(produced):
                    os.replace(produced, tmp_docx)
            elif pandoc:
                subprocess.run([pandoc, src, "-o", tmp_docx], check=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                messagebox.showerror(
                    APP_NAME,
                    "soffice(LibreOffice) 또는 pandoc 이 필요합니다.\n"
                    "설치 후 다시 시도하세요.",
                )
                return

            self.single_path.set(tmp_docx)
            self.status.set("중간 변환 완료 — markitdown 으로 변환합니다.")
            self.do_single()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"위임 변환 실패: {exc}")

    # ---------------------------------------------------------------- batch
    def preview_batch_list(self):
        folder = self.folder_path.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showinfo(APP_NAME, "폴더를 선택하세요.")
            return
        exts = [e for e, v in self.ext_vars.items() if v.get()]
        if not exts:
            messagebox.showinfo(APP_NAME, "형식을 하나 이상 선택하세요.")
            return
        files = engine.collect_files(folder, exts, self.recursive.get())
        if not files:
            messagebox.showinfo(APP_NAME, "조건에 맞는 파일이 없습니다.")
            return
        self._choose_from_list(folder, files)

    def do_batch(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        folder = self.folder_path.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showinfo(APP_NAME, "폴더를 선택하세요.")
            return
        if self.output_mode.get() == "folder" and not self.output_dir.get().strip():
            messagebox.showinfo(APP_NAME, "출력 폴더를 지정하세요.")
            return

        exts = [e for e, v in self.ext_vars.items() if v.get()]
        if not exts:
            messagebox.showinfo(APP_NAME, "형식을 하나 이상 선택하세요.")
            return

        files = engine.collect_files(folder, exts, self.recursive.get())
        if not files:
            messagebox.showinfo(APP_NAME, "조건에 맞는 파일이 없습니다.")
            return

        plan = engine.plan_batch(
            files, self.output_mode.get(), self.output_dir.get(), folder, self.conflict_mode.get()
        )

        self.cancel_event.clear()
        self.batch_total = len(plan)
        self.batch_done = 0
        self.batch_failed = []
        self.batch_skipped = 0
        self.batch_empty = 0
        self.batch_started = __import__("time").monotonic()
        self.progress.configure(maximum=max(1, len(plan)), value=0)
        self.btn_start.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self._log("")
        self._log(f"=== 일괄 변환 시작: {len(plan)}개 파일 / {folder} ===")

        opts = self.options()
        timeout = self.timeout_seconds()
        out_mode = self.output_mode.get()
        out_dir = self.output_dir.get().strip()

        def work():
            for index, (src, target, action) in enumerate(plan, start=1):
                if self.cancel_event.is_set():
                    break
                if action == "skip":
                    self.batch_skipped += 1
                    self.queue.put(("progress", (index, src, "skip", "")))
                    continue
                self.current_file = src
                result = engine.convert_one(
                    src, target, opts, timeout=timeout, cancel_check=self.cancel_event.is_set
                )
                state = "ok" if result.ok else "fail"
                error = result.error
                if result.ok:
                    empty = False
                    try:
                        if result.output and os.path.exists(result.output):
                            empty = os.path.getsize(result.output) == 0
                    except OSError:
                        pass
                    if empty:
                        state = "empty"
                        error = "결과가 비어 있습니다 (OCR/메타데이터 부재 가능)"
                self.queue.put(("progress", (index, src, state, error)))
            self.queue.put(("batch_done", None))

        self.worker_thread = threading.Thread(target=work, daemon=True)
        self.worker_thread.start()

    def cancel_batch(self):
        self.cancel_event.set()
        self.status.set("취소 중… (현재 파일이 끝나면 중단)")
        self._log("취소 요청됨 — 현재 파일 완료 후 중단합니다.")

    def _finish_batch(self):
        import time

        elapsed = time.monotonic() - self.batch_started
        self.btn_start.configure(state="normal")
        self.btn_cancel.configure(state="disabled")
        ok = self.batch_done - len(self.batch_failed) - self.batch_skipped - self.batch_empty
        parts = f"성공 {ok} · 실패 {len(self.batch_failed)} · 건너뜀 {self.batch_skipped}"
        if self.batch_empty:
            parts += f" · 빈 결과 {self.batch_empty}"
        self.status.set(f"완료: {parts}")
        self._log(f"=== 완료: {parts} · {elapsed:.1f}초 ===")
        if self.batch_empty:
            self._log("! 빈 결과는 실패가 아니지만 내용이 없습니다. OCR/메타데이터 옵션을 확인하세요.")
        if self.batch_failed:
            self._write_failed_report()
        self._save_log()

    def _write_failed_report(self):
        base = self.output_dir.get().strip() or self.folder_path.get().strip() or os.getcwd()
        path = os.path.join(base, ".mdstudio-failed.txt")
        try:
            with open(path, "w", encoding="utf-8") as fh:
                for src, err in self.batch_failed:
                    fh.write(f"{src}\t{err}\n")
            self._log(f"실패 목록 저장: {path}")
        except OSError as exc:
            self._log(f"실패 목록 저장 실패: {exc}")

    def _save_log(self):
        try:
            path = settings.log_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.log.get("1.0", "end"), encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------------ pump
    def _pump(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "single":
                    self._on_single(payload)
                elif kind == "stream":
                    self._on_stream(payload)
                elif kind == "progress":
                    self._on_progress(payload)
                elif kind == "batch_done":
                    self._finish_batch()
        except queue.Empty:
            pass
        self.after(80, self._pump)

    def _empty_hint(self, source: str) -> str:
        """결과가 비었을 때 형식별로 원인을 알려준다."""
        ext = formats.ext_of(source)
        if ext == ".pdf":
            return (
                "[경고] 텍스트가 추출되지 않았습니다.\n"
                "markitdown 은 OCR 을 하지 않습니다. 스캔본(이미지) PDF 라면\n"
                "먼저 OCR 을 거치거나 Azure Document Intelligence(-d)를 사용하세요.\n"
                "PDF 에 비밀번호가 걸려 있어도 결과가 비어 나옵니다.\n"
            )
        if ext in (".jpg", ".jpeg", ".png"):
            if self.exiftool_path.get().strip():
                return (
                    "[경고] 메타데이터를 읽지 못했습니다.\n"
                    "exiftool 경로가 올바른지 확인하세요. 이미지 설명(캡션)은\n"
                    "온라인 LLM 옵션을 켜야 생성됩니다.\n"
                )
            return (
                "[경고] 결과가 비어 있습니다.\n"
                "이미지는 (1) exiftool 이 있어야 메타데이터를,\n"
                "(2) LLM 캡션 옵션을 켜야 설명을 추출합니다.\n"
                "현재는 둘 다 없어 빈 결과가 나옵니다.\n"
            )
        if ext in (".wav", ".mp3", ".m4a", ".mp4"):
            return (
                "[경고] 결과가 비어 있습니다.\n"
                "오디오는 exiftool(태그) + SpeechRecognition(음성인식)이 필요합니다.\n"
                "음성인식은 엔진에 따라 네트워크를 사용합니다.\n"
            )
        return "[경고] 결과가 비어 있습니다. 파일이 손상되었거나 지원되지 않는 내부 구조일 수 있습니다.\n"

    def _on_single(self, result: engine.JobResult):
        self.btn_convert.configure(state="normal")
        if result.ok:
            self.status.set(f"변환 완료 ({result.duration:.1f}초) → {result.output}")
            self._log(f"✓ {os.path.basename(result.source)} → {result.output} ({result.duration:.1f}s)")
            md = result.markdown or ""
            self.preview.delete("1.0", "end")
            self.preview.insert("1.0", md)
            if not md.strip():
                self.preview.insert("1.0", self._empty_hint(result.source) + "\n")
        else:
            self.status.set("변환 실패")
            self._log(f"✗ {os.path.basename(result.source)}: {result.error}")
            self.preview.delete("1.0", "end")
            self.preview.insert("1.0", f"[실패]\n{result.error}")
            messagebox.showerror(APP_NAME, result.error)

    def _on_stream(self, result: engine.JobResult):
        if result.ok:
            self.stream_text.delete("1.0", "end")
            self.stream_text.insert("1.0", result.markdown or "")
            self.status.set("스트림 변환 완료")
        else:
            self.status.set("스트림 변환 실패")
            messagebox.showerror(APP_NAME, result.error)

    def _on_progress(self, payload):
        index, src, state, err = payload
        self.batch_done += 1
        self.progress.configure(value=index)
        name = os.path.basename(src)
        if state == "ok":
            self._log(f"[{index}/{self.batch_total}] ✓ {name}")
            self.status.set(f"{index}/{self.batch_total} — {name}")
        elif state == "skip":
            self._log(f"[{index}/{self.batch_total}] - 건너뜀 {name} (이미 존재)")
        elif state == "empty":
            self.batch_empty += 1
            self._log(f"[{index}/{self.batch_total}] ! 비어 있음 {name}: {err}")
            self.status.set(f"{index}/{self.batch_total} — 빈 결과: {name}")
        else:
            self.batch_failed.append((src, err))
            self._log(f"[{index}/{self.batch_total}] ✗ {name}: {err}")
            self.status.set(f"{index}/{self.batch_total} — 실패: {name}")

    def _log(self, message: str):
        import time

        stamp = time.strftime("%H:%M:%S")
        self.log.insert("end", f"{stamp}  {message}\n")
        self.log.see("end")

    # ----------------------------------------------------------------- close
    def _collect_settings(self) -> dict:
        chosen = [e for e, v in self.ext_vars.items() if v.get()]
        if len(chosen) == len(formats.ALL_EXTENSIONS):
            ext_value = ["*"]
        else:
            ext_value = chosen
        return {
            "output_mode": self.output_mode.get(),
            "output_dir": self.output_dir.get(),
            "conflict_mode": self.conflict_mode.get(),
            "recursive": self.recursive.get(),
            "extensions": ext_value,
            "keep_data_uris": self.keep_data_uris.get(),
            "use_plugins": self.use_plugins.get(),
            "per_file_timeout": self._timeout_int(),
            "last_input_dir": self.cfg.get("last_input_dir", ""),
            "last_output_dir": self.cfg.get("last_output_dir", ""),
            "window_geometry": self.geometry(),
            "hint_extension": self.hint_ext.get(),
            "hint_mime": self.hint_mime.get(),
            "hint_charset": self.hint_charset.get(),
            "exiftool_path": self.exiftool_path.get(),
            "audio_language": self.audio_language.get(),
        }

    def _timeout_int(self) -> int:
        try:
            return int(float(self.timeout_var.get()))
        except ValueError:
            return 300

    def _on_close(self):
        if self.worker_thread and self.worker_thread.is_alive():
            if not messagebox.askyesno(APP_NAME, "변환이 진행 중입니다. 취소하고 종료할까요?"):
                return
            self.cancel_event.set()
        settings.save(self._collect_settings())
        self.destroy()


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
