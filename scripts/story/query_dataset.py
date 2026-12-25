"""Query the verified Atlas dataset without editing it."""

import argparse
import json
import sys
from collections.abc import Sequence


def _limit(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 50:
        raise argparse.ArgumentTypeError("must be an integer from 1 to 50")
    return number


def _offset(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be a nonnegative integer")
    return number


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.story.query_dataset",
        description="Query the local, verified Atlas dataset. Results are JSON.",
    )
    parser.add_argument(
        "--dataset",
        choices=("v1", "v2"),
        default="v2",
        help="verified local snapshot (default v2, original v1)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("describe", help="show the dataset version, restrictions and counts")
    events = commands.add_parser("events", help="list or search events")
    events.add_argument("--query", metavar="TEXT", help="filter events by text")
    events.add_argument("--limit", type=_limit, help="return 1–50 events (default all)")
    events.add_argument("--offset", type=_offset, default=0, help="skip matches (default 0)")
    for command, help_text in (
        ("reports", "list an event's source reports"),
        ("places", "list an event's places"),
        ("stations", "list an event's stations"),
    ):
        page = commands.add_parser(command, help=help_text)
        page.add_argument("event_id", metavar="EVENT_ID")
        page.add_argument(
            "--limit", type=_limit, default=20, help="rows per page (1–50; default 20)"
        )
        page.add_argument("--offset", type=_offset, default=0, help="rows to skip (default 0)")
        if command == "reports":
            page.add_argument("--source", choices=("ntwc", "ncei"), help="filter by report source")

    coverage = commands.add_parser(
        "coverage",
        help="show a station's full coverage record (may be large)",
        description="Return one complete coverage record. The JSON result may be large.",
    )
    coverage.add_argument("event_id", metavar="EVENT_ID")
    coverage.add_argument("station_id", metavar="STATION_ID")
    args = parser.parse_args(argv)

    from pipeline import atlas_dataset

    try:
        atlas = atlas_dataset.load(args.dataset)
        match args.command:
            case "describe":
                result = atlas.describe()
            case "events":
                result = atlas.events(query=args.query, limit=args.limit, offset=args.offset)
            case "reports":
                result = atlas.reports(
                    args.event_id, source=args.source, limit=args.limit, offset=args.offset
                )
            case "places":
                result = atlas.places(args.event_id, limit=args.limit, offset=args.offset)
            case "stations":
                result = atlas.stations(args.event_id, limit=args.limit, offset=args.offset)
            case "coverage":
                result = atlas.coverage(args.event_id, args.station_id)
            case _:
                parser.error("unknown command")
        print(json.dumps(result, allow_nan=False))
    except ValueError as error:
        print(f"{parser.prog}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
