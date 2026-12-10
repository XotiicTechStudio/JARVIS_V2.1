using System.Windows;

namespace Jarvis.Desktop.Controls;

/// <summary>Where the head points (radians) and how far the eyes lead (-1..1).</summary>
public readonly record struct HeadPose(double Yaw, double Pitch, double Roll, double EyeX, double EyeY);

/// <summary>
/// Where JARVIS looks: his eyes get there first and the head follows (critically damped springs).
/// He looks around by himself, up and aside while thinking, faces you while listening or talking,
/// and follows the mouse pointer while it moves. Same rules as the web command center (avatar.js).
/// </summary>
public sealed class HeadMotion
{
    private readonly Random _rnd;
    private double _yaw, _pitch, _vy, _vp, _gx, _gy, _vgx, _vgy, _ty, _tp, _next = 0.5;

    public HeadMotion(int seed) => _rnd = new Random(seed);

    private static (double X, double V) Spring(double x, double v, double target, double w, double dt)
    {
        v = (v + w * w * dt * (target - x)) / (1 + 2 * w * dt + w * w * dt * dt);
        return (x + v * dt, v);
    }

    /// <param name="pointer">Pointer direction from the face (-1..1 each way) while it moves, else null.</param>
    public HeadPose Update(double dt, double t, double think, double flash, double jaw, bool attending, Vector? pointer)
    {
        if (pointer is Vector p)
        {
            _ty = Math.Clamp(p.X, -1, 1) * 0.45;
            _tp = Math.Clamp(p.Y, -1, 1) * 0.22;
            _next = 1.2;
        }
        else if ((_next -= dt) <= 0)
        {
            double R() => _rnd.NextDouble();
            if (think > 0.5) { _ty = (R() < 0.5 ? -1 : 1) * (0.15 + R() * 0.2); _tp = -0.1 - R() * 0.1; _next = 0.9 + R() * 1.3; }
            else if (attending) { _ty = (R() - 0.5) * 0.14; _tp = (R() - 0.5) * 0.08; _next = 1 + R() * 1.5; }
            else if (R() < 0.35) { _ty = (R() - 0.5) * 0.06; _tp = (R() - 0.5) * 0.04; _next = 2 + R() * 3; }
            else { _ty = (R() - 0.5) * 0.85; _tp = (R() - 0.5) * 0.32; _next = 1.6 + R() * 3.4; }
        }
        (_gx, _vgx) = Spring(_gx, _vgx, _ty, 20, dt);
        (_gy, _vgy) = Spring(_gy, _vgy, _tp, 20, dt);
        (_yaw, _vy) = Spring(_yaw, _vy, _ty * 0.85, 4.2, dt);
        (_pitch, _vp) = Spring(_pitch, _vp, _tp * 0.8, 4.2, dt);
        double talk = Math.Min(1, jaw * 1.5);
        double yaw = _yaw + 0.02 * Math.Sin(t * 0.31) + 0.03 * talk * Math.Sin(t * 1.7);
        double pitch = _pitch + 0.015 * Math.Sin(t * 0.23) + 0.035 * talk * Math.Sin(t * 5.1) - 0.03 * flash;
        return new HeadPose(yaw, pitch, -0.16 * yaw + 0.02 * Math.Sin(t * 0.47),
            Math.Clamp((_gx - _yaw) / 0.3, -1, 1), Math.Clamp((_gy - _pitch) / 0.2, -1, 1));
    }
}

/// <summary>
/// The face picture laid over a 3D head shape (a rounded head with a nose and a neck, placed from
/// the marked eyes and mouth) as a grid mesh. The mesh is cut along the lips so the jaw can drop
/// and show the open mouth. X is in picture heights (0..Aspect), Y is 0..1.
/// </summary>
public sealed class HeadMesh
{
    private const int NC = 36, NR = 36;
    private readonly double _a, _d, _cx, _eyY, _cy, _rx, _ry, _mx, _my, _mw, _chinY, _shY;
    private readonly List<double[]> _v = new(); // X Y z weight jaw lift nx ny nz

