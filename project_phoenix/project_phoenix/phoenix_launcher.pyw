"""Double-click me to start Project: Phoenix (.pyw = opens with no console window)."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def report(text):
    """No console here, so show errors in a dialog and keep a copy in a log file."""
    log = os.path.join(os.path.expanduser("~"), ".project_phoenix", "error.log")
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("Project: Phoenix", text + f"\n\n(also saved to {log})")
        r.destroy()
    except Exception:
        pass


if __name__ == "__main__":
    try:
        import main
        code = main.main()
    except Exception:
        report(traceback.format_exc())
        sys.exit(1)
    if code:
        report("Project: Phoenix could not start. Is tkinter installed with your Python?")
    sys.exit(code)
