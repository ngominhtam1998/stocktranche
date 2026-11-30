#!/usr/bin/env python3
"""
StockTranche — 90-Second 1080p 30fps Broadcast Demo Video Generator
For Base Builder Quest: Stocks Maxxing Season (Track 3: Programmable Stock Markets, $20,000 Base USDC)

100% FREE local tools ($0.00 API cost):
  1. Loads live Base Mainnet B20 telemetry (web/data/mainnet_market.json) and verified
     Base Sepolia proof ledger (web/data/sepolia_proof.json).
  2. Captures 6 crisp 2x-retina interactive views of https://ngominhtam1998.github.io/stocktranche/
     via native headless Chrome DevTools Protocol (CDP) over aiohttp:
       - View 1: Hero + KPI strip + B20 equity selector + NVDAc Waterfall workbench
       - View 2: Workbench — NVDAc 2:1 Stock Split immunity (Naive Junior $0.00 vs StockTranche $14,784.88 / $14,637.76)
       - View 3: Workbench — SNDKc (8.00x) 8:1 Split-Invariance stress test (0.00 bps drift, 0 wei leak)
       - View 4: Workbench — SANc (1.0106x) Buffered Collar Note (15% downside shield / +12% sold call cap)
       - View 5: Base Mainnet Live B20 Equity Structured Series Matrix (100 B20, 14 NAV feeds, 8 active multipliers)
       - View 6: Verified Base Sepolia (84532) On-Chain Proof Explorer (5 contracts, Epoch #1 settled, Epoch #2 live, 32 TXs)
  3. Synthesizes broadcast voiceover via FREE Microsoft Edge TTS (en-US-BrianMultilingualNeural),
     audits pronunciation via local faster-whisper, mixes a subtle D-minor/Fmaj9 institutional ambient pad,
     and masters via 2-pass linear FFmpeg loudnorm (-14.0 LUFS, TP <= -1.0 dBFS).
  4. Renders deterministic 1920x1080 @ 30fps H.264 High (yuv420p bt709) + AAC 48kHz stereo MP4 (+faststart).
  5. Runs Gate 3 QA: ffprobe sync check (<= 0.05s), ebur128 loudness check (-14.0 +/- 0.5 LUFS),
     filesize < 40 MB, true encoded Frame 0 (qa/frame0_real_encoded.jpg), and 3x3 contact sheet (qa/contact_sheet.jpg).

Usage:
  python demo_video/build_demo_video.py           # Full build + Gate 3 QA
  python demo_video/build_demo_video.py --preview # Capture + audio + 9 preview PNGs only
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import html
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

import aiohttp
import edge_tts
import numpy as np

DEMO_DIR = Path(__file__).resolve().parent
REPO_ROOT = DEMO_DIR.parent
MAINNET_JSON = REPO_ROOT / "web" / "data" / "mainnet_market.json"
SEPOLIA_PROOF_JSON = REPO_ROOT / "web" / "data" / "sepolia_proof.json"

BUILD_DIR = DEMO_DIR / "build"
CAP_DIR = BUILD_DIR / "captures"
AUDIO_DIR = BUILD_DIR / "audio"
QA_DIR = DEMO_DIR / "qa"
OUT_MP4 = DEMO_DIR / "stocktranche_demo_90s.mp4"

LIVE_WEB_URL = "https://ngominhtam1998.github.io/stocktranche/"
GITHUB_URL = "https://github.com/ngominhtam1998/stocktranche"
ENGINE_ADDR = "0x183482cdB908Bd6a08Fc4b52271d02FCbE7598E8"
ENGINE_SCAN_SHORT = "sepolia.basescan.org/address/0x183482cd...7598E8"

VOICE = "en-US-BrianMultilingualNeural"
VOICE_RATE = "+12%"
FPS = 30


def find_browser() -> str:
    candidates = [
        os.environ.get("CHROME_BIN", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("chrome") or "",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    raise RuntimeError("No Chromium/Chrome/Edge executable found. Set CHROME_BIN env var.")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def load_project_data() -> dict[str, Any]:
    market = json.loads(MAINNET_JSON.read_text(encoding="utf-8"))
    proof = json.loads(SEPOLIA_PROOF_JSON.read_text(encoding="utf-8"))
    return {"market": market, "proof": proof}


class CDPBrowser:
    """Minimal pure-Python Chrome DevTools Protocol driver over aiohttp WebSocket."""

    def __init__(self, width: int = 1920, height: int = 1080):
        self.width = width
        self.height = height
        self.proc: subprocess.Popen[bytes] | None = None
        self.tmp_dir: str | None = None
        self.session: aiohttp.ClientSession | None = None
        self.ws: aiohttp.ClientWebSocketResponse | None = None
        self._msg_id = 0

    async def __aenter__(self) -> "CDPBrowser":
        chrome = find_browser()
        port = free_port()
        self.tmp_dir = tempfile.mkdtemp(prefix="stocktranche_cdp_")
        cmd = [
            chrome,
            "--headless=new",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-gpu-vsync",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            f"--window-size={self.width},{self.height}",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={self.tmp_dir}",
            "about:blank",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.session = aiohttp.ClientSession()

        ws_url = None
        deadline = time.time() + 20.0
        while time.time() < deadline:
            try:
                async with self.session.get(
                    f"http://127.0.0.1:{port}/json/list", timeout=aiohttp.ClientTimeout(total=2)
                ) as r:
                    targets = await r.json()
                    for t in targets:
                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                            ws_url = t["webSocketDebuggerUrl"]
                            break
                    if ws_url:
                        break
            except Exception:
                await asyncio.sleep(0.25)

        if not ws_url:
            raise RuntimeError("Failed to attach to headless Chrome CDP endpoint.")

        self.ws = await self.session.ws_connect(ws_url, max_msg_size=64 * 1024 * 1024)
        await self.send("Page.enable")
        await self.send("Runtime.enable")
        await self.set_viewport(self.width, self.height, 1.0)
        return self

    async def __aexit__(self, *exc: Any) -> None:
        try:
            if self.ws:
                await self.ws.close()
        except Exception:
            pass
        try:
            if self.session:
                await self.session.close()
        except Exception:
            pass
        if self.proc:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=5)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        if self.tmp_dir:
            shutil.rmtree(self.tmp_dir, ignore_errors=True)

    async def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        assert self.ws is not None
        self._msg_id += 1
        cid = self._msg_id
        payload: dict[str, Any] = {"id": cid, "method": method}
        if params:
            payload["params"] = params
        await self.ws.send_json(payload)
        while True:
            msg = await self.ws.receive()
            if msg.type == aiohttp.WSMsgType.TEXT:
                data = json.loads(msg.data)
                if data.get("id") == cid:
                    if "error" in data:
                        raise RuntimeError(f"CDP error on {method}: {data['error']}")
                    return data.get("result", {})
            elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                raise RuntimeError(f"CDP WebSocket closed unexpectedly during {method}")

    async def set_viewport(self, w: int, h: int, dpr: float = 1.0) -> None:
        await self.send(
            "Emulation.setDeviceMetricsOverride",
            {"width": w, "height": h, "deviceScaleFactor": dpr, "mobile": False},
        )

    async def navigate(self, url: str, wait_sec: float = 2.0) -> None:
        await self.send("Page.navigate", {"url": url})
        for _ in range(80):
            res = await self.eval_js("document.readyState")
            if res == "complete":
                break
            await asyncio.sleep(0.15)
        await asyncio.sleep(wait_sec)

    async def eval_js(self, expr: str, await_promise: bool = False) -> Any:
        res = await self.send(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": await_promise},
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    async def screenshot_bytes(self, fmt: str = "png", quality: int = 92) -> bytes:
        params: dict[str, Any] = {"format": fmt, "fromSurface": True}
        if fmt == "jpeg":
            params["quality"] = quality
        res = await self.send("Page.captureScreenshot", params)
        return base64.b64decode(res["data"])


async def capture_live_webapp() -> dict[str, Path]:
    """Capture 6 crisp 2x-retina interactive views of https://ngominhtam1998.github.io/stocktranche/."""
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "web_hero": CAP_DIR / "web_hero.png",
        "web_split2x": CAP_DIR / "web_split2x.png",
        "web_split8x": CAP_DIR / "web_split8x.png",
        "web_collar": CAP_DIR / "web_collar.png",
        "web_matrix": CAP_DIR / "web_matrix.png",
        "web_proof": CAP_DIR / "web_proof.png",
    }

    print(f"[capture] Opening live StockTranche web app: {LIVE_WEB_URL}", flush=True)
    async with CDPBrowser(1520, 890) as br:
        await br.set_viewport(1520, 890, 2.0)
        await br.navigate(LIVE_WEB_URL, wait_sec=2.5)
        await br.eval_js("document.fonts.ready", await_promise=True)
        # Let container breathe cleanly across 1520px desktop width & ensure compare-strip fits inside 890px viewport with zero bottom clipping
        await br.eval_js("""
            (() => {
              const st = document.createElement('style');
              st.textContent = `
                .container, .topbar-inner { max-width: 1460px !important; }
                .hero-header { margin-bottom: 14px !important; padding-bottom: 14px !important; }
                .container { padding-top: 16px !important; }
                .panel { padding: 14px 16px !important; }
                .panel-title-row { margin-bottom: 8px !important; }
                .chart-frame { padding: 8px 10px 4px !important; }
                svg#payoffChart { max-height: 295px !important; }
                .control-box { margin-top: 8px !important; padding: 9px 12px !important; }
                .corp-bar { flex-wrap: nowrap !important; gap: 5px !important; margin-top: 6px !important; }
                .corp-btn { padding: 5px 8px !important; font-size: 11px !important; white-space: nowrap !important; }
                .compare-strip { margin-top: 8px !important; }
                .compare-box { padding: 8px 11px !important; }
                .tranche-cards { margin-top: 10px !important; }
                .conservation-bar { margin-top: 9px !important; padding: 7px 11px !important; }
              `;
              document.head.appendChild(st);
            })()
        """)

        # Wait for mainnet_market.json and sepolia_proof.json to hydrate UI
        for _ in range(30):
            ready = await br.eval_js("""
                (() => {
                  const tok = document.getElementById('kpiTokens')?.textContent || '';
                  const txs = document.getElementById('kpiTxs')?.textContent || '';
                  const chips = document.querySelectorAll('#assetStrip .asset-chip').length;
                  const rows = document.querySelectorAll('#txTableBody tr').length;
                  return tok.includes('100') && txs.includes('32') && chips >= 10 && rows >= 20;
                })()
            """)
            if ready:
                break
            await asyncio.sleep(0.35)
        await asyncio.sleep(0.4)

        async def scroll_to_section(selector: str, extra_pad: int = 12) -> int:
            y = await br.eval_js(f"""
                (() => {{
                  const el = document.querySelector('{selector}');
                  const tb = document.querySelector('.topbar');
                  if (!el) return 0;
                  return Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - (tb ? tb.offsetHeight : 64) - {extra_pad}));
                }})()
            """)
            y_int = int(y or 0)
            await br.eval_js(f"window.scrollTo(0, {y_int})")
            await asyncio.sleep(0.35)
            return y_int

        # 1. Hero + Live KPIs + B20 Selector + NVDAc Waterfall Workbench (set shock +25% so stSNR & stJNR labels are cleanly separated)
        await br.eval_js("""
            (() => {
              const sl = document.getElementById('shockSlider');
              if (sl) { sl.value = '25'; sl.dispatchEvent(new Event('input', { bubbles: true })); }
              window.scrollTo(0, 0);
            })()
        """)
        await asyncio.sleep(0.35)
        files["web_hero"].write_bytes(await br.screenshot_bytes("png"))
        print(f"  captured {files['web_hero'].name} (scrollY=0)", flush=True)

        # 2. Workbench: NVDAc 2:1 Stock Split Immunity (exact Epoch #1 parity: 50/50, +50bps, 0% shock -> Naive $0.00 vs Norm $14,784.88 / $14,637.76)
        await br.eval_js("""
            (() => {
              const chip = document.querySelector('#assetStrip .asset-chip[data-symbol="NVDAc"]');
              if (chip) chip.click();
              const setRange = (id, val) => {
                const el = document.getElementById(id);
                if (!el) return;
                el.value = String(val);
                el.dispatchEvent(new Event('input', { bubbles: true }));
              };
              setRange('shockSlider', 0);
              setRange('seniorShareSlider', 50);
              setRange('couponSlider', 50);
              setRange('unitsSlider', 200);
              const split2 = document.querySelector('#corpButtons .corp-btn[data-corp="split2"]');
              if (split2) split2.click();
            })()
        """)
        await asyncio.sleep(0.45)
        y_wb = await scroll_to_section("#workbench", 10)
        files["web_split2x"].write_bytes(await br.screenshot_bytes("png"))
        split2_read = await br.eval_js("""
            (() => ({
              naiveS: document.getElementById('cmpNaiveSenior')?.textContent,
              naiveJ: document.getElementById('cmpNaiveJunior')?.textContent,
              normS: document.getElementById('cmpNormSenior')?.textContent,
              normJ: document.getElementById('cmpNormJunior')?.textContent
            }))()
        """)
        print(f"  captured {files['web_split2x'].name} (scrollY={y_wb}) | {split2_read}", flush=True)

        # 3. Workbench: SNDKc (8.00x) 8:1 Stock Split Stress Test
        await br.eval_js("""
            (() => {
              const chip = document.querySelector('#assetStrip .asset-chip[data-symbol="SNDKc"]');
              if (chip) chip.click();
              const setRange = (id, val) => {
                const el = document.getElementById(id);
                if (!el) return;
                el.value = String(val);
                el.dispatchEvent(new Event('input', { bubbles: true }));
              };
              setRange('shockSlider', 0);
              setRange('unitsSlider', 200);
              const split8 = document.querySelector('#corpButtons .corp-btn[data-corp="split8"]');
              if (split8) split8.click();
            })()
        """)
        await asyncio.sleep(0.45)
        await scroll_to_section("#workbench", 10)
        files["web_split8x"].write_bytes(await br.screenshot_bytes("png"))
        split8_read = await br.eval_js("""
            (() => ({
              title: document.getElementById('chartTitle')?.textContent,
              naiveJ: document.getElementById('cmpNaiveJunior')?.textContent,
              normJ: document.getElementById('cmpNormJunior')?.textContent
            }))()
        """)
        print(f"  captured {files['web_split8x'].name} | {split8_read}", flush=True)

        # 4. Workbench: SANc (1.0106x) Buffered Collar Note (15% Downside Buffer / +12% Upside Cap at -10% drop)
        await br.eval_js("""
            (() => {
              const chip = document.querySelector('#assetStrip .asset-chip[data-symbol="SANc"]');
              if (chip) chip.click();
              const noneBtn = document.querySelector('#corpButtons .corp-btn[data-corp="none"]');
              if (noneBtn) noneBtn.click();
              const setRange = (id, val) => {
                const el = document.getElementById(id);
                if (!el) return;
                el.value = String(val);
                el.dispatchEvent(new Event('input', { bubbles: true }));
              };
              setRange('shockSlider', -10);
              setRange('unitsSlider', 1000);
            })()
        """)
        await asyncio.sleep(0.45)
        await scroll_to_section("#workbench", 10)
        files["web_collar"].write_bytes(await br.screenshot_bytes("png"))
        collar_read = await br.eval_js("""
            (() => ({
              title: document.getElementById('chartTitle')?.textContent,
              outS: document.getElementById('outSeniorUsd')?.textContent,
              outSRet: document.getElementById('outSeniorRet')?.textContent,
              outJ: document.getElementById('outJuniorUsd')?.textContent,
              outJRet: document.getElementById('outJuniorRet')?.textContent
            }))()
        """)
        print(f"  captured {files['web_collar'].name} | {collar_read}", flush=True)

        # 5. Live Base Mainnet B20 Equity Structured Series Matrix
        y_mat = await scroll_to_section("#series-matrix", 14)
        files["web_matrix"].write_bytes(await br.screenshot_bytes("png"))
        print(f"  captured {files['web_matrix'].name} (scrollY={y_mat})", flush=True)

        # 6. Live Base Sepolia (84532) On-Chain Proof Explorer (5 contracts + 3 epoch/split cards + filtered TXs)
        y_prf = await scroll_to_section("#sepolia-proof", 14)
        files["web_proof"].write_bytes(await br.screenshot_bytes("png"))
        print(f"  captured {files['web_proof'].name} (scrollY={y_prf})", flush=True)

    return files


