#!/usr/bin/env python3
"""Vertical travel-recap video from a Google Maps Timeline.json export."""
import argparse, bisect, colorsys, datetime as dt, functools, json, math, os, statistics, subprocess, sys, time, urllib.request
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
DRAW_S, ZOOM_S, HOLD_S = 23.0, 2.5, 2.5          # total 28 s
TILE_URL = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"
LAND_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_land.geojson"
CREDIT_SAT = "Sentinel-2 cloudless (s2maps.eu) by EOX · contains modified Copernicus Sentinel data 2016 & 2017"
CREDIT_PLAIN = "Map data: Natural Earth"
# Optional town labels: places.json = [["Name", lat, lon], ...]
PLACES = json.load(open('places.json', encoding='utf-8')) if os.path.exists('places.json') else []

# ---------- data ----------
T = dt.datetime.fromisoformat
def latlng(s): return tuple(float(x.replace('°', '')) for x in s.split(','))
def merc(lat, lon):                                # world coords in 0..1
    s = math.sin(math.radians(lat))
    return ((lon + 180) / 360, 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi))
def dist(a, b):
    p, q = math.radians(a[0]), math.radians(b[0])
    h = math.sin((q-p)/2)**2 + math.cos(p)*math.cos(q)*math.sin(math.radians(b[1]-a[1])/2)**2
    return 12742 * math.asin(math.sqrt(h))

def clean(ll, km):
    """Drop GPS spikes: points that make a route far longer than Google's own distance."""
    length = lambda r: sum(dist(a, b) for a, b in zip(r, r[1:]))
    while len(ll) > 2 and length(ll) > km * 1.3 + 2:
        worst = max(range(1, len(ll)-1), key=lambda i: dist(ll[i-1], ll[i]) + dist(ll[i], ll[i+1]) - dist(ll[i-1], ll[i+1]))
        del ll[worst]
    return ll

def load(path, year):
    seg = json.load(open(path, encoding='utf-8'))['semanticSegments']
    pts = sorted((T(p['time']), latlng(p['point'])) for s in seg for p in s.get('timelinePath', []))
    times = [p[0] for p in pts]
    acts, homes = [], []
    for s in seg:
        t0 = T(s['startTime'])
        if t0.year != year: continue
        v = s.get('visit', {}).get('topCandidate', {})
        if v.get('semanticType') in ('HOME', 'INFERRED_HOME'):
            homes.append(latlng(v['placeLocation']['latLng']))
        if 'activity' in s:
            a = s['activity']
            start, end = latlng(a['start']['latLng']), latlng(a['end']['latLng'])
            i, j = bisect.bisect_left(times, t0), bisect.bisect_right(times, T(s['endTime']))
            km = float(a.get('distanceMeters', 0)) / 1000
            ll = clean([start] + [p for _, p in pts[i:j]] + [end], km)
            acts.append(dict(t=t0, end=end, km=km,
                             xy=np.array([merc(*p) for p in ll])))
    if not acts: sys.exit(f"No journeys found for {year}")
    acts.sort(key=lambda a: a['t'])
    # A "trip" runs from leaving home until getting back.
    home = tuple(statistics.median(h[k] for h in homes) for k in (0, 1)) if homes else None
    trip, away, day = -1, False, None
    for a in acts:
        new = (not away) if home else (a['t'].date() != day)
        trip += new
        day = a['t'].date()
        if home: away = dist(a['end'], home) > 0.5
        a['trip'] = trip
        r, g, b = colorsys.hsv_to_rgb((trip * 0.618034) % 1, 0.75, 1.0)
        a['col'] = (int(r*255), int(g*255), int(b*255))
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(a['xy'], axis=0).T))]
        a['frac'] = d / d[-1] if d[-1] > 0 else np.linspace(0, 1, len(d))
    return acts, trip + 1

# ---------- camera: (centre x, centre y, width in world units) ----------
def fit(xy, pad, min_w):
    lo, hi = xy.min(0), xy.max(0)
    w = max((hi[0]-lo[0])*pad, (hi[1]-lo[1])*pad*W/H, min_w)
    return np.array([(lo[0]+hi[0])/2, (lo[1]+hi[1])/2, w])

