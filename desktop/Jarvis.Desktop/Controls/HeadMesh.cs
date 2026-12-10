using System.Windows;

namespace Jarvis.Desktop.Controls;

/// <summary>Where the head points (radians), how far the eyes lead (-1..1), and his mood's look:
/// eye glow (1 = normal), eyelids (1 = open) and eye colour (warm &gt; 0, cool &lt; 0).</summary>
public readonly record struct HeadPose(double Yaw, double Pitch, double Roll, double EyeX, double EyeY,
                                       double Glow = 1, double Lid = 1, double Warm = 0);

/// <summary>How a mood holds the head and lights the eyes.</summary>
public readonly record struct Mood(double Tilt, double Pitch, double Glow, double Lid, double Bounce, double Warm);

/// <summary>
/// Where JARVIS looks and how he feels: his eyes get there first and the head follows (critically
/// damped springs). He looks around by himself, up and aside while thinking, faces you while
/// listening or talking, and only now and then glances at the mouse pointer when it starts moving
/// after a rest. Moods (calm, happy, curious, focused, concerned, bored, surprised) change his tilt,
/// nods, eye glow, lids and eye colour. Same rules as the web command center (avatar.js).
/// </summary>
public sealed class HeadMotion
{
    public static readonly IReadOnlyDictionary<string, Mood> Moods = new Dictionary<string, Mood>
    {
        ["calm"] = new(0, 0, 1, 1, 0, 0),
        ["happy"] = new(0.07, -0.03, 1.3, 0.8, 1, 1),
        ["curious"] = new(0.13, -0.02, 1.15, 1.05, 0, 0.3),
        ["focused"] = new(0, 0.02, 1.2, 0.88, 0, 0),
        ["concerned"] = new(-0.06, 0.07, 0.75, 0.85, 0, -0.6),
        ["bored"] = new(-0.04, 0.1, 0.7, 0.7, 0, -0.3),
        ["surprised"] = new(0, -0.07, 1.7, 1.15, 0, 0.5),
    };

    private readonly Random _rnd;
    private double _yaw, _pitch, _vy, _vp, _gx, _gy, _vgx, _vgy, _ty, _tp, _next = 0.5;
    private double _t, _moodUntil, _idleSince, _glanceUntil = -1, _glanceCool;
    private double _mTilt, _mPitch, _mGlow = 1, _mLid = 1, _mBounce, _mWarm;

    public HeadMotion(int seed) => _rnd = new Random(seed);

    public string Mood { get; private set; } = "calm";

    /// <summary>Sets a mood for a while (unknown names are ignored).</summary>
    public void SetMood(string name, double seconds)
    {
        if (!Moods.ContainsKey(name)) return;
        Mood = name; _moodUntil = _t + seconds; _idleSince = _t;
    }

    /// <summary>A feeling from what he says (chat or voice reply text).</summary>
    public void Feel(string text)
    {
        var s = (text ?? "").ToLowerInvariant().Trim();
        if (s.Length == 0) return;
        bool Has(params string[] words) => words.Any(w => System.Text.RegularExpressions.Regex.IsMatch(s, @"\b" + System.Text.RegularExpressions.Regex.Escape(w) + @"\b"));
        if (Has("sorry", "can't", "cannot", "couldn't", "unfortunately", "not done", "error", "failed", "problem")) SetMood("concerned", 6);
        else if (s.Contains('!') || Has("haha", "lol", "great", "awesome", "nice", "love", "glad", "perfect", "done", "ready")) SetMood("happy", 6);
        else if (s.EndsWith('?') || Has("hmm", "interesting", "curious", "wonder")) SetMood("curious", 5);
        else SetMood("calm", 4);
    }

    /// <summary>The mouse pointer just started moving after a rest: sometimes he glances at it.</summary>
    public void PointerWoke()
    {
        if (_t < _glanceCool || _rnd.NextDouble() >= 0.4) return;
        _glanceUntil = _t + 1.1 + _rnd.NextDouble() * 1.4;
        _glanceCool = _t + 9 + _rnd.NextDouble() * 9;
    }

    private static (double X, double V) Spring(double x, double v, double target, double w, double dt)
    {
        v = (v + w * w * dt * (target - x)) / (1 + 2 * w * dt + w * w * dt * dt);
        return (x + v * dt, v);
    }