def build_narration_beats() -> list[dict[str, str]]:
    """5 crisp broadcast beats (~87-91s total) calibrated for en-US-BrianMultilingualNeural."""
    return [
        {
            "id": "beat1",
            "chapter": "01 · B20 Split Crisis",
            "tts": (
                "Coinbase's B-twenty tokenized stocks on Base carry live corporate-action multipliers, "
                "like SanDisk at eight-X and Santander at one-point-zero-one-X. "
                "When a stock splits, raw Chainlink prices drop fifty to eighty-seven percent, "
                "breaking standard vaults. Meet Stock Tranche."
            ),
        },
        {
            "id": "beat2",
            "chapter": "02 · Payoff Workbench",
            "tts": (
                "Stock Tranche builds split-immune Senior and Junior equity tranches "
                "and buffered collar notes natively on Base B-twenty collateral, "
                "pricing multiplier-normalized value. "
                "Toggle a two-to-one Nvidia split or eight-to-one SanDisk split: "
                "naive vaults crush Junior capital to zero dollars, while Stock Tranche preserves "
                "fourteen thousand seven hundred eighty-four dollars Senior and fourteen thousand "
                "six hundred thirty-seven dollars Junior at zero basis points drift. "
                "Switch to Santander Buffered Collar for a fifteen percent downside shield and twelve percent cap."
            ),
        },
        {
            "id": "beat3",
            "chapter": "03 · Live On-Chain Proofs",
            "tts": (
                "The live workbench tracks one hundred Base Mainnet B-twenty stocks, fourteen Chainlink "
                "feeds, and eight active multipliers. "
                "On Base Sepolia, five contracts confirm thirty-two Base Scan transactions: "
                "Epoch One survived a live two-to-one split with zero wei leaked, "
                "and Epoch Two Santander Buffered Collar stays live and active."
            ),
        },
        {
            "id": "beat4",
            "chapter": "04 · Compliance & Audits",
            "tts": (
                "Tranche Policy Registry enforces compliance on-chain, "
                "permanently reverting U.S. addresses with U.S. jurisdiction blocked. "
                "Thirty-five of thirty-five Foundry tests pass "
                "across three thousand seventy-two fuzz and invariant calls, "
                "plus twelve of twelve Node big-integer parity tests."
            ),
        },
        {
            "id": "beat5",
            "chapter": "05 · Live Links",
            "tts": (
                "Built for Base Builder Quest, Stocks Maxxing Season, Track Three: Programmable Stock Markets. "
                "Explore Stock Tranche live and inspect every Base Scan proof on screen."
            ),
        },
    ]


