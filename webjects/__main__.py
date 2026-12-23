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
    parser.add_argument("folder", nargs="?", type=Path, default=None,
                        help="private working directory (default .working)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--library", action="store_true", help="open the local image library")
    mode.add_argument("--import-image", metavar="SOURCE", type=Path,
                      help="install a reviewed image directory or ZIP into a new folder and exit")
    mode.add_argument("--export", metavar="DEST", type=Path,
                      help="write a Git-friendly text image and exit")
    parser.add_argument("--trust-image", action="store_true",
                        help="approve the reviewed image code for this development copy")
    parser.add_argument("--update", action="store_true", help="replace an existing text export")
    parser.add_argument("--include-workspace", action="store_true",
                        help="export personal editor and transcript contents too")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true", help="open the local desktop in a browser")
    parser.add_argument("--cert", type=Path, help="TLS certificate chain for 127.0.0.1")
    parser.add_argument("--key", type=Path, help="matching private key")
    args = parser.parse_args()
    if bool(args.cert) != bool(args.key):
        parser.error("Specify --cert and --key together")
    if args.trust_image != bool(args.import_image):
        parser.error("Use --import-image SOURCE with --trust-image only after reviewing the code")
    if (args.include_workspace or args.update) and not args.export:
        parser.error("--update and --include-workspace require --export")
    folder = (args.folder or Path(".webjects-images" if args.library else ".working")).absolute()
    certificate = (args.cert, args.key) if args.cert else None
    try:
        if args.library:
            from .library import Library
            with Library(folder, args.port, certificate) as library:
                run(library, args.open)
            return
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
    with Desktop(path, args.port, certificate=certificate) as server:
        run(server, args.open)


def run(server, open_browser):
    print(f"TLS certificate: {server.cert}\nPrivate launch URL (runs local Python): "
          f"{server.url}\nCtrl-C to stop.", flush=True)
    if open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
