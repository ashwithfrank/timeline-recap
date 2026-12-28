# 🗺️ Timeline Recap

Turn a Google Maps `Timeline.json` export into a 28-second vertical travel animation on satellite imagery, with a km counter and a colour for each trip.

**Live app:** https://ashwithfrank.github.io/timeline-recap/

## Demo
![Timeline Recap web app playing a year of trips](docs/demo.gif)

[▶ Watch in full quality](https://ashwithfrank.github.io/timeline-recap/demo.mp4) (animation shown at 2× speed)

## Get your data
Android: Settings → Location → Location services → Timeline → Export Timeline data.

## Web app
Choose the file, pick a year, then **Preview** or **Record & download**. Your file stays in the browser; only map tiles are requested from EOX. Output is 720×1280, MP4 or WebM depending on the browser. Recording runs in real time, so keep the tab visible.

## Python script (1080×1920 MP4)
Windows, macOS or Linux:

    pip install -r requirements.txt
    python timeline_anim.py Timeline.json

Android (Termux). Do not `pip install numpy` there:

    pkg update && pkg upgrade
    pkg install x11-repo
    pkg install python python-numpy python-pillow opencv-python ffmpeg
    python timeline_anim.py Timeline.json

Options: `--year 2025`, `--offline` (plain coastline map), `-o name.mp4`.
Town labels (script only): copy `places.example.json` to `places.json` and edit.

## How it works
- Distance is the sum of Google's per-journey distances, walking included.
- A trip runs from leaving your inferred home until you return.
- GPS spikes are removed. Sparse recordings appear as straight lines.

## Deploy the web app
Repository **Settings → Pages → Deploy from a branch → `main` / `docs`**.

## Privacy
Never commit your `Timeline.json` or videos. `.gitignore` excludes the usual names. Routes can reveal where you live.

## Credits and licence
Imagery: [Sentinel-2 cloudless](https://s2maps.eu) by EOX, contains modified Copernicus Sentinel data 2016 & 2017, CC BY 4.0. Offline map: Natural Earth. Code: MIT.