async def synthesize_voice(beats: list[dict[str, str]], run_asr: bool = True) -> dict[str, Any]:
    """Synthesize FREE Edge TTS narration, audit via faster-whisper, mix institutional pad, 2-pass loudnorm."""
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    results = []

    for b in beats:
        mp3 = AUDIO_DIR / f"{b['id']}.mp3"
        ok = False
        for attempt in range(6):
            try:
                comm = edge_tts.Communicate(b["tts"], VOICE, rate=VOICE_RATE)
                with open(mp3, "wb") as f:
                    async for chunk in comm.stream():
                        if chunk["type"] == "audio":
                            f.write(chunk["data"])
                if mp3.exists() and mp3.stat().st_size > 2000:
                    ok = True
                    break
            except Exception as exc:
                print(f"  [tts retry {attempt + 1}] {b['id']}: {exc}", flush=True)
                await asyncio.sleep(1.8 + attempt)
        if not ok:
            raise RuntimeError(f"Edge TTS failed on {b['id']}")
        dur = probe_duration(mp3)
        results.append({**b, "mp3": str(mp3), "duration": round(dur, 3), "asr": ""})
        print(f"  [tts] {b['id']}: {dur:.3f}s", flush=True)
        await asyncio.sleep(0.35)

    if run_asr:
        try:
            from faster_whisper import WhisperModel

            model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
            for r in results:
                pcm = subprocess.check_output(
                    ["ffmpeg", "-v", "error", "-i", r["mp3"], "-ar", "16000", "-ac", "1", "-f", "f32le", "-"]
                )
                audio = np.frombuffer(pcm, dtype=np.float32)
                segs, _ = model.transcribe(audio, language="en")
                r["asr"] = " ".join(s.text.strip() for s in segs)
                print(f"  [asr] {r['id']}: {r['asr']}", flush=True)
        except Exception as exc:
            print(f"  [asr warn] Skipped ASR check: {exc}", flush=True)

    cur = 0.0
    scenes = []
    for i, r in enumerate(results):
        s_start = cur
        pre_pad = 0.20 if i == 0 else 0.28
        post_pad = 1.25 if i == len(results) - 1 else 0.42
        speech_start = round(s_start + pre_pad, 3)
        speech_end = round(speech_start + r["duration"], 3)
        s_end = round(speech_end + post_pad, 3)
        scenes.append(
            {
                "id": r["id"],
                "chapter": r["chapter"],
                "scene_start": round(s_start, 3),
                "speech_start": speech_start,
                "speech_end": speech_end,
                "scene_end": s_end,
                "speech_dur": r["duration"],
                "tts": r["tts"],
                "asr": r["asr"],
                "mp3": r["mp3"],
            }
        )
        cur = s_end

    total_frames = int(round(cur * FPS))
    total_dur = round(total_frames / FPS, 6)
    scenes[-1]["scene_end"] = total_dur

    print(f"[audio] Timeline total: {total_dur:.3f}s ({total_frames} frames @ {FPS}fps)", flush=True)
    for sc in scenes:
        print(f"  {sc['id']} ({sc['chapter']}): [{sc['scene_start']:.2f}s -> {sc['scene_end']:.2f}s]", flush=True)

    # Subtle structured-finance ambient pad (Dm9 -> Bbmaj9 -> Fmaj9 -> Csus2 -> Dm9)
    pad_wav = AUDIO_DIR / "ambient_pad.wav"
    sr = 48000
    n = int(round(total_dur * sr))
    t = np.linspace(0.0, total_dur, n, endpoint=False, dtype=np.float64)
    chords = [
        [73.42, 146.83, 174.61, 220.00, 329.63],  # Dm9
        [58.27, 116.54, 174.61, 220.00, 261.63],  # Bbmaj9
        [87.31, 130.81, 174.61, 220.00, 293.66],  # Fmaj9
        [65.41, 130.81, 146.83, 196.00, 293.66],  # Csus2
        [73.42, 146.83, 220.00, 261.63, 329.63],  # Dm9 resolve
    ]
    seg = total_dur / len(chords)
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)
    for idx, freqs in enumerate(chords):
        c0 = idx * seg
        c1 = (idx + 1) * seg
        fade = 1.6
        env = np.clip((t - (c0 - fade * 0.5)) / fade, 0.0, 1.0) * np.clip(((c1 + fade * 0.5) - t) / fade, 0.0, 1.0)
        env = env * env * (3.0 - 2.0 * env)
        for j, freq in enumerate(freqs):
            amp = 0.22 / (j + 1.0)
            det = 0.0018 * (1 if j % 2 == 0 else -1)
            lfo = 1.0 + 0.09 * np.sin(2.0 * math.pi * (0.13 + 0.03 * j) * t + j)
            left += env * amp * lfo * np.sin(2.0 * math.pi * freq * (1.0 + det) * t + j * 0.8)
            right += env * amp * lfo * np.sin(2.0 * math.pi * freq * (1.0 - det) * t + j * 1.2)

    master_env = np.clip(t / 1.0, 0.0, 1.0) * np.clip((total_dur - t) / 1.6, 0.0, 1.0)
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    gain = 0.032 / peak
    stereo = np.stack(
        [np.clip(left * gain * master_env, -0.95, 0.95), np.clip(right * gain * master_env, -0.95, 0.95)],
        axis=1,
    )
    with wave.open(str(pad_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((stereo * 32767.0).astype(np.int16).tobytes())

    raw_mix = AUDIO_DIR / "raw_mix.wav"
    inputs = ["-i", str(pad_wav)]
    filters = ["[0:a]aresample=48000,aformat=channel_layouts=stereo[bg]"]
    mix_labels = ["[bg]"]
    for i, sc in enumerate(scenes):
        inputs += ["-i", sc["mp3"]]
        delay_ms = int(round(sc["speech_start"] * 1000))
        lbl = f"[v{i + 1}]"
        filters.append(
            f"[{i + 1}:a]aresample=48000,highpass=f=75,aformat=channel_layouts=stereo,adelay={delay_ms}|{delay_ms}{lbl}"
        )
        mix_labels.append(lbl)
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"apad=whole_dur={total_dur:.6f},atrim=0:{total_dur:.6f}[out]"
    )
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(raw_mix),
        ]
    )

    # 2-pass linear loudnorm to -14.0 LUFS, TP -1.5 dBFS
    p1 = subprocess.run(
        ["ffmpeg", "-i", str(raw_mix), "-af", "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    if not m:
        raise RuntimeError(f"loudnorm pass 1 failed:\n{p1.stderr[-800:]}")
    stats = json.loads(m.group(0))

    master_wav = AUDIO_DIR / "master_audio.wav"
    ln_filter = (
        f"loudnorm=I=-14:TP=-1.5:LRA=7:linear=true:"
        f"measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}:"
        f"measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']},apad=whole_dur={total_dur:.6f},atrim=0:{total_dur:.6f}"
    )
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(raw_mix),
            "-af",
            ln_filter,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(master_wav),
        ]
    )

    timeline = {
        "fps": FPS,
        "total_frames": total_frames,
        "total_duration": total_dur,
        "master_wav": str(master_wav),
        "scenes": scenes,
    }
    (AUDIO_DIR / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    return timeline


def to_data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def build_stage_html(pdata: dict[str, Any], timeline: dict[str, Any], captures: dict[str, Path]) -> Path:
    """Build 1920x1080 Slate Obsidian + Sovereign Emerald + Bullion Gold broadcast stage."""
    scenes = timeline["scenes"]
    s1, s2, s3, s4, s5 = scenes
    stats = pdata["market"]["registryStats"]
    proof = pdata["proof"]
    sp = proof["splitProofOnChain"]
    ep1 = proof["epochs"][0]
    ep2 = proof["epochs"][1]

    total_b20 = int(stats["totalB20Tokens"])
    cl_feeds = int(stats["totalChainlinkNavFeeds"])
    active_mults = int(stats["activeCorporateActionMultipliers"])
    total_txs = int(proof["gasSummary"]["txCount"])

    # 5 curated headline confirmed Base Sepolia proof rows straight from sepolia_proof.json
    proof_rows = [
        {
            "tag": "POLICY · #65620525",
            "action": "Non-US Attestation (SG & GB) · US Address Blocked On-Chain",
            "detail": "tx: 0x88697ed6a2b9c28d9a73...5997c74a1368f2 · UsJurisdictionBlocked()",
            "badge": "US REVERT ✓",
            "tone": "rd",
        },
        {
            "tag": "2:1 SPLIT · #65620855",
            "action": "Live NVDAc 2:1 Split (1.000538x → 2.001076x, NAV $147.03 → $73.52)",
            "detail": "tx: 0xc150353a2ee66d8ded0f...322dbb479210 · nav sync: 0x2f20bdb8...f8107f",
            "badge": "0 BPS DRIFT ✓",
            "tone": "gd",
        },
        {
            "tag": "SETTLE #1 · #65621227",
            "action": "Epoch #1 Settled at +10% Rally ($161.8245 Normalized Econ Price)",
            "detail": "tx: 0xfa9cdcdcd4a23656c5ce45516647533564de7d9513fdf617421c48d32aeaa7b6",
            "badge": "0 WEI LEAK ✓",
            "tone": "em",
        },
        {
            "tag": "CLAIMS #1 · #65621249",
            "action": "Senior 91.36 NVDAc (+0.50%) & Junior 108.64 NVDAc (+19.50%) Claimed",
            "detail": "SNR: 0x281fd4b05e47b0e9...69faaa62 · JNR: 0xd8e9a9d3c04aff05...fedaacec8",
            "badge": "200.00 EXACT ✓",
            "tone": "em",
        },
        {
            "tag": "EPOCH #2 · #65621359",
            "action": "SANc Buffered Collar (15% Buf / +12% Cap · 1,000 SANc) Locked 30D",
            "detail": "tx: 0xaf4ee24d50cd6c66fb9d3b55848c9bea68e4d3ba95d80069df7670ffcae3b5f8",
            "badge": "LIVE ACTIVE ✓",
            "tone": "gd",
        },
    ]

    proof_rows_html = "\n".join(
        f"""
        <div class="tx-row" id="txRow{i}">
          <div class="tx-net">{html.escape(r['tag'])}</div>
          <div>
            <div class="tx-act">{html.escape(r['action'])}</div>
            <div class="tx-hash">{html.escape(r['detail'])}</div>
          </div>
          <div class="tx-badge {r['tone']}">{html.escape(r['badge'])}</div>
        </div>
        """
        for i, r in enumerate(proof_rows, 1)
    )

    def split_captions(sc: dict[str, Any], lines: list[str]) -> list[list[Any]]:
        t0, t1 = sc["scene_start"], sc["scene_end"]
        span = t1 - t0
        weights = [max(len(re.sub(r"<[^>]+>", "", ln)), 15) for ln in lines]
        wsum = sum(weights)
        out = []
        acc = t0
        for idx, (ln, w) in enumerate(zip(lines, weights)):
            nxt = t1 if idx == len(lines) - 1 else round(acc + span * (w / wsum), 3)
            out.append([round(acc, 3), nxt, ln])
            acc = nxt
        return out

    captions = (
        split_captions(
            s1,
            [
                'Base B20 equities carry live <span class="gd">corporate-action multipliers</span> (<span class="rd">SNDKc 8.00x</span>, <span class="gd">SANc 1.0106x</span>).',
                'Stock splits slash raw Chainlink NAV by <span class="rd">50%–87.5%</span> — meet <span class="em">StockTranche</span>, built natively for B20.',
            ],
        )
        + split_captions(
            s2,
            [
                'Every epoch prices <span class="em">economicPrice = nav × b20Multiplier / 1e18</span> across <span class="em">stSNR</span> &amp; <span class="gd">stJNR</span>.',
                '<span class="rd">2:1 &amp; 8:1 Split Proof</span>: Naive DeFi wipes Junior to <span class="rd">$0.00</span>; StockTranche holds <span class="em">$14,784.88</span> &amp; <span class="gd">$14,637.76</span> (<span class="em">0 bps</span> drift).',
                '<span class="gd">SANc Buffered Collar</span> shields Senior with a <span class="em">15% downside buffer</span> funded by a <span class="gd">+12% sold call cap</span>.',
            ],
        )
        + split_captions(
            s3,
            [
                f'Live Base Mainnet telemetry across <span class="em">{total_b20} B20 stocks</span>, <span class="gd">{cl_feeds} Chainlink NAVs</span> &amp; <span class="gd">{active_mults} active multipliers</span>.',
                f'<span class="em">5 Base Sepolia contracts · {total_txs} TXs</span>: Epoch #1 settled (<span class="em">0 wei leak</span>) &amp; Epoch #2 <span class="gd">SANc Collar LIVE</span>.',
            ],
        )
        + split_captions(
            s4,
            [
                '<span class="rd">TranchePolicyRegistry</span> enforces Non-US gating on-chain — US addresses revert <span class="rd">UsJurisdictionBlocked()</span>.',
                '<span class="em">35 / 35 Foundry tests PASS</span> (<span class="gd">3,072 fuzz &amp; invariant calls</span>) + <span class="em">12 / 12 Node BigInt parity tests</span>.',
            ],
        )
        + split_captions(
            s5,
            [
                '<span class="gd">Base Builder Quest · Track 3: Programmable Stock Markets</span> — Explore StockTranche live at the links above.',
            ],
        )
    )

    stage_cfg = {
        "total": timeline["total_duration"],
        "boundaries": [s1["scene_start"], s2["scene_start"], s3["scene_start"], s4["scene_start"], s5["scene_start"]],
        "captions": captions,
        "proofCount": len(proof_rows),
    }

    logo_svg_sm = """
      <svg width="24" height="24" viewBox="0 0 32 32" fill="none">
        <path d="M5 21L16 14L27 21L16 27L5 21Z" fill="#d4a843" fill-opacity="0.92"/>
        <path d="M5 13L16 6L27 13L16 19L5 13Z" fill="#10b981"/>
      </svg>
    """
    logo_svg_lg = """
      <svg width="44" height="44" viewBox="0 0 32 32" fill="none">
        <path d="M5 21L16 14L27 21L16 27L5 21Z" fill="#d4a843" fill-opacity="0.95"/>
        <path d="M5 13L16 6L27 13L16 19L5 13Z" fill="#10b981"/>
      </svg>
    """

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1920, initial-scale=1.0" />
<title>StockTranche — 90s Broadcast Demo</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@600;700&display=swap" rel="stylesheet" />
<style>
  :root {{
    --bg: #080b0f;
    --bg2: #0d1218;
    --card: rgba(16, 22, 29, 0.94);
    --card2: rgba(20, 28, 37, 0.96);
    --border: rgba(212, 168, 67, 0.28);
    --border-em: rgba(16, 185, 129, 0.34);
    --emerald: #10b981;
    --emerald-bright: #34d399;
    --emerald-dim: rgba(16, 185, 129, 0.16);
    --gold: #d4a843;
    --gold-bright: #f5c451;
    --gold-dim: rgba(212, 168, 67, 0.17);
    --red: #fb7185;
    --red-strong: #f43f5e;
    --red-dim: rgba(244, 63, 94, 0.18);
    --text: #f1f5f9;
    --muted: #94a3b8;
    --display: 'Space Grotesk', 'Segoe UI', system-ui, sans-serif;
    --sans: 'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif;
    --mono: 'IBM Plex Mono', 'Cascadia Code', Consolas, monospace;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: var(--bg); color: var(--text); font-family: var(--sans);
    -webkit-font-smoothing: antialiased;
  }}
  #bg-canvas {{
    position: absolute; inset: 0;
    background:
      radial-gradient(1080px 620px at 12% 10%, rgba(16, 185, 129, 0.19), transparent 62%),
      radial-gradient(960px 580px at 88% 12%, rgba(212, 168, 67, 0.18), transparent 60%),
      radial-gradient(900px 520px at 50% 100%, rgba(16, 185, 129, 0.10), transparent 65%),
      linear-gradient(180deg, #0b0f14 0%, #070a0e 100%);
  }}
  #bg-grid {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(rgba(212, 168, 67, 0.036) 1px, transparent 1px),
      linear-gradient(90deg, rgba(16, 185, 129, 0.030) 1px, transparent 1px);
    background-size: 56px 56px;
  }}

  /* Top Broadcast Bar */
  .top-bar {{
    position: absolute; top: 0; left: 0; right: 0; height: 62px; padding: 0 40px;
    display: flex; align-items: center; justify-content: space-between;
    background: rgba(9, 13, 18, 0.92); border-bottom: 1px solid rgba(212, 168, 67, 0.28); z-index: 40;
  }}
  .brand-lockup {{ display: flex; align-items: center; gap: 12px; }}
  .brand-mark {{
    width: 38px; height: 38px; border-radius: 10px;
    background: #121820; border: 1.5px solid rgba(212, 168, 67, 0.65);
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 0 22px rgba(212, 168, 67, 0.25);
  }}
  .brand-name {{ font-family: var(--display); font-size: 21px; font-weight: 700; letter-spacing: -0.025em; color: #fff; }}
  .brand-tag {{
    font-family: var(--mono); font-size: 11px; font-weight: 700; color: var(--gold-bright);
    background: var(--gold-dim); border: 1px solid rgba(245, 196, 81, 0.45);
    padding: 3px 10px; border-radius: 999px;
  }}
  .chapter-pills {{ display: flex; align-items: center; gap: 7px; }}
  .ch-pill {{
    font-size: 12px; font-weight: 600; padding: 6px 12px; border-radius: 999px;
    color: var(--muted); background: rgba(16, 22, 30, 0.85); border: 1px solid rgba(255,255,255,0.08);
  }}
  .ch-pill.active {{
    color: #080b0f; background: linear-gradient(90deg, #34d399, #f5c451);
    border-color: #fde68a; box-shadow: 0 0 18px rgba(212, 168, 67, 0.40); font-weight: 700;
  }}
  .ch-pill.done {{
    color: var(--emerald-bright); border-color: rgba(52,211,153,0.45); background: var(--emerald-dim);
  }}
  .live-badge {{
    display: flex; align-items: center; gap: 8px; font-family: var(--mono); font-size: 11.5px; font-weight: 700;
    color: var(--emerald-bright); background: var(--emerald-dim); border: 1px solid rgba(52,211,153,0.45);
    padding: 5px 12px; border-radius: 999px;
  }}
  .pulse-dot {{ width: 8px; height: 8px; border-radius: 50%; background: var(--emerald-bright); box-shadow: 0 0 10px var(--emerald); }}
  .progress-track {{ position: absolute; left: 0; right: 0; bottom: -1px; height: 3px; background: rgba(255,255,255,0.06); }}
  .progress-fill {{ height: 100%; width: 0%; background: linear-gradient(90deg, #10b981, #34d399, #f5c451); }}

  /* Stage */
  .stage {{ position: absolute; top: 62px; left: 0; right: 0; bottom: 82px; padding: 22px 42px 16px 42px; overflow: hidden; }}
  .scene {{ position: absolute; inset: 22px 42px 16px 42px; opacity: 0; pointer-events: none; }}

  /* Browser Mockup */
  .browser-frame {{
    background: #0b0e11; border-radius: 16px; border: 1.5px solid rgba(212, 168, 67, 0.44);
    box-shadow: 0 24px 68px rgba(0,0,0,0.75), 0 0 38px rgba(16, 185, 129, 0.12);
    overflow: hidden; display: flex; flex-direction: column; position: relative;
    align-self: center; width: 100%; aspect-ratio: 1520 / 964; max-height: 100%;
  }}
  .browser-bar {{
    height: 36px; background: #11171e; border-bottom: 1px solid rgba(255,255,255,0.08);
    padding: 0 14px; display: flex; align-items: center; gap: 10px; flex-shrink: 0;
  }}
  .mac-dots {{ display: flex; gap: 6px; }}
  .mac-dots span {{ width: 10px; height: 10px; border-radius: 50%; }}
  .mac-dots .d1 {{ background: #ef4444; }} .mac-dots .d2 {{ background: #f59e0b; }} .mac-dots .d3 {{ background: #10b981; }}
  .url-pill {{
    flex: 1; background: rgba(8,11,15,0.9); border: 1px solid rgba(255,255,255,0.09); border-radius: 7px;
    padding: 3px 12px; font-family: var(--mono); font-size: 11.8px; color: #cbd5e1;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .url-tag {{
    font-family: var(--mono); font-size: 11px; font-weight: 700; padding: 3px 10px; border-radius: 6px;
    background: var(--gold-dim); color: var(--gold-bright); border: 1px solid rgba(245, 196, 81, 0.48); white-space: nowrap;
  }}
  .url-tag.red {{ background: var(--red-dim); color: var(--red); border-color: rgba(251,113,133,0.5); }}
  .url-tag.green {{ background: var(--emerald-dim); color: var(--emerald-bright); border-color: rgba(52,211,153,0.5); }}
  .browser-viewport {{ position: relative; flex: 1; overflow: hidden; background: #0b0e11; }}
  .browser-viewport img {{
    position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; object-position: top center;
    transform-origin: center top;
  }}
  .browser-footer {{
    height: 36px; flex-shrink: 0; padding: 0 16px;
    display: flex; align-items: center; justify-content: space-between;
    background: #10161e; border-top: 1px solid rgba(212, 168, 67, 0.34);
    font-family: var(--mono); font-size: 12px; font-weight: 700; color: var(--gold-bright);
  }}
  .browser-footer.green {{ border-top-color: rgba(52, 211, 153, 0.45); color: var(--emerald-bright); background: rgba(8, 25, 21, 0.96); }}
  .browser-footer.red {{ border-top-color: rgba(251, 113, 133, 0.50); color: var(--red); background: rgba(31, 11, 17, 0.96); }}

  /* Scene 1: Hook & Problem */
  .s1-grid {{ display: grid; grid-template-columns: 655px 1fr; gap: 28px; height: 100%; align-items: stretch; }}
  .s1-left {{ display: flex; flex-direction: column; justify-content: center; gap: 16px; }}
  .eyebrow {{
    display: inline-flex; align-items: center; gap: 8px; align-self: flex-start;
    font-family: var(--mono); font-size: 11.5px; font-weight: 700; letter-spacing: 0.04em;
    color: var(--gold-bright); background: var(--gold-dim); border: 1px solid rgba(245,196,81,0.44);
    padding: 5px 13px; border-radius: 999px;
  }}
  .hero-title {{ font-family: var(--display); font-size: 54px; font-weight: 700; line-height: 1.03; letter-spacing: -0.03em; color: #fff; }}
  .hero-title .grad {{
    background: linear-gradient(90deg, #34d399, #a7f3d0 42%, #f5c451);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }}
  .hero-sub {{ font-size: 17.5px; line-height: 1.48; color: #cbd5e1; }}
  .hero-sub code {{
    font-family: var(--mono); font-size: 15px; color: var(--gold-bright);
    background: rgba(212, 168, 67, 0.16); padding: 2px 7px; border-radius: 5px;
  }}
  .compare-box {{
    display: grid; grid-template-columns: 1fr 26px 1fr; align-items: center; gap: 10px;
    background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px;
  }}
  .cmp h4 {{ font-family: var(--mono); font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 5px; }}
  .cmp.bad h4 {{ color: var(--red); }} .cmp.good h4 {{ color: var(--emerald-bright); }}
  .cmp p {{ font-size: 13.4px; color: #e2e8f0; line-height: 1.38; font-weight: 500; }}
  .cmp-arrow {{ text-align: center; font-size: 22px; font-weight: 700; color: var(--gold-bright); }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
  .kpi-card {{ background: var(--card); border: 1px solid rgba(226, 232, 240, 0.11); border-radius: 13px; padding: 13px 15px; }}
  .kpi-lbl {{ font-family: var(--mono); font-size: 10.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi-val {{ font-family: var(--mono); font-size: 24px; font-weight: 700; margin-top: 4px; color: var(--gold-bright); }}
  .kpi-val.em {{ color: var(--emerald-bright); }}
  .kpi-note {{ font-size: 11.8px; color: #94a3b8; margin-top: 2px; }}
  .ticker-strip {{
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    background: linear-gradient(90deg, rgba(16, 185, 129, 0.18), rgba(212, 168, 67, 0.16));
    border: 1px solid rgba(52, 211, 153, 0.45); border-radius: 12px; padding: 11px 16px; font-family: var(--mono);
  }}
  .ticker-lbl {{ font-size: 11.4px; color: #e2e8f0; font-weight: 600; white-space: nowrap; }}
  .ticker-num {{ font-size: 15px; font-weight: 700; color: var(--emerald-bright); white-space: nowrap; }}

  /* Scene 2 & Scene 3 Shared Two-Column Layout */
  .split-grid {{ display: grid; grid-template-columns: 585px 1fr; gap: 28px; height: 100%; align-items: stretch; }}
  .split-left {{ display: flex; flex-direction: column; justify-content: space-between; gap: 12px; }}
  .sec-head {{ font-family: var(--display); font-size: 33px; font-weight: 700; letter-spacing: -0.025em; line-height: 1.12; color: #fff; }}
  .sec-head .em {{ color: var(--emerald-bright); }}
  .sec-head .gd {{ color: var(--gold-bright); }}
  .step-card {{
    background: var(--card); border: 1.5px solid rgba(226, 232, 240, 0.10); border-radius: 14px; padding: 14px 16px;
  }}
  .step-card.lit-em {{ border-color: var(--emerald-bright); background: rgba(11, 30, 26, 0.94); box-shadow: 0 0 22px rgba(16,185,129,0.22); }}
  .step-card.lit-gd {{ border-color: var(--gold-bright); background: rgba(30, 24, 12, 0.94); box-shadow: 0 0 22px rgba(212,168,67,0.22); }}
  .step-card.lit-rd {{ border-color: var(--red); background: rgba(34, 13, 20, 0.94); box-shadow: 0 0 22px rgba(244,63,94,0.24); }}
  .step-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; gap: 8px; }}
  .step-name {{ font-family: var(--display); font-size: 16px; font-weight: 700; color: #fff; }}
  .step-pill {{ font-family: var(--mono); font-size: 10.8px; font-weight: 700; padding: 3px 9px; border-radius: 999px; background: var(--emerald-dim); color: var(--emerald-bright); white-space: nowrap; }}
  .step-pill.gd {{ background: var(--gold-dim); color: var(--gold-bright); }}
  .step-pill.rd {{ background: var(--red-dim); color: var(--red); }}
  .step-body {{ font-size: 13.4px; line-height: 1.44; color: #cbd5e1; }}
  .step-body code {{ font-family: var(--mono); font-size: 12px; color: var(--gold-bright); background: rgba(255,255,255,0.07); padding: 1px 6px; border-radius: 4px; }}
  .code-box {{
    background: #0a0e13; border: 1px solid rgba(16,185,129,0.34); border-radius: 12px; padding: 12px 15px;
    font-family: var(--mono); font-size: 12.2px; line-height: 1.56; color: #cbd5e1;
  }}
  .code-box .kw {{ color: var(--gold-bright); }} .code-box .fn {{ color: var(--emerald-bright); }} .code-box .cm {{ color: #64748b; }}

  /* Scene 4: Base Sepolia 32-TX Proofs + Foundry 35/35 & Node 12/12 */
  .s4-grid {{ display: grid; grid-template-columns: 930px 1fr; gap: 26px; height: 100%; align-items: stretch; }}
  .s4-left {{ display: flex; flex-direction: column; gap: 13px; }}
  .tx-table {{
    background: var(--card); border: 1.5px solid var(--border); border-radius: 16px; overflow: hidden; flex: 1; display: flex; flex-direction: column;
  }}
  .tx-head {{
    display: grid; grid-template-columns: 185px 1fr 145px; padding: 12px 20px;
    background: rgba(212, 168, 67, 0.14); border-bottom: 1px solid var(--border);
    font-family: var(--mono); font-size: 11.8px; font-weight: 700; color: var(--gold-bright); text-transform: uppercase;
  }}
  .tx-row {{
    display: grid; grid-template-columns: 185px 1fr 145px; padding: 13px 20px; align-items: center;
    border-bottom: 1px solid rgba(255,255,255,0.06); flex: 1;
  }}
  .tx-row:last-child {{ border-bottom: none; }}
  .tx-row.active {{ background: linear-gradient(90deg, rgba(16,185,129,0.18), rgba(212,168,67,0.10)); box-shadow: inset 4px 0 0 #34d399; }}
  .tx-net {{ font-family: var(--mono); font-size: 11.8px; font-weight: 700; color: var(--gold-bright); }}
  .tx-act {{ font-size: 14.2px; font-weight: 700; color: #fff; }}
  .tx-hash {{ font-family: var(--mono); font-size: 11px; color: #94a3b8; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .tx-badge {{
    justify-self: end; font-family: var(--mono); font-size: 10.8px; font-weight: 700; padding: 5px 10px; border-radius: 999px; white-space: nowrap;
  }}
  .tx-badge.em {{ background: var(--emerald-dim); color: var(--emerald-bright); border: 1px solid rgba(52,211,153,0.45); }}
  .tx-badge.gd {{ background: var(--gold-dim); color: var(--gold-bright); border: 1px solid rgba(245,196,81,0.45); }}
  .tx-badge.rd {{ background: var(--red-dim); color: var(--red); border: 1px solid rgba(251,113,133,0.45); }}

  .term-box {{
    background: #0a0e13; border: 1.5px solid rgba(52,211,153,0.40); border-radius: 16px;
    display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 20px 55px rgba(0,0,0,0.65);
  }}
  .term-head {{
    height: 38px; padding: 0 16px; background: #111820; border-bottom: 1px solid rgba(255,255,255,0.08);
    display: flex; align-items: center; justify-content: space-between; font-family: var(--mono); font-size: 11.8px; color: var(--muted);
  }}
  .term-body {{ flex: 1; padding: 15px 19px; font-family: var(--mono); font-size: 12.8px; line-height: 1.48; overflow: hidden; display: flex; flex-direction: column; gap: 9px; }}
  #termScroll {{ flex: 1; display: flex; flex-direction: column; justify-content: space-between; }}
  .term-cmd {{ color: var(--gold-bright); font-weight: 700; flex-shrink: 0; }}
  .t-line {{ color: #d5e2ee; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .t-pass {{ color: var(--emerald-bright); font-weight: 700; }}
  .t-ok {{ color: var(--gold-bright); font-weight: 700; display: inline-block; margin-top: 5px; }}
  .term-foot {{
    padding: 13px 18px; background: rgba(16,185,129,0.12); border-top: 1px solid rgba(52,211,153,0.34);
    display: flex; align-items: center; justify-content: space-between;
  }}
  .pass-big {{ font-family: var(--mono); font-size: 18px; font-weight: 700; color: var(--emerald-bright); }}
  .pass-sub {{ font-size: 11.8px; color: #a7f3d0; margin-top: 2px; }}

  /* Scene 5: Closing CTA */
  .s5-wrap {{
    height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 22px; text-align: center;
  }}
  .s5-wrap .eyebrow {{ align-self: center; }}
  .cta-logo-row {{ display: flex; align-items: center; gap: 18px; }}
  .cta-icon {{
    width: 72px; height: 72px; border-radius: 18px;
    background: #121820; border: 2px solid rgba(245, 196, 81, 0.7);
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 0 42px rgba(212, 168, 67, 0.34), 0 0 22px rgba(16, 185, 129, 0.28);
  }}
  .cta-title {{ font-family: var(--display); font-size: 64px; font-weight: 700; letter-spacing: -0.035em; color: #fff; }}
  .cta-sub {{ font-size: 22px; color: #cbd5e1; max-width: 1300px; line-height: 1.4; }}
  .cta-chips {{ display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; }}
  .cta-chip {{
    font-family: var(--mono); font-size: 13.2px; font-weight: 700; padding: 8px 16px; border-radius: 999px;
    background: var(--emerald-dim); color: var(--emerald-bright); border: 1px solid rgba(52,211,153,0.45);
  }}
  .cta-chip.gd {{ background: var(--gold-dim); color: var(--gold-bright); border-color: rgba(245,196,81,0.48); }}
  .cta-chip.rd {{ background: var(--red-dim); color: var(--red); border-color: rgba(251,113,133,0.45); }}
  .cta-links {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; width: 100%; max-width: 1640px; margin-top: 6px; }}
  .link-card {{
    background: var(--card2); border: 1.5px solid rgba(212,168,67,0.42); border-radius: 16px; padding: 20px 22px; text-align: left;
  }}
  .link-lbl {{ font-family: var(--mono); font-size: 11.8px; color: var(--gold-bright); font-weight: 700; text-transform: uppercase; margin-bottom: 8px; }}
  .link-url {{ font-family: var(--mono); font-size: 14.5px; color: #fff; font-weight: 600; word-break: break-all; }}
  .cta-compliance {{
    font-family: var(--mono); font-size: 12.8px; color: #fecdd3;
    background: rgba(244, 63, 94, 0.12); border: 1px solid rgba(244, 63, 94, 0.42);
    padding: 8px 18px; border-radius: 10px;
  }}

  /* Bottom Subtitle Ribbon */
  .sub-bar {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 82px; padding: 0 42px;
    display: flex; align-items: center; justify-content: center;
    background: linear-gradient(180deg, rgba(8,11,15,0.0), rgba(8,11,15,0.97) 35%); z-index: 45;
  }}
  .sub-pill {{
    background: rgba(13, 19, 26, 0.96); border: 1px solid rgba(212,168,67,0.38); border-radius: 12px;
    padding: 11px 26px; font-size: 19.5px; font-weight: 600; color: #f1f5f9;
    white-space: nowrap; max-width: 1830px; overflow: hidden; text-overflow: ellipsis;
    box-shadow: 0 10px 30px rgba(0,0,0,0.62);
  }}
  .sub-pill .em {{ color: var(--emerald-bright); font-weight: 700; }}
  .sub-pill .gd {{ color: var(--gold-bright); font-weight: 700; }}
  .sub-pill .rd {{ color: var(--red); font-weight: 700; }}
</style>
</head>
<body>
  <div id="bg-canvas"></div>
  <div id="bg-grid"></div>

  <!-- Top Broadcast Bar -->
  <div class="top-bar">
    <div class="brand-lockup">
      <div class="brand-mark">{logo_svg_sm}</div>
      <div class="brand-name">StockTranche</div>
      <div class="brand-tag">Track 3 · Programmable Stock Markets</div>
    </div>
    <div class="chapter-pills">
      <div class="ch-pill active" id="ch1">01 · B20 Split Crisis</div>
      <div class="ch-pill" id="ch2">02 · Payoff Workbench</div>
      <div class="ch-pill" id="ch3">03 · Live On-Chain Proofs</div>
      <div class="ch-pill" id="ch4">04 · Compliance &amp; Audits</div>
      <div class="ch-pill" id="ch5">05 · Live Links</div>
    </div>
    <div class="live-badge"><span class="pulse-dot" id="liveDot"></span>BASE 8453 TELEMETRY · SEPOLIA 84532</div>
    <div class="progress-track"><div class="progress-fill" id="progFill"></div></div>
  </div>

  <div class="stage">
    <!-- SCENE 1: HOOK & PROBLEM (Bright & Sharp at Frame 0!) -->
    <div class="scene" id="scene1" style="opacity:1;">
      <div class="s1-grid">
        <div class="s1-left">
          <div class="eyebrow">● BASE BUILDER QUEST · PROGRAMMABLE STOCK MARKETS ($20K USDC)</div>
          <div class="hero-title">StockTranche<br/><span class="grad">B20 Equity Tranches</span></div>
          <div class="hero-sub">
            Coinbase B20 stocks on Base encode splits &amp; dividends via on-chain multipliers
            (<code>SNDKc 8.00x</code>, <code>PMc 1.56x</code>, <code>SANc 1.0106x</code>).
            StockTranche delivers corporate-action-immune Senior/Junior tranches &amp; buffered collars.
          </div>
          <div class="compare-box">
            <div class="cmp bad">
              <h4>Naive DeFi Vault</h4>
              <p>Reads raw NAV only → <code>2:1</code> or <code>8:1</code> split cuts NAV 50–87.5%, wiping Junior to <strong>$0.00</strong>.</p>
            </div>
            <div class="cmp-arrow">→</div>
            <div class="cmp good">
              <h4>StockTranche (stSNR / stJNR)</h4>
              <p>Snapshots <code>nav × mult / 1e18</code> → <strong>0.00 bps</strong> split drift &amp; <strong>0 wei</strong> waterfall leak.</p>
            </div>
          </div>
          <div class="kpi-row">
            <div class="kpi-card">
              <div class="kpi-lbl">Base B20 Registry</div>
              <div class="kpi-val">{total_b20} / {cl_feeds}</div>
              <div class="kpi-note">B20 stocks &amp; Chainlink NAV</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-lbl">Active Multipliers</div>
              <div class="kpi-val">{active_mults} Live</div>
              <div class="kpi-note">SNDKc 8x · SANc 1.0106x</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-lbl">Split Economic Drift</div>
              <div class="kpi-val em">0.00 bps</div>
              <div class="kpi-note">Proven live on Sepolia</div>
            </div>
          </div>
          <div class="ticker-strip">
            <span class="ticker-lbl">SEPOLIA 2:1 SPLIT · NAIVE $0.00 VS NORM</span>
            <span class="ticker-num">$14,784.88 / $14,637.76 ✓</span>
          </div>
        </div>

        <div class="browser-frame">
          <div class="browser-bar">
            <div class="mac-dots"><span class="d1"></span><span class="d2"></span><span class="d3"></span></div>
            <div class="url-pill">{html.escape(LIVE_WEB_URL)}</div>
            <div class="url-tag green">100 B20 · 14 NAV FEEDS · 32 TXS</div>
          </div>
          <div class="browser-viewport">
            <img id="imgHero" src="{to_data_uri(captures['web_hero'])}" alt="StockTranche Live Interactive App" />
          </div>
          <div class="browser-footer green">
            <span>✓ Live Base Mainnet B20 Selector (NVDAc · SNDKc 8.00x · TSLAc · ANTc · SANc 1.0106x)</span>
            <span>READ-ONLY · $0</span>
          </div>
        </div>
      </div>
    </div>

    <!-- SCENE 2: INTERACTIVE PAYOFF WORKBENCH (2:1 Split -> 8:1 SNDKc Split -> SANc Buffered Collar) -->
    <div class="scene" id="scene2">
      <div class="split-grid">
        <div class="split-left">
          <div>
            <div class="eyebrow" style="margin-bottom:8px;">INTERACTIVE PAYOFF WORKBENCH · EXACT SOLIDITY BIGINT PARITY</div>
            <div class="sec-head">Split-Immune <span class="em">Tranches</span> &amp; <span class="gd">Collars</span></div>
          </div>

          <div class="step-card lit-rd" id="s2Card1">
            <div class="step-top"><div class="step-name">1. NVDAc 2:1 Split — 0 bps Drift Proof</div><span class="step-pill rd">NAIVE JUNIOR $0.00</span></div>
            <div class="step-body">Mid-epoch <code>2:1</code> split halves NAV &amp; doubles multiplier. Naive vault wipes Junior to <code>$0.00 (-100%)</code>; StockTranche preserves exact <code>$14,784.88</code> Senior &amp; <code>$14,637.76</code> Junior.</div>
          </div>

          <div class="step-card" id="s2Card2">
            <div class="step-top"><div class="step-name">2. SNDKc 8:1 Split Stress Test (8.00x)</div><span class="step-pill gd">0 WEI LEAK</span></div>
            <div class="step-body">Even under an extreme <code>8:1</code> SanDisk-class adjustment (<code>-87.5%</code> raw NAV drop), <code>stSNR</code> &amp; <code>stJNR</code> payoff curves hold 100% invariant with exact <code>0 wei</code> conservation.</div>
          </div>

          <div class="step-card" id="s2Card3">
            <div class="step-top"><div class="step-name">3. SANc Buffered Collar Note (1.0106x)</div><span class="step-pill">15% BUF / +12% CAP</span></div>
            <div class="step-body">Defined <code>15.0%</code> downside protection shields Senior principal on a <code>-10%</code> drawdown, funded by selling equity upside beyond <code>+12.0%</code> to Junior underwriters.</div>
          </div>

          <div class="code-box">
            <span class="cm">// StockTrancheEngine.sol — exact corporate-action invariant</span><br/>
            <span class="kw">uint256</span> econPrice = <span class="fn">FullMath.mulDiv</span>(nav8, b20.<span class="fn">multiplier</span>(), <span class="fn">1e18</span>);<br/>
            <span class="cm">// 2:1 or 8:1 split: (nav/k) × (mult*k) == exact 0.00 bps drift</span>
          </div>
        </div>

        <div class="browser-frame">
          <div class="browser-bar">
            <div class="mac-dots"><span class="d1"></span><span class="d2"></span><span class="d3"></span></div>
            <div class="url-pill" id="s2Url">{html.escape(LIVE_WEB_URL)}#workbench — NVDAc 2:1 Split Lab</div>
            <div class="url-tag red" id="s2Tag">2:1 SPLIT · NAIVE $0.00</div>
          </div>
          <div class="browser-viewport">
            <img id="imgSplit2" src="{to_data_uri(captures['web_split2x'])}" alt="NVDAc 2:1 Split Immunity Proof" />
            <img id="imgSplit8" src="{to_data_uri(captures['web_split8x'])}" alt="SNDKc 8:1 Split Immunity Proof" style="opacity:0;" />
            <img id="imgCollar" src="{to_data_uri(captures['web_collar'])}" alt="SANc Buffered Collar Note Payoff Curve" style="opacity:0;" />
          </div>
          <div class="browser-footer red" id="s2Callout">
            <span id="s2CalloutText">Naive Junior Crushed to $0.00 (-100%) · StockTranche Senior $14,784.88 / Junior $14,637.76</span>
            <span id="s2CalloutBadge">0 BPS DRIFT</span>
          </div>
        </div>
      </div>
    </div>

    <!-- SCENE 3: LIVE BASE MAINNET B20 MATRIX & BASE SEPOLIA PROOF EXPLORER -->
    <div class="scene" id="scene3">
      <div class="split-grid">
        <div class="split-left">
          <div>
            <div class="eyebrow" style="margin-bottom:8px;">READ-ONLY BASE MAINNET (8453) · LIVE SEPOLIA (84532)</div>
            <div class="sec-head">Live B20 Matrix &amp; <span class="em">Sepolia Proofs</span></div>
          </div>

          <div class="step-card lit-gd" id="s3Card1">
            <div class="step-top"><div class="step-name">1. Base Mainnet B20 Structured Matrix</div><span class="step-pill gd">100 B20 · 14 NAV</span></div>
            <div class="step-body">Streams live Coinbase B20 registry &amp; Chainlink <code>latestRoundData()</code> across <code>NVDAc</code>, <code>SNDKc 8.00x</code>, <code>TSLAc</code>, <code>MSFTc</code>, <code>ANTc</code>, <code>SANc 1.0106x</code> &amp; <code>PMc 1.56x</code>.</div>
          </div>

          <div class="step-card" id="s3Card2">
            <div class="step-top"><div class="step-name">2. Epoch #1 Settled After Live 2:1 Split</div><span class="step-pill">200.00 NVDAc EXACT</span></div>
            <div class="step-body">Settled post-split <code>+10%</code> rally (<code>$161.8245</code>): Senior claimed <code>{ep1['seniorRawClaimed']} NVDAc (+0.50%)</code>, Junior claimed <code>{ep1['juniorRawClaimed']} NVDAc (+19.50%)</code> — <code>0 wei</code> leak!</div>
          </div>

          <div class="step-card" id="s3Card3">
            <div class="step-top"><div class="step-name">3. Epoch #2 SANc Buffered Collar LIVE</div><span class="step-pill gd">30D ACTIVE · 5 CONTRACTS</span></div>
            <div class="step-body"><code>{ep2['seriesLabel']}</code> locks <code>1,000 SANc</code> at live <code>{ep2['startMultiplier']}x</code> dividend multiplier (<code>15%</code> buffer / <code>+12%</code> cap) on Base Sepolia for judge inspection.</div>
          </div>
        </div>

        <div class="browser-frame">
          <div class="browser-bar">
            <div class="mac-dots"><span class="d1"></span><span class="d2"></span><span class="d3"></span></div>
            <div class="url-pill" id="s3Url">{html.escape(LIVE_WEB_URL)}#series-matrix — Base Mainnet B20 Matrix</div>
            <div class="url-tag" id="s3Tag">100 B20 · 8 MULTIPLIERS</div>
          </div>
          <div class="browser-viewport">
            <img id="imgMatrix" src="{to_data_uri(captures['web_matrix'])}" alt="Base Mainnet B20 Structured Series Matrix" />
            <img id="imgProof" src="{to_data_uri(captures['web_proof'])}" alt="Verified Base Sepolia Proof Explorer" style="opacity:0;" />
          </div>
          <div class="browser-footer" id="s3Callout">
            <span id="s3CalloutText">Base Mainnet Live B20 Series Matrix · Naive -100% vs Normalized Exact</span>
            <span id="s3CalloutBadge">BASE 8453 READ-ONLY</span>
          </div>
        </div>
      </div>
    </div>

    <!-- SCENE 4: LIVE BASE SEPOLIA 32-TX PROOFS + FOUNDRY 35/35 & NODE 12/12 -->
    <div class="scene" id="scene4">
      <div class="s4-grid">
        <div class="s4-left">
          <div>
            <div class="eyebrow" style="margin-bottom:8px;">LIVE BASE SEPOLIA (84532) · 5 CONTRACTS · {total_txs} CONFIRMED BASESCAN TXS</div>
            <div class="sec-head" style="font-size:32px;">Verified On-Chain <span class="gd">BaseScan Ledger</span></div>
          </div>

          <div class="tx-table">
            <div class="tx-head">
              <div>Stage · Block</div>
              <div>Confirmed Base Sepolia Transaction Proof</div>
              <div style="text-align:right;">Invariant</div>
            </div>
            {proof_rows_html}
          </div>
        </div>

        <div class="term-box">
          <div class="term-head">
            <span>forge test --root contracts -vv &amp;&amp; node --test</span>
            <span style="color:var(--emerald-bright); font-weight:700;">0 WARNINGS · 100% PASS</span>
          </div>
          <div class="term-body">
            <div class="term-cmd">$ forge test --root contracts -vv &amp;&amp; node --test engine/tranche.test.mjs</div>
            <div id="termScroll"></div>
          </div>
          <div class="term-foot">
            <div>
              <div class="pass-big">35/35 Foundry · 12/12 Node</div>
              <div class="pass-sub">3,072 fuzz &amp; invariant calls (0 reverts · exact BigInt parity)</div>
            </div>
            <div class="tx-badge em">AUDIT-READY ✓</div>
          </div>
        </div>
      </div>
    </div>

    <!-- SCENE 5: CLOSING CTA & COMPLIANCE -->
    <div class="scene" id="scene5">
      <div class="s5-wrap">
        <div class="eyebrow">● BASE BUILDER QUEST: STOCKS MAXXING SEASON · TRACK 3: PROGRAMMABLE STOCK MARKETS</div>
        <div class="cta-logo-row">
          <div class="cta-icon">{logo_svg_lg}</div>
          <div class="cta-title">StockTranche</div>
        </div>
        <div class="cta-sub">
          Corporate-Action-Immune Senior/Junior Equity Tranches &amp; Buffered Collar Notes Built Natively for Base B20 Stocks
        </div>
        <div class="cta-chips">
          <div class="cta-chip">✓ 35/35 Foundry (3,072 Fuzz &amp; Invariant Calls)</div>
          <div class="cta-chip gd">✓ 12/12 Node BigInt Parity Tests</div>
          <div class="cta-chip">✓ 5 Contracts · 32 Base Sepolia TXs</div>
          <div class="cta-chip rd">✓ 0 bps Split Drift · US Blocked On-Chain</div>
        </div>
        <div class="cta-links">
          <div class="link-card">
            <div class="link-lbl">Live Interactive Workbench</div>
            <div class="link-url">{html.escape(LIVE_WEB_URL)}</div>
          </div>
          <div class="link-card">
            <div class="link-lbl">Open-Source GitHub Repo (MIT)</div>
            <div class="link-url">{html.escape(GITHUB_URL)}</div>
          </div>
          <div class="link-card">
            <div class="link-lbl">Live Base Sepolia Engine (84532)</div>
            <div class="link-url">{html.escape(ENGINE_SCAN_SHORT)}</div>
          </div>
        </div>
        <div class="cta-compliance">
          NON-US TESTNET COMPLIANCE: Read-Only Base Mainnet (8453) Telemetry + Base Sepolia (84532) Testnet Protocol · US Strictly Reverts On-Chain
        </div>
      </div>
    </div>
  </div>

  <!-- Bottom 1-Line Subtitle Ribbon -->
  <div class="sub-bar">
    <div class="sub-pill" id="subPill">{captions[0][2]}</div>
  </div>

<script>
const CFG = {json.dumps(stage_cfg)};
const TEST_LINES = [
  {{ t: 'pass', s: '[PASS] test_PolicyBlocksUSAttestation() &amp; CannotUnblockUS()' }},
  {{ t: 'pass', s: '[PASS] test_B20SplitInvariance2To1And8To1()' }},
  {{ t: 'pass', s: '[PASS] test_B20UsAndUnattestedTransfersRevert()' }},
  {{ t: 'pass', s: '[PASS] test_OracleChainlinkLatestRoundData() &amp; StaleNavReverts()' }},
  {{ t: 'pass', s: '[PASS] test_WaterfallFlatMarketSeniorGetsCoupon()' }},
  {{ t: 'pass', s: '[PASS] test_WaterfallDownsideBuffer20PctDrop()' }},
  {{ t: 'pass', s: '[PASS] test_WaterfallExtremeCrash60PctJuniorWipeout()' }},
  {{ t: 'pass', s: '[PASS] test_WaterfallUpsideRally25PctJuniorLeveraged()' }},
  {{ t: 'pass', s: '[PASS] test_Split2To1ZeroDistortionVsNoSplit()' }},
  {{ t: 'pass', s: '[PASS] test_Split8To1ZeroDistortionSndkcStyle()' }},
  {{ t: 'pass', s: '[PASS] test_DividendMultiplierAlphaSancStyle()' }},
  {{ t: 'pass', s: '[PASS] test_BufferedCollarInsideBufferProtected() &amp; UpsideCap()' }},
  {{ t: 'pass', s: '[PASS] test_MultiDepositorProRataClaimsAndSolvency()' }},
  {{ t: 'pass', s: '[PASS] test_SecurityUsAndUnattestedDepositOrClaimReverts()' }},
  {{ t: 'pass', s: '[PASS] testFuzz_Waterfall + BufferedCollar + SplitInvariance (1,024 runs)' }},
  {{ t: 'pass', s: '[PASS] invariant_VaultCollateralConserved &amp; UsAlwaysIneligible (2,048 calls)' }},
  {{ t: 'pass', s: '[PASS] tranche.test.mjs: 12/12 PASS (BigInt parity + 8:1 SNDKc + SANc div)' }},
  {{ t: 'ok',   s: 'Foundry: 35 passed; 0 failed (3,072 fuzz/inv) · Node Parity: 12/12 PASS' }},
];
document.getElementById('termScroll').innerHTML = TEST_LINES.map(l =>
  l.t === 'ok'
    ? `<div class="t-line"><span class="t-ok">${{l.s}}</span></div>`
    : `<div class="t-line"><span class="t-pass">✓</span> ${{l.s}}</div>`
).join('');

function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}
function smooth(x) {{ const c = clamp(x, 0, 1); return c * c * (3 - 2 * c); }}

window.renderFrame = function(t) {{
  document.getElementById('progFill').style.width = `${{clamp((t / CFG.total) * 100, 0, 100).toFixed(3)}}%`;
  document.getElementById('liveDot').style.opacity = (0.62 + 0.38 * Math.sin(t * 4.5)).toFixed(3);

  const B = CFG.boundaries;
  let sIdx = 0;
  for (let i = B.length - 1; i >= 0; i--) {{
    if (t >= B[i]) {{ sIdx = i; break; }}
  }}
  for (let i = 0; i < 5; i++) {{
    document.getElementById(`ch${{i+1}}`).className = 'ch-pill' + (i === sIdx ? ' active' : (i < sIdx ? ' done' : ''));
    document.getElementById(`scene${{i+1}}`).style.opacity = (i === sIdx) ? '1' : '0';
  }}

  let cap = CFG.captions[CFG.captions.length - 1][2];
  for (const [a, b, h] of CFG.captions) {{
    if (t >= a && t < b) {{ cap = h; break; }}
  }}
  const sub = document.getElementById('subPill');
  if (sub._last !== cap) {{ sub.innerHTML = cap; sub._last = cap; }}

  // Scene 1 subtle Ken Burns zoom on live StockTranche Hero + Workbench
  if (sIdx === 0) {{
    const p = clamp(t / Math.max(B[1], 1), 0, 1);
    document.getElementById('imgHero').style.transform = `scale(${{(1.0 + p * 0.025).toFixed(4)}})`;
  }}

  // Scene 2 crossfade: NVDAc 2:1 Split -> SNDKc 8:1 Split -> SANc Buffered Collar
  if (sIdx === 1) {{
    const dur = B[2] - B[1];
    const lt = t - B[1];
    const p1End = dur * 0.44;
    const p2End = dur * 0.72;
    const i2 = document.getElementById('imgSplit2');
    const i8 = document.getElementById('imgSplit8');
    const iC = document.getElementById('imgCollar');
    const url = document.getElementById('s2Url');
    const tag = document.getElementById('s2Tag');
    const call = document.getElementById('s2Callout');
    const callTxt = document.getElementById('s2CalloutText');
    const callBdg = document.getElementById('s2CalloutBadge');
    const c1 = document.getElementById('s2Card1');
    const c2 = document.getElementById('s2Card2');
    const c3 = document.getElementById('s2Card3');

    if (lt < p1End) {{
      const p = clamp(lt / p1End, 0, 1);
      i2.style.opacity = '1'; i2.style.transform = `scale(${{(1.0 + p * 0.024).toFixed(4)}})`;
      i8.style.opacity = '0'; iC.style.opacity = '0';
      c1.className = 'step-card lit-rd'; c2.className = 'step-card'; c3.className = 'step-card';
      url.textContent = '{LIVE_WEB_URL}#workbench — NVDAc 2:1 Stock Split Lab';
      tag.className = 'url-tag red'; tag.textContent = '2:1 SPLIT · NAIVE $0.00';
      call.className = 'browser-footer red';
      callTxt.textContent = 'Naive Junior Crushed to $0.00 (-100%) · StockTranche Senior $14,784.88 / Junior $14,637.76';
      callBdg.textContent = '0 BPS DRIFT';
    }} else if (lt < p2End) {{
      const f = smooth((lt - p1End) / 0.45);
      const p = clamp((lt - p1End) / (p2End - p1End), 0, 1);
      i2.style.opacity = (1 - f).toFixed(3);
      i8.style.opacity = f.toFixed(3); i8.style.transform = `scale(${{(1.0 + p * 0.024).toFixed(4)}})`;
      iC.style.opacity = '0';
      c1.className = 'step-card'; c2.className = 'step-card lit-gd'; c3.className = 'step-card';
      url.textContent = '{LIVE_WEB_URL}#workbench — SNDKc (8.00x) 8:1 Split Stress Test';
      tag.className = 'url-tag'; tag.textContent = 'SNDKc 8.00x · 8:1 SPLIT';
      call.className = 'browser-footer';
      callTxt.textContent = '8:1 SNDKc Split (-87.5% Raw NAV): StockTranche Holds Exact 0.00 bps & 0 wei Leak';
      callBdg.textContent = 'CONSERVATION EXACT';
    }} else {{
      const f = smooth((lt - p2End) / 0.45);
      const p = clamp((lt - p2End) / Math.max(dur - p2End, 1), 0, 1);
      i2.style.opacity = '0';
      i8.style.opacity = (1 - f).toFixed(3);
      iC.style.opacity = f.toFixed(3); iC.style.transform = `scale(${{(1.0 + p * 0.024).toFixed(4)}})`;
      c1.className = 'step-card'; c2.className = 'step-card'; c3.className = 'step-card lit-em';
      url.textContent = '{LIVE_WEB_URL}#workbench — SANc (1.0106x) Buffered Collar Note';
      tag.className = 'url-tag green'; tag.textContent = '15% BUFFER · +12% CAP';
      call.className = 'browser-footer green';
      callTxt.textContent = 'SANc Buffered Collar (-10% Shock): Senior Principal 100% Protected (+0.00%) Inside 15% Buffer';
      callBdg.textContent = 'BUFFERED COLLAR';
    }}
  }}

  // Scene 3 crossfade: Base Mainnet B20 Matrix -> Live Base Sepolia Proof Explorer
  if (sIdx === 2) {{
    const dur = B[3] - B[2];
    const lt = t - B[2];
    const p1End = dur * 0.45;
    const p2End = dur * 0.74;
    const iM = document.getElementById('imgMatrix');
    const iP = document.getElementById('imgProof');
    const url = document.getElementById('s3Url');
    const tag = document.getElementById('s3Tag');
    const call = document.getElementById('s3Callout');
    const callTxt = document.getElementById('s3CalloutText');
    const callBdg = document.getElementById('s3CalloutBadge');
    const c1 = document.getElementById('s3Card1');
    const c2 = document.getElementById('s3Card2');
    const c3 = document.getElementById('s3Card3');

    if (lt < p1End) {{
      const p = clamp(lt / p1End, 0, 1);
      iM.style.opacity = '1'; iM.style.transform = `scale(${{(1.0 + p * 0.024).toFixed(4)}})`;
      iP.style.opacity = '0';
      c1.className = 'step-card lit-gd'; c2.className = 'step-card'; c3.className = 'step-card';
      url.textContent = '{LIVE_WEB_URL}#series-matrix — Base Mainnet B20 Matrix';
      tag.className = 'url-tag'; tag.textContent = '100 B20 · 8 MULTIPLIERS';
      call.className = 'browser-footer';
      callTxt.textContent = 'Base Mainnet Live B20 Series Matrix · Naive -100% vs Normalized Exact';
      callBdg.textContent = 'BASE 8453 READ-ONLY';
    }} else {{
      const f = smooth((lt - p1End) / 0.45);
      const p = clamp((lt - p1End) / Math.max(dur - p1End, 1), 0, 1);
      iM.style.opacity = (1 - f).toFixed(3);
      iP.style.opacity = f.toFixed(3); iP.style.transform = `scale(${{(1.0 + p * 0.024).toFixed(4)}})`;
      if (lt < p2End) {{
        c1.className = 'step-card'; c2.className = 'step-card lit-em'; c3.className = 'step-card';
        tag.className = 'url-tag green'; tag.textContent = '5 CONTRACTS · 32 TXS';
        call.className = 'browser-footer green';
        callTxt.textContent = 'Epoch #1 Settled (200.00 NVDAc Exact, 0 wei Leak) · US Revert Verified Live';
        callBdg.textContent = 'EPOCH #1 SETTLED';
      }} else {{
        c1.className = 'step-card'; c2.className = 'step-card'; c3.className = 'step-card lit-gd';
        tag.className = 'url-tag'; tag.textContent = 'EPOCH #2 LIVE ACTIVE';
        call.className = 'browser-footer';
        callTxt.textContent = 'Epoch #2 SANc-BufferedCollar-30D-Live (15% Buf / +12% Cap) ACTIVE on Sepolia';
        callBdg.textContent = 'BASE SEPOLIA 84532';
      }}
      url.textContent = '{LIVE_WEB_URL}#sepolia-proof — Verified Base Sepolia Explorer';
    }}
  }}

  // Scene 4 row highlight + terminal progressive reveal
  if (sIdx === 3) {{
    const dur = B[4] - B[3];
    const lt = clamp((t - B[3]) / Math.max(dur, 1), 0, 0.999);
    const activeRow = Math.min(CFG.proofCount, Math.floor(lt * CFG.proofCount) + 1);
    for (let i = 1; i <= CFG.proofCount; i++) {{
      const el = document.getElementById(`txRow${{i}}`);
      if (el) el.className = 'tx-row' + (i === activeRow ? ' active' : '');
    }}
    const nodes = document.getElementById('termScroll').children;
    const vis = Math.min(nodes.length, Math.max(6, Math.floor(6 + lt * (nodes.length - 5))));
    for (let i = 0; i < nodes.length; i++) {{
      nodes[i].style.opacity = i < vis ? '1' : '0.24';
    }}
  }}
}};
</script>
</body>
</html>
"""
    stage_path = BUILD_DIR / "stage.html"
    stage_path.write_text(html_doc, encoding="utf-8")
    return stage_path


async def render_stage_to_mp4(stage_path: Path, timeline: dict[str, Any], preview_only: bool = False) -> None:
    """Render stage.html frames via pure-Python CDP into FFmpeg H.264/AAC MP4."""
    total_frames = int(timeline["total_frames"])
    master_wav = timeline["master_wav"]
    stage_url = stage_path.resolve().as_uri()
    scenes = timeline["scenes"]
    s1, s2, s3, s4, s5 = scenes

    async with CDPBrowser(1920, 1080) as br:
        await br.set_viewport(1920, 1080, 1.0)
        await br.navigate(stage_url, wait_sec=1.2)
        await br.eval_js("document.fonts.ready", await_promise=True)

        if preview_only:
            QA_DIR.mkdir(parents=True, exist_ok=True)
            sample_times = [
                0.0,
                s2["scene_start"] + (s2["scene_end"] - s2["scene_start"]) * 0.18,  # NVDAc 2:1 Split
                s2["scene_start"] + (s2["scene_end"] - s2["scene_start"]) * 0.56,  # SNDKc 8:1 Split
                s2["scene_start"] + (s2["scene_end"] - s2["scene_start"]) * 0.86,  # SANc Collar
                s3["scene_start"] + (s3["scene_end"] - s3["scene_start"]) * 0.20,  # Base Mainnet Matrix
                s3["scene_start"] + (s3["scene_end"] - s3["scene_start"]) * 0.62,  # Sepolia Proof Ep1
                s3["scene_start"] + (s3["scene_end"] - s3["scene_start"]) * 0.88,  # Sepolia Proof Ep2
                s4["scene_start"] + (s4["scene_end"] - s4["scene_start"]) * 0.60,  # 32 TXs + 35/35 Foundry
                s5["scene_start"] + (s5["scene_end"] - s5["scene_start"]) * 0.50,  # Closing CTA
            ]
            from PIL import Image

            thumbs: list[Path] = []
            for idx, sec in enumerate(sample_times, 1):
                await br.eval_js(f"window.renderFrame({sec:.3f})")
                p = QA_DIR / f"preview_{idx}.png"
                p.write_bytes(await br.screenshot_bytes("png"))
                thumbs.append(p)
            sheet = Image.new("RGB", (640 * 3, 360 * 3), (8, 11, 15))
            for i, tp in enumerate(thumbs):
                im = Image.open(tp).convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
                sheet.paste(im, ((i % 3) * 640, (i // 3) * 360))
                im.close()
            sheet.save(QA_DIR / "preview_sheet.jpg", quality=92)
            print(f"[preview] Wrote 9 preview PNGs + preview_sheet.jpg to {QA_DIR}", flush=True)
            return

        DEMO_DIR.mkdir(parents=True, exist_ok=True)
        ff_cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "warning",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-framerate",
            str(FPS),
            "-i",
            "pipe:0",
            "-i",
            master_wav,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-profile:v",
            "high",
            "-level",
            "4.1",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_range",
            "tv",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-shortest",
            str(OUT_MP4),
        ]
        ff = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
        assert ff.stdin is not None
        t0 = time.time()
        try:
            for f in range(total_frames):
                sec = f / FPS
                await br.eval_js(f"window.renderFrame({sec:.6f})")
                frame_bytes = await br.screenshot_bytes("jpeg", quality=92)
                ff.stdin.write(frame_bytes)
                if f % 300 == 0 or f == total_frames - 1:
                    el = time.time() - t0
                    pct = (f + 1) / total_frames * 100.0
                    print(f"  [render] frame {f + 1}/{total_frames} ({pct:.1f}%) in {el:.1f}s", flush=True)
        finally:
            ff.stdin.close()
        rc = ff.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg exited with code {rc}")
        print(f"[render] COMPLETE: {OUT_MP4} ({OUT_MP4.stat().st_size / (1024 * 1024):.2f} MiB)", flush=True)


def run_qa(timeline: dict[str, Any]) -> dict[str, Any]:
    """Run Gate 3 QA: ffprobe sync, ebur128 loudness, filesize < 40 MB, true Frame 0, and 3x3 contact sheet."""
    QA_DIR.mkdir(parents=True, exist_ok=True)
    probe = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(OUT_MP4)],
            text=True,
        )
    )
    v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    v_dur = float(v_stream.get("duration") or probe["format"]["duration"])
    a_dur = float(a_stream.get("duration") or probe["format"]["duration"])
    sync_diff = abs(v_dur - a_dur)
    size_mb = OUT_MP4.stat().st_size / (1024 * 1024)

    eb = subprocess.run(
        ["ffmpeg", "-i", str(OUT_MP4), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    i_match = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", eb.stderr)
    tp_match = re.findall(r"Peak:\s*(-?\d+\.\d+)\s*dBFS", eb.stderr)
    lufs = float(i_match[-1]) if i_match else float("nan")
    peak_dbfs = float(tp_match[-1]) if tp_match else float("nan")

    # True encoded Frame 0
    frame0_path = QA_DIR / "frame0_real_encoded.jpg"
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-i", str(OUT_MP4), "-frames:v", "1", "-q:v", "2", str(frame0_path)]
    )

    # 3x3 Contact Sheet covering all 5 chapters + all interactive captures
    cs_path = QA_DIR / "contact_sheet.jpg"
    scenes = timeline["scenes"]
    s1, s2, s3, s4, s5 = scenes
    sample_times = [
        0.04,
        s2["scene_start"] + (s2["scene_end"] - s2["scene_start"]) * 0.18,
        s2["scene_start"] + (s2["scene_end"] - s2["scene_start"]) * 0.56,
        s2["scene_start"] + (s2["scene_end"] - s2["scene_start"]) * 0.86,
        s3["scene_start"] + (s3["scene_end"] - s3["scene_start"]) * 0.20,
        s3["scene_start"] + (s3["scene_end"] - s3["scene_start"]) * 0.62,
        s3["scene_start"] + (s3["scene_end"] - s3["scene_start"]) * 0.88,
        s4["scene_start"] + (s4["scene_end"] - s4["scene_start"]) * 0.60,
        s5["scene_start"] + (s5["scene_end"] - s5["scene_start"]) * 0.50,
    ]
    thumbs: list[Path] = []
    for idx, ts in enumerate(sample_times, 1):
        ts_clamped = max(0.0, min(v_dur - 0.1, ts))
        tp = QA_DIR / f"_cs_{idx}.jpg"
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{ts_clamped:.3f}",
                "-i",
                str(OUT_MP4),
                "-frames:v",
                "1",
                "-vf",
                "scale=640:360",
                "-q:v",
                "2",
                str(tp),
            ]
        )
        thumbs.append(tp)

    from PIL import Image

    sheet = Image.new("RGB", (640 * 3, 360 * 3), (8, 11, 15))
    for i, tp in enumerate(thumbs):
        im = Image.open(tp)
        sheet.paste(im, ((i % 3) * 640, (i // 3) * 360))
        im.close()
        tp.unlink(missing_ok=True)
    sheet.save(cs_path, quality=92)

    qa = {
        "mp4": str(OUT_MP4),
        "size_mib": round(size_mb, 2),
        "size_bytes": OUT_MP4.stat().st_size,
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "fps": v_stream.get("r_frame_rate"),
        "v_codec": v_stream.get("codec_name"),
        "a_codec": a_stream.get("codec_name"),
        "sample_rate": int(a_stream.get("sample_rate", 0)),
        "video_dur": round(v_dur, 4),
        "audio_dur": round(a_dur, 4),
        "sync_diff": round(sync_diff, 4),
        "lufs": lufs,
        "peak_dbfs": peak_dbfs,
        "frame0": str(frame0_path),
        "contact_sheet": str(cs_path),
        "pass": (
            int(v_stream["width"]) == 1920
            and int(v_stream["height"]) == 1080
            and 75.0 <= v_dur <= 95.0
            and sync_diff <= 0.05
            and (-14.5 <= lufs <= -13.5)
            and (peak_dbfs <= -1.0)
            and size_mb < 40.0
        ),
    }
    (QA_DIR / "qa_report.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")
    print("[qa] REPORT:", json.dumps(qa, indent=2), flush=True)
    if not qa["pass"]:
        raise RuntimeError(f"Gate 3 QA FAILED: {qa}")
    return qa


async def main() -> None:
    parser = argparse.ArgumentParser(description="Build StockTranche 90s broadcast demo MP4.")
    parser.add_argument("--preview", action="store_true", help="Capture + TTS + 9 preview PNGs only.")
    parser.add_argument("--skip-asr", action="store_true", help="Skip faster-whisper ASR audit.")
    parser.add_argument("--reuse-assets", action="store_true", help="Reuse existing captures & audio for fast stage rebuild.")
    args = parser.parse_args()

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    pdata = load_project_data()

    cap_files = {
        "web_hero": CAP_DIR / "web_hero.png",
        "web_split2x": CAP_DIR / "web_split2x.png",
        "web_split8x": CAP_DIR / "web_split8x.png",
        "web_collar": CAP_DIR / "web_collar.png",
        "web_matrix": CAP_DIR / "web_matrix.png",
        "web_proof": CAP_DIR / "web_proof.png",
    }
    if args.reuse_assets and all(p.exists() for p in cap_files.values()):
        print("[capture] Reusing existing captures.", flush=True)
        captures = cap_files
    else:
        captures = await capture_live_webapp()

    tl_path = AUDIO_DIR / "timeline.json"
    if args.reuse_assets and tl_path.exists() and (AUDIO_DIR / "master_audio.wav").exists():
        print("[audio] Reusing existing timeline & master_audio.wav.", flush=True)
        timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    else:
        beats = build_narration_beats()
        timeline = await synthesize_voice(beats, run_asr=not args.skip_asr)

    stage_path = build_stage_html(pdata, timeline, captures)
    await render_stage_to_mp4(stage_path, timeline, preview_only=args.preview)
    if not args.preview:
        run_qa(timeline)


if __name__ == "__main__":
    asyncio.run(main())
