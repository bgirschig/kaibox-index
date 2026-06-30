#!/usr/bin/env python3
import argparse
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

AUDIO_EXTENSIONS = {
    ".mp3",
    ".m4a",
    ".aac",
    ".wav",
    ".flac",
    ".ogg",
    ".opus",
    ".m4b",
    ".wma",
    ".aiff",
    ".aif",
    ".alac",
}


def format_index(index: int) -> str:
    return f"{index:03d}"


def parse_track_filename(filename: str) -> Tuple[str, str]:
    name = Path(filename).name
    stem = Path(name).stem
    stem = re.sub(r"^(?:\d+[-_.\s]+)+", "", stem)
    if " - " in stem:
        title, artist = stem.rsplit(" - ", 1)
        return title.strip(), artist.strip()
    return stem.strip(), ""


def normalize_tag(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned


def parse_bitrate_kbps(value: object) -> Optional[int]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    if text.lower().endswith("k"):
        text = text[:-1]
        try:
            return int(float(text))
        except ValueError:
            return None

    if text.lower().endswith("m"):
        text = text[:-1]
        try:
            return int(float(text) * 1000)
        except ValueError:
            return None

    try:
        value_int = int(float(text))
    except ValueError:
        return None

    if value_int >= 1000:
        return value_int // 1000
    return value_int


def get_audio_bitrate_kbps(input_path: Path) -> Optional[int]:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=bit_rate",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(input_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return parse_bitrate_kbps(result.stdout.strip())


def extract_tags_from_metadata(metadata: Optional[Dict[str, object]]) -> List[str]:
    if not metadata:
        return []

    tags: List[str] = []
    for key, value in metadata.items():
        if not isinstance(value, str):
            continue
        normalized = value.strip()
        if not normalized:
            continue
        key_lower = key.lower()
        if key_lower in {"genre", "style", "mood", "tag", "tags", "category", "album"}:
            normalized_tag = normalize_tag(normalized)
            if normalized_tag and normalized_tag not in tags:
                tags.append(normalized_tag)
    return tags


def sanitize_filename_component(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", value.strip())
    cleaned = cleaned.replace("\n", " ").replace("\r", " ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "track"


def build_audio_target_name(index: str, title: str, artist: str, extension: str) -> str:
    safe_title = sanitize_filename_component(title or "track")
    safe_artist = sanitize_filename_component(artist or "artist")
    base_name = f"{safe_title} - {safe_artist}" if safe_artist and safe_artist != "artist" else safe_title
    return f"{index}-{base_name}{extension}"


def check_command(name: str) -> bool:
    return shutil.which(name) is not None


def replace_path(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(source, destination)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        shutil.move(str(source), str(destination))


def resolve_catalog_path(path_value: Optional[str], repo_root: Path) -> Path:
    if path_value:
        return Path(path_value).expanduser().resolve()
    return repo_root / "kaibox.json"


def load_catalog(catalog_path: Path) -> Dict[str, object]:
    if catalog_path.exists():
        with catalog_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
            if isinstance(data, dict):
                return data
    return {}


def save_catalog(catalog_path: Path, catalog: Dict[str, object]) -> None:
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    with catalog_path.open("w", encoding="utf-8") as handle:
        json.dump(catalog, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def read_metadata(input_path: Path) -> Dict[str, object]:
    metadata: Dict[str, object] = {}
    command = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(input_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        return metadata

    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return metadata

    format_tags = payload.get("format", {}).get("tags", {}) if isinstance(payload.get("format"), dict) else {}
    if isinstance(format_tags, dict):
        metadata.update(format_tags)

    streams = payload.get("streams", [])
    if isinstance(streams, list):
        for stream in streams:
            if isinstance(stream, dict):
                stream_tags = stream.get("tags", {})
                if isinstance(stream_tags, dict):
                    metadata.update(stream_tags)
    return metadata


def extract_cover_image(input_path: Path, output_path: Path, thumbnail_path: Path) -> bool:
    if not check_command("ffmpeg"):
        raise RuntimeError("ffmpeg must be installed to extract covers")

    extract_cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-map",
        "0:v:0?",
        "-frames:v",
        "1",
        str(output_path),
    ]
    result = subprocess.run(extract_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return False

    resize_cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(output_path),
        "-frames:v",
        "1",
        "-vf",
        "scale=min(800,iw):-1:flags=lanczos",
        str(output_path),
    ]
    subprocess.run(resize_cmd, capture_output=True, text=True, check=False)

    if check_command("pngquant"):
        optimize_cmd = [
            "pngquant",
            "--force",
            "--strip",
            "--quality",
            "60-80",
            "--output",
            str(output_path),
            str(output_path),
        ]
        subprocess.run(optimize_cmd, capture_output=True, text=True, check=False)

    thumb_cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(output_path),
        "-frames:v",
        "1",
        "-vf",
        "scale=160:-1:flags=lanczos",
        str(thumbnail_path),
    ]
    subprocess.run(thumb_cmd, capture_output=True, text=True, check=False)

    if check_command("pngquant") and thumbnail_path.exists():
        optimize_thumb_cmd = [
            "pngquant",
            "--force",
            "--strip",
            "--quality",
            "60-80",
            "--output",
            str(thumbnail_path),
            str(thumbnail_path),
        ]
        subprocess.run(optimize_thumb_cmd, capture_output=True, text=True, check=False)

    return output_path.exists()


def optimize_audio_file(input_path: Path, remove_silence: bool = True, max_bitrate_kbps: int = 64) -> None:
    if not check_command("ffmpeg"):
        raise RuntimeError("ffmpeg must be installed to optimize audio")

    bitrate_kbps = get_audio_bitrate_kbps(input_path)
    if bitrate_kbps is None:
        bitrate_kbps = max_bitrate_kbps
    else:
        bitrate_kbps = min(bitrate_kbps, max_bitrate_kbps)

    with tempfile.NamedTemporaryFile(suffix=".tmp.mp3", delete=False) as handle:
        temp_path = Path(handle.name)

    try:
        command = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_path)]
        if remove_silence:
            command.extend(["-af", "silenceremove=start_periods=1:start_duration=0.5:start_threshold=-50dB"])
        command.extend([
            "-vn",
            "-acodec",
            "libmp3lame",
            "-b:a",
            f"{bitrate_kbps}k",
            "-maxrate",
            f"{bitrate_kbps}k",
            "-bufsize",
            f"{bitrate_kbps * 2}k",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            str(temp_path),
        ])
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr or "ffmpeg failed to optimize audio")

        replace_path(temp_path, input_path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


def process_audio_file(
    input_path: Path,
    catalog_path: Path,
    repo_root: Path,
    current_index: int,
    remove_silence: bool,
    max_bitrate_kbps: int,
) -> Tuple[int, Optional[str]]:
    title, artist = parse_track_filename(input_path.name)
    display_index = format_index(current_index)

    target_audio_name = build_audio_target_name(display_index, title, artist, input_path.suffix)
    output_audio_path = input_path.parent / target_audio_name
    if output_audio_path != input_path:
        replace_path(input_path, output_audio_path)
    audio_path = output_audio_path

    cover_dir = repo_root / "covers"
    thumb_dir = cover_dir / "thumbs"
    cover_dir.mkdir(parents=True, exist_ok=True)
    thumb_dir.mkdir(parents=True, exist_ok=True)

    cover_output_path = cover_dir / f"{display_index}.png"
    thumbnail_output_path = thumb_dir / f"{display_index}.png"
    cover_extracted = extract_cover_image(audio_path, cover_output_path, thumbnail_output_path)
    cover_filename = f"{display_index}.png" if cover_extracted else ""

    optimize_audio_file(audio_path, remove_silence=remove_silence, max_bitrate_kbps=max_bitrate_kbps)

    metadata = read_metadata(audio_path)
    tags = extract_tags_from_metadata(metadata)

    catalog = load_catalog(catalog_path)
    catalog[display_index] = {
        "index": display_index,
        "title": title,
        "artist": artist,
        "cover": cover_filename,
        "tags": tags,
    }
    save_catalog(catalog_path, catalog)

    return current_index + 1, cover_filename or None


def discover_audio_files(folder: Path) -> List[Path]:
    if not folder.exists():
        raise FileNotFoundError(f"Folder does not exist: {folder}")
    audio_files = [
        item for item in sorted(folder.iterdir(), key=lambda p: p.name.lower())
        if item.is_file() and item.suffix.lower() in AUDIO_EXTENSIONS
    ]
    return audio_files


def prompt_for_start_index(existing_catalog: Dict[str, object]) -> int:
    highest = 0
    for key in existing_catalog.keys():
        try:
            highest = max(highest, int(str(key)))
        except ValueError:
            continue
    default = highest + 1
    if not sys.stdin.isatty():
        return default

    try:
        answer = input(f"Starting index (default {default}): ").strip()
    except EOFError:
        return default

    if not answer:
        return default
    try:
        return int(answer)
    except ValueError as exc:
        raise ValueError("Starting index must be an integer") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ingest audio tracks into kaibox.json and optimize them")
    parser.add_argument("folder", nargs="?", default=".", help="Folder containing audio files to ingest")
    parser.add_argument("--start-index", type=int, help="Starting index for the ingestion run")
    parser.add_argument("--catalog", help="Path to the kaibox.json catalog file")
    parser.add_argument("--max-bitrate", default="64k", help="Maximum MP3 bitrate for output, e.g. 64k")
    parser.add_argument("--optimize-only", action="store_true", help="Only optimize audio files in place without updating the catalog")
    parser.add_argument("--no-remove-silence", action="store_true", help="Skip silence removal during optimization")
    parser.add_argument("--skip-prompt", action="store_true", help="Skip the interactive starting index prompt")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    folder = Path(args.folder).expanduser().resolve()
    catalog_path = resolve_catalog_path(args.catalog, repo_root)

    if not check_command("ffmpeg"):
        print("ffmpeg is required but was not found in PATH", file=sys.stderr)
        return 2

    max_bitrate_kbps = parse_bitrate_kbps(args.max_bitrate)
    if max_bitrate_kbps is None or max_bitrate_kbps <= 0:
        print("Invalid max bitrate. Use a value like 64k.", file=sys.stderr)
        return 2

    if args.optimize_only:
        audio_files = discover_audio_files(folder)
        if not audio_files:
            print("No supported audio files found")
            return 0
        for audio_file in audio_files:
            print(f"Optimizing {audio_file.name}...")
            optimize_audio_file(audio_file, remove_silence=not args.no_remove_silence, max_bitrate_kbps=max_bitrate_kbps)
        print(f"Optimized {len(audio_files)} file(s)")
        return 0

    existing_catalog = load_catalog(catalog_path)
    if args.start_index is None and not args.skip_prompt:
        start_index = prompt_for_start_index(existing_catalog)
    else:
        start_index = args.start_index or 1

    audio_files = discover_audio_files(folder)
    if not audio_files:
        print("No supported audio files found")
        return 0

    current_index = start_index
    for audio_file in audio_files:
        print(f"Processing {audio_file.name}...")
        current_index, _ = process_audio_file(
            audio_file,
            catalog_path,
            repo_root,
            current_index,
            remove_silence=not args.no_remove_silence,
            max_bitrate_kbps=max_bitrate_kbps,
        )

    print(f"Processed {len(audio_files)} file(s); catalog updated at {catalog_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
