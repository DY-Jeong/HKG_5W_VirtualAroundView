package dev.hkgvav.probe;

import hmgapi.hook.LoadedApp;
import hmgapi.hook.ModContext;
import hmgapi.hook.ModEntry;

/**
 * HMG-API entry point for the 1-minute rear camera + HSCAN probe.
 */
public final class VavProbeEntry extends ModEntry {
    private static final String TARGET_PKG = "com.hkmc.system.app.rearcamera";

    @Override
    public void zygoteInit(ModContext mod) {
        mod.log("zygoteInit: vav-probe v" + mod.version + " ready");
    }

    @Override
    public void appLoaded(ModContext mod, LoadedApp app) {
        if (app == null || !TARGET_PKG.equals(app.packageName)) {
            return;
        }
        if (!cameraAllowed(mod, SystemInspector.detectVehicleProfile())) return;
        RearCameraHooks.install(mod, app);
    }

    @Override
    public void onSettingsChanged(ModContext mod) {
        if (!cameraAllowed(mod, SystemInspector.detectVehicleProfile())) return;
        RearCameraHooks.onConfigOrEnableChanged(mod);
    }

    @Override
    public void onEnabled(ModContext mod, boolean enabled) {
        if (!cameraAllowed(mod, SystemInspector.detectVehicleProfile())) return;
        RearCameraHooks.onConfigOrEnableChanged(mod);
    }

    private static volatile boolean provisionalLogged;

    static boolean cameraAllowed(ModContext mod, VehicleProfile p) {
        if (p.isFailClosed()) {
            String msg = p.displayName + " [UNVERIFIED CAL/CAN - HOOKS BLOCKED]";
            BootLogger.logAlways(msg);
            mod.log(msg);
            return false;
        }
        if (p.isProvisional() && !provisionalLogged) {
            provisionalLogged = true;
            String msg = p.statusTag() + " - provisional capture/recording enabled";
            BootLogger.logAlways(msg);
            mod.log(msg);
        }
        return true;
    }
}
