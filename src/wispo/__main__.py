"""Set the Linux process name before importing the command dispatcher."""

from pathlib import Path


def main() -> int:
    # Resources reads the Linux process name on first sight, before the
    # desktop window exists. Set it before loading the CLI and NumPy.
    try:
        Path("/proc/self/comm").write_text("Wispo ASR", encoding="utf-8")
    except OSError:
        pass  # A restricted /proc should never prevent startup.

    from wispo.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
