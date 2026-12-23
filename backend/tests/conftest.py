import os

# Tests build many app instances; never start the background reminder scheduler in them.
os.environ["REMINDER_SCHEDULER"] = "0"
