"""Video stitcher: concatenate scene clips into a final mp4 using ffmpeg.

Uses the ffmpeg concat demuxer (stream copy) for clips that share the same codec
and resolution, which is the common case when all scenes use the same provider
and aspect ratio.
"""
from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

log = logging.getLogger("snapgen.stitcher")


class StitchError(Exception):
    pass


def stitch(
    scene_paths: list[Path],
    out_path: Path,
    *,
    transition: str = "cut",
) -> Path:
    """Concatenate scene clips into a single mp4.

    Args:
        scene_paths: Ordered list of absolute paths to input .mp4 files.
        out_path: Destination path for the stitched output.
        transition: Only "cut" is supported in v1; "crossfade" raises NotImplementedError.

    Returns:
        out_path (for chaining)

    Raises:
        StitchError: on ffmpeg failure.
        NotImplementedError: if transition != "cut".
    """
    if not scene_paths:
        raise StitchError("No scene paths provided for stitching")

    if transition == "crossfade":
        raise NotImplementedError("Crossfade transitions are deferred to v2")

    if transition != "cut":
        raise ValueError(f"Unknown transition: {transition!r}")

    out_path.parent.mkdir(parents=True, exist_ok=True)

    if len(scene_paths) == 1:
        # Single scene: just copy directly
        import shutil
        shutil.copy2(str(scene_paths[0]), str(out_path))
        log.info("stitcher: single scene, copied to %s", out_path)
        return out_path

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        for p in scene_paths:
            # ffmpeg concat list format requires escaped single-quote paths
            escaped = str(p.resolve()).replace("'", "\\'")
            f.write(f"file '{escaped}'\n")
        list_path = f.name

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", list_path,
        "-c", "copy",
        str(out_path),
    ]
    log.info("stitcher: running %s", " ".join(cmd))
    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
        )
        log.info("stitcher: done, output=%s", out_path)
    except subprocess.CalledProcessError as e:
        stderr = e.stderr or ""
        log.error("stitcher: ffmpeg failed\nstdout=%s\nstderr=%s", e.stdout, stderr)
        raise StitchError(f"ffmpeg concat failed: {stderr[-500:]!r}") from e
    finally:
        try:
            Path(list_path).unlink(missing_ok=True)
        except OSError:
            pass

    return out_path
