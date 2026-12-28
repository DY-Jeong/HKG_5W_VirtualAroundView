package dev.hkgvav.probe;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.ImageFormat;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Zero-copy Camera(0) -> SurfaceTexture -> Mali GLES 2.0 split-screen Virtual Around View bridge (P3).
 * Uses VavGlEngine's persistent EGLContext + Pbuffer surface so Camera(0) capture starts at
 * RearCamera.open() while WindowManager attaches the visible SurfaceView at startPreview().
 */
@SuppressWarnings("deprecation")
public final class VavLiveGlBridge {
    private static final int TYPE_REAR_CAMERA_OVERLAY = 2035;
    private static final int TYPE_SPLIT_FLOATING_OVERLAY = 2045;
    private static final int TYPE_FLOATING_OVERLAY = 2046;

    private static final long POST_RELEASE_SETTLE_MS = 35L;
    private static final long RETRY_WAIT_MS = 350L;
    private static final long RETRY_REOPEN_PAUSE_MS = 80L;
    private static final long FALLBACK_WAIT_MS = 3000L;
    private static final long ORPHAN_ATTACH_TIMEOUT_MS = 5000L;

    private static final Object CAMERA_HW_LOCK = new Object();
    private static volatile boolean cameraClosing;

    public interface FallbackHandler {
        void onFallback(String reason);
    }

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final Object lock = new Object();
    private final AtomicBoolean overlayAttached = new AtomicBoolean(false);

    private ProbeSession session;
    private WindowManager windowManager;
    private SurfaceView surfaceView;
    private View floorButton;
    private int engineGen;
    private SurfaceTexture activeSurfaceTexture;
    private Camera activeCamera;

    private volatile boolean stopped;
    private volatile boolean fallbackInvoked;
    private volatile long availCount;
    private volatile boolean blackFrameDetected;
    private volatile boolean retriedReopen;
    private volatile long overlayAttachedAtMs;
    private volatile int attachedOverlayType = -1;
    private volatile String stCbThreadName = "none";

    private final int cameraId = 0;
    private int previewW = 720;
    private int previewH = 480;
    private int previewFmt = ImageFormat.YUY2;

    public static boolean awaitCameraClosed(long timeoutMs) {
        if (!cameraClosing) return true;
        long deadline = SystemClock.uptimeMillis() + Math.max(0L, timeoutMs);
        synchronized (CAMERA_HW_LOCK) {
            while (cameraClosing) {
                long rem = deadline - SystemClock.uptimeMillis();
                if (rem <= 0L) return false;
                try {
                    CAMERA_HW_LOCK.wait(rem);
                } catch (InterruptedException ignored) {
                    return !cameraClosing;
                }
            }
            return !cameraClosing;
        }
    }

    /**
     * Serializes a one-shot camera HAL operation (e.g. cold-boot prewarm) with open/close locks
     * without holding CAMERA_HW_LOCK monitor during blocking JNI calls.
     */
    public static boolean runWithCameraHwGuard(Runnable op, long postReleaseSettleMs) {
        if (op == null) return false;
        synchronized (CAMERA_HW_LOCK) {
            long deadline = SystemClock.uptimeMillis() + 1500L;
            while (cameraClosing) {
                long rem = deadline - SystemClock.uptimeMillis();
                if (rem <= 0L) return false;
                try {
                    CAMERA_HW_LOCK.wait(rem);
                } catch (InterruptedException ignored) {
                    return false;
                }
            }
            cameraClosing = true;
        }
        try {
            op.run();
            return true;
        } finally {
            if (postReleaseSettleMs > 0L) {
                try {
                    Thread.sleep(postReleaseSettleMs);
                } catch (InterruptedException ignored) {
                }
            }
            synchronized (CAMERA_HW_LOCK) {
                cameraClosing = false;
                CAMERA_HW_LOCK.notifyAll();
            }
        }
    }

    public int attachedOverlayType() {
        return attachedOverlayType;
    }

    public boolean start(final Context ctx, final ProbeSession sess, final ProbeSession.Config cfg,
                         int stockOverlayX, int stockOverlayY,
                         final FallbackHandler fallbackHandler) {
        return start(ctx, sess, cfg, stockOverlayX, stockOverlayY,
                POST_RELEASE_SETTLE_MS, true, false, fallbackHandler);
    }

