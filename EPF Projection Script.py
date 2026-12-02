"""EPF projection calculator with the earlier Tkinter layout and live updates."""

import math
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk


# Input labels, default values, and validation rules.
FIELDS = (
    ("age", "Current Age", "30", "integer"),
    ("retirement", "Retirement Age", "58", "integer"),
    ("opening", "Opening PF Balance", "740000", "amount"),
    ("basic", "Monthly Basic", "64254", "amount"),
    ("increment", "Annual Salary Increment (%)", "2", "rate"),
    ("interest", "EPF Interest Rate (%)", "8.25", "rate"),
    ("wages", "Monthly Pension Wages", "25000", "amount"),
    ("employee", "Employee Contribution (%)", "12", "rate"),
    ("eps", "EPS Rate (%)", "8.33", "rate"),
    ("year", "Projection Start Year", "2027", "integer"),
)

COLUMNS = (
    ("Year", "Year", 70), ("Age", "Age", 60), ("Basic", "Basic / Month", 130),
    ("Employee", "Employee", 130), ("EPS", "EPS", 110), ("Employer", "Employer EPF", 130),
    ("PF", "Total PF", 130), ("Opening", "Opening Balance", 150),
    ("Interest", "Interest", 130), ("Closing", "Closing Balance", 150),
)

SUMMARY = ("Final PF Balance", "Total Contributions", "Total Interest", "Projection Period")


def calculate_epf(values):
    """Calculate an annual projection using the existing EPF formulas."""
    rows = []
    basic = values["basic"]
    opening = values["opening"]
    rate = values["interest"]
    eps = values["wages"] * values["eps"] * 12

    for offset, age in enumerate(range(values["age"], values["retirement"])):
        employee = basic * values["employee"] * 12
        employer_epf = employee - eps
        total_pf = employee + employer_epf
        interest = opening * rate + (rate / 12) * (total_pf / 12) * 66
        closing = opening + total_pf + interest
        amounts = (basic, employee, eps, employer_epf, total_pf, opening, interest, closing)
        if not all(math.isfinite(value) for value in amounts):
            raise ValueError("The projection is too large. Reduce the input values.")

        rows.append((values["year"] + offset, age, *amounts))
        opening = closing
        basic *= 1 + values["increment"]

    contributions = sum(row[6] for row in rows)
    interest_total = sum(row[8] for row in rows)
    if not all(math.isfinite(value) for value in (contributions, interest_total)):
        raise ValueError("The projection totals are too large. Reduce the input values.")
    return rows, opening, contributions, interest_total


def fit_column_widths(available, preferred, minimums):
    """Share the extra width without making headings or values unreadable."""
    minimum_total = sum(minimums)
    if available <= minimum_total:
        return list(minimums)  # The horizontal scrollbar handles the rest.

    weights = [max(1, target - minimum) for target, minimum in zip(preferred, minimums)]
    weight_total = sum(weights)
    extra = available - minimum_total
    widths = []
    cumulative_weight = 0
    allocated = 0
    for minimum, weight in zip(minimums, weights):
        cumulative_weight += weight
        new_allocated = extra * cumulative_weight // weight_total
        widths.append(minimum + new_allocated - allocated)
        allocated = new_allocated
    return widths


def fit_window_to_work_area(window, work_area):
    """Return an (x, y, width, height) that fits inside the monitor work area."""
    left, top, right, bottom = window
    work_left, work_top, work_right, work_bottom = work_area
    width = min(right - left, work_right - work_left)
    height = min(bottom - top, work_bottom - work_top)
    x = max(work_left, min(left, work_right - width))
    y = max(work_top, min(top, work_bottom - height))
    return x, y, width, height


