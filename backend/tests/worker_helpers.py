"""Stand-in child processes for extract_isolated tests (must be importable: "spawn" imports them anew)."""

import os
import time


def sleepy_child(path, settings, conn):
    time.sleep(60)  # a PDF that never finishes


def crashing_child(path, settings, conn):
    os._exit(3)  # dies without a word, like a crash in C code
