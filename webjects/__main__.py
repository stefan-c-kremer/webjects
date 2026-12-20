import argparse
from pathlib import Path
import webbrowser

from .image import initialize, connect
from .portable import import_image, export_image
from .server import Desktop


def main():
    parser = argparse.ArgumentParser(prog="python3 -m webjects",
                                     description="Webjects 1.0 local image host")
    parser.add_argument("--version", action="version", version="Webjects 1.0")
    parser.add_argument("folder", nargs="?", type=Path, default=Path(".working"),
                        help="private working directory (default .working)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--import-image", metavar="SOURCE", type=Path,
                      help="install a reviewed text image into a new folder and exit")
    mode.add_argument("--export", metavar="DEST", type=Path,
                      help="write a Git-friendly text image and exit")
    parser.add_argument("--trust-image", action="store_true",
                        help="approve the reviewed image code for this development copy")
    parser.add_argument("--update", action="store_true", help="replace an existing text export")
    parser.add_argument("--include-workspace", action="store_true",
                        help="export personal editor and transcript contents too")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true", help="open the local desktop in a browser")
    args = parser.parse_args()
    if args.trust_image != bool(args.import_image):
        parser.error("Use --import-image SOURCE with --trust-image only after reviewing the code")
    if (args.include_workspace or args.update) and not args.export:
        parser.error("--update and --include-workspace require --export")
    folder = args.folder.absolute()
    try:
        if args.import_image:
            print("Installed", import_image(folder, args.import_image))
            return
        if args.export:
            export_image(folder / "desktop.db", args.export.absolute(),
                         include_workspace=args.include_workspace, update=args.update)
            print("Exported", args.export)
            return
        path = folder / "desktop.db" if folder.exists() else initialize(folder)
        with connect(path) as db:
            db.check_integrity()
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    with Desktop(path, args.port) as server:
        print(f"Working image: {path}\nPrivate developer URL (runs local Python): "
              f"{server.url}\nCtrl-C to stop.", flush=True)
        if args.open:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