    public boolean start(final Context ctx, final ProbeSession sess, final ProbeSession.Config cfg,
                         int stockOverlayX, int stockOverlayY,
                         long postReleaseSettleMs, boolean attachOverlayNow,
                         final FallbackHandler fallbackHandler) {
        return start(ctx, sess, cfg, stockOverlayX, stockOverlayY,
                postReleaseSettleMs, attachOverlayNow, false, fallbackHandler);
    }

    public boolean start(final Context ctx, final ProbeSession sess, final ProbeSession.Config cfg,
                         int stockOverlayX, int stockOverlayY,
                         long postReleaseSettleMs, boolean attachOverlayNow,
                         boolean forceAboveStock,
                         final FallbackHandler fallbackHandler) {
        if (ctx == null || sess == null) {
            return false;
        }
        this.session = sess;
        this.stopped = false;
        this.fallbackInvoked = false;
        this.availCount = 0L;
        this.blackFrameDetected = false;
        this.retriedReopen = false;
        this.overlayAttached.set(false);
        this.overlayAttachedAtMs = 0L;
        this.attachedOverlayType = -1;
        this.stCbThreadName = "none";

        sess.setActiveCallbackKind("vav_live_gl");

        final VavGlEngine engine = VavGlEngine.get();
        final int[] genBox = new int[1];
        VavGlRenderer.Callbacks cb = new VavGlRenderer.Callbacks() {
            @Override
            public void onSurfaceTextureReady(final SurfaceTexture st) {
                st.setOnFrameAvailableListener(new SurfaceTexture.OnFrameAvailableListener() {
                    @Override
                    public void onFrameAvailable(SurfaceTexture surfaceTexture) {
                        long nowMs = SystemClock.uptimeMillis();
                        if ("none".equals(stCbThreadName)) {
                            stCbThreadName = Thread.currentThread().getName();
                        }
                        int prevPending = engine.renderer().markFrameArrived();
                        sess.perf().onFrameArrival(prevPending >= 2, nowMs);
                        long c = ++availCount;
                        if (c == 1L) {
                            sess.perf().markFirstAvail(nowMs, retriedReopen);
                            sess.addEvent("vav_gl_first_frame stCb=" + stCbThreadName);
                        }
                        if (!stopped) {
                            engine.notifyFrameAvailable(genBox[0]);
                        }
                    }
                });
                synchronized (lock) {
                    activeSurfaceTexture = st;
                    lock.notifyAll();
                }
            }

            @Override
            public void onBlackFrameDetected() {
                blackFrameDetected = true;
                sess.addEvent("vav_gl_black_frame_detected");
            }

            @Override
            public void onFrame30Reached() {
                if (sess.isPersistSession()) {
                    sess.requestSurfaceFlingerDumpAsync();
                }
            }

            @Override
            public void onGlError(String detail) {
                RearCameraHooks.logBoot("VavGlEngine err: " + detail);
                if (cfg.autoFallback) {
                    triggerFallbackAsync(fallbackHandler, "vav_gl_err");
                }
            }
        };
        int gen = engine.beginSession(ctx, sess.odometry(), sess, cb);
        genBox[0] = gen;
        synchronized (lock) {
            this.engineGen = gen;
        }

        launchCameraOpenThread(sess, cfg, postReleaseSettleMs, fallbackHandler);

        if (attachOverlayNow) {
            attachOverlayWindow(ctx, sess, cfg, stockOverlayX, stockOverlayY, forceAboveStock, fallbackHandler);
        }
        return true;
    }

    public void attachOverlayWindow(final Context ctx, final ProbeSession sess, final ProbeSession.Config cfg,
                                    int stockOverlayX, int stockOverlayY,
                                    final FallbackHandler fallbackHandler) {
        attachOverlayWindow(ctx, sess, cfg, stockOverlayX, stockOverlayY, false, fallbackHandler);
    }

    public void attachOverlayWindow(final Context ctx, final ProbeSession sess, final ProbeSession.Config cfg,
                                    int stockOverlayX, int stockOverlayY,
                                    final boolean forceAboveStock,
                                    final FallbackHandler fallbackHandler) {
        if (ctx == null || sess == null || stopped) return;
        if (!overlayAttached.compareAndSet(false, true)) return;

        final boolean fullscreen = "fullscreen_split".equals(cfg.layoutMode);
        final int ovX = fullscreen ? 0 : (stockOverlayX >= 0 ? stockOverlayX : 140);
        final int ovY = fullscreen ? 0 : (stockOverlayY >= 0 ? stockOverlayY : 0);
        final int ovW = 1920 - ovX;
        final int ovH = 720;

        Runnable createTask = new Runnable() {
            @Override
            public void run() {
                createOverlayOnMain(ctx, sess, cfg, ovX, ovY, ovW, ovH, forceAboveStock, fallbackHandler);
            }
        };
        if (Looper.myLooper() == Looper.getMainLooper()) {
            createTask.run();
        } else {
            mainHandler.post(createTask);
        }
    }

