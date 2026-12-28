"""Rebuild paired CN7NPE previews after scripts/package-usb.ps1 (NumPy, OpenCV, Pillow)."""
import csv
import io
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from typing import NamedTuple
import zipfile

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
CAP = ROOT.parents[1] / "50_captures/261221/VAV_PROBE"
OUT = ROOT.parents[1] / "build-output/vav_previews"
APK = ROOT.parents[1] / ("50_captures/261117/hmg-collect-20261117-154515/"
                         "system-full/system/app/HKMC_RearCamera.apk")
SPRITE = "res/drawable-nodpi/cam_pdw_car_cn7npe.webp"
# Clip stem suffix, session suffix, recording start in session time, forward interval (session ms).
PAIRS = [
    ("133223_343_01", "133222-830-001", 513, None),
    ("133758_705_03", "133758-304-004", 401, (6800, 11200)),
    ("151745_474_01", "151744-893-001", 581, None),
]
# Session times with substantial fused floor and opposite, measured steering.
FLOOR_TIMES_MS = {"133223_343_01": 8500, "133758_705_03": 16000}
S = 80  # pixels/m: display 8 x 9 m, with origin at rear axle
H, W = 720, 640
Y = 4 - (np.arange(W) + .5) / S
X = 5.2 - (np.arange(H) + .5) / S
CAR = (X[:, None] >= -1.070) & (X[:, None] <= 3.640) & (abs(Y) <= 1.020)
FRONT_TRACK_M, REAR_TRACK_M = 1.584, 1.579
BODY_WIDTH_M = 1.825  # Floor outline only; CAR includes the mirrors.
SLATE = np.float32([34, 25, 20])  # BGR


class Tables(NamedTuple):
    cam_x: float
    steer_ratio: float
    fuse: tuple
    wedge: tuple


def load_mesh(classpath, mode):
    b = io.BytesIO(subprocess.check_output(["java", "-cp", classpath, "ReplayMesh", mode]))
    cam_x, sr = struct.unpack(">fd", b.read(12))
    b.read(16)  # fuse bounds

    def array(dtype):
        length, = struct.unpack(">i", b.read(4))
        return np.frombuffer(b.read(length * np.dtype(dtype).itemsize), dtype).astype(dtype[1:])

    f, w, _ = [array(">f4") for _ in range(3)]
    fi, wi = [array(">u2").reshape(-1, 3) for _ in range(2)]
    assert not b.read()
    f = f.reshape(25, 29, 7)
    w = w.reshape(17, 21, 5)
    # Wedge position is stored in viewport NDC, unlike fuse position (metres).
    w[:, :, :2] = np.stack(((w[:, :, 1]+1)*4.5-3.8, -4*w[:, :, 0]), axis=-1)
    return Tables(cam_x, sr, lut(f, fi, cam_x, 320), lut(w, wi, 5.2, H))


