# Dyson Sphere — 30-second, 11-shot film

Code-generated Blender 5.3.1 / Cycles project. `scripts/build_scene.py` creates
the whole scene (no downloaded models or textures), `scripts/validate.py`
measures the requirements on it, and `.github/workflows/render.yml` renders it.

Output: 2560×1440, 16:9, 24 fps, 720 frames, H.264, BT.709, AgX view, no audio.

## Status

| Item | State |
|---|---|
| Scene build and validation | Run and passing on Blender 5.3.1 (`docs/validation_report.json`) |
| Unit tests (8) | Passing |
| Motion preview of the full edit | Rendered: **384×216, 12 fps, 6 samples** |
| Stills of all 11 shots | Rendered at 640×360 |
| Full-resolution detail | One 640×360 crop of a 1440p frame |
| **Final 2560×1440 film** | **Not rendered** |
| GitHub Actions run | **Not run** (YAML parses; scripts it calls were exercised locally) |

## Layout

```
.github/workflows/render.yml   CI: validate -> render matrix (max 20) -> assemble
config/render.json             resolution, fps, samples, validation thresholds
config/shots.json              the edit: durations, transitions, cameras, fly-bys
config/assets.json             reference hashes, pinned Blender checksum + mirrors
references/                    the five supplied images
scripts/build_scene.py         builds build/dyson.blend
scripts/validate.py            measured requirement checks
scripts/render.py              renders frames of one shot (restart-safe)
scripts/plan_chunks.py         splits frames into CI jobs
scripts/assemble.py            dissolves, encode, output QA
scripts/compare.py             render-vs-reference sheet
scripts/preflight.py           input and Blender checks
scripts/fetch_blender.sh       checksum-verified download with mirrors
scripts/ci_setup.sh, run_local.sh
scripts/dyson/                 geo, materials, rings, hubs, devices, structure,
                               star, ships, cameras, look, gears, timeline ...
tests/test_project.py          timing, chunk coverage, gear meshing, job cap
docs/                          validation report, detail crop
```

## Edit (total exactly 720 frames = 30.000 s)

| Shot | Name | Time (s) | Frames | Seconds | Out | Moving mechanisms | Ships |
|---|---|---|---|---|---|---|---|
| S01 | Arrival | 0.000 – 3.000 | 72 | 3.00 | match cut | 160 | 34 |
| S02 | Crown | 3.000 – 5.750 | 66 | 2.75 | dissolve | 132 | 23 |
| S03 | Collector run | 5.750 – 8.500 | 66 | 2.75 | dissolve | 102 | 29 |
| S04 | Girder approach | 8.500 – 11.250 | 66 | 2.75 | dissolve | 54 | 11 |
| S05 | Drive hub | 11.250 – 13.750 | 60 | 2.50 | dissolve | 41 | 6 |
| S06 | Gear train | 13.750 – 16.500 | 66 | 2.75 | dissolve | 22 | 3 |
| S07 | Iris | 16.500 – 19.250 | 66 | 2.75 | dissolve | 22 | 6 |
| S08 | Maintenance deck | 19.250 – 21.750 | 60 | 2.50 | dissolve | 30 | 5 |
| S09 | Convoy | 21.750 – 24.500 | 66 | 2.75 | dissolve | 63 | 14 |
| S10 | Inside the cage | 24.500 – 27.000 | 60 | 2.50 | dissolve | 18 | 7 |
| S11 | Final reveal | 27.000 – 30.000 | 72 | 3.00 | end | 169 | 53 |

Dissolves are 12 frames, centred on the boundary. The match cut was checked: the
star shifts 4.5 % of frame width and keeps 97 % of its size.

**How mechanisms are counted:** an element must be in frame, not hidden (ray
cast), at least 8 px, and move at least 3 px on screen (at 1440p) with the
camera frozen. A multi-blade iris or a set of four pistons counts once.
Types: spur and pinion gears (tooth-phase locked), bearing drums, iris shutters,
clamp pistons, turbines, IK welding arms, louvre shutters, folding radiators,
tracking dishes, rail trams, strut carriages, solar trackers, radar sweepers,
spinning rings and their rollers (rolling without slip).

