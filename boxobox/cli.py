"""The `boxobox` command: `boxobox build file.rmn [-o out] [--target windows|linux]
[--memory-limit MB] [--emit-c] [--run]`, the same as `ramen build`."""

import sys

USAGE = ("boxobox build file.rmn [-o out] [--emit-c] [--run] [--target windows|linux] "
         "[--memory-limit MB]\n"
         "          compile a RAMEN program to a native program with zig\n"
         "boxobox --version")


def recursion_limit(version):
    """The limit for this Python (`sys.version_info`). As `ramen build`: the default of 1000 refuses
    100 nested brackets. Below 3.11 every Python call also uses the C stack, and at 10000 a deeply
    nested file ends in a segfault before the limit is reached."""
    return 10000 if version >= (3, 11) else 4000


def main(argv=None):
    import ramen
    from boxobox import VERSION, build
    sys.setrecursionlimit(recursion_limit(sys.version_info))
    arguments = list(sys.argv[1:] if argv is None else argv)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if arguments in (["--version"], ["-V"]):
        print(f"BOXoBOX (compiles RAMEN {VERSION})")
        return
    if arguments[:1] == ["build"] and ("--help" in arguments or "-h" in arguments):
        print(USAGE)
        return
    if not arguments or arguments in (["--help"], ["-h"], ["help"]) or arguments[0] != "build":
        print(USAGE, file=sys.stdout if arguments and arguments[0] in ("--help", "-h", "help")
              else sys.stderr)
        sys.exit(0 if arguments and arguments[0] in ("--help", "-h", "help") else 2)
    flags, rest = ramen.split_flags(arguments[1:])
    try:
        sys.exit(build.command(rest, flags))
    except RecursionError:  # a later step of the build went deeper than the check did
        ramen.print_problem("", ramen.describe("RuntimeError",
                                               "the program is nested too deeply"))
        sys.exit(1)
