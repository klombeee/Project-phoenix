#!/usr/bin/env python3
"""Double-click me to start Project: Phoenix."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import main
    code = main.main()
    if code:  # keep the console open so an error message can be read
        input("\nPress Enter to close...")
    sys.exit(code)
