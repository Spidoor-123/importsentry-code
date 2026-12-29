"""Command-line interface. Step 1 has one command: `importsentry meta <package>`."""

import argparse
import sys

from importsentry.registry.pypi import PyPIClient

EXIT_EXISTS, EXIT_MISSING, EXIT_ERROR = 0, 2, 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="importsentry")
    sub = parser.add_subparsers(dest="command", required=True)
    meta = sub.add_parser("meta", help="show registry metadata (read-only, never installs)")
    meta.add_argument("package")
    meta.add_argument("--json", action="store_true", help="print JSON")
    meta.add_argument("--downloads", action="store_true", help="also fetch pypistats downloads")
    args = parser.parse_args(argv)

    result = PyPIClient().get_metadata(args.package, with_downloads=args.downloads)

    if args.json:
        print(result.model_dump_json(indent=2))
    elif result.exists is None:
        print(f"{result.name}: could not verify ({result.error})")
    elif not result.exists:
        print(f"{result.name}: NOT FOUND on PyPI" + (f" ({result.error})" if result.error else ""))
    else:
        first = result.first_release.date() if result.first_release else "?"
        print(f"{result.name} {result.latest_version}  [{result.project_status}]")
        print(f"  first release : {first}")
        print(f"  releases      : {result.n_releases}")
        print(f"  owners        : {', '.join(result.owners) or 'unknown'}")
        print(f"  has wheel     : {result.latest_has_wheel}")
        if args.downloads:
            print(f"  downloads/mo  : {result.downloads_last_month}")

    if result.exists is None:
        return EXIT_ERROR
    return EXIT_EXISTS if result.exists else EXIT_MISSING


if __name__ == "__main__":
    sys.exit(main())