## How the references are used

`references/` is read at build time: `scripts/dyson/palette.py` samples the star
gradient, metal, trim, cool accent and sky colours from those pixels. Each shot
names the image it follows, and `compare.py` puts them side by side. The images'
contents are not pasted into the render.

## Run locally

Needs Linux x64, Python 3.10+, ffmpeg.

```bash
pip install -r requirements.txt
export BLENDER=/path/to/blender-5.3.1-linux-x64/blender   # omit to auto-download
scripts/run_local.sh preview      # 640x360
scripts/run_local.sh final        # 2560x1440 (very long on CPU)
```

Single steps:

```bash
$BLENDER -b --factory-startup --python-exit-code 1 --python scripts/build_scene.py -- --out build/dyson.blend
$BLENDER -b build/dyson.blend --python-exit-code 1 --python scripts/validate.py
$BLENDER -b build/dyson.blend --python-exit-code 1 --python scripts/render.py -- --shot S06 --frames 363 --quality final
```

Fast motion preview: add `--step 2 --scale 15 --samples 6` to `render.py` for
every shot, then run `assemble.py --quality preview --step 2 --scale 15`.
On a GPU machine set `DYSON_DEVICE=OPTIX` (or `CUDA`, `HIP`, `ONEAPI`); untested.

## Run on GitHub Actions

1. Commit the folder contents to the root of a repository.
2. Actions → **Render Dyson sphere film** → Run workflow → `preview` first.
3. Download the `film-*` artifact. Then run again with `final`.
4. If jobs fail: **Re-run failed jobs** (finished frames are reused), or start a
   new run with `resume_run_id` (same code and quality only).

### Division, recombination, seams

* Every job renders **whole frames** of one shot (default 4). There are no
  tiles, so there are no spatial seams.
* The scene is built once and the same `.blend` goes to every job, with a fixed
  seed and a checksum-pinned Blender.
* A dissolve's frames are rendered by both neighbouring shots; `assemble.py`
  blends them. 720 output frames need 828 renders, 210 jobs at chunk size 4.
* `assemble.py` refuses to encode if any frame is missing, and then checks frame
  count, size, audio, black frames and clipped highlights.

### Limits, caching, storage

* One run at a time (`concurrency`), one matrix, `max-parallel: 20`.
* The Blender archive is cached. `download.blender.org` sometimes refuses hosted
  runners, so mirrors are tried; set repository variable `BLENDER_URL` to host
  your own copy. The SHA-256 must match.
* Frame artifacts: 5 days. Film: 30 days. A final render produces roughly 4 GB of
  frames. **A private repository on a small storage quota can run out**; check
  yours first.

### Time and cost (estimates, not measured on GitHub)

Measured on the 1-vCPU build machine: about 30 minutes per final frame. Assuming
a 4-vCPU public-repo runner is about 3× faster: ~10 min/frame, ~140 runner-hours,
~7 hours wall time at 20 jobs, and 4-frame jobs well inside the 6-hour limit.
A 2-vCPU private-repo runner could take about twice as long and is billed per
minute (on the order of US$100 at $0.006/min). Run `preview` first, then one
final shot (`shots: S06`), and use its real timings before committing to the film.

## Tuning

* `config/render.json` → `quality.final`: 72 max samples, threshold 0.045. In a
  full-resolution crop this looked the same as 144 samples / 0.02 and was about
  2.2× faster. Raise it if you see denoiser shimmer in motion.
* `config/shots.json`: camera `p0/p1` (position), `t0/t1` (target), `lens`,
  `ships` as `[class, [screen_x, screen_y, depth], [...]]`. Rebuild and validate
  after editing.

## Known gaps

* The references have a softer, brighter star glow, a broader nebula and denser
  surface detail than this build.
* No distant planets; the references show none.
* The preview renders are low-resolution and low-sample. Judge motion from them,
  not final noise or fine detail.