    private void createOverlayOnMain(Context ctx, final ProbeSession sess, final ProbeSession.Config cfg,
                                     final int ovX, final int ovY, final int ovW, final int ovH,
                                     final boolean forceAboveStock,
                                     final FallbackHandler fallbackHandler) {
        if (stopped) return;
        try {
            WindowManager wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
            if (wm == null) {
                sess.addEvent("vav_overlay_wm_null");
                if (cfg.autoFallback) triggerFallbackAsync(fallbackHandler, "vav_wm_null");
                return;
            }

            final int myGen;
            synchronized (lock) {
                myGen = this.engineGen;
            }
            final SurfaceView sv = new SurfaceView(ctx);
            sv.getHolder().setFormat(VavGlEngine.get().preferredPixelFormat());
            sv.setZOrderOnTop(true);
            sv.getHolder().addCallback(new SurfaceHolder.Callback() {
                @Override
                public void surfaceCreated(SurfaceHolder holder) {
                    if (!stopped) {
                        VavGlEngine.get().onWindowSurfaceCreated(myGen, holder);
                    }
                }

                @Override
                public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
                    if (!stopped) {
                        VavGlEngine.get().onWindowSurfaceChanged(myGen, holder, width, height);
                    }
                }

                @Override
                public void surfaceDestroyed(SurfaceHolder holder) {
                    VavGlEngine.get().onWindowSurfaceDestroyed(myGen, holder);
                }
            });

            int reqType = (forceAboveStock || "above_split".equals(cfg.overlayLayer))
                    ? TYPE_SPLIT_FLOATING_OVERLAY
                    : TYPE_REAR_CAMERA_OVERLAY;
            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    ovW,
                    ovH,
                    ovX,
                    ovY,
                    reqType,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                            | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.OPAQUE);
            lp.gravity = Gravity.TOP | Gravity.LEFT;
            addOverlayWithFallback(wm, sv, lp, sess);