def lut(v, indices, top, height):
    """Interpolate UV, alpha, bumper margin and depth on *emitted Java triangles*."""
    nx, ny = v.shape[0]-1, v.shape[1]-1
    xs, ys = -v[:, 0, 0], v[0, :, 1]  # ordered axes
    xx, yy = (np.arange(height)[:, None]+.5)/S-top, Y
    i = np.clip(np.searchsorted(xs, xx)-1, 0, nx-1)
    j = np.clip(np.searchsorted(ys, yy)-1, 0, ny-1)
    a = (xx-xs[i])/(xs[i+1]-xs[i])
    b = (yy-ys[j])/(ys[j+1]-ys[j])
    v0, vi, vj, v1 = v[i,j,2:], v[i+1,j,2:], v[i,j+1,2:], v[i+1,j+1,2:]
    attr = (v0 * (1-np.maximum(a,b))[...,None] + np.maximum(0,a-b)[...,None]*vi
            + np.maximum(0,b-a)[...,None]*vj + np.minimum(a,b)[...,None]*v1).astype("float32")
    emitted = np.zeros((nx,ny,2), bool)
    base = indices[:,0]
    emitted[base//(ny+1), base%(ny+1), (indices[:,1] != base+ny+1).astype(int)] = True
    valid = (a>=0)&(a<=1)&(b>=0)&(b<=1)&emitted[i,j,(a<b).astype(int)]
    # 512x192 encoder: 171px BEV and 341px live. Undo RecordingPolicy.computeLiveCropSpan.
    u = (attr[:,:,0]-.5)*341/min(1,341*720/(192*1280)) + 170.5 - .5
    vpx = (1-attr[:,:,1])*192 - .5
    valid &= (u>=0)&(u<=340)&(vpx>=0)&(vpx<=191)
    alpha = np.where(valid, attr[:,:,2], 0)
    if attr.shape[2] == 5:
        alpha[attr[:,:,3]<=0] = 0
    return (cv.convertMaps(u, vpx, cv.CV_16SC2), alpha, attr[:,:,-1])


def forward(t, interval):
    return interval is not None and interval[0] <= t <= interval[1]


def trajectory(path, interval, steer_ratio):
    x = y = yaw = dist = last_speed = 0.
    rows = []
    last_t = None
    tail = False
    with path.open(newline="") as stream:
        for r in csv.DictReader(stream):
            if r["fn_hex"] != "0x6E":
                continue
            t = int(r["t_ms"])
            rl, rr = float(r["whl_rl"]), float(r["whl_rr"])
            speed = .5*(rl+rr)
            dt = (t-last_t)/1000 if last_t is not None else 0
            if speed > last_speed+.05 or forward(t, interval) != forward(last_t or 0, interval):
                tail = False
            elif .01 < dt and .036 < speed < .75 and last_speed > speed:
                tail |= dt / (3.6/speed - 3.6/last_speed) < .085
            sign = 1 if forward(t, interval) else -1
            v = sign*speed/3.6 if speed >= .20 and not tail else 0.
            sas = float(r["sas_deg"])
            sas_rate = v/2.720 * math.tan(math.radians(sas/steer_ratio))
            whl_rate = sign*(rr-rl)/3.6/1.550
            weight = 0.
            if speed >= 1.2 and abs(sas_rate) >= .04 and .65 <= whl_rate/sas_rate <= 1.45:
                weight = .45 * min(1., (speed-1.2)/1.3)
            dyaw = dt*((1-weight)*sas_rate + weight*whl_rate)
            if 0 < dt < .5:
                x += dt*v*math.cos(yaw+.5*dyaw)
                y += dt*v*math.sin(yaw+.5*dyaw)
                yaw += dyaw
                dist += abs(dt*v)
            rows.append((t,x,y,yaw,dist,abs(v)*3.6,sas))
            last_t, last_speed = t, speed
    return np.array(rows)


def guide_colors(pixels):
    b,g,r = np.moveaxis(pixels.astype(np.float32)/255, -1, 0)
    rb = ((b>.30)&(b-r>.13)&(b-g>.08) | (r>.44)&(g<.46)&(b<.52)&(r-g>.19)&(r-b>.18)&(g-b<.10))
    yl = (r>.45)&(g>.34)&(g-b>.20)&(r-b>.26)&(g-r<.08)&((r-g<.16)|((r-g<.22)&(g-b>.26)&(r-b>.42)))
    return rb, yl


def guides(live):
    """Mask burned-in coloured PGS and its dark halo at the recorded resolution."""
    rb, yl = guide_colors(live)
    solid = cv.erode(yl.astype("uint8"), np.ones((11,13),np.uint8))
    near = cv.dilate((rb|yl).astype("uint8"), np.ones((5,7),np.uint8))
    halo = cv.dilate(near, np.ones((3,3),np.uint8))
    return ((near & ~solid) | (halo & (live.max(axis=2)<92))).astype("uint8")


def samples(live, guide, table, cutoff):
    maps, base_alpha, _ = table
    color = cv.remap(live, *maps, cv.INTER_LINEAR)
    blocked = cv.remap(guide, *maps, cv.INTER_LINEAR)
    alpha = base_alpha * (blocked==0)
    if cutoff == .02:
        alpha[color.min(axis=2)>239] *= .25
    alpha[alpha<cutoff] = 0
    return color, alpha


def smooth(lo, hi, value):
    t = np.clip((value-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)


def taps(image, u, v):
    """Bilinear samples at a sparse set of coordinates; pack into short OpenCV rows."""
    coords = np.column_stack((u, v)).astype("float32")
    grid = np.empty(((len(u)+255)//256, 256, 2), np.float32)
    grid.reshape(-1,2)[:len(u)] = coords
    grid.reshape(-1,2)[len(u):] = 0
    return cv.remap(image, grid, None, cv.INTER_LINEAR).reshape(-1,image.shape[2])[:len(u)]


def bridge(atlas, matrix, footprint, alpha, floor, vis):
    # Offsets are WORLD axes, not screen axes; donors can even be off-screen.
    rows, cols = np.nonzero(footprint & (alpha < .22))
    for radius, diag in ((11,8), (22,16), (40,28)):
        if not len(rows):
            break
        u = matrix[0,0]*cols + matrix[0,1]*rows + matrix[0,2]
        v = matrix[1,0]*cols + matrix[1,1]*rows + matrix[1,2]
        total = np.zeros((len(rows),3), np.float32)
        weight = np.zeros(len(rows), np.float32)
        for dx,dy in ((radius,0),(0,radius),(diag,diag),(diag,-diag)):
            lo,hi = taps(atlas,u-dx,v-dy), taps(atlas,u+dx,v+dy)
            wt = np.minimum(lo[:,3],hi[:,3])
            ok = wt > .20
            total[ok] += .5*wt[ok,None]*(np.clip(lo[ok,:3]/lo[ok,3:],0,255)
                                         + np.clip(hi[ok,:3]/hi[ok,3:],0,255))
            weight[ok] += wt[ok]
        hit = weight >= .01
        iy,ix = rows[hit],cols[hit]
        orig = smooth(.03,.22,alpha[iy,ix,None])
        floor[iy,ix] = total[hit]/weight[hit,None]*(1-orig) + floor[iy,ix]*orig
        vis[iy,ix] = np.maximum(vis[iy,ix],smooth(.16,.38,weight[hit]))
        rows,cols = rows[~hit],cols[~hit]


def wedge_inpaint(live, uv, base, color, alpha):
    rows,cols = np.nonzero((base >= .01) & (alpha == 0))
    cardinal = ((-1,0),(1,0),(0,-1),(0,1))
    crop = min(1.,341*720/(192*1280))
    for k,offsets in ((2.5,cardinal), (4.8,cardinal+((-1,-1),(-1,1),(1,-1),(1,1)))):
        if not len(rows):
            break
        u,v = uv[rows,cols].T
        acc = np.zeros((len(rows),3), np.float32)
        bright = np.zeros_like(acc)
        cnt = np.zeros(len(acc), np.int32)
        cnt_bright = np.zeros_like(cnt)
        for dx,dy in offsets:
            x = u + dx*k*(6/720)*341/crop
            y = v + dy*k*(3.2/240)*192
            c = taps(live,x,y)
            rb,yl = guide_colors(c)
            ok = ~(rb|yl) & (x>=0)&(x<=340)&(y>=0)&(y<=191)
            lit = ok & (c.max(axis=1) >= .24*255)
            acc[ok] += c[ok]
            bright[lit] += c[lit]
            cnt += ok
            cnt_bright += lit
        hit = cnt > 0
        lit = cnt_bright > 0
        color[rows[hit],cols[hit]] = acc[hit]/cnt[hit,None]
        color[rows[lit],cols[lit]] = bright[lit]/cnt_bright[lit,None]
        alpha[rows[hit],cols[hit]] = base[rows[hit],cols[hit]]
        rows,cols = rows[~hit],cols[~hit]


class Pane(NamedTuple):
    rgb: np.ndarray
    measured: np.ndarray      # raw support; estimated colors never count as observations
    visibility: np.ndarray    # display opacity over slate, including both repairs


class World:
    """Unwrapped session-local atlas, so unrelated toroidal tiles never alias."""
    def __init__(self, path, tables):
        self.tables = tables
        hi = path[:,1:3].max(axis=0)+7
        lo = path[:,1:3].min(axis=0)-7
        self.hi = hi
        shape = tuple(np.ceil((hi-lo)*S).astype(int))
        self.rgba = np.zeros((*shape,4), np.float32)  # premultiplied BGR + [0,1] alpha
        self.depth = np.ones(shape,np.float32)
        self.footprint = np.zeros(shape,np.uint8)
        self.wedge_uv = cv.convertMaps(*tables.wedge[0], cv.CV_32FC2)[0]

    def matrix(self, pose, top):
        x,y,h = pose[:3]
        c,s = math.cos(h), math.sin(h)
        # Map local raster pixel centres to world raster pixel centres.
        rot = np.array([[c,s],[-s,c]])
        off = (self.hi[::-1]-[y,x])*S - .5 - rot @ (np.array([4,top])*S-.5)
        return np.column_stack((rot,off))

    def fuse(self, pose, live, mask, fwd):
        color, alpha = samples(live, mask, self.tables.fuse, .02)
        src = np.dstack((color*alpha[:,:,None], alpha))
        matrix = self.matrix(pose,self.tables.cam_x)
        corners = np.float32([[0,0],[W,0],[0,320],[W,320]]) @ matrix[:,:2].T + matrix[:,2]
        x0,y0 = np.floor(corners.min(axis=0)-1).astype(int)
        x1,y1 = np.ceil(corners.max(axis=0)+1).astype(int)
        assert 0<=x0<x1<=self.rgba.shape[1] and 0<=y0<y1<=self.rgba.shape[0]
        matrix[:,2] -= (x0,y0)
        size = (x1-x0,y1-y0)
        support = cv.warpAffine((self.tables.fuse[1]>=.02).astype("uint8"),matrix,size,
                                flags=cv.INTER_NEAREST)
        self.footprint[y0:y1,x0:x1] |= support
        src = cv.warpAffine(src,matrix,size)
        z = cv.warpAffine(self.tables.fuse[2],matrix,size,borderValue=1)
        z = np.clip(z+(.25 if fwd else 0.),.02,.98)
        depth = self.depth[y0:y1,x0:x1]
        dst = self.rgba[y0:y1,x0:x1]
        ok = (src[:,:,3]>=.02)&(z<=depth)
        if fwd:
            dst[ok] += src[ok]*(1-dst[:,:,3][ok,None])
        else:
            dst[ok] = src[ok] + dst[ok]*(1-src[:,:,3][ok,None])
        depth[ok] = z[ok]

    def pane(self, pose, live, mask, repaired=True, grid=False):
        matrix = self.matrix(pose,5.2)
        src = cv.warpAffine(self.rgba,matrix,(W,H),
                            flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP)
        a = src[:,:,3]
        floor = src[:,:,:3]/np.maximum(.035,a[:,:,None])
        vis = smooth(.03,.16,a)
        if repaired:
            footprint = cv.warpAffine(self.footprint,matrix,(W,H),
                                      flags=cv.INTER_NEAREST|cv.WARP_INVERSE_MAP).astype(bool)
            bridge(self.rgba,matrix,footprint,a,floor,vis)
        rgb = floor*vis[:,:,None] + SLATE*(1-vis[:,:,None])
        if grid:
            lines = (np.abs(X-X.round())[:,None] <= .75/S) | (np.abs(Y-Y.round()) <= .75/S)
            rgb[lines] = .70*rgb[lines] + .30*np.array([.42,.32,.24])*255
        # Display-only wedge, never written into the atlas.
        color, b = samples(live, mask, self.tables.wedge, .01)
        filled = (1-(1-a)*(1-b)) >= .16
        if repaired and pose[3] < 1.60:
            missing = (b == 0) & footprint
            wedge_inpaint(live,self.wedge_uv,self.tables.wedge[1],color,b)
            donor = missing & (b > 0)
            raw_vis = smooth(.03,.16,a[donor])
            b[donor] += (1-raw_vis)*np.maximum(0,smooth(.03,.16,b[donor])-b[donor])
        rgb = color*b[:,:,None] + rgb*(1-b[:,:,None])
        return Pane(np.clip(rgb,0,255).astype("uint8"), filled, 1-(1-vis)*(1-b))


def coverage(filled):
    return 100 * filled[~CAR].mean()


def start_measure(world, pose, live, before, after):
    """Same first keyframe, no-guide *alpha* reference (never fuse unmasked color)."""
    matrix = world.matrix(pose, world.tables.cam_x)
    _,base = samples(live,np.zeros(live.shape[:2], np.uint8),world.tables.fuse,.02)
    atlas = cv.warpAffine(base,matrix,world.depth.shape[::-1])
    atlas[atlas<.02] = 0
    view = world.matrix(pose,5.2)
    ref = cv.warpAffine(atlas,view,(W,H),flags=cv.WARP_INVERSE_MAP|cv.INTER_LINEAR)
    roi = (ref >= .16) & ~CAR
    outside = (ref == 0) & (world.tables.wedge[1] < .01)
    bleed = np.count_nonzero(outside & np.any(before.rgb != after.rgb,axis=2))
    empty = [int(np.count_nonzero(roi & (p.visibility == 0))) for p in (before,after)]
    low = [int(np.count_nonzero(roi & (p.visibility < .16))) for p in (before,after)]
    assert empty[0] > 0 and empty[1] == low[1] == bleed == 0, (empty,low,bleed)
    return int(roi.sum()), empty, low, bleed


def parking(panes, clip):
    """Fit the same two side markings on matched scanlines, before any UI is drawn."""
    # Identify the physical white bay lines, not reflections, wheel stops or remnants
    # of the camera's yellow guidelines. Fixed lateral ROIs (m), shared by both meshes.
    bands = {"133223_343_01": ((-1.27,-.92),(1.21,1.56)),
             "133758_705_03": ((-1.55,-1.23),(.86,1.15))}
    if clip not in bands:
        # 151745 is an unmarked outdoor driveway ending at a wall, not a painted bay.
        return [None, None], "No painted bay on the driveway."
    # On each side look for a bright stripe (positive contrast on *both* flanks).
    values = []
    for frame, filled, _ in panes:
        gray = cv.GaussianBlur(cv.cvtColor(frame,cv.COLOR_BGR2GRAY).astype("float32"),(5,5),0)
        points = {}
        for row in np.flatnonzero((X>=-1.5)&(X<=3.5))[::4]:
            for side,(lo,hi) in zip((-1,1),bands[clip]):
                cols = np.flatnonzero((Y>=lo)&(Y<=hi))
                delta = 8  # 10 cm each side of the stripe
                cand = cols[filled[row,cols]&filled[row,cols-delta]&filled[row,cols+delta]]
                if not len(cand):
                    continue
                score = gray[row,cand]-np.maximum(gray[row,cand-delta],gray[row,cand+delta])
                k = score.argmax()
                if score[k] >= 12:
                    # Contrast-weighted centre near the peak, rather than one edge
                    # of a flat-topped bright stripe. Require approximately neutral paint.
                    stripe = (abs(cand-cand[k])<=4) & (score>=.5*score[k])
                    pix = frame[row,cand[k]].astype(int)
                    if max(pix)-min(pix) <= 35:
                        points[row,side] = np.average(Y[cand[stripe]], weights=score[stripe])
        values.append(points)
    keys = sorted(values[0].keys() & values[1].keys())
    # Compare identical left/right pairs at identical longitudinal stations.
    rows = [r for r,s in keys if s==-1 and (r,1) in keys]
    if len(rows)<8 or np.ptp(X[rows])<.75:
        raise ValueError(f"Insufficient paired stripe observations: {len(rows)}")
    keys = [(r,s) for r in rows for s in (-1,1)]
    A = np.array([[1,X[r],s] for r,s in keys])
    result = []
    for pts in values:
        obs = np.array([pts[k] for k in keys])
        coeff = np.linalg.lstsq(A, obs, rcond=None)[0]
        scale = np.hypot(1,coeff[1])
        angles, bends = [], []
        x = X[rows]
        for side in (1, -1):  # +Y is the vehicle's left
            y = np.array([pts[r,side] for r in rows])
            slope = np.polyfit(x,y,1)[0]
            angles.append(math.degrees(math.atan(slope)))
            # Maximum distance of fitted quadratic from its endpoint chord.
            a,b,_ = np.polyfit(x,y,2)
            chord_slope = a*(x.min()+x.max()) + b
            bends.append(100*abs(a)*np.ptp(x)**2/(4*np.hypot(1,chord_slope)))
        result.append((100*np.sqrt(np.mean((obs-A@coeff)**2))/scale, *angles,
                       angles[0]-angles[1], max(bends), 2*coeff[2]/scale))
    return result, f"{len(rows)} matched scanlines (x {x.min():+.2f} to {x.max():+.2f} m)"


def label(im, text, xy, scale=.54, color=(225,232,235)):
    cv.putText(im,text,xy,cv.FONT_HERSHEY_SIMPLEX,scale,color,1,cv.LINE_AA)


def load_sprite(apk):
    if not apk.is_file():
        print("Stock APK absent; rendering rectangle", flush=True)
        return None
    # Only use the threshold to find the content bounds. Preserve the soft alpha
    # inside them, then scale as the renderer does (256x512 texture -> car quad).
    with zipfile.ZipFile(apk) as z, Image.open(io.BytesIO(z.read(SPRITE))) as im:
        rgba = im.convert("RGBA")
    bounds = rgba.getchannel("A").point(lambda a: 255 if a >= 20 else 0).getbbox()
    if bounds is None:
        raise ValueError(f"Empty stock sprite: {SPRITE}")
    ys,xs = np.nonzero(CAR)
    rect = np.s_[ys.min():ys.max()+1, xs.min():xs.max()+1]
    h,w = CAR[rect].shape
    tex = rgba.crop(bounds).resize((256,512), Image.Resampling.BILINEAR)
    pixels = np.asarray(tex.resize((w,h), Image.Resampling.BILINEAR))
    alpha = pixels[:,:,3:4].astype("float32")/255
    print(f"Preview sprite {SPRITE}: {rgba.size}, crop {bounds}, quad {w}x{h}", flush=True)
    return rect, pixels[:,:,2::-1]*alpha, 1-alpha


def paint_car(pane, sprite, opacity):
    if sprite is None:
        pane[CAR] = np.rint(opacity*np.array([110,91,67]) + (1-opacity)*pane[CAR])
    else:
        rect, premul, transmittance = sprite
        if opacity == 1:
            pane[rect] = np.rint(premul + pane[rect]*transmittance)
        else:
            pane[rect] = np.rint(opacity*premul + pane[rect]*(1-opacity*(1-transmittance)))


def draw_floor_button(pane, on):
    """Mirror FloorIconButton's 64 px canvas; supersample only its translucent tile."""
    size, k = 64, 8
    x, y = pane.width - size - 14, 14
    tile = pane.crop((x, y, x+size, y+size)).resize((size*k, size*k), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(tile, "RGBA")

    def box(l, t, r, b):
        # Pillow includes the last pixel; Canvas bounds end at the pixel edge.
        return (round(l*k), round(t*k), round(r*k)-1, round(b*k)-1)

    ink = "#FFFFFF" if on else "#E2E8F0"
    draw.rounded_rectangle(box(1.5, 1.5, 62.5, 62.5), 14*k,
                           fill="#0EA5E9D9" if on else "#0E121ACC")
    half = 1 if on else .75
    draw.rounded_rectangle(box(1.5-half, 1.5-half, 62.5+half, 62.5+half), (14+half)*k,
                           outline="#38BDF8" if on else "#94A3B880", width=round(2*half*k))
    draw.rounded_rectangle(box(21, 12, 43, 52), 6*k, fill="#FFFFFF28" if on else "#E2E8F038")
    half = .75 if on else .5
    for row in (25, 32, 39):
        draw.rectangle(box(24, row-half, 40, row+half), fill="#FFFFFFCC" if on else "#94A3B866")

    # Same clockwise contour, nose-centre origin and continuous 4-on/3-off dash phase.
    points = [(32, 12)]
    for cx, cy, start in ((37, 18, -90), (37, 46, 0), (27, 46, 90), (27, 18, 180)):
        angles = np.radians(np.linspace(start, start+90, 33))
        points.extend(zip(cx + 6*np.cos(angles), cy + 6*np.sin(angles)))
    points.append(points[0])
    px, py = np.asarray(points).T
    length = np.r_[0, np.cumsum(np.hypot(np.diff(px), np.diff(py)))]
    for start in np.arange(0, length[-1], 7):
        end = min(start+4, length[-1])
        samples = np.r_[np.arange(start, end, 1/k), end]
        dash = list(zip(k*np.interp(samples, length, px), k*np.interp(samples, length, py)))
        draw.line(dash, fill=ink, width=round((2 if on else 1.8)*k))
    for wx in (13, 45):
        for wy in (15, 37):
            draw.rounded_rectangle(box(wx, wy, wx+6, wy+12), 2.5*k, fill=ink)
    if on:
        for radius, color in ((2.5, "#FFFFFFAA"), (1.25, ink)):
            draw.ellipse(box(32-radius, 18-radius, 32+radius, 18+radius), fill=color)
    pane.paste(tile.resize((size, size), Image.Resampling.BOX), (x, y))


def tire_perimeter():
    """245/35R19, vehicle-local metres; same arc order as VavGlRenderer."""
    width, length, radius, steps = .245, 19*.0254 + 2*.245*.35, .060, 4
    x, y = length/2-radius, width/2-radius
    for corner, (cx, cy) in enumerate(((-x,y), (-x,-y), (x,-y), (x,y))):
        for step in range(steps+1):
            a = (corner+1+step/steps) * (math.pi/2)
            yield cx+radius*math.cos(a), cy+radius*math.sin(a)


TIRE_PERIMETER = tuple(tire_perimeter())


def floor_comparison(ground, sprite, sas, ratio, fwd, session, t):
    """Same full-resolution BEV in both panes, only vehicle layers and toggle state differ."""
    fonts = Path(os.environ["WINDIR"])/"Fonts"
    def font(px, bold=False):
        return ImageFont.truetype(str(fonts/("malgunbd.ttf" if bold else "malgun.ttf")), px)

    def pixel(x, y):
        return (round((4-y)*S-.5), round((5.2-x)*S-.5))

    ys,xs = np.nonzero(CAR)
    left,top,right,bottom = xs.min(),ys.min(),xs.max(),ys.max()
    steer_deg = np.clip(sas/ratio,-38,38)  # recorded sasOff is zero in both sessions
    a = math.radians(steer_deg)
    base = Image.fromarray(cv.cvtColor(ground,cv.COLOR_BGR2RGB))
    # Same dashed path as the renderer, behind both cars.
    draw = ImageDraw.Draw(base, "RGBA")
    arc_track = FRONT_TRACK_M if fwd else REAR_TRACK_M
    for cy in (arc_track/2, -arc_track/2):
        x0 = 2.720+.05 if fwd else -1.070-.05
        pts = []
        for ds in np.linspace(0, 2 if fwd else -2, 20):
            if abs(a) < .001:
                pts.append(pixel(x0+ds, cy))
            else:
                r = 2.720/math.tan(a)
                c,s = math.cos(ds/r),math.sin(ds/r)
                pts.append(pixel(x0*c-(cy-r)*s, r+x0*s+(cy-r)*c))
        for i in range(0,len(pts),2):
            draw.line(pts[i:i+2], fill=(64,212,255,199) if fwd else (255,196,56,209), width=3)

    result = Image.new("RGB",(2*W,H+106),"#101823")
    caption = ImageDraw.Draw(result)
    for on in (False,True):
        pane = base.copy()
        if on:
            draw = ImageDraw.Draw(pane, "RGBA")
            for cx,track,angle in ((0,REAR_TRACK_M,0), (2.720,FRONT_TRACK_M,a)):
                c,s = math.cos(angle),math.sin(angle)
                for cy in (track/2,-track/2):
                    pts = [pixel(cx+c*dx-s*dy,cy+s*dx+c*dy) for dx,dy in TIRE_PERIMETER]
                    draw.polygon(pts, fill=(26,31,38,245))
                    draw.line(pts+pts[:1], fill=(219,235,250,242), width=2)
        else:
            # Renderer expands and offsets the shadow quad (+0.030,-0.025 NDC).
            alpha = 1-sprite[2][:,:,0] if sprite else CAR[top:bottom+1,left:right+1]
            mask = Image.fromarray(np.uint8(255*.45*alpha)).resize((64,128),Image.Resampling.BILINEAR)
            mask = mask.resize((right-left+14,bottom-top+12),Image.Resampling.BILINEAR)
            pane.paste("black",(left+3,top+4,left+3+mask.width,top+4+mask.height),mask)
        bgr = cv.cvtColor(np.asarray(pane),cv.COLOR_RGB2BGR)
        paint_car(bgr,sprite,.10 if on else 1)
        pane = Image.fromarray(cv.cvtColor(bgr,cv.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pane,"RGBA")
        if on:
            body_cols = np.flatnonzero(abs(Y) <= BODY_WIDTH_M / 2)
            draw.rectangle((body_cols[0],top,body_cols[-1],bottom),outline=(209,230,250,115))
        draw.line([(W-104,H-30),(W-104,H-24),(W-24,H-24),(W-24,H-30)],fill=(219,230,245,217),width=2)
        draw.rounded_rectangle((14,14,261,47),radius=6,fill=(14,18,26,180))
        draw.text((26,31),"VIRTUAL AROUND VIEW",font=font(17,True),anchor="lm",fill="#EBF2FC")
        draw_floor_button(pane, on)
        col = W if on else 0
        result.paste(pane,(col,48))
        caption.text((col+14,24),"바닥뷰 ON · 차체 90% 투명 + 4바퀴 표시" if on else "일반 뷰 · 불투명 차체",
                     font=font(23,True),anchor="lm",fill="#78DCFF" if on else "#E2E8F0")
    caption.text((14,H+62),f"{session}   /   {t/1000:.2f} s   /   SAS {sas:+.1f}° ÷ {ratio:.1f}"
                 f"   /   앞바퀴 {steer_deg:+.1f}°",font=font(17),fill="#DAE7F6")
    caption.text((2*W-14,H+62),"기록 영상 합성 · 실시간 하부 카메라 아님",anchor="ra",font=font(17),fill="#BCCAD9")
    return result


def compose(live, panes, session, t, offset, poses, fwd, kfs, tables, sprite,
            headings=("PREVIOUS","OPTION B")):
    # Full 8 x 9 m panes; headings and metrics outside the measured pixel area.
    canvas = np.full((800,2420,3), (29,23,18),np.uint8)
    canvas[40:760,:1140] = cv.resize(live[:,18:-19],(1140,720))
    label(canvas,"RECORDED REAR CAMERA   /   "+session,(18,27),.7)
    for n,(rgb,filled,_) in enumerate(panes):
        pane = rgb.copy()
        paint_car(pane,sprite,1)
        col = 1140+n*W
        canvas[40:760,col:col+W] = pane
        label(canvas, f"{headings[n]}   X {tables[n].cam_x:.2f} m   "
              f"SR {tables[n].steer_ratio:.1f}   |   {coverage(filled):.1f}% non-car fill", (col+12,27),.65)
    label(canvas, f"Session {t/1000:.2f} s   /   PTS + {offset} ms   /   "
          f"{'FORWARD' if fwd else 'REVERSE'}   /   {poses[1][3]:.2f} m   /   "
          f"before/after yaw {math.degrees(poses[0][2]):+.1f}/{math.degrees(poses[1][2]):+.1f} deg"
          f"   /   {kfs[0]}/{kfs[1]} keyframes",(18,788),.68)
    label(canvas,"Ground-plane simulation   /   filled does not mean clear",(1570,788),.67)
    return canvas


def replay(pair, tables, sprite, tmp):
    clip, suffix, offset, interval = pair
    session = "session-20261221-"+suffix
    paths = [trajectory(CAP/session/"telemetry.csv", interval, table.steer_ratio) for table in tables]
    worlds = [World(path,table) for path,table in zip(paths,tables)]
    cap = cv.VideoCapture(str(CAP/"recordings"/("vav_20261221_"+clip+".mp4")))
    count = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
    assert count>0 and (cap.get(3),cap.get(4)) == (512,192)
    filename = f"sim_{session}.mp4"
    writer = cv.VideoWriter(str(tmp/filename), cv.CAP_MSMF, cv.VideoWriter_fourcc(*"H264"),
                            cap.get(cv.CAP_PROP_FPS), (1210,400))
    if not writer.isOpened():
        raise RuntimeError("H.264/MP4 writer unavailable")
    last_pose = [None, None]
    prev_dir = False
    last_time = [-1000, -1000]
    kf = [0, 0]
    skip = 0
    mid = f"vav_mid_{session}.png"
    start = f"vav_start_{session}.png"
    floor = f"vav_floorview_{session}.png" if clip in FLOOR_TIMES_MS else None
    try:
        for n in range(count):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Missing frame {n}/{count} in {clip}")
            t = cap.get(cv.CAP_PROP_POS_MSEC)+offset
            poses = [np.array([np.interp(t,path[:,0],col) for col in path[:,1:].T]) for path in paths]
            live = frame[:,:341]
            mask = guides(live)
            fwd = forward(t,interval)
            if prev_dir != fwd:
                skip = 2
            prev_dir = fwd
            if skip:
                skip -= 1
            else:
                for i,(world,p) in enumerate(zip(worlds,poses)):
                    prev = last_pose[i]
                    if prev is None or (p[4]>=.2 and t-last_time[i]>=60 and
                            (np.linalg.norm(p[:2]-prev[:2])>=.09 or abs(p[2]-prev[2])>=math.radians(1.5))):
                        world.fuse(p,live,mask,fwd)
                        last_pose[i], last_time[i], kf[i] = p, t, kf[i]+1
            panes = [world.pane(p,live,mask) for world,p in zip(worlds,poses)]
            if floor and t >= FLOOR_TIMES_MS[clip] and not (tmp/floor).exists():
                ground = worlds[1].pane(poses[1],live,mask,grid=True).rgb
                floor_comparison(ground,sprite,poses[1][5],tables[1].steer_ratio,
                                 fwd,session,t).save(tmp/floor)
            if n == 0:
                # Isolate the display change from the unrelated "previous/Option B" calibration comparison.
                old = worlds[1].pane(poses[1],live,mask,repaired=False)
                area,empty,low,bleed = start_measure(worlds[1],poses[1],live,old,panes[1])
                summary = (f"Frame 0, Option B, {area} footprint pixels: "
                           f"slate holes {empty[0]} ({100*empty[0]/area:.3f}%) -> "
                           f"{empty[1]} ({100*empty[1]/area:.3f}%); "
                           f"visibility <16%: {low[0]} ({100*low[0]/area:.3f}%) -> "
                           f"{low[1]} ({100*low[1]/area:.3f}%); exterior changed: {bleed}")
                print(clip, summary, flush=True)
                paired = compose(live,(old,panes[1]),session,t,offset,[poses[1]]*2,
                                 fwd,[kf[1]]*2,[tables[1]]*2,sprite,("NO REPAIR","REPAIRED"))
                if not cv.imwrite(str(tmp/start),paired):
                    raise IOError(start)
            canvas = compose(live,panes,session,t,offset,poses,fwd,kf,tables,sprite)
            if n == count//2 and not cv.imwrite(str(tmp/mid),canvas):
                raise IOError(mid)
            writer.write(cv.resize(canvas,(1210,400),interpolation=cv.INTER_AREA))
    finally:
        cap.release()
        writer.release()
    still = f"vav_final_{session}.png"
    if not cv.imwrite(str(tmp/still),canvas):
        raise IOError(still)
    metrics, support = parking(panes, clip)
    old_metrics, _ = parking([world.pane(p,live,mask,repaired=False)
                              for world,p in zip(worlds,poses)], clip)
    for new,old in zip(metrics,old_metrics):
        if old is not None:
            assert new[0] <= old[0]+.02 and abs(new[-1]-old[-1]) <= .001, (old,new)
    scores = [(coverage(pane.measured),line) for pane,line in zip(panes,metrics)]
    print(clip, count, "frames,", kf, "keyframes;", support, flush=True)
    for mode,(pct,line) in zip(("Previous","Option B"),scores):
        desc = ("RMSE %.3f cm; L/R %+.3f/%+.3f deg; L-R %+.3f deg; bend %.3f cm; width %.3f m" % line
                if line else "no painted lines")
        print(f"  {mode}: {pct:.3f}% non-car fill; {desc}", flush=True)
    return session, filename, still, mid, start, floor, scores, support, count, offset, summary


def index(results, sprite):
    cards = []
    for session,video,still,mid,start,floor,scores,support,count,offset,summary in results:
        rows = ""
        for mode,(pct,metrics) in zip(("Previous wide","Option B wide"),scores):
            line = ("<td>%.3f</td><td>%+.3f</td><td>%+.3f</td><td>%+.3f</td><td>%.3f</td><td>%.3f</td>" % metrics
                    if metrics else '<td colspan="6">N/A — no painted bay</td>')
            rows += f"<tr><th>{mode}</th><td>{pct:.2f}%</td>{line}</tr>"
        comparison = f'<p><a href="{floor}">일반 뷰 / 바닥뷰 ON 비교 (PNG)</a></p>' if floor else ""
        cards.append(f"""<section><h2>{session}</h2>{comparison}<p>{count} frames · PTS + {offset} ms · {support}</p>
<p>{summary.replace('<','&lt;')} · <a href="{start}">Parking start: repair off / on (PNG)</a></p>
<table><tr><th>Profile</th><th>Non-car fill</th><th>RMSE (cm)</th><th>L (°)</th><th>R (°)</th>
<th>L−R (°)</th><th>Bend (cm)</th><th>Width (m)</th></tr>{rows}</table><a href="{mid}">Midpoint PNG</a>
<a href="{still}"><img src="{still}" alt="Final recorded camera and paired bird’s-eye views"></a>
<video controls preload="none" src="{video}"></video> <a href="{video}">MP4 replay</a></section>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8"><title>CN7NPE · 261221 paired replay</title>
<style>body{background:#121920;color:#e5e9ec;font:16px/1.5 system-ui;max-width:1200px;margin:auto;padding:20px}
section{padding:1em 0;border-top:1px solid #49515b}img,video{max-width:100%;margin-top:12px}
video{width:min(100%,800px)}a{color:#8acbff}td,th{padding:.25em .8em;text-align:left}th{color:#9edbca}</style>
<h1>CN7NPE · 261221 calibration comparison</h1>
<p>Left: recorded rear camera. Middle: previous calibration. Right: Option B.
Both wide meshes: fuse 0.20–3.60 m × ±3.80 m; live wedge 0.18–2.80 m × ±2.80 m from each camera.</p>
<p>Flat-ground monocular IPM projects walls, cars and raised obstacles onto the apparent floor.
Filled area is image support, <strong>not free space</strong>. There is no wall segmentation.</p>
<p>Start PNGs hold the Option B calibration, pose and fused keyframe fixed. Frame-0 holes
are zero display opacity over slate inside the non-car, guide-independent fuse footprint
(unmasked reference alpha ≥0.16). Low-opacity counts also include partial fades below 16%.
Exterior changes compare RGB outside both projected footprints. Inpainting estimates appearance;
it does not add observed floor to the atlas or to the coverage and line-fit masks.</p>
<p>Same recorded live pixels, Java mesh triangles, frame PTS and telemetry for both runs.
Previous: FX/FY 378.75/319.81, K1/K2 0.0543/0.1109, effective pitch/roll/yaw 26.45/0/−1.55°,
camera Z/X 0.910/−0.800 m, SR 12.6. Option B: 378.2449/312.1740, 0.0486/0.1185,
25.7049/0.1500/−1.0000°, 0.9137/−1.0300 m, SR 13.2.
Both: CX/CY 635.5/391.82, minVPx 320, WB 2.720 m, effective rear track 1.550 m,
gated wheel-difference weight 0.45. Reverse except 6800–11200 ms of session 133758 (telemetry time).</p>
<p>Coverage is measured on the <b>last frame</b>: pixels with combined atlas + current wedge alpha ≥0.16,
divided by all pixels outside the 4.710 × 2.040 m car footprint in the full 8 × 9 m BEV (80 px/m).
No HUD, car graphics or hole filling count. Parking lines: scan the full x −1.5 to +3.5 m window;
locate neutral paint by two-sided contrast in fixed, visually identified stripe bands shared by both meshes;
fit two parallel straight lines by least squares to the contrast-weighted centres.
RMSE is perpendicular residual; width is perpendicular centre-to-centre separation, not paint thickness.
Independent straight fits give left (+Y) and right angles from +X; negative L−R narrows toward the front.
Bend is the larger of the two perpendicular midpoint bows of independently fitted quadratics against their
endpoint chords over the observed span. Only matched, visible paint is measured, not extrapolated endpoints.
These are image measurements, not errors against a surveyed reference.</p>
<p>The replay samples the compressed 341 × 192 live pane, not raw camera frames. CPU guide masking,
unwrapped atlas and raster resampling approximate GLES; these results are not on-device measurements.
MP4s preserve all source frames at each clip’s average playback rate; pose lookup uses original variable PTS.</p>
""" + f"<p>Car overlay: {SPRITE if sprite is not None else 'rectangle (stock APK absent)'}</p>" + "\n".join(cards) + "</html>\n"


if __name__ == "__main__":
    cv.setNumThreads(2)
    with tempfile.TemporaryDirectory(dir=ROOT/"out") as scratch:
        tmp = Path(scratch)
        classes = ROOT/"out/classes"
        subprocess.run(["javac","-encoding","UTF-8","-cp",str(classes),"-d",scratch,
                        str(ROOT/"tools/ReplayMesh.java")],check=True)
        cp = os.pathsep.join(map(str,(tmp,classes)))
        tables = [load_mesh(cp,m) for m in ("before","after")]
        sprite = load_sprite(APK)
        results = [replay(pair,tables,sprite,tmp) for pair in PAIRS]
        (tmp/"index.html").write_text(index(results,sprite),encoding="utf-8")
        for _,video,still,mid,start,floor,*_ in results:
            for name in (video,still,mid,start,floor):
                if name:
                    (tmp/name).replace(OUT/name)
        (tmp/"index.html").replace(OUT/"index.html")
