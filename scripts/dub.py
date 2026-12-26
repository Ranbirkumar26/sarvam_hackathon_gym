"""Dubs the "how it works" video into other Indian languages with Sarvam Content Studio, for the picker on the page.

    .venv-live/bin/python scripts/dub.py film.mp4 --from hi-IN --to ta-IN te-IN

Costs about Rs 40 for each minute of video in each language, so it shows the price and asks first.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from live.voice import load_env  # noqa: E402

OUT = ROOT / "web" / "how"
LANGUAGES = ("en-IN", "hi-IN", "bn-IN", "mr-IN", "te-IN", "ta-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN", "od-IN")
theirs = lambda code: code.replace("od-IN", "or-IN")   # Content Studio writes Odia "or"  # noqa: E731
RUPEES_A_MINUTE = 40


def data(r: httpx.Response) -> dict:
    if not r.is_success:
        raise SystemExit(f"Content Studio said {r.status_code}: {r.text[:300]}")
    body = r.json().get("data")
    return body if isinstance(body, dict) else {}


async def dub(film: Path, source: str, targets: list[str], key: str, out: Path = OUT, pause: float = 10,
              transport: httpx.AsyncBaseTransport | None = None) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(base_url="https://api.sarvam.ai/dubbing", timeout=120, transport=transport,
                                 headers={"api-subscription-key": key}) as api, \
            httpx.AsyncClient(timeout=600, transport=transport, follow_redirects=True) as files:     # signed links must never get the key
        job = data(await api.post("/jobs", json={"src_lang": theirs(source), "target_langs": [theirs(t) for t in targets], "export_options": ["video"],
                                                 "voice_cloning": True, "num_speakers": 1, "register": "modern-colloquial", "editor_flow": False,
                                                 "job_name": "Agla Rep: how it works"}))
        put = await files.put(job["upload_url"], content=film.read_bytes(), headers={"x-ms-blob-type": "BlockBlob"})
        if not put.is_success:
            raise SystemExit(f"The upload failed: {put.status_code}")
        data(await api.post(f"/jobs/{job['job_id']}/start"))
        while True:
            now = data(await api.get(f"/jobs/{job['job_id']}/live-status"))
            print(f"{now.get('progress') or 0}% {now.get('current_step_label') or now.get('status')}", flush=True)
            if now.get("status") in ("completed", "failed"):
                break
            await asyncio.sleep(pause)
        if now["status"] == "failed":
            raise SystemExit(f"Dubbing failed: {now.get('error_message')}")
        done: list[str] = []
        for _ in range(60):          # each language finishes on its own
            got = data(await api.get(f"/jobs/{job['job_id']}/export-status", params={"limit": 100})).get("exports") or []
            for e in got:
                code = str(e.get("target_language")).replace("or-IN", "od-IN")
                if code in targets and code not in done and e.get("export_type") == "video" and e.get("status") == "completed" and e.get("download_url"):
                    r = await files.get(e["download_url"])
                    if r.is_success:
                        (out / f"{code}.mp4").write_bytes(r.content)
                        done.append(code)
                        print(f"saved {code}")
            if len(done) == len(targets) or (len(got) >= len(targets) and all(e.get("status") in ("completed", "failed") for e in got)):
                break
            await asyncio.sleep(pause)
    return done


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("film", type=Path)
    p.add_argument("--from", dest="source", default="hi-IN", choices=LANGUAGES)
    p.add_argument("--to", nargs="+", required=True, choices=LANGUAGES)
    a = p.parse_args()
    load_env()
    import os
    key = os.environ.get("SARVAM_API_KEY", "")
    if not key or not a.film.is_file():
        raise SystemExit("Add SARVAM_API_KEY to .env, and give the path of a video.")
    targets = [t for t in dict.fromkeys(a.to) if t != a.source]
    cost = ""
    if shutil.which("ffprobe"):
        length = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(a.film)],
                                                 capture_output=True, text=True, check=True).stdout)["format"]["duration"])
        cost = f" {length:.0f} seconds, about Rs {length / 60 * RUPEES_A_MINUTE * len(targets):.0f}."
    if input(f"Dub into {', '.join(targets)}?{cost} [y/N] ").strip().lower() != "y":
        raise SystemExit("Nothing was sent.")
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(a.film, OUT / f"{a.source}.mp4")
    done = asyncio.run(dub(a.film, a.source, targets, key))
    print("Done:", ", ".join(done) or "none", "- commit web/how to show them on the page.")


if __name__ == "__main__":
    main()
