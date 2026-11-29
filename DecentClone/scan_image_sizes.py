"""Print image dimensions or scale textures in bulk.

Usage:
    # Scan and report current dimensions (as before):
    python scan_image_sizes.py
    python scan_image_sizes.py Textures/WallTextures
    python scan_image_sizes.py Textures/WallTextures png
    python scan_image_sizes.py Textures/WallTextures *.jpg

    # Scale matching images to target width & height:
    python scan_image_sizes.py Textures/WallTextures png 1024 1024
    python scan_image_sizes.py Textures/WallTextures *.jpg 512 512
    python scan_image_sizes.py Textures/WallTextures * 1024 1024
    python scan_image_sizes.py Textures/WallTextures 512 512

    # Using optional flags:
    python scan_image_sizes.py Textures/WallTextures -e png -W 1024 -H 1024
    python scan_image_sizes.py Textures/WallTextures --ext png --width 1024 --height 1024
    python scan_image_sizes.py Textures/WallTextures --width 512 --height 512 --dry-run
"""

from __future__ import annotations

import argparse
import fnmatch
from pathlib import Path

from PIL import Image


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tga", ".tiff"}


def is_power_of_two(value: int) -> bool:
    """Returns True if value is a positive power of two."""
    return value > 0 and value & (value - 1) == 0


def status_for(width: int, height: int) -> str:
    """Calculates status annotations for texture dimension checks."""
    notes: list[str] = []
    if width != height:
        notes.append("not-square")
    if not is_power_of_two(width) or not is_power_of_two(height):
        notes.append("not-power-of-two")
    if width == height == 1024:
        notes.append("ideal-1024")
    elif width == height == 2048:
        notes.append("large-2048")
    return ", ".join(notes) if notes else "ok"


def matches_pattern(path: Path, pattern: str | None) -> bool:
    """
    Checks whether a file matches the specified extension or wildcard pattern.
    If pattern is None or '*', matches any standard image file.
    Supports single extensions ('png', '.png'), wildcards ('*.jpg', 'wall*.*'),
    or comma-separated lists ('png,jpg').
    """
    if not path.is_file():
        return False

    suffix_lower = path.suffix.lower()

    # If no pattern or wildcard matching all files, filter by known image extensions
    if not pattern or pattern.strip() in ("*", "*.*", "all"):
        return suffix_lower in IMAGE_EXTS

    patterns = [p.strip() for p in pattern.split(",") if p.strip()]
    for pat in patterns:
        pat_lower = pat.lower()
        if "*" in pat_lower or "?" in pat_lower:
            if fnmatch.fnmatch(path.name.lower(), pat_lower):
                return True
        else:
            ext = pat_lower if pat_lower.startswith(".") else f".{pat_lower}"
            if suffix_lower == ext:
                return True
            # Convenience: 'jpg' matches '.jpeg' and vice-versa
            if ext in (".jpg", ".jpeg") and suffix_lower in (".jpg", ".jpeg"):
                return True
    return False