    public int Count => _v.Count;
    public double Aspect => _a;
    public double MouthW => _mw;
    public Point[] Uv { get; }
    public int[] Triangles { get; }
    public int[] UpperLip { get; }
    public int[] LowerLip { get; }
    /// <summary>Head center and radii (for the thinking ring).</summary>
    public (double Cx, double Cy, double Rx, double Ry) Head => (_cx, _cy, _rx, _ry);

    public HeadMesh(PhotoFace f)
    {
        _a = f.Aspect;
        var (e0, e1) = (f.Eyes[0], f.Eyes[1]);
        _d = Math.Max(0.05, Math.Sqrt(Math.Pow((e1.X - e0.X) * _a, 2) + Math.Pow(e1.Y - e0.Y, 2)));
        _eyY = (e0.Y + e1.Y) / 2; _cx = (e0.X + e1.X) / 2 * _a;
        _cy = _eyY - 0.07 * _d; _rx = 1.2 * _d; _ry = 1.46 * _d;
        _mx = f.Mouth.X * _a; _my = f.Mouth.Y; _mw = Math.Max(0.02, f.MouthW * _a);
        _chinY = _my + 0.5 * _d; _shY = _my + 1.05 * _d;

        var xs = Enumerable.Range(0, NC + 1).Select(i => (double)i / NC * _a).ToArray();
        var ys = Enumerable.Range(0, NR + 1).Select(j => (double)j / NR).ToArray();
        int cL = Snap(xs, _mx - _mw / 2), cR = Snap(xs, _mx + _mw / 2), rM = Snap(ys, _my);
        int Id(int i, int j) => j * (NC + 1) + i;
        for (int j = 0; j <= NR; j++) for (int i = 0; i <= NC; i++) Add(xs[i], ys[j], false);
        var lower = new Dictionary<int, int>();
        if (cR - cL >= 2) for (int i = cL + 1; i < cR; i++) lower[i] = Add(xs[i], ys[rM], true);
        var tris = new List<int>();
        for (int j = 0; j < NR; j++)
            for (int i = 0; i < NC; i++)
            {
                int a = Id(i, j), b = Id(i + 1, j), c = Id(i, j + 1), d = Id(i + 1, j + 1);
                if (j == rM) { a = lower.GetValueOrDefault(i, a); b = lower.GetValueOrDefault(i + 1, b); }
                tris.AddRange(new[] { a, c, b, b, c, d });
            }
        Triangles = tris.ToArray();
        UpperLip = Enumerable.Range(cL, cR - cL + 1).Select(i => Id(i, rM)).ToArray();
        LowerLip = Enumerable.Range(cL, cR - cL + 1).Select(i => lower.GetValueOrDefault(i, Id(i, rM))).ToArray();
        Uv = _v.Select(v => new Point(v[0] / _a, v[1])).ToArray();
    }

    private static int Snap(double[] arr, double v)
    {
        int b = 1;
        for (int i = 1; i < arr.Length - 1; i++) if (Math.Abs(arr[i] - v) < Math.Abs(arr[b] - v)) b = i;
        arr[b] = v;
        return b;
    }

    private static double Smooth(double a, double b, double x)
    {
        var k = Math.Clamp((x - a) / (b - a), 0, 1);
        return k * k * (3 - 2 * k);
    }

    public double Depth(double x, double y)
    {
        double ex = (x - _cx) / _rx, ey = (y - _cy) / _ry, e2 = ex * ex + ey * ey;
        double z = e2 < 1 ? 0.9 * _rx * Math.Sqrt(1 - e2) : 0;
        double noseY = _eyY + (_my - _eyY) * 0.6;
        z += 0.1 * _rx * Math.Exp(-Math.Pow(x - _cx, 2) / (2 * Math.Pow(0.13 * _d, 2)) - Math.Pow(y - noseY, 2) / (2 * Math.Pow(0.3 * _d, 2)));
        if (y > _cy)
        {
            double k = Math.Abs(x - _cx) / (0.62 * _rx);
            if (k < 1) z = Math.Max(z, 0.5 * _rx * Math.Sqrt(1 - k * k) * (1 - Smooth(_shY, _shY + 0.8 * _d, y)));
        }
        return z;
    }

