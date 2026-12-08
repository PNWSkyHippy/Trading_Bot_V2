import sys

import pyglet

arg = sys.argv[1] if len(sys.argv) > 1 else None

print(help(arg)) if arg else print(help())
