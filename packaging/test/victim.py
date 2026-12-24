"""Stands in for a busy terminal program: logs each Ctrl+C and each line typed at it."""
import sys

with open(sys.argv[1], "w", buffering=1, encoding="utf-8") as log:
    log.write("ready\n")
    while True:
        try:
            log.write("line:" + input() + "\n")
        except KeyboardInterrupt:
            log.write("SIGINT\n")