            View button = !stopped && VavGlRenderer.supportsFloorView(cfg.vehicleProfile)
                    ? addFloorButtonOnMain(ctx, wm, sess, ovX + ovW, ovY, lp.type) : null;
            boolean publish;
            synchronized (lock) {
                publish = !stopped && session == sess && engineGen == myGen;
                if (publish) {
                    this.windowManager = wm;
                    this.surfaceView = sv;
                    this.floorButton = button;
                    this.attachedOverlayType = lp.type;
                    this.overlayAttachedAtMs = SystemClock.uptimeMillis();
                }
            }
            if (!publish) {
                // stop() raced addView, before either reference could be published.
                removeViewOnMain(wm, button);
                removeViewOnMain(wm, sv);
                return;
            }
            sess.addEvent("vav_overlay_added " + ovW + "x" + ovH + "@" + ovX + "," + ovY + " ty=" + lp.type);
        } catch (Throwable t) {
            sess.addEvent("vav_overlay_err: " + t);
            RearCameraHooks.logBoot("VavLive overlay err: " + t);
            if (cfg.autoFallback) {
                triggerFallbackAsync(fallbackHandler, "vav_overlay_err");
            }
        }
    }

    private View addFloorButtonOnMain(Context ctx, WindowManager wm, final ProbeSession sess,
                                      int right, int top, int surfaceType) {
        try {
            final FloorIconButton button = new FloorIconButton(ctx, VavGlRenderer.isFloorViewEnabled());
            button.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    if (stopped || fallbackInvoked || !sess.isActive()) return;
                    // The running 30 fps preview reads the volatile flag on its next draw.
                    boolean enabled = VavGlRenderer.toggleFloorView();
                    button.setEnabledState(enabled);
                    sess.addEvent(enabled ? "vav_floor_view=on" : "vav_floor_view=off");
                }
            });
            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    FloorIconButton.SIZE, FloorIconButton.SIZE, right - FloorIconButton.SIZE - 14, top + 14, TYPE_FLOATING_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                            | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN, PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.TOP | Gravity.LEFT;
            int[] types = {TYPE_FLOATING_OVERLAY, TYPE_SPLIT_FLOATING_OVERLAY, surfaceType};
            for (int i = 0; i < types.length; i++) {
                if (i == 2 && (surfaceType == types[0] || surfaceType == types[1])) break;
                lp.type = types[i];
                try {
                    wm.addView(button, lp);
                    return button;
                } catch (RuntimeException e) {
                    sess.addEvent("vav_floor_button_ty" + lp.type + "_err: " + e);
                }
            }
        } catch (Throwable t) {
            sess.addEvent("vav_floor_button_err: " + t);
        }
        // The extra control is optional; keep an opaque, working VAV if it is unavailable.
        VavGlRenderer.setFloorViewEnabled(false);
        return null;
    }

    private static final class FloorIconButton extends View {
        static final int SIZE = 64;
        private final RectF tile = new RectF(1.5f, 1.5f, 62.5f, 62.5f);
        private final RectF wheel = new RectF();
        private final Path body = new Path();
        private final Paint background = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint border = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint ghost = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint outline = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint grid = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint tires = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint indicator = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final DashPathEffect dashes = new DashPathEffect(new float[]{4f, 3f}, 0f);
        private boolean floorOn;

        FloorIconButton(Context ctx, boolean enabled) {
            super(ctx);
            // KitKat's hardware canvas does not reliably honor path effects.
            setLayerType(View.LAYER_TYPE_SOFTWARE, null);
            border.setStyle(Paint.Style.STROKE);
            outline.setStyle(Paint.Style.STROKE);
            outline.setPathEffect(dashes);
            indicator.setColor(0xAAFFFFFF);
            // Clockwise from the nose centre: the replay uses the same dash origin.
            body.moveTo(32f, 12f);
            addCorner(37f, 18f, -90f);
            addCorner(37f, 46f, 0f);
            addCorner(27f, 46f, 90f);
            addCorner(27f, 18f, 180f);
            body.close();
            setEnabledState(enabled);
        }

        private void addCorner(float cx, float cy, float start) {
            body.arcTo(new RectF(cx - 6f, cy - 6f, cx + 6f, cy + 6f), start, 90f);
        }

        void setEnabledState(boolean enabled) {
            floorOn = enabled;
            background.setColor(enabled ? 0xD90EA5E9 : 0xCC0E121A);
            border.setColor(enabled ? 0xFF38BDF8 : 0x8094A3B8);
            border.setStrokeWidth(enabled ? 2f : 1.5f);
            ghost.setColor(enabled ? 0x28FFFFFF : 0x38E2E8F0);
            int ink = enabled ? 0xFFFFFFFF : 0xFFE2E8F0;
            tires.setColor(ink);
            outline.setColor(ink);
            outline.setStrokeWidth(enabled ? 2f : 1.8f);
            grid.setColor(enabled ? 0xCCFFFFFF : 0x6694A3B8);
            grid.setStrokeWidth(enabled ? 1.5f : 1f);
            setContentDescription(enabled ? "바닥뷰 ON" : "바닥뷰");
            invalidate();
        }

        @Override protected void onDraw(Canvas canvas) {
            int save = canvas.save();
            float scale = Math.min(getWidth(), getHeight()) / (float) SIZE;
            canvas.translate((getWidth() - SIZE * scale) / 2f, (getHeight() - SIZE * scale) / 2f);
            canvas.scale(scale, scale);
            canvas.drawRoundRect(tile, 14f, 14f, background);
            canvas.drawRoundRect(tile, 14f, 14f, border);
            canvas.drawPath(body, ghost);
            for (int y = 25; y <= 39; y += 7) canvas.drawLine(24f, y, 40f, y, grid);
            canvas.drawPath(body, outline);
            for (int x = 13; x <= 45; x += 32) {
                for (int y = 15; y <= 37; y += 22) {
                    wheel.set(x, y, x + 6, y + 12);
                    canvas.drawRoundRect(wheel, 2.5f, 2.5f, tires);
                }
            }
            if (floorOn) {
                canvas.drawCircle(32f, 18f, 2.5f, indicator);
                canvas.drawCircle(32f, 18f, 1.25f, tires);
            }
            canvas.restoreToCount(save);
        }
    }

    private static void removeViewOnMain(WindowManager wm, View view) {
        if (wm == null || view == null) return;
        try { wm.removeViewImmediate(view); } catch (Throwable ignored) {
            try { wm.removeView(view); } catch (Throwable ignored2) {}
        }
    }

    private static void addOverlayWithFallback(WindowManager wm, SurfaceView sv,
                                               WindowManager.LayoutParams lp, ProbeSession sess) {
        int[] order = (lp.type == TYPE_SPLIT_FLOATING_OVERLAY)
                ? new int[]{TYPE_SPLIT_FLOATING_OVERLAY, TYPE_FLOATING_OVERLAY, TYPE_REAR_CAMERA_OVERLAY, WindowManager.LayoutParams.TYPE_SYSTEM_OVERLAY}
                : new int[]{TYPE_REAR_CAMERA_OVERLAY, WindowManager.LayoutParams.TYPE_SYSTEM_OVERLAY};
        Throwable lastErr = null;
        for (int i = 0; i < order.length; i++) {
            lp.type = order[i];
            try {
                wm.addView(sv, lp);
                return;
            } catch (Throwable t) {
                lastErr = t;
                sess.addEvent("vav_overlay_ty" + lp.type + "_err: " + t);
            }
        }
        throw new RuntimeException("All overlay addView attempts failed", lastErr);
    }

    private void launchCameraOpenThread(final ProbeSession sess,
                                        final ProbeSession.Config cfg,
                                        final long postReleaseSettleMs,
                                        final FallbackHandler fallbackHandler) {
        Thread openThread = new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_DISPLAY);
                } catch (Throwable ignored) {
                }
                if (postReleaseSettleMs > 0L) {
                    try {
                        Thread.sleep(postReleaseSettleMs);
                    } catch (InterruptedException ignored) {
                        return;
                    }
                }
                if (stopped || !sess.isActive()) return;

                boolean started = openAndStartCamera(sess, cfg, false);
                if (!started && !stopped && sess.isActive()) {
                    try { Thread.sleep(100L); } catch (InterruptedException ignored) { return; }
                    if (!stopped && sess.isActive()) {
                        started = openAndStartCamera(sess, cfg, true);
                    }
                }
                if (!started) {
                    if (!stopped && sess.isActive()) {
                        sess.dumpLogcatNow("vav_cam_start_failed");
                        if (cfg.autoFallback) {
                            triggerFallbackAsync(fallbackHandler, "vav_cam_start_failed");
                        }
                    }
                    return;
                }

                long camStartedMs = SystemClock.uptimeMillis();

                if (cfg.forceFallbackTest) {
                    long attachWaitEnd = SystemClock.uptimeMillis() + 2000L;
                    while (overlayAttachedAtMs == 0L && !stopped && sess.isActive()
                            && SystemClock.uptimeMillis() < attachWaitEnd) {
                        try { Thread.sleep(20L); } catch (InterruptedException ignored) { return; }
                    }
                    try {
                        Thread.sleep(1000L);
                    } catch (InterruptedException ignored) {
                        return;
                    }
                    if (!stopped && sess.isActive()) {
                        sess.addEvent("vav_force_fallback_test");
                        RearCameraHooks.logBoot("VavLiveGl force_fallback_test triggering stock fallback");
                        triggerFallbackAsync(fallbackHandler, "force_fallback_test");
                    }
                    return;
                }

                // Watchdog 1: 350 ms -> reopen Camera(0) in YUY2 if 0 frames arrived
                try {
                    Thread.sleep(RETRY_WAIT_MS);
                } catch (InterruptedException ignored) {
                    return;
                }
                if (stopped || !sess.isActive()) return;

                if (availCount == 0L && !retriedReopen) {
                    retryCameraReopen(sess, cfg, "0frames_" + RETRY_WAIT_MS + "ms");
                }

                // Wait for overlay attachment, black-frame check, and healthy stream flow (>= 20 frames)
                long orphanDeadline = camStartedMs + ORPHAN_ATTACH_TIMEOUT_MS;
                long fallbackDeadline = camStartedMs + FALLBACK_WAIT_MS;
                boolean checkedBlackFrame = false;
                long lastProgressAvail = availCount;
                long lastProgressMs = SystemClock.uptimeMillis();
                while (!stopped && sess.isActive()) {
                    long now = SystemClock.uptimeMillis();
                    long curAvail = availCount;
                    if (curAvail > lastProgressAvail) {
                        lastProgressAvail = curAvail;
                        lastProgressMs = now;
                    }
                    if (curAvail == 0L && now >= fallbackDeadline) {
                        sess.dumpLogcatNow("vav_gl_0frames_3000ms");
                        sess.addEvent("vav_gl_watchdog_0frames_fallback");
                        RearCameraHooks.logBoot("VavLiveGl 0 frames after 3s; triggering stock fallback");
                        if (cfg.autoFallback) {
                            triggerFallbackAsync(fallbackHandler, "vav_gl_0frames_3000ms");
                        }
                        return;
                    }
                    long attachedAt = overlayAttachedAtMs;
                    if (attachedAt > 0L) {
                        if (!checkedBlackFrame && now >= attachedAt + 250L) {
                            checkedBlackFrame = true;
                            if (blackFrameDetected && !retriedReopen) {
                                retryCameraReopen(sess, cfg, "black_frame5");
                                lastProgressAvail = 0L;
                                lastProgressMs = SystemClock.uptimeMillis();
                                fallbackDeadline = lastProgressMs + FALLBACK_WAIT_MS;
                            }
                        }
                        long stallAgeMs = now - Math.max(lastProgressMs, attachedAt);
                        if (curAvail < 20L && stallAgeMs >= 1200L) {
                            if (!retriedReopen) {
                                retryCameraReopen(sess, cfg, "stream_stalled_" + curAvail + "f");
                                lastProgressAvail = 0L;
                                lastProgressMs = SystemClock.uptimeMillis();
                                fallbackDeadline = lastProgressMs + FALLBACK_WAIT_MS;
                            } else if (stallAgeMs >= 2200L) {
                                sess.dumpLogcatNow("vav_gl_stalled_" + curAvail + "f");
                                sess.addEvent("vav_gl_watchdog_stalled_fallback frames=" + curAvail);
                                RearCameraHooks.logBoot("VavLiveGl stream stalled at " + curAvail + " frames; triggering stock fallback");
                                if (cfg.autoFallback) {
                                    triggerFallbackAsync(fallbackHandler, "vav_gl_stalled_" + curAvail + "f");
                                }
                                return;
                            }
                        }
                        if (curAvail >= 20L && checkedBlackFrame) {
                            return;
                        }
                    } else if (now >= orphanDeadline) {
                        sess.addEvent("vav_gl_orphan_timeout");
                        RearCameraHooks.logBoot("VavLiveGl overlay never attached; stopping orphan session");
                        stop();
                        return;
                    }
                    try {
                        Thread.sleep(50L);
                    } catch (InterruptedException ignored) {
                        return;
                    }
                }
            }
        }, "vav-cam-open");
        openThread.setDaemon(true);
        openThread.start();
    }

    private void retryCameraReopen(ProbeSession sess, ProbeSession.Config cfg, String reason) {
        retriedReopen = true;
        sess.perf().markRetryTriggered(SystemClock.uptimeMillis(), reason);
        sess.addEvent("vav_cam_retry_yuy2 reason=" + reason);
        RearCameraHooks.logBoot("VavLiveGl retrying Camera(0) YUY2 reason=" + reason);
        releaseActiveCameraSync();
        try {
            Thread.sleep(RETRY_REOPEN_PAUSE_MS);
        } catch (InterruptedException ignored) {
            return;
        }
        if (!stopped && sess.isActive()) {
            availCount = 0L;
            blackFrameDetected = false;
            VavGlEngine.get().renderer().resetPacer();
            openAndStartCamera(sess, cfg, true);
        }
    }

    private boolean openAndStartCamera(final ProbeSession sess,
                                       ProbeSession.Config cfg, boolean isRetry) {
        synchronized (CAMERA_HW_LOCK) {
            long waitDeadline = SystemClock.uptimeMillis() + 1500L;
            while (cameraClosing && !stopped) {
                long rem = waitDeadline - SystemClock.uptimeMillis();
                if (rem <= 0L) break;
                try { CAMERA_HW_LOCK.wait(rem); } catch (InterruptedException ignored) { return false; }
            }
            if (stopped) return false;

            Camera cam = openWithRetry(cameraId);
            if (cam == null) {
                sess.addEvent("vav_cam_open_null id=" + cameraId);
                return false;
            }
            if (!isRetry) {
                sess.perf().markCam0OpenOk(SystemClock.uptimeMillis());
            }
            synchronized (lock) {
                if (stopped) {
                    try { cam.release(); } catch (Throwable ignored) {}
                    return false;
                }
                activeCamera = cam;
            }

            try {
                cam.setErrorCallback(new Camera.ErrorCallback() {
                    @Override
                    public void onError(int error, Camera camera) {
                        sess.addEvent("vav_cam_err=" + error);
                        RearCameraHooks.logBoot("VavLiveGl Camera error=" + error);
                    }
                });

                Camera.Parameters p = cam.getParameters();
                if (p != null) {
                    boolean changed = applyPreviewParams(p, cam, cfg, sess);
                    if (changed) {
                        p = cam.getParameters();
                    }
                    if (p != null) {
                        Camera.Size sz = p.getPreviewSize();
                        if (sz != null && sz.width > 0 && sz.height > 0) {
                            previewW = sz.width;
                            previewH = sz.height;
                        }
                        int pf = p.getPreviewFormat();
                        if (pf > 0) previewFmt = pf;
                    }
                }
                sess.updateCameraFormat(previewW, previewH, previewFmt);

                SurfaceTexture st;
                synchronized (lock) {
                    long stDeadline = SystemClock.uptimeMillis() + 2000L;
                    while (activeSurfaceTexture == null && !stopped) {
                        long rem = stDeadline - SystemClock.uptimeMillis();
                        if (rem <= 0L) break;
                        try { lock.wait(rem); } catch (InterruptedException ignored) { break; }
                    }
                    st = activeSurfaceTexture;
                }
                if (stopped || st == null) {
                    releaseActiveCameraLocked();
                    return false;
                }

                cam.setPreviewTexture(st);
                final int myGen;
                synchronized (lock) {
                    myGen = this.engineGen;
                }
                boolean winReady = VavGlEngine.get().awaitWindowSurfaceReady(myGen, 1200L);
                if (!winReady && !stopped) {
                    sess.addEvent("vav_cam_win_wait_timeout");
                }
                if (stopped) {
                    releaseActiveCameraLocked();
                    return false;
                }
                cam.startPreview();
                sess.perf().markCam0StartOk(SystemClock.uptimeMillis(), previewFmt, isRetry);
                sess.addEvent(String.format(Locale.US,
                        "vav_cam_startPreview ok id=%d %dx%d fmt=%d retry=%s",
                        cameraId, previewW, previewH, previewFmt, isRetry));
                RearCameraHooks.logBoot("VavLiveGl Camera(" + cameraId + ") started " + previewW + "x" + previewH + " fmt=" + previewFmt);
                return true;
            } catch (Throwable t) {
                sess.addEvent("vav_cam_start_err: " + t);
                RearCameraHooks.logBoot("VavLiveGl startPreview err: " + t);
                releaseActiveCameraLocked();
                return false;
            }
        }
    }

    private Camera openWithRetry(int id) {
        for (int attempt = 0; attempt < 3; attempt++) {
            if (stopped) return null;
            try {
                return Camera.open(id);
            } catch (Throwable t) {
                RearCameraHooks.logBoot("VavLiveGl Camera.open(" + id + ") attempt=" + attempt + " err=" + t);
                try {
                    Thread.sleep(60L);
                } catch (InterruptedException ignored) {
                    return null;
                }
            }
        }
        return null;
    }

    private static boolean applyPreviewParams(Camera.Parameters p, Camera cam,
                                              ProbeSession.Config cfg,
                                              ProbeSession sess) {
        boolean changed = false;
        int[] req = VavCalibration.resolvePreviewSize(cfg.previewSize, SystemInspector.boardPlatform());
        if (req == null) {
            sess.addEvent("vav_size_native_default");
        } else {
            int reqW = req[0];
            int reqH = req[1];
            try {
                Camera.Size cur = p.getPreviewSize();
                if (cur == null || cur.width != reqW || cur.height != reqH) {
                    List<Camera.Size> sizes = p.getSupportedPreviewSizes();
                    boolean ok = false;
                    if (sizes != null) {
                        for (int i = 0; i < sizes.size(); i++) {
                            Camera.Size s = sizes.get(i);
                            if (s.width == reqW && s.height == reqH) {
                                ok = true;
                                break;
                            }
                        }
                    }
                    if (ok) {
                        p.setPreviewSize(reqW, reqH);
                        changed = true;
                        sess.addEvent("vav_set_size=" + reqW + "x" + reqH);
                    }
                }
            } catch (Throwable ignored) {}
        }

        int reqFmt;
        if ("nv21".equals(cfg.previewFormat)) {
            reqFmt = ImageFormat.NV21;
        } else if ("yv12".equals(cfg.previewFormat)) {
            reqFmt = ImageFormat.YV12;
        } else {
            reqFmt = ImageFormat.YUY2;
        }
        try {
            if (p.getPreviewFormat() != reqFmt) {
                List<Integer> fmts = p.getSupportedPreviewFormats();
                if (fmts != null && fmts.contains(Integer.valueOf(reqFmt))) {
                    p.setPreviewFormat(reqFmt);
                    changed = true;
                    sess.addEvent("vav_set_fmt=" + reqFmt);
                }
            }
        } catch (Throwable ignored) {}

        if (changed) {
            try {
                cam.setParameters(p);
            } catch (Throwable t) {
                sess.addEvent("vav_set_params_err=" + t);
            }
        }
        return changed;
    }

    private void releaseActiveCameraSync() {
        synchronized (CAMERA_HW_LOCK) {
            releaseActiveCameraLocked();
        }
    }

    private void releaseActiveCameraLocked() {
        final Camera cam;
        synchronized (lock) {
            cam = activeCamera;
            activeCamera = null;
        }
        if (cam != null) {
            try { cam.stopPreview(); } catch (Throwable ignored) {}
            try { cam.release(); } catch (Throwable ignored) {}
            RearCameraHooks.logBoot("VavLiveGl Camera(" + cameraId + ") released");
        }
    }

    private void triggerFallbackAsync(final FallbackHandler fallbackHandler, final String reason) {
        if (stopped || fallbackHandler == null) return;
        synchronized (lock) {
            if (fallbackInvoked || stopped) return;
            fallbackInvoked = true;
        }
        Thread t = new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    fallbackHandler.onFallback(reason);
                } catch (Throwable ignored) {
                }
            }
        }, "vav-live-fb");
        t.setDaemon(true);
        t.start();
    }

    public void stop() {
        final WindowManager wm;
        final SurfaceView sv;
        final View button;
        final ProbeSession sess;
        final SurfaceTexture st;
        final Camera cam;
        final int myGen;
        synchronized (lock) {
            if (stopped) return;
            stopped = true;
            wm = windowManager;
            windowManager = null;
            sv = surfaceView;
            surfaceView = null;
            button = floorButton;
            floorButton = null;
            myGen = engineGen;
            st = activeSurfaceTexture;
            activeSurfaceTexture = null;
            cam = activeCamera;
            activeCamera = null;
            sess = session;
            session = null;
            lock.notifyAll();
        }

        if (sess != null) {
            sess.addEvent(VavGlEngine.get().renderer().pacerStatsEvent(stCbThreadName));
        }

        if (myGen > 0) {
            VavGlEngine.get().cancelSessionWait(myGen);
        }

        if (st != null) {
            try { st.setOnFrameAvailableListener(null); } catch (Throwable ignored) {}
        }

        // Hide view immediately (<16 ms); SurfaceView surfaceDestroyed detaches ONLY windowSurface
        // while keeping SurfaceTexture + EGLContext intact until Camera(0) closes cleanly (174353 invariant).
        if (sv != null || button != null) {
            Runnable hideTask = new Runnable() {
                @Override
                public void run() {
                    removeViewOnMain(wm, button);
                    try {
                        if (sv != null) sv.setVisibility(View.INVISIBLE);
                    } catch (Throwable ignored) {}
                }
            };
            if (Looper.myLooper() == Looper.getMainLooper()) {
                hideTask.run();
            } else {
                mainHandler.post(hideTask);
            }
        }

        if (cam != null || st != null || myGen > 0) {
            cameraClosing = true;
            Thread closeThread = new Thread(new Runnable() {
                @Override
                public void run() {
                    synchronized (CAMERA_HW_LOCK) {
                        try {
                            if (cam != null) {
                                try { cam.stopPreview(); } catch (Throwable ignored) {}
                                try { cam.release(); } catch (Throwable ignored) {}
                                RearCameraHooks.logBoot("VavLiveGl Camera(" + cameraId + ") released (async)");
                            }
                            if (myGen > 0) {
                                VavGlEngine.get().endSessionAndReleaseSt(myGen);
                            }
                        } finally {
                            cameraClosing = false;
                            CAMERA_HW_LOCK.notifyAll();
                        }
                    }
                    if (wm != null && sv != null) {
                        mainHandler.post(new Runnable() {
                            @Override
                            public void run() {
                                removeViewOnMain(wm, sv);
                            }
                        });
                    }
                }
            }, "vav-cam-close");
            closeThread.setDaemon(true);
            closeThread.start();
        }
    }
}
