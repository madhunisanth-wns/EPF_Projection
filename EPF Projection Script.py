"""EPF projection calculator with live updates."""

import math
import tkinter as tk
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


class EPFProjectionApp:
    REFRESH_DELAY_MS = 300

    def __init__(self, root):
        self.root = root
        self.refresh_job = None
        self.has_results = False
        self.root.title("EPF Projection Calculator")
        self.root.geometry("1450x850")
        self.root.minsize(1100, 700)
        self.configure_style()

        self.inputs = {key: tk.StringVar(root, default) for key, _, default, _ in FIELDS}
        self.summary = {title: tk.StringVar(root, "") for title in SUMMARY}
        self.status = tk.StringVar(root)

        main = ttk.Frame(root, padding=15)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="EPF Projection Calculator", style="Title.TLabel").pack(pady=(0, 15))

        self.build_inputs(main)
        self.build_rate_help(main)
        self.build_buttons(main)
        self.build_summary(main)
        self.build_table(main)

        for variable in self.inputs.values():
            variable.trace_add("write", self.schedule_refresh)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.run_projection()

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
            ttk.Label(frame, text=label, wraplength=125).grid(
                row=row, column=column, padx=(5, 5), pady=8, sticky="w"
            )
            ttk.Entry(frame, textvariable=self.inputs[key], width=9).grid(
                row=row, column=column + 1, padx=(0, 8), pady=8, sticky="ew"
            )
            frame.columnconfigure(column + 1, weight=1)

    def build_rate_help(self, parent):
        frame = ttk.LabelFrame(parent, text="What do these rates mean?", padding=(12, 8))
        frame.pack(fill="x", pady=(0, 12))
        ttk.Label(frame, wraplength=950, justify="left", text=(
            "Employee Contribution (%): Applied to monthly basic salary to calculate your EPF contribution. "
            "This tool uses the same rate for the employer's total share before deducting EPS."
        )).pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, wraplength=950, justify="left", text=(
            "EPS Rate (%): Applied to monthly pension wages, not monthly basic salary. "
            "This amount goes to the Employees' Pension Scheme from the employer's share "
            "and is not added to your EPF balance."
        )).pack(anchor="w")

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
            box.grid(row=0, column=column, padx=20, sticky="nsew")
            frame.columnconfigure(column, weight=1)
            ttk.Label(box, text=title, style="SummaryTitle.TLabel").pack()
            ttk.Label(box, textvariable=self.summary[title], style="SummaryValue.TLabel").pack(pady=(5, 0))

    def build_table(self, parent):
        frame = ttk.LabelFrame(parent, text="Year-by-Year Projection", padding=10)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=[key for key, _, _ in COLUMNS], show="headings")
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
                    raise ValueError(f"{label} must be between 0 and 100.")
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
        for year, age, *amounts in rows:
            formatted = [f"{amount:,.2f}" for amount in amounts]
            self.tree.insert("", "end", values=(year, age, *formatted))
        self.tree.xview_moveto(x_position)
        self.tree.yview_moveto(y_position)
        self.has_results = True
        self.status.set("Projection updated.")

    def reset_inputs(self):
        for key, _, default, _ in FIELDS:
            self.inputs[key].set(default)
        self.run_projection()

    def close(self):
        self.cancel_pending_refresh()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    EPFProjectionApp(root)
    root.mainloop()