class WindowsMonitorFit:
    """Fit a restored Tk window when it moves to a different Windows monitor."""

    def __init__(self, root):
        import ctypes as ct
        from ctypes import wintypes as wt

        class MonitorInfo(ct.Structure):
            _fields_ = [
                ("cbSize", wt.DWORD),
                ("rcMonitor", wt.RECT),
                ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD),
            ]

        self.root = root
        self.rect_type = wt.RECT
        self.info_type = MonitorInfo
        self.sizeof = ct.sizeof
        self.byref = ct.byref
        self.user32 = ct.WinDLL("user32", use_last_error=True)
        bindings = {
            "GetAncestor": ([wt.HWND, wt.UINT], wt.HWND),
            "MonitorFromWindow": ([wt.HWND, wt.DWORD], wt.HANDLE),
            "GetMonitorInfoW": ([wt.HANDLE, ct.POINTER(MonitorInfo)], wt.BOOL),
            "GetWindowRect": ([wt.HWND, ct.POINTER(wt.RECT)], wt.BOOL),
            "SetWindowPos": ([wt.HWND, wt.HWND, ct.c_int, ct.c_int,
                              ct.c_int, ct.c_int, wt.UINT], wt.BOOL),
            "GetAsyncKeyState": ([ct.c_int], ct.c_short),
        }
        for name, (arguments, result) in bindings.items():
            function = getattr(self.user32, name)
            function.argtypes = arguments
            function.restype = result

        self.last_work_area = None
        self.job = root.after_idle(self.check_monitor)

    @staticmethod
    def bounds(rect):
        return rect.left, rect.top, rect.right, rect.bottom

    def check_monitor(self):
        try:
            self.fit_if_needed()
        finally:
            self.job = self.root.after(200, self.check_monitor)

    def fit_if_needed(self):
        # Let Windows handle maximized and minimized windows. Wait until
        # the mouse button is released so sizing does not fight the drag.
        if self.root.state() != "normal":
            return
        if any(self.user32.GetAsyncKeyState(button) & 0x8000 for button in (1, 2)):
            return

        hwnd = self.user32.GetAncestor(self.root.winfo_id(), 2)  # GA_ROOT
        if not hwnd:
            return
        monitor = self.user32.MonitorFromWindow(hwnd, 2)  # nearest monitor
        info = self.info_type()
        info.cbSize = self.sizeof(info)
        if not monitor or not self.user32.GetMonitorInfoW(monitor, self.byref(info)):
            return
        work_area = (monitor, self.bounds(info.rcWork))
        if work_area == self.last_work_area:
            return

        rect = self.rect_type()
        if not self.user32.GetWindowRect(hwnd, self.byref(rect)):
            return
        old = self.bounds(rect)
        target = fit_window_to_work_area(old, work_area[1])
        current = (old[0], old[1], old[2] - old[0], old[3] - old[1])
        if target != current:
            # Keep the existing z-order and do not steal keyboard focus.
            if not self.user32.SetWindowPos(hwnd, None, *target, 0x0014):
                return
        self.last_work_area = work_area

    def stop(self):
        self.root.after_cancel(self.job)