# ---------- basemaps ----------
class Satellite:
    credit = CREDIT_SAT
    def __init__(self, cache='tile_cache'):
        self.cache = cache
        self.tile = functools.lru_cache(maxsize=600)(self.tile)   # keep recent tiles decoded
        os.makedirs(cache, exist_ok=True)
    def tile(self, z, x, y):
        f = os.path.join(self.cache, f"{z}_{x}_{y}.jpg")
        if not os.path.exists(f):
            req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={'User-Agent': 'timeline-anim/1.0 (personal)'})
            for n in range(4):
                try:
                    data = urllib.request.urlopen(req, timeout=30).read(); break
                except Exception as e:
                    if n == 3: sys.exit(f"Map download failed: {e}\nCheck your internet, or run with --offline")
                    time.sleep(2**n)
            open(f, 'wb').write(data)
        return np.asarray(Image.open(f).convert('RGB'))
    def render(self, cam):
        cx, cy, w = cam
        z = max(3, min(14, math.ceil(math.log2(W / (w * 256)))))
        n = 256 * 2**z
        x0, y0 = (cx - w/2)*n, (cy - w*H/W/2)*n
        s = w*n / W                                  # source px per output px
        tx0, ty0 = int(x0//256), int(y0//256)
        tx1, ty1 = int((x0 + w*n)//256), int((y0 + w*n*H/W)//256)
        img = np.vstack([np.hstack([self.tile(z, x % 2**z, y) for x in range(tx0, tx1+1)]) for y in range(ty0, ty1+1)])
        M = np.float32([[s, 0, x0 - tx0*256], [0, s, y0 - ty0*256]])
        out = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)
        return (out * 0.8).astype(np.uint8)

class Plain:
    credit = CREDIT_PLAIN
    def __init__(self, acts):
        f = 'ne_10m_land.geojson'
        if not os.path.exists(f): urllib.request.urlretrieve(LAND_URL, f)
        allxy = np.vstack([a['xy'] for a in acts])
        lo, hi = allxy.min(0) - 0.08, allxy.max(0) + 0.08
        self.rings = []
        for ft in json.load(open(f, encoding='utf-8'))['features']:
            g = ft['geometry']
            for poly in ([g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']):
                r = np.array([merc(max(-85, min(85, la)), lo_) for lo_, la in poly[0]])
                if (r.max(0) > lo).all() and (r.min(0) < hi).all(): self.rings.append(r)
    def render(self, cam):
        img = np.full((H, W, 3), (12, 27, 46), np.uint8)
        polys = [to_px(r, cam) for r in self.rings]
        cv2.fillPoly(img, polys, (38, 50, 44), cv2.LINE_AA, 4)
        cv2.polylines(img, polys, True, (90, 125, 130), 2, cv2.LINE_AA, 4)
        return img

def to_px(xy, cam):                                # fixed-point (4 bit) pixel coords
    cx, cy, w = cam
    p = (xy - (cx, cy)) * (W / w) + (W/2, H/2)
    return np.round(np.clip(p, -1e5, 1e5) * 16).astype(np.int32)

# ---------- text ----------
def font(size):
    for f in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "/system/fonts/Roboto-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        try: return ImageFont.truetype(f, size)
        except OSError: pass
    return ImageFont.load_default(size)
F_KM, F_SUB, F_TITLE, F_PLACE, F_CREDIT = font(112), font(36), font(46), font(28), font(17)

def overlay(img, cam, km, sub, title, credit):
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    def text(xy, s, f, anchor='mm'):
        d.text(xy, s, font=f, anchor=anchor, fill='white', stroke_width=3, stroke_fill=(0, 0, 0))
    used = []
    for name, la, lo in PLACES:
        x, y = to_px(np.array([merc(la, lo)]), cam)[0] / 16
        if 20 < x < W-20 and 420 < y < H-80 and all(abs(x-a) > 190 or abs(y-b) > 40 for a, b in used):
            used.append((x, y))
            d.ellipse((x-6, y-6, x+6, y+6), fill='white', outline='black')
            right = x > W-240
            text((x-14 if right else x+14, y), name, F_PLACE, 'rm' if right else 'lm')
    text((W/2, 180), f"{km:,.0f} km", F_KM)
    text((W/2, 265), sub, F_SUB)
    text((W/2, 335), title, F_TITLE)
    text((W/2, H-30), credit, F_CREDIT)
    return np.asarray(im)

# ---------- render ----------
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('timeline'); ap.add_argument('-o', '--out', default='travel_2026.mp4')
    ap.add_argument('--year', type=int, default=2026)
    ap.add_argument('--offline', action='store_true', help='plain map instead of satellite imagery')
    args = ap.parse_args()
    acts, ntrips = load(args.timeline, args.year)
    base = Plain(acts) if args.offline else Satellite()

    weight = np.array([0.6 + math.sqrt(a['km']) * 0.5 for a in acts])
    edges = np.r_[0, np.cumsum(weight)] / weight.sum()
    cum = np.r_[0, np.cumsum([a['km'] for a in acts])]
    min_w = (merc(0, 0.28)[0] - merc(0, 0)[0])            # about 30 km across
    everything = fit(np.vstack([a['xy'] for a in acts]), 1.18, min_w)
    title = f"My Travel Timeline {args.year}"
    total_label = f"{ntrips} trips · {acts[0]['t']:%b} – {acts[-1]['t']:%b} {args.year}"

    try:
        import imageio_ffmpeg; ff = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError: ff = 'ffmpeg'
    enc = subprocess.Popen([ff, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                            '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '21', '-pix_fmt', 'yuv420p',
                            '-movflags', '+faststart', args.out], stdin=subprocess.PIPE)
    nd, nz, nh = int(DRAW_S*FPS), int(ZOOM_S*FPS), int(HOLD_S*FPS)
    cam = last = None
    for f in range(nd + nz + nh):
        if f < nd:
            p = (f + 1) / nd
            i = min(len(acts) - 1, bisect.bisect_right(edges, p) - 1)
            u = min(1.0, (p - edges[i]) / (edges[i+1] - edges[i]))
            a = acts[i]
            head = np.array([np.interp(u, a['frac'], a['xy'][:, k]) for k in (0, 1)])
            part = np.vstack([a['xy'][a['frac'] <= u], head])
            # frame the journeys coming up and just drawn
            j, k = np.searchsorted(edges, [p - 0.012, p + 0.025])
            target = fit(np.vstack([b['xy'] for b in acts[max(0, j-1):max(k, i+1)]]), 1.5, min_w)
            if cam is None: cam = target.copy()
            else:
                cam[:2] += (target[:2] - cam[:2]) * 0.09
                cam[2] *= (target[2] / cam[2]) ** 0.07
            # never let the moving dot leave the safe area
            off = head - cam[:2]
            cam[2] = max(cam[2], abs(off[0]) / 0.42, abs(off[1]) / 0.32 * W / H)
            km = cum[i] + a['km'] * u
            sub = f"{a['t']:%b} {args.year}"
            done = acts[:i]; last = cam.copy()
        else:
            u = min(1.0, (f - nd) / nz); e = u*u*(3 - 2*u)
            w = last[2] * (everything[2] / last[2]) ** e
            r = e if abs(everything[2]-last[2]) < 1e-12 else (w - last[2]) / (everything[2] - last[2])
            cam = np.array([*(last[:2] + (everything[:2] - last[:2]) * r), w])
            done, part, head, km, sub = acts, None, None, cum[-1], total_label

        if f <= nd + nz:                              # the hold frames are identical
            img = np.ascontiguousarray(base.render(cam))
            lines = [(to_px(b['xy'], cam), b['col']) for b in done]
            if part is not None: lines.append((to_px(part, cam), a['col']))
            shadow = img.copy()
            cv2.polylines(shadow, [l for l, _ in lines], False, (0, 0, 0), 8, cv2.LINE_AA, 4)
            img = cv2.addWeighted(shadow, 0.35, img, 0.65, 0)
            for l, col in lines: cv2.polylines(img, [l], False, col, 4, cv2.LINE_AA, 4)
            if head is not None:
                c = tuple(int(v) for v in to_px(head[None], cam)[0])
                cv2.circle(img, c, 15*16, (0, 0, 0), -1, cv2.LINE_AA, 4)
                cv2.circle(img, c, 11*16, (255, 255, 255), -1, cv2.LINE_AA, 4)
            frame = overlay(img, cam, km, sub, title, base.credit)
        enc.stdin.write(frame.tobytes())
        if f % 90 == 0: print(f"frame {f}/{nd+nz+nh}", flush=True)
    enc.stdin.close()
    if enc.wait(): sys.exit("ffmpeg failed")
    print(f"Saved {args.out}: {cum[-1]:,.0f} km, {ntrips} trips")

if __name__ == '__main__': main()
