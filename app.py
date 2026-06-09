"""Desktop UI for VICIdial list management with login and dashboard."""

import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from list_batch import (
    ListJob,
    build_list_jobs,
    collect_from_folder,
    collect_from_paths,
    description_from_filename,
    format_id_range,
    merge_file_lists,
    run_batch,
)
from vicidial_api import DEFAULT_BASE_URL, add_list, verify_credentials

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

SIDEBAR_WIDTH = 200
NAV_ACTIVE = ("#dbeafe", "#1e3a5f")
NAV_IDLE = "transparent"
ADD_FILES_FG = ("gray92", "gray20")
ADD_FILES_HOVER = ("gray85", "gray28")

class VicidialApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        self.title("VICIdial List Manager")
        self.geometry("480x420")
        self.minsize(420, 380)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.session: dict[str, str] | None = None
        self._current_view: ctk.CTkFrame | None = None

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_login()

    def _on_close(self) -> None:
        self.destroy()

    def _clear_view(self) -> None:
        if self._current_view is not None:
            self._current_view.destroy()
            self._current_view = None

    def show_login(self) -> None:
        self.session = None
        self._clear_view()
        self.geometry("480x420")
        self.minsize(420, 380)
        self.title("VICIdial List Manager — Sign In")

        self._current_view = LoginView(
            self,
            on_success=self.show_dashboard,
        )
        self._current_view.grid(row=0, column=0, sticky="nsew")

    def show_dashboard(self, session: dict[str, str]) -> None:
        self.session = session
        self._clear_view()
        self.geometry("960x780")
        self.minsize(860, 680)
        self.title("VICIdial List Manager — Dashboard")

        self._current_view = DashboardView(
            self,
            session=session,
            on_logout=self.show_login,
        )
        self._current_view.grid(row=0, column=0, sticky="nsew")


class LoginView(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTk,
        *,
        on_success: Callable[[dict[str, str]], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")

        self.on_success = on_success
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        card = ctk.CTkFrame(self)
        card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.88, relheight=0.82)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="VICIdial",
            font=ctk.CTkFont(size=28, weight="bold"),
        ).grid(row=0, column=0, padx=32, pady=(36, 4))

        ctk.CTkLabel(
            card,
            text="Sign in to manage calling lists",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray60"),
        ).grid(row=1, column=0, padx=32, pady=(0, 28))

        ctk.CTkLabel(card, text="Username", anchor="w").grid(
            row=2, column=0, padx=32, pady=(0, 4), sticky="w"
        )
        self.username_entry = ctk.CTkEntry(card, height=40, placeholder_text="API username")
        self.username_entry.grid(row=3, column=0, padx=32, pady=(0, 12), sticky="ew")

        ctk.CTkLabel(card, text="Password", anchor="w").grid(
            row=4, column=0, padx=32, pady=(0, 4), sticky="w"
        )
        self.password_entry = ctk.CTkEntry(
            card, height=40, show="•", placeholder_text="API password"
        )
        self.password_entry.grid(row=5, column=0, padx=32, pady=(0, 8), sticky="ew")
        self.password_entry.bind("<Return>", lambda _e: self._on_login())

        self.error_label = ctk.CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("#c0392b", "#e74c3c"),
            wraplength=320,
        )
        self.error_label.grid(row=6, column=0, padx=32, pady=(4, 8))

        self.login_btn = ctk.CTkButton(
            card,
            text="Sign In",
            height=42,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._on_login,
        )
        self.login_btn.grid(row=7, column=0, padx=32, pady=(8, 36), sticky="ew")

        self.username_entry.focus()

    def _set_error(self, message: str) -> None:
        self.error_label.configure(text=message)

    def _on_login(self) -> None:
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        if not username or not password:
            self._set_error("Please enter username and password.")
            return

        self._set_error("")
        self.login_btn.configure(state="disabled", text="Signing in...")

        def worker() -> None:
            ok, message = verify_credentials(
                base_url=DEFAULT_BASE_URL,
                user=username,
                password=password,
            )
            self.after(0, lambda: self._finish_login(ok, message, username, password))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_login(
        self,
        ok: bool,
        message: str,
        username: str,
        password: str,
    ) -> None:
        self.login_btn.configure(state="normal", text="Sign In")

        if not ok:
            self._set_error(message)
            return

        self.on_success(
            {
                "base_url": DEFAULT_BASE_URL,
                "user": username,
                "password": password,
            }
        )