def process_images(
    folder: Path,
    extension: str | None = None,
    target_width: int | None = None,
    target_height: int | None = None,
    dry_run: bool = False,
) -> int:
    """
    Scans or scales matching images in the specified folder.

    If target_width and target_height are None, reports dimensions.
    If target_width and target_height are integers, scales all matching images.
    """
    if not folder.exists():
        print(f"Folder not found: {folder}")
        return 1
    if not folder.is_dir():
        print(f"Not a folder: {folder}")
        return 1

    # Validate target dimensions if scaling mode is active
    scaling_mode = target_width is not None or target_height is not None
    if scaling_mode:
        if target_width is None or target_height is None:
            print("Error: Both target width and height must be provided to scale images.")
            return 1
        if target_width <= 0 or target_height <= 0:
            print("Error: Target width and height must be positive integers.")
            return 1

    files = sorted(
        path for path in folder.iterdir()
        if matches_pattern(path, extension)
    )
    if not files:
        filter_desc = f" matching '{extension}'" if extension and extension not in ("*", "*.*", "all") else ""
        print(f"No image files found{filter_desc} in: {folder}")
        return 0

    name_width = max(len(path.name) for path in files)
    resample_filter = getattr(Image, "Resampling", Image).LANCZOS

    # Scan-only mode (reports dimensions as before)
    if not scaling_mode:
        for path in files:
            try:
                with Image.open(path) as image:
                    width, height = image.size
            except Exception as exc:
                print(f"{path.name:<{name_width}}  ERROR {exc}")
                continue

            print(
                f"{path.name:<{name_width}}  "
                f"Width {width:<5} Height {height:<5}  {status_for(width, height)}"
            )
        return 0

    # Scaling mode
    mode_prefix = "[DRY RUN] " if dry_run else ""
    print(
        f"{mode_prefix}Scaling {len(files)} image(s) to "
        f"{target_width}x{target_height} in: {folder}\n"
    )

    scaled_count = 0
    already_count = 0
    error_count = 0

    for path in files:
        try:
            with Image.open(path) as image:
                orig_w, orig_h = image.size
                if orig_w == target_width and orig_h == target_height:
                    print(
                        f"{path.name:<{name_width}}  "
                        f"Width {orig_w:<5} Height {orig_h:<5}  "
                        f"already-{target_width}x{target_height} ({status_for(orig_w, orig_h)})"
                    )
                    already_count += 1
                    continue

                image.load()
                img_format = image.format or (
                    "JPEG" if path.suffix.lower() in (".jpg", ".jpeg")
                    else "PNG" if path.suffix.lower() == ".png"
                    else None
                )
                resized = image.resize((target_width, target_height), resample=resample_filter)

                # Convert RGBA/palette to RGB if writing to JPEG
                if path.suffix.lower() in (".jpg", ".jpeg") and resized.mode in ("RGBA", "LA", "P"):
                    resized = resized.convert("RGB")

            if not dry_run:
                save_kwargs = {}
                if path.suffix.lower() in (".jpg", ".jpeg"):
                    save_kwargs = {"quality": 95, "optimize": True}
                resized.save(path, format=img_format, **save_kwargs)

            status = status_for(target_width, target_height)
            action_tag = "[DRY-RUN] Would scale" if dry_run else "Scaled"
            print(
                f"{path.name:<{name_width}}  "
                f"{action_tag} {orig_w}x{orig_h} -> {target_width}x{target_height}  {status}"
            )
            scaled_count += 1
        except Exception as exc:
            print(f"{path.name:<{name_width}}  ERROR {exc}")
            error_count += 1

    print(
        f"\nSummary: {scaled_count} scaled, {already_count} already target size, "
        f"{error_count} error(s) out of {len(files)} total file(s)."
    )
    return 0 if error_count == 0 else 1


def scan_images(
    folder: Path,
    extension: str | None = None,
    target_width: int | None = None,
    target_height: int | None = None,
    dry_run: bool = False,
) -> int:
    """Backward-compatible alias for process_images."""
    return process_images(
        folder=folder,
        extension=extension,
        target_width=target_width,
        target_height=target_height,
        dry_run=dry_run,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="List image dimensions, texture-size warnings, or scale matching images in bulk."
    )
    parser.add_argument(
        "folder",
        nargs="?",
        default="Textures/WallTextures",
        help="Folder to scan/process (default: Textures/WallTextures)",
    )
    parser.add_argument(
        "extension",
        nargs="?",
        default=None,
        help="File extension or wildcard pattern to filter files (e.g. png, .jpg, *.png, *; default: all image types)",
    )
    parser.add_argument(
        "width",
        nargs="?",
        default=None,
        help="Target width in pixels to scale matching images to (e.g. 1024)",
    )
    parser.add_argument(
        "height",
        nargs="?",
        default=None,
        help="Target height in pixels to scale matching images to (e.g. 1024)",
    )
    # Named flags for optional explicit parameter passing
    parser.add_argument(
        "-e", "--ext", "--extension-flag",
        dest="flag_ext",
        default=None,
        help="Filter by file extension or wildcard pattern",
    )
    parser.add_argument(
        "-W", "--width",
        dest="flag_width",
        type=int,
        default=None,
        help="Target width in pixels",
    )
    parser.add_argument(
        "-H", "--height",
        dest="flag_height",
        type=int,
        default=None,
        help="Target height in pixels",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate scaling and preview actions without modifying files on disk",
    )

    args = parser.parse_args(argv)

    folder = Path(args.folder)
    extension = args.flag_ext if args.flag_ext is not None else args.extension
    width: int | None = args.flag_width
    height: int | None = args.flag_height

    # Smart detection for positional arguments when extension is omitted:
    # e.g.: `scan_image_sizes.py Textures/WallTextures 512 512`
    # In that case:
    #   args.extension == "512"
    #   args.width == "512"
    #   args.height == None
    if (
        width is None
        and height is None
        and args.extension is not None
        and args.extension.isdigit()
        and args.width is not None
        and args.width.isdigit()
        and args.height is None
    ):
        width = int(args.extension)
        height = int(args.width)
        extension = "*"
    else:
        # Normal positional width/height parsing
        if width is None and args.width is not None:
            try:
                width = int(args.width)
            except ValueError:
                print(f"Error: Invalid width '{args.width}', expected an integer.")
                return 1

        if height is None and args.height is not None:
            try:
                height = int(args.height)
            except ValueError:
                print(f"Error: Invalid height '{args.height}', expected an integer.")
                return 1

    return process_images(
        folder=folder,
        extension=extension,
        target_width=width,
        target_height=height,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
