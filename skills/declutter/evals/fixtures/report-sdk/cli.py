import sys

from reports import render

if __name__ == "__main__":
    print(render(sys.argv[1:]))
