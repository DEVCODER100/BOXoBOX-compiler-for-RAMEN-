# Changelog

## 0.2.0 (2026-12-13)

### Changed

- Compiles RAMEN 0.9.1 (0.1.1 compiled RAMEN 0.9.0).

### Added

- A standalone `boxobox` for Linux x86_64 on GitHub Releases: no Python needed. zig 0.17.1 is not
  included.
- `install.sh` and `uninstall.sh`.
- The license notices of the libraries inside the program, in `app/licenses/`.
- Example programs in `examples/`.

### Fixed

- `boxobox build` no longer says "the program is nested too deeply" for programs that `ramen build`
  accepts (it refused 100 brackets inside each other). On Python 3.10 (a `pip` install; the
  standalone program has 3.12) the limit is lower, so that a very deep file is an error, not a crash.

## 0.1.1 (2026-12-13)

**Warning: in 0.1.0, `boxobox build` could overwrite your source file.** The compiled program was
written over your RAMEN text, and the build reported success. It happened in two cases:

- `-o` named the source file: `boxobox build p.rmn -o p.rmn`
- the source file had no `.rmn` ending: `boxobox build hello`

0.1.1 refuses both and leaves the file as it is. If you still have 0.1.0, update.

### Changed

- Compiles RAMEN 0.9.0 (0.1.0 compiled RAMEN 0.8.0).

### Fixed

- The program, or the C file, is never written over the source file.
- A clear error, not a Python traceback, when the output cannot be written or zig cannot be started.
- `-o` with the name of a folder is refused.
- A wrong `RAMEN_ZIG` path is named in the error.
- `boxobox build --help` shows the usage, and an unknown option is named.

## 0.1.0

The first release. It has the source overwrite bug described above.
