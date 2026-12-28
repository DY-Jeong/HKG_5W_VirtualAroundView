import dev.hkgvav.probe.VavMesh;
import dev.hkgvav.probe.VehicleProfile;
import java.io.BufferedOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;

/** Host-only bridge: give the CPU replay the actual GL mesh, including triangle culling. */
public final class ReplayMesh {
    private static void writeMesh(DataOutputStream out, VehicleProfile p, double pitch) throws IOException {
        VavMesh m = VavMesh.forProfileAndPitch(p, pitch);
        for (float v : new float[]{m.fuse.minXv, m.fuse.maxXv, m.fuse.minYv, m.fuse.maxYv}) out.writeFloat(v);
        for (float[] a : new float[][]{m.fuse.vertices, m.wedge.vertices, m.gridLines}) {
            out.writeInt(a.length);
            for (float v : a) out.writeFloat(v);
        }
        for (short[] a : new short[][]{m.fuse.indices, m.wedge.indices}) {
            out.writeInt(a.length);
            for (short v : a) out.writeShort(v);
        }
    }

    public static void main(String[] args) throws IOException {
        DataOutputStream out = new DataOutputStream(new BufferedOutputStream(System.out));
        if ("legacy-sweep".equals(args[0])) {
            for (VehicleProfile p : new VehicleProfile[]{VehicleProfile.NIRO_EV, VehicleProfile.IKPE2}) {
                for (int k = -40; k <= 40; ++k) writeMesh(out, p, k / 10.0);
            }
        } else {
            VehicleProfile c = VehicleProfile.CN7NPE;
            // Freeze the previous calibration, not a legacy vehicle's narrower mesh.
            if ("before".equals(args[0])) {
                c = c.withCalibration(378.75f, 319.81f, .0543f, .1109f, 635.5f, 391.82f,
                        24.45f, 0f, .45f, .910f, -.800f, 320f, 635f, 28f,
                        c.wheelbaseM, c.trackM, c.rearTrackM, c.effectiveRearTrackM,
                        c.rearOverhangM, c.frontOverhangM, c.widthMirrorsM, 12.6);
            } else if (!"after".equals(args[0])) {
                throw new IllegalArgumentException(args[0]);
            }
            VehicleProfile calibrated = c.withCalibration(c.fx, c.fy, c.k1, c.k2, c.cx, c.cy,
                    c.pitchDeg, c.rollDeg, c.yawDeg - 2f, c.camZ, c.camX, c.minVPx, c.bumperVEdge,
                    c.bumperVArch, c.wheelbaseM, c.trackM, c.rearTrackM, c.effectiveRearTrackM,
                    c.rearOverhangM, c.frontOverhangM, c.widthMirrorsM, c.defaultSteerRatio);
            out.writeFloat(c.camX);
            out.writeDouble(c.defaultSteerRatio);
            writeMesh(out, calibrated, 2.0);
        }
        out.flush();
    }
}