class EPFProjectionApp:
    REFRESH_DELAY_MS = 300

    def __init__(self, root):
        self.root = root
        self.refresh_job = None
        self.has_results = False
        self.root.title("EPF Projection Calculator")
        width = min(1450, max(640, self.root.winfo_screenwidth() - 70))
        height = min(850, max(480, self.root.winfo_screenheight() - 100))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(640, 480)
        self.configure_style()

        self.inputs = {key: tk.StringVar(root, default) for key, _, default, _ in FIELDS}
        self.summary = {title: tk.StringVar(root, "") for title in SUMMARY}
        self.status = tk.StringVar(root)

        main = ttk.Frame(root, padding=15)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="EPF Projection Calculator", style="Title.TLabel").pack(pady=(0, 15))

        self.build_resizable_sections(main)

        for variable in self.inputs.values():
            variable.trace_add("write", self.schedule_refresh)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.run_projection()
        self.monitor_fit = WindowsMonitorFit(root) if sys.platform == "win32" else None

    def build_resizable_sections(self, parent):
        """Let the user drag the divider to change the projection table height."""
        splitter = tk.PanedWindow(
            parent, orient=tk.VERTICAL, sashwidth=12, sashrelief=tk.RAISED,
            showhandle=True, handlesize=9, handlepad=12,
            bd=0, opaqueresize=True,
        )
        splitter.pack(fill="both", expand=True)

        upper = ttk.Frame(splitter)
        lower = ttk.Frame(splitter)
        splitter.add(upper, minsize=75, stretch="never")
        splitter.add(lower, minsize=125, stretch="always")

        # Keep the inputs accessible when the upper pane is made shorter.
        canvas = tk.Canvas(upper, highlightthickness=0, borderwidth=0, height=1)
        scroll = ttk.Scrollbar(upper, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        controls = ttk.Frame(canvas)
        controls_id = canvas.create_window((0, 0), window=controls, anchor="nw")
        controls.bind("<Configure>", lambda event: canvas.configure(
            scrollregion=canvas.bbox(controls_id)
        ))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(
            controls_id, width=event.width
        ))

        self.build_inputs(controls)
        self.build_rate_help(controls)
        self.build_buttons(controls)
        self.build_summary(controls)
        self.build_table(lower)

        def set_initial_divider(event):
            if event.height < 212:
                return
            splitter.unbind("<Configure>", initial_binding)

            def place_divider():
                available = splitter.winfo_height()
                maximum = available - 137  # Bottom pane plus divider.
                if maximum >= 75:
                    requested = controls.winfo_reqheight()
                    splitter.sash_place(0, 0, max(75, min(requested, maximum)))

            splitter.after_idle(place_divider)

        # Set the starting position once. Do not reset it on recalculation.
        initial_binding = splitter.bind("<Configure>", set_initial_divider, add="+")

    def configure_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"))
        style.configure("SummaryTitle.TLabel", font=("Segoe UI", 10))
        style.configure("SummaryValue.TLabel", font=("Segoe UI", 15, "bold"), foreground="#0067B8")
        style.configure("Treeview", rowheight=28, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("Calculate.TButton", font=("Segoe UI", 10, "bold"))

    def build_inputs(self, parent):
        frame = ttk.LabelFrame(parent, text="Projection Inputs", padding=15)
        frame.pack(fill="x", pady=(0, 15))

        # Original layout: two rows, five label-and-input pairs per row.
        for index, (key, label, _, _) in enumerate(FIELDS):
            row, group = divmod(index, 5)
            column = group * 2
            ttk.Label(frame, text=label, wraplength=92).grid(
                row=row, column=column, padx=(2, 4), pady=5, sticky="w"
            )
            ttk.Entry(frame, textvariable=self.inputs[key], width=6).grid(
                row=row, column=column + 1, padx=(0, 5), pady=5, sticky="ew"
            )
            frame.columnconfigure(column + 1, weight=1)

    def build_rate_help(self, parent):
        frame = ttk.LabelFrame(parent, text="What do these rates mean?", padding=(12, 8))
        frame.pack(fill="x", pady=(0, 12))
        employee_help = ttk.Label(frame, wraplength=950, justify="left", text=(
            "Employee Contribution (%): Applied to monthly basic salary to calculate your EPF contribution. "
            "This tool uses the same rate for the employer's total share before deducting EPS."
        ))
        employee_help.pack(anchor="w", pady=(0, 4))
        eps_help = ttk.Label(frame, wraplength=950, justify="left", text=(
            "EPS Rate (%): Applied to monthly pension wages, not monthly basic salary. "
            "This amount goes to the Employees' Pension Scheme from the employer's share "
            "and is not added to your EPF balance."
        ))
        eps_help.pack(anchor="w")

        def wrap_help(event):
            width = max(100, event.width - 30)
            if int(employee_help.cget("wraplength")) != width:
                employee_help.configure(wraplength=width)
                eps_help.configure(wraplength=width)

        frame.bind("<Configure>", wrap_help, add="+")

    def build_buttons(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill="x", pady=(0, 15))
        ttk.Button(frame, text="Calculate Projection", command=self.run_projection,
                   style="Calculate.TButton").pack(side="left", padx=(0, 10))
        ttk.Button(frame, text="Reset", command=self.reset_inputs).pack(side="left")
        ttk.Label(frame, textvariable=self.status, wraplength=700, justify="left").pack(
            side="left", padx=(12, 0)
        )

    def build_summary(self, parent):
        frame = ttk.LabelFrame(parent, text="Projection Summary", padding=15)
        frame.pack(fill="x", pady=(0, 15))
        for column, title in enumerate(SUMMARY):
            box = ttk.Frame(frame, padding=10)
            box.grid(row=0, column=column, padx=5, sticky="nsew")
            frame.columnconfigure(column, weight=1)
            ttk.Label(box, text=title, style="SummaryTitle.TLabel").pack()
            ttk.Label(box, textvariable=self.summary[title], style="SummaryValue.TLabel").pack(pady=(5, 0))

    def build_table(self, parent):
        frame = ttk.LabelFrame(parent, text="Year-by-Year Projection", padding=10)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            frame, columns=[key for key, _, _ in COLUMNS], show="headings", height=5
        )
        self.table_heading_font = tkfont.Font(self.root, font=("Segoe UI", 9, "bold"))
        self.table_value_font = tkfont.Font(self.root, font=("Segoe UI", 9))
        self.table_min_widths = []
        for key, label, width in COLUMNS:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, stretch=False, anchor="e")
        vertical = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.tree.bind("<Configure>", self.resize_table, add="+")

    def resize_table(self, event=None):
        if not self.table_min_widths:
            return
        viewport_width = (event.width if event is not None else self.tree.winfo_width()) - 6
        if viewport_width <= 0:
            return
        preferred = [width for _, _, width in COLUMNS]
        widths = fit_column_widths(viewport_width, preferred, self.table_min_widths)
        for (key, _, _), width in zip(COLUMNS, widths):
            if self.tree.column(key, "width") != width:
                self.tree.column(key, width=width)

    def read_inputs(self):
        values = {}
        for key, label, _, kind in FIELDS:
            text = self.inputs[key].get().strip()
            if not text:
                raise ValueError(f"{label} is required.")
            try:
                value = int(text) if kind == "integer" else float(text.replace(",", ""))
            except ValueError:
                expected = "a whole number" if kind == "integer" else "a number"
                raise ValueError(f"{label} must be {expected}.") from None
            if value < 0 or (kind != "integer" and not math.isfinite(value)):
                raise ValueError(f"{label} must be a finite, non-negative number.")
            if kind == "rate":
                if value > 100:
                    raise ValueError(f"{label} must between 0 and 100.")
                value /= 100
            values[key] = value

        age, retirement, year = values["age"], values["retirement"], values["year"]
        if not age < retirement <= 120:
            raise ValueError("Retirement age must be greater than current age and no more than 120.")
        if year < 1 or year + retirement - age - 1 > 9999:
            raise ValueError("All projection years must be between 1 and 9999.")
        return values

    def cancel_pending_refresh(self):
        if self.refresh_job is not None:
            self.root.after_cancel(self.refresh_job)
            self.refresh_job = None

    def schedule_refresh(self, *_):
        self.cancel_pending_refresh()
        self.status.set("Updating projection...")
        self.refresh_job = self.root.after(self.REFRESH_DELAY_MS, self.run_scheduled_refresh)

    def run_scheduled_refresh(self):
        self.refresh_job = None
        self.run_projection()

    def run_projection(self):
        self.cancel_pending_refresh()
        try:
            rows, balance, contributions, interest = calculate_epf(self.read_inputs())
        except ValueError as error:
            suffix = " Showing the last valid results." if self.has_results else ""
            self.status.set(f"{error}{suffix}")
            return

        self.summary["Final PF Balance"].set(f"{balance:,.2f}")
        self.summary["Total Contributions"].set(f"{contributions:,.2f}")
        self.summary["Total Interest"].set(f"{interest:,.2f}")
        years = len(rows)
        self.summary["Projection Period"].set(f"{years} {'Year' if years == 1 else 'Years'}")

        x_position = self.tree.xview()[0]
        y_position = self.tree.yview()[0]
        items = self.tree.get_children()
        if items:
            self.tree.delete(*items)
        self.table_min_widths = [
            self.table_heading_font.measure(heading) + 18 for _, heading, _ in COLUMNS
        ]
        for year, age, *amounts in rows:
            formatted = (str(year), str(age), *(f"{amount:,.2f}" for amount in amounts))
            self.tree.insert("", "end", values=formatted)
            for index, value in enumerate(formatted):
                value_width = self.table_value_font.measure(value) + 18
                self.table_min_widths[index] = max(self.table_min_widths[index], value_width)
        self.resize_table()
        self.tree.xview_moveto(x_position)
        self.tree.yview_moveto(y_position)
        self.has_results = True
        self.status.set("Projection updated.")

    def reset_inputs(self):
        for key, _, default, _ in FIELDS:
            self.inputs[key].set(default)
        self.run_projection()

    def close(self):
        if self.monitor_fit is not None:
            self.monitor_fit.stop()
        self.cancel_pending_refresh()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    EPFProjectionApp(root)
    root.mainloop()