class SingleListPanel(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkFrame, *, session: dict[str, str]) -> None:
        super().__init__(master, fg_color="transparent")

        self.session = session

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_form()
        self._build_actions()
        self._build_response_section()

    def _section_label(self, parent: ctk.CTkFrame, text: str, row: int) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).grid(row=row, column=0, padx=8, pady=(16, 8), sticky="ew")

    def _labeled_entry(
        self,
        parent: ctk.CTkFrame,
        label: str,
        row: int,
        *,
        default: str = "",
    ) -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, anchor="w").grid(
            row=row, column=0, padx=8, pady=(4, 0), sticky="w"
        )
        entry = ctk.CTkEntry(parent, height=36)
        entry.grid(row=row + 1, column=0, padx=8, pady=(2, 8), sticky="ew")
        if default:
            entry.insert(0, default)
        return entry

    def _build_form(self) -> None:
        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        form.grid_columnconfigure(0, weight=1)
        form.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(form)
        frame.grid(row=0, column=0, padx=8, pady=4, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(6, weight=1)

        self._section_label(frame, "Create New List", 0)

        self.list_id_entry = self._labeled_entry(frame, "List ID", 1, default="900001")
        self.list_name_entry = self._labeled_entry(
            frame, "List Name", 3, default="TEST_TIRE_SHOP_TX"
        )

        ctk.CTkLabel(frame, text="List Description", anchor="w").grid(
            row=5, column=0, padx=8, pady=(4, 0), sticky="w"
        )
        self.list_desc_entry = ctk.CTkTextbox(frame, height=120)
        self.list_desc_entry.grid(row=6, column=0, padx=8, pady=(2, 8), sticky="nsew")
        self.list_desc_entry.insert("1.0", "Test list created from desktop app")

        self.campaign_entry = self._labeled_entry(
            frame, "Campaign ID", 7, default="Xpertrix"
        )

        ctk.CTkLabel(frame, text="Active", anchor="w").grid(
            row=9, column=0, padx=8, pady=(4, 0), sticky="w"
        )
        self.active_var = tk.StringVar(value="Y")
        active_frame = ctk.CTkFrame(frame, fg_color="transparent")
        active_frame.grid(row=10, column=0, padx=8, pady=(2, 8), sticky="w")
        ctk.CTkRadioButton(
            active_frame, text="Yes", variable=self.active_var, value="Y"
        ).pack(side="left", padx=(0, 16))
        ctk.CTkRadioButton(
            active_frame, text="No", variable=self.active_var, value="N"
        ).pack(side="left")

    def _build_actions(self) -> None:
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=1, column=0, padx=16, pady=(0, 8), sticky="ew")
        actions.grid_columnconfigure(0, weight=1)

        self.submit_btn = ctk.CTkButton(
            actions,
            text="Add List",
            height=42,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._on_submit,
        )
        self.submit_btn.grid(row=0, column=0, sticky="ew")

    def _build_response_section(self) -> None:
        frame = ctk.CTkFrame(self)
        frame.grid(row=2, column=0, padx=16, pady=(8, 16), sticky="ew")
        frame.grid_columnconfigure(0, weight=1)

        header_row = ctk.CTkFrame(frame, fg_color="transparent")
        header_row.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")

        ctk.CTkLabel(
            header_row,
            text="Response",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        self.status_badge = ctk.CTkLabel(
            header_row,
            text="Ready",
            font=ctk.CTkFont(size=12),
            fg_color=("gray85", "gray25"),
            corner_radius=6,
            width=80,
            height=24,
        )
        self.status_badge.pack(side="right")

        self.response_box = ctk.CTkTextbox(frame, height=72, state="disabled")
        self.response_box.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")

    def _set_response(self, status_code: int | None, text: str, *, busy: bool = False) -> None:
        if busy:
            self.status_badge.configure(text="Working...", fg_color=("#f0ad4e", "#b8860b"))
        elif status_code is None:
            self.status_badge.configure(text="Error", fg_color=("#d9534f", "#a94442"))
        elif 200 <= status_code < 300:
            self.status_badge.configure(text=f"HTTP {status_code}", fg_color=("#5cb85c", "#3d8b3d"))
        else:
            self.status_badge.configure(text=f"HTTP {status_code}", fg_color=("#d9534f", "#a94442"))

        self.response_box.configure(state="normal")
        self.response_box.delete("1.0", "end")
        self.response_box.insert("1.0", text)
        self.response_box.configure(state="disabled")

    def _validate(self) -> dict[str, str] | None:
        fields = {
            "List ID": self.list_id_entry.get().strip(),
            "List Name": self.list_name_entry.get().strip(),
            "List Description": self.list_desc_entry.get("1.0", "end").strip(),
            "Campaign ID": self.campaign_entry.get().strip(),
        }

        missing = [label for label, value in fields.items() if not value]
        if missing:
            messagebox.showwarning(
                "Missing fields",
                "Please fill in:\n• " + "\n• ".join(missing),
            )
            return None

        return fields

    def _on_submit(self) -> None:
        data = self._validate()
        if data is None:
            return

        self.submit_btn.configure(state="disabled")
        self._set_response(None, "Sending request...", busy=True)

        def worker() -> None:
            try:
                status_code, body = add_list(
                    base_url=self.session["base_url"],
                    user=self.session["user"],
                    password=self.session["password"],
                    list_id=data["List ID"],
                    list_name=data["List Name"],
                    list_description=data["List Description"],
                    campaign_id=data["Campaign ID"],
                    active=self.active_var.get(),
                )
                self.after(0, lambda: self._finish_submit(status_code, body, None))
            except Exception as exc:
                self.after(0, lambda: self._finish_submit(None, str(exc), exc))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_submit(
        self,
        status_code: int | None,
        body: str,
        error: Exception | None,
    ) -> None:
        self.submit_btn.configure(state="normal")

        if error is not None:
            self._set_response(None, f"Request failed:\n{body}")
            messagebox.showerror("Request failed", body)
            return

        self._set_response(status_code, body)

        if status_code is not None and 200 <= status_code < 300:
            messagebox.showinfo("Success", "List added successfully.")
        else:
            messagebox.showerror(
                "API error",
                f"Server returned HTTP {status_code}.\n\n{body}",
            )


class MultipleListPanel(ctk.CTkFrame):
    LEFT_MIN_WIDTH = 400

    def __init__(self, master: ctk.CTkFrame, *, session: dict[str, str]) -> None:
        super().__init__(master, fg_color="transparent")

        self.session = session
        self._files: list[Path] = []

        self.grid_columnconfigure(0, weight=0, minsize=self.LEFT_MIN_WIDTH)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.left_panel = ctk.CTkFrame(self, fg_color="transparent", width=self.LEFT_MIN_WIDTH)
        self.left_panel.grid(row=0, column=0, padx=(8, 4), pady=8, sticky="nsew")
        self.left_panel.grid_columnconfigure(0, weight=1)

        self._build_form(self.left_panel)
        self._build_actions(self.left_panel)
        self._build_results(self.left_panel)
        self._build_preview()
        self._refresh_preview()

    def _section_label(self, parent: ctk.CTkFrame, text: str, row: int) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).grid(row=row, column=0, padx=8, pady=(12, 8), sticky="ew")

    def _labeled_entry(
        self,
        parent: ctk.CTkFrame,
        label: str,
        row: int,
        *,
        default: str = "",
    ) -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, anchor="w").grid(
            row=row, column=0, padx=8, pady=(4, 0), sticky="w"
        )
        entry = ctk.CTkEntry(parent, height=36)
        entry.grid(row=row + 1, column=0, padx=8, pady=(2, 8), sticky="ew")
        if default:
            entry.insert(0, default)
        entry.bind("<KeyRelease>", lambda _e: self._refresh_preview())
        return entry

    def _build_form(self, parent: ctk.CTkFrame) -> None:
        form = ctk.CTkFrame(parent, fg_color="transparent")
        form.grid(row=0, column=0, sticky="new")
        form.grid_columnconfigure(0, weight=1)

        self._section_label(form, "Create Multiple Lists", 0)

        fields = ctk.CTkFrame(form, fg_color="transparent")
        fields.grid(row=1, column=0, sticky="ew")
        fields.grid_columnconfigure((0, 1), weight=1)

        left = ctk.CTkFrame(fields, fg_color="transparent")
        left.grid(row=0, column=0, padx=(8, 4), sticky="nsew")
        left.grid_columnconfigure(0, weight=1)

        right = ctk.CTkFrame(fields, fg_color="transparent")
        right.grid(row=0, column=1, padx=(4, 8), sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        self.start_id_entry = self._labeled_entry(left, "Start List ID", 0, default="5001")
        self.list_name_entry = self._labeled_entry(left, "List Name (all lists)", 2, default="XSDR")

        self.campaign_entry = self._labeled_entry(
            right, "Campaign ID (all lists)", 0, default="Xpertrix"
        )

        ctk.CTkLabel(right, text="Active", anchor="w").grid(
            row=2, column=0, padx=8, pady=(4, 0), sticky="w"
        )
        self.active_var = tk.StringVar(value="Y")
        active_frame = ctk.CTkFrame(right, fg_color="transparent")
        active_frame.grid(row=3, column=0, padx=8, pady=(2, 8), sticky="w")
        ctk.CTkRadioButton(
            active_frame, text="Yes", variable=self.active_var, value="Y"
        ).pack(side="left", padx=(0, 16))
        ctk.CTkRadioButton(
            active_frame, text="No", variable=self.active_var, value="N"
        ).pack(side="left")

        pick_row = ctk.CTkFrame(form, fg_color="transparent")
        pick_row.grid(row=2, column=0, padx=8, pady=4, sticky="ew")
        pick_row.grid_columnconfigure(2, weight=1)

        ctk.CTkButton(
            pick_row,
            text="Select folder",
            width=120,
            command=self._pick_folder,
        ).grid(row=0, column=0, padx=(0, 8))

        ctk.CTkButton(
            pick_row,
            text="Select files…",
            width=120,
            command=self._pick_files,
        ).grid(row=0, column=1, padx=(0, 8))

        ctk.CTkButton(
            pick_row,
            text="Clear",
            width=70,
            fg_color="transparent",
            border_width=1,
            text_color=("gray20", "gray90"),
            command=self._clear_files,
        ).grid(row=0, column=2, padx=(0, 8), sticky="w")

        self.file_count_label = ctk.CTkLabel(
            pick_row,
            text="0 files selected",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray60"),
        )
        self.file_count_label.grid(row=0, column=3, sticky="e")

        self._build_add_files_zone(form)

        self.range_label = ctk.CTkLabel(
            form,
            text="Range: —",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        )
        self.range_label.grid(row=4, column=0, padx=16, pady=(0, 4), sticky="w")

    def _build_add_files_zone(self, form: ctk.CTkFrame) -> None:
        zone = ctk.CTkFrame(form, fg_color="transparent")
        zone.grid(row=3, column=0, padx=8, pady=(8, 4), sticky="ew")
        zone.grid_columnconfigure(0, weight=1)

        self.add_files_btn = ctk.CTkButton(
            zone,
            text="+ Add Excel files (.xlsx / .xlsm)",
            height=48,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=ADD_FILES_FG,
            hover_color=ADD_FILES_HOVER,
            text_color=("gray10", "gray90"),
            border_width=2,
            border_color=("gray70", "gray35"),
            command=self._pick_files,
        )
        self.add_files_btn.grid(row=0, column=0, sticky="ew")

        ctk.CTkLabel(
            zone,
            text="Select many files at once, or use Select folder above for all files in a folder.",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray60"),
        ).grid(row=1, column=0, pady=(6, 0), sticky="w")

    def _build_preview(self) -> None:
        frame = ctk.CTkFrame(self)
        frame.grid(row=0, column=1, padx=(4, 12), pady=8, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Preview",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        self.preview_count_label = ctk.CTkLabel(
            header,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray60"),
        )
        self.preview_count_label.grid(row=0, column=1, sticky="e")

        self.preview_box = ctk.CTkTextbox(
            frame,
            height=420,
            state="disabled",
            font=ctk.CTkFont(family="Consolas", size=12),
            wrap="none",
        )
        self.preview_box.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")

    def _build_actions(self, parent: ctk.CTkFrame) -> None:
        actions = ctk.CTkFrame(parent, fg_color="transparent")
        actions.grid(row=1, column=0, padx=8, pady=(8, 4), sticky="ew")
        actions.grid_columnconfigure(0, weight=1)

        self.create_btn = ctk.CTkButton(
            actions,
            text="Create Lists",
            height=42,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._on_create,
        )
        self.create_btn.grid(row=0, column=0, sticky="ew")

    def _build_results(self, parent: ctk.CTkFrame) -> None:
        frame = ctk.CTkFrame(parent)
        frame.grid(row=2, column=0, padx=8, pady=(4, 0), sticky="ew")
        frame.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")

        ctk.CTkLabel(
            header,
            text="Results",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        self.status_badge = ctk.CTkLabel(
            header,
            text="Ready",
            font=ctk.CTkFont(size=12),
            fg_color=("gray85", "gray25"),
            corner_radius=6,
            width=100,
            height=24,
        )
        self.status_badge.pack(side="right")

        self.results_box = ctk.CTkTextbox(frame, height=88, state="disabled")
        self.results_box.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")

    def _parse_start_id(self) -> int | None:
        raw = self.start_id_entry.get().strip()
        if not raw.isdigit():
            return None
        value = int(raw)
        if value < 1:
            return None
        return value

    def _add_files(self, found: list[Path]) -> None:
        if not found:
            messagebox.showwarning(
                "No Excel files",
                "No .xlsx or .xlsm files found.",
            )
            return

        self._files = merge_file_lists(self._files, found)
        self._refresh_preview()

    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select folder with .xlsx files")
        if not folder:
            return
        self._add_files(collect_from_folder(folder))

    def _pick_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Select .xlsx files",
            filetypes=[("Excel files", "*.xlsx *.xlsm"), ("All files", "*.*")],
        )
        if not paths:
            return
        self._add_files(collect_from_paths(paths))

    def _clear_files(self) -> None:
        self._files = []
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        count = len(self._files)
        self.file_count_label.configure(text=f"{count} file{'s' if count != 1 else ''} selected")

        start_id = self._parse_start_id()
        if start_id is not None and count > 0:
            self.range_label.configure(text=f"Range: {format_id_range(start_id, count)}")
        else:
            self.range_label.configure(text="Range: —")

        list_name = self.list_name_entry.get().strip() or "—"
        campaign = self.campaign_entry.get().strip() or "—"

        lines = [
            f"{'#':<4}{'List ID':<10}{'Description':<28}{'Name':<12}{'Campaign'}",
            "-" * 72,
        ]

        if start_id is not None:
            for index, path in enumerate(self._files):
                lines.append(
                    f"{index + 1:<4}{start_id + index:<10}"
                    f"{description_from_filename(path):<28}{list_name:<12}{campaign}"
                )
        elif self._files:
            for index, path in enumerate(self._files):
                lines.append(
                    f"{index + 1:<4}{'—':<10}"
                    f"{description_from_filename(path):<28}{list_name:<12}{campaign}"
                )
        else:
            lines.append("Select a folder or files to see the preview.")

        if count:
            self.preview_count_label.configure(
                text=f"{count} file{'s' if count != 1 else ''}"
            )
        else:
            self.preview_count_label.configure(text="")

        self.preview_box.configure(state="normal")
        self.preview_box.delete("1.0", "end")
        self.preview_box.insert("1.0", "\n".join(lines))
        self.preview_box.configure(state="disabled")

    def _set_results(self, text: str, *, badge: str, success_tone: bool | None = None) -> None:
        if success_tone is True:
            color = ("#5cb85c", "#3d8b3d")
        elif success_tone is False:
            color = ("#d9534f", "#a94442")
        elif badge == "Working...":
            color = ("#f0ad4e", "#b8860b")
        else:
            color = ("gray85", "gray25")

        self.status_badge.configure(text=badge, fg_color=color)
        self.results_box.configure(state="normal")
        self.results_box.delete("1.0", "end")
        self.results_box.insert("1.0", text)
        self.results_box.configure(state="disabled")

    def _validate(self) -> tuple[int, str, str, list[ListJob]] | None:
        start_id = self._parse_start_id()
        if start_id is None:
            messagebox.showwarning("Invalid Start List ID", "Enter a positive number (e.g. 5001).")
            return None

        list_name = self.list_name_entry.get().strip()
        campaign_id = self.campaign_entry.get().strip()

        if not list_name:
            messagebox.showwarning("Missing field", "Please enter a list name.")
            return None
        if not campaign_id:
            messagebox.showwarning("Missing field", "Please enter a campaign ID.")
            return None
        if not self._files:
            messagebox.showwarning(
                "No files",
                "Select a folder or one or more .xlsx files first.",
            )
            return None

        jobs = build_list_jobs(
            start_id=start_id,
            list_name=list_name,
            campaign_id=campaign_id,
            files=self._files,
            active=self.active_var.get(),
        )
        return start_id, list_name, campaign_id, jobs

    def _on_create(self) -> None:
        validated = self._validate()
        if validated is None:
            return

        _, _, _, jobs = validated
        self.create_btn.configure(state="disabled")
        self._set_results("Creating lists...\n", badge="Working...", success_tone=None)

        def progress(
            current: int,
            total: int,
            job: ListJob,
            status_code: int | None,
            body: str,
            success: bool,
        ) -> None:
            status = "OK" if success else "FAIL"
            code = status_code if status_code is not None else "—"
            line = f"{job.list_id} | {job.list_description} | {status} ({code})\n"
            if not success and body:
                line += f"  {body[:120]}\n"

            def update() -> None:
                existing = self.results_box.get("1.0", "end").strip()
                if existing == "Creating lists...":
                    existing = ""
                self._set_results(
                    existing + line,
                    badge=f"{current}/{total}",
                    success_tone=None,
                )

            self.after(0, update)

        def worker() -> None:
            result = run_batch(self.session, jobs, on_progress=progress)

            def finish() -> None:
                self.create_btn.configure(state="normal")
                summary = (
                    f"\nDone: {result.succeeded} succeeded, {result.failed} failed "
                    f"({len(result.results)} total)."
                )
                existing = self.results_box.get("1.0", "end").strip()
                tone = result.failed == 0
                self._set_results(
                    existing + summary,
                    badge="Complete" if tone else "Errors",
                    success_tone=tone,
                )
                if result.failed == 0:
                    messagebox.showinfo(
                        "Success",
                        f"Created {result.succeeded} list(s) successfully.",
                    )
                else:
                    messagebox.showwarning(
                        "Completed with errors",
                        f"{result.succeeded} succeeded, {result.failed} failed.\n"
                        "See Results for details.",
                    )

            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()


class DashboardView(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTk,
        *,
        session: dict[str, str],
        on_logout: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")

        self.session = session
        self.on_logout = on_logout

        self._list_menu_expanded = True
        self._active_page = "single"
        self._nav_buttons: dict[str, ctk.CTkButton] = {}

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_sidebar()
        self._build_content_area()
        self._select_page("single")

    def _build_header(self) -> None:
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, padx=24, pady=(20, 8), sticky="ew")
        bar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            bar,
            text="Dashboard",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            bar,
            text=f"Logged in as {self.session['user']}",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray60"),
        ).grid(row=1, column=0, pady=(4, 0), sticky="w")

        ctk.CTkButton(
            bar,
            text="Sign Out",
            width=100,
            height=32,
            fg_color="transparent",
            border_width=1,
            text_color=("gray20", "gray90"),
            command=self.on_logout,
        ).grid(row=0, column=1, rowspan=2, padx=(16, 0), sticky="e")

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=SIDEBAR_WIDTH, corner_radius=0)
        sidebar.grid(row=1, column=0, padx=(16, 0), pady=(0, 16), sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            sidebar,
            text="Menu",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("gray40", "gray60"),
        ).grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        nav = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew")
        nav.grid_columnconfigure(0, weight=1)

        self.list_btn = ctk.CTkButton(
            nav,
            text="▾  List",
            anchor="w",
            height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=NAV_IDLE,
            hover_color=("gray90", "gray25"),
            text_color=("gray10", "gray90"),
            command=self._toggle_list_menu,
        )
        self.list_btn.grid(row=0, column=0, padx=12, pady=2, sticky="ew")
        self._nav_buttons["list"] = self.list_btn

        self.submenu = ctk.CTkFrame(nav, fg_color="transparent")
        self.submenu.grid(row=1, column=0, sticky="ew")
        self.submenu.grid_columnconfigure(0, weight=1)

        self.single_btn = ctk.CTkButton(
            self.submenu,
            text="Single List",
            anchor="w",
            height=32,
            fg_color=NAV_IDLE,
            hover_color=("gray90", "gray25"),
            text_color=("gray10", "gray90"),
            command=lambda: self._select_page("single"),
        )
        self.single_btn.grid(row=0, column=0, padx=24, pady=2, sticky="ew")
        self._nav_buttons["single"] = self.single_btn

        self.multiple_btn = ctk.CTkButton(
            self.submenu,
            text="Multiple List",
            anchor="w",
            height=32,
            fg_color=NAV_IDLE,
            hover_color=("gray90", "gray25"),
            text_color=("gray10", "gray90"),
            command=lambda: self._select_page("multiple"),
        )
        self.multiple_btn.grid(row=1, column=0, padx=24, pady=2, sticky="ew")
        self._nav_buttons["multiple"] = self.multiple_btn

    def _build_content_area(self) -> None:
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=1, column=1, padx=(8, 16), pady=(0, 16), sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self.single_panel = SingleListPanel(self.content, session=self.session)
        self.multiple_panel = MultipleListPanel(self.content, session=self.session)

    def _toggle_list_menu(self) -> None:
        self._list_menu_expanded = not self._list_menu_expanded
        if self._list_menu_expanded:
            self.submenu.grid()
            self.list_btn.configure(text="▾  List")
        else:
            self.submenu.grid_remove()
            self.list_btn.configure(text="▸  List")

    def _highlight_nav(self, active: str) -> None:
        for key, btn in self._nav_buttons.items():
            if key == active:
                btn.configure(fg_color=NAV_ACTIVE)
            elif key != "list":
                btn.configure(fg_color=NAV_IDLE)

        if active in ("single", "multiple"):
            self.list_btn.configure(fg_color=NAV_ACTIVE)

    def _select_page(self, page: str) -> None:
        self._active_page = page

        if not self._list_menu_expanded:
            self._toggle_list_menu()

        self.single_panel.grid_forget()
        self.multiple_panel.grid_forget()

        if page == "single":
            self.single_panel.grid(row=0, column=0, sticky="nsew")
            self._highlight_nav("single")
        else:
            self.multiple_panel.grid(row=0, column=0, sticky="nsew")
            self._highlight_nav("multiple")


def run() -> None:
    app = VicidialApp()
    app.mainloop()