    public double Weight(double x, double y)
    {
        double ex = (x - _cx) / _rx, ey = (y - _cy) / _ry;
        double head = 1 - Smooth(1.0, 1.45, Math.Sqrt(ex * ex + ey * ey));
        double neck = y > _cy ? (1 - Smooth(0.7, 1.2, Math.Abs(x - _cx) / (0.75 * _rx))) * (1 - Smooth(_chinY, _shY, y)) : 0;
        return Math.Max(head, neck);
    }

    private int Add(double x, double y, bool lip)
    {
        const double e = 0.004;
        double z = Depth(x, y);
        double gx = (Depth(x + e, y) - Depth(x - e, y)) / (2 * e), gy = (Depth(x, y + e) - Depth(x, y - e)) / (2 * e);
        double n = Math.Sqrt(gx * gx + gy * gy + 1);
        double lens = Math.Max(0, 1 - Math.Pow((x - _mx) / (_mw / 2), 2));
        double jaw = 0, lift = 0;
        if (lip) jaw = lens;
        else if (y > _my + 1e-6) jaw = (1 - Smooth(0.3 * _mw, 0.9 * _mw, Math.Abs(x - _mx))) * (1 - Smooth(_chinY, _chinY + 0.5 * _d, y));
        else if (Math.Abs(y - _my) < 1e-6) lift = lens;
        _v.Add(new[] { x, y, z, Weight(x, y), jaw, lift, -gx / n, -gy / n, 1 / n });
        return _v.Count - 1;
    }

    /// <summary>Turns one point with the head: picture position, depth (toward you) and shade.</summary>
    public (double X, double Y, double Z, double Shade) Turn(HeadPose p, double x, double y, double z, double w,
                                                           double nx = 0, double ny = 0, double nz = 1)
    {
        double py0 = _chinY, pz0 = -0.4 * _rx, F = 2.6;
        double dx = x - _cx, dy = y - py0, dz = z - pz0, ax = nx, ay = ny, az = nz, q;
        if (w > 0.001)
        {
            double c = Math.Cos(w * p.Roll), s = Math.Sin(w * p.Roll);
            q = dx * c - dy * s; dy = dx * s + dy * c; dx = q;
            q = ax * c - ay * s; ay = ax * s + ay * c; ax = q;
            c = Math.Cos(w * p.Pitch); s = Math.Sin(w * p.Pitch);
            q = dy * c + dz * s; dz = -dy * s + dz * c; dy = q;
            q = ay * c + az * s; az = -ay * s + az * c; ay = q;
            c = Math.Cos(w * p.Yaw); s = Math.Sin(w * p.Yaw);
            q = dx * c + dz * s; dz = -dx * s + dz * c; dx = q;
            q = ax * c + az * s; az = -ax * s + az * c;
        }
        double zr = pz0 + dz, k = (F - z) / (F - zr);
        return (_cx + dx * k, _cy + (py0 + dy - _cy) * k, zr, Math.Clamp(1 + 1.1 * (az - nz), 0.45, 1.1));
    }

    /// <summary>All mesh points turned with the head; drop = how far the jaw is open.</summary>
    public void Deform(HeadPose p, double drop, (double X, double Y, double Z, double Shade)[] output)
    {
        for (int k = 0; k < _v.Count; k++)
        {
            var v = _v[k];
            output[k] = Turn(p, v[0], v[1] + drop * v[4] - 0.2 * drop * v[5], v[2], v[3], v[6], v[7], v[8]);
        }
    }

    /// <summary>A feature point (eye, chest light) turned with the head.</summary>
    public (double X, double Y) Feature(HeadPose p, double x, double y, double lift = 0.01)
    {
        var r = Turn(p, x, y, Depth(x, y) + lift, Weight(x, y));
        return (r.X, r.Y);
    }
}