    /// <param name="pointer">Pointer direction from the face (-1..1 each way), or null if unknown.</param>
    public HeadPose Update(double dt, double t, double think, double flash, double jaw, bool attending, Vector? pointer)
    {
        _t = t;
        double R() => _rnd.NextDouble();
        // his mood: what's happening sets it; with nothing going on he drifts between moods himself
        if (flash > 0.6) SetMood("surprised", 0.9);
        else if (think > 0.5 && Mood != "focused") SetMood("focused", 1.5);
        if (attending || think > 0.5) _idleSince = t;
        if (t > _moodUntil)
        {
            double idle = t - _idleSince;
            if (attending) SetMood("focused", 2);
            else if (idle > 45 && R() < 0.6) SetMood("bored", 6 + R() * 8);
            else
            {
                double pick = R();
                SetMood(pick < 0.2 ? "curious" : pick < 0.32 ? "happy" : "calm", 4 + R() * 7);
                _idleSince = t - idle;
            }
        }
        var goal = Moods[Mood];
        double k = Math.Min(1, dt * 2.5);
        _mTilt += (goal.Tilt - _mTilt) * k; _mPitch += (goal.Pitch - _mPitch) * k;
        _mGlow += (goal.Glow - _mGlow) * k; _mLid += (goal.Lid - _mLid) * k;
        _mBounce += (goal.Bounce - _mBounce) * k; _mWarm += (goal.Warm - _mWarm) * k;

        if (t < _glanceUntil && pointer is Vector p)          // a glance at the pointer
        {
            _ty = Math.Clamp(p.X, -1, 1) * 0.4;
            _tp = Math.Clamp(p.Y, -1, 1) * 0.2;
            _next = 0.6 + R() * 0.8;
        }
        else if ((_next -= dt) <= 0)                          // his own thoughts
        {
            if (think > 0.5) { _ty = (R() < 0.5 ? -1 : 1) * (0.15 + R() * 0.2); _tp = -0.1 - R() * 0.1; _next = 0.9 + R() * 1.3; }
            else if (attending) { _ty = (R() - 0.5) * 0.14; _tp = (R() - 0.5) * 0.08; _next = 1 + R() * 1.5; }
            else if (Mood == "bored") { _ty = (R() - 0.5) * 0.6; _tp = 0.05 + R() * 0.12; _next = 3 + R() * 4; }
            else if (Mood == "curious") { _ty = (R() < 0.5 ? -1 : 1) * (0.2 + R() * 0.3); _tp = (R() - 0.5) * 0.2; _next = 0.8 + R() * 1.4; }
            else if (R() < 0.35) { _ty = (R() - 0.5) * 0.06; _tp = (R() - 0.5) * 0.04; _next = 2 + R() * 3; }
            else { _ty = (R() - 0.5) * 0.85; _tp = (R() - 0.5) * 0.32; _next = 1.6 + R() * 3.4; }
        }
        (_gx, _vgx) = Spring(_gx, _vgx, _ty, 20, dt);
        (_gy, _vgy) = Spring(_gy, _vgy, _tp, 20, dt);
        (_yaw, _vy) = Spring(_yaw, _vy, _ty * 0.85, 4.2, dt);
        (_pitch, _vp) = Spring(_pitch, _vp, _tp * 0.8, 4.2, dt);
        double talk = Math.Min(1, jaw * 1.5);
        double yaw = _yaw + 0.02 * Math.Sin(t * 0.31) + 0.03 * talk * Math.Sin(t * 1.7);
        double pitch = _pitch + _mPitch + 0.015 * Math.Sin(t * 0.23) + 0.035 * talk * Math.Sin(t * 5.1) - 0.03 * flash
            + 0.025 * _mBounce * Math.Max(0, Math.Sin(t * 5.5)) * (0.4 + talk);
        return new HeadPose(yaw, pitch, -0.16 * yaw + _mTilt + 0.02 * Math.Sin(t * 0.47),
            Math.Clamp((_gx - _yaw) / 0.3, -1, 1), Math.Clamp((_gy - _pitch) / 0.2, -1, 1),
            _mGlow, _mLid, _mWarm);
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
    /// <summary>Grid size: the first (Cols+1)*(Rows+1) points are the grid, row by row.</summary>
    public const int Cols = NC, Rows = NR;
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
