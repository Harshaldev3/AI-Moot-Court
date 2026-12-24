from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List

from app.config import settings
from app.voice.tts_router import TTSRouter, tts_router

logger = logging.getLogger(__name__)

JUDGE_FILLER_CLIPS: Dict[str, str] = {
    "proceed.mp3": "Proceed, Counsel.",
    "cite_authority.mp3": "Please state your legal authority, Counsel.",
    "time_up.mp3": "Your time is up. Please yield the floor.",
    "hear_opposition.mp3": "The Court will now hear from opposing counsel.",
    "order_court.mp3": "Order in the court. Address the specific issue.",
}


def list_filler_clip_urls() -> Dict[str, Dict[str, object]]:
    """Return metadata and static URLs for all standard Judge filler clips."""
    cache_dir = Path(settings.audio_cache_dir)
    info: Dict[str, Dict[str, object]] = {}
    for filename, text in JUDGE_FILLER_CLIPS.items():
        path = cache_dir / filename
        key = filename.removesuffix(".mp3")
        info[key] = {
            "filename": filename,
            "url": f"/static/audio_cache/{filename}",
            "text": text,
            "cached": path.exists() and path.stat().st_size > 0,
        }
    return info


def precache_judge_fillers(
    *,
    router: TTSRouter = tts_router,
    cache_dir: Path | None = None,
    force: bool = False,
) -> List[Dict[str, object]]:
    """Pre-generate and cache the 5 standard Judge filler clips (skips existing files)."""
    target_dir = Path(cache_dir or settings.audio_cache_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, object]] = []

    for filename, text in JUDGE_FILLER_CLIPS.items():
        out_path = target_dir / filename
        if out_path.exists() and out_path.stat().st_size > 0 and not force:
            logger.info("Skipping cached filler clip: %s (%d bytes)", out_path.name, out_path.stat().st_size)
            results.append(
                {
                    "filename": filename,
                    "path": str(out_path),
                    "status": "skipped_existing",
                    "bytes": out_path.stat().st_size,
                    "provider_used": "cache",
                }
            )
            continue

        synth = router.synthesize(text, role="judge")
        audio_bytes = synth.get("audio_bytes")
        if synth.get("fallback_to_browser") or not audio_bytes:
            logger.warning("Could not cache filler clip %s (all TTS providers unavailable).", filename)
            results.append(
                {
                    "filename": filename,
                    "path": str(out_path),
                    "status": "failed_browser_fallback",
                    "bytes": 0,
                    "provider_used": synth.get("provider_used", "browser"),
                }
            )
            continue

        out_path.write_bytes(audio_bytes)
        logger.info(
            "Cached filler clip %s (%d bytes, provider=%s, mime=%s)",
            filename,
            len(audio_bytes),
            synth.get("provider_used"),
            synth.get("content_type"),
        )
        results.append(
            {
                "filename": filename,
                "path": str(out_path),
                "status": "generated",
                "bytes": len(audio_bytes),
                "provider_used": synth.get("provider_used"),
                "content_type": synth.get("content_type"),
            }
        )
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    summary = precache_judge_fillers()
    for item in summary:
        print(item)
