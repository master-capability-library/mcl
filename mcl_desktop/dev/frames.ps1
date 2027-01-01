# Counts the new pictures that Windows gets from one window, with the capture of windows that Windows has (Windows.Graphics.Capture): no permission, no installation
# and nothing inside the program. For window.ps1 -Part frames. It keeps no picture: only the time of each one. While it counts, Windows draws a border around the window.
# What it says is of the whole window and after the compositor: it is not the time that the room takes to draw, and it cannot be more than the screen shows.
Add-Type -ReferencedAssemblies System.Collections, System.Runtime.InteropServices, System.Threading, System.Threading.Thread -TypeDefinition @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Threading;
public static class Frames {
  [StructLayout(LayoutKind.Sequential)] public struct Size2 { public int W, H; }
  [ComImport, Guid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IItemMaker { [PreserveSig] int CreateForWindow(IntPtr window, ref Guid iid, out IntPtr item); }
  [ComImport, Guid("79C3F95B-31F7-4EC2-A464-632EF5D30760"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IItem { void I1(); void I2(); void I3(); [PreserveSig] int Name(out IntPtr s); [PreserveSig] int Size(out Size2 s); }
  [ComImport, Guid("589B103F-6BBC-5DF5-A991-02E28B3B66D5"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IPoolMaker { void I1(); void I2(); void I3(); [PreserveSig] int CreateFreeThreaded(IntPtr device, int format, int buffers, Size2 size, out IntPtr pool); }
  [ComImport, Guid("24EB6D22-1975-422E-82E7-780DBD8DDF24"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IPool {
    void I1(); void I2(); void I3(); void Recreate(); [PreserveSig] int TryGetNextFrame(out IntPtr frame); void Add(); void Remove(); [PreserveSig] int CreateCaptureSession(IntPtr item, out IntPtr session); }
  [ComImport, Guid("814E42A9-F70F-4AD7-939B-FDDCC6EB880D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ISession { void I1(); void I2(); void I3(); [PreserveSig] int StartCapture(); }
  [ComImport, Guid("2C39AE40-7D2E-5044-804E-8B6799D4CF9E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ISession2 { void I1(); void I2(); void I3(); [PreserveSig] int GetCursor(out byte on); [PreserveSig] int SetCursor(byte on); }
  [ComImport, Guid("67C0EA62-1F85-5061-925A-239BE0AC09CB"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ISession5 { void I1(); void I2(); void I3(); [PreserveSig] int GetEvery(out long t); [PreserveSig] int SetEvery(long t); }
  [ComImport, Guid("FA50C623-38DA-4B32-ACF3-FA9734AD800E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IFrame { void I1(); void I2(); void I3(); void Surface(); [PreserveSig] int Time(out long t); }
  [ComImport, Guid("30D5A829-7FA4-4026-83BB-D75BAE4EA99E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IClose { void I1(); void I2(); void I3(); [PreserveSig] int Close(); }
  [DllImport("combase.dll")] static extern int RoInitialize(int how);
  [DllImport("combase.dll", CharSet = CharSet.Unicode)] static extern int WindowsCreateString(string s, int n, out IntPtr h);
  [DllImport("combase.dll")] static extern int WindowsDeleteString(IntPtr h);
  [DllImport("combase.dll")] static extern int RoGetActivationFactory(IntPtr name, ref Guid iid, out IntPtr factory);
  [DllImport("d3d11.dll")] static extern int D3D11CreateDevice(IntPtr a, int type, IntPtr s, uint flags, IntPtr l, uint n, uint sdk, out IntPtr device, out int level, out IntPtr context);
  [DllImport("d3d11.dll")] static extern int CreateDirect3D11DeviceFromDXGIDevice(IntPtr dxgi, out IntPtr device);
  static void Must(int hr, string what) { if (hr < 0) throw new Exception(what + " 0x" + hr.ToString("x8")); }
  static T As<T>(IntPtr p) => (T)Marshal.GetObjectForIUnknown(p);
  static T Factory<T>(string name) { Must(WindowsCreateString(name, name.Length, out IntPtr s), name); var iid = typeof(T).GUID; int hr = RoGetActivationFactory(s, ref iid, out IntPtr f); WindowsDeleteString(s); Must(hr, name); try { return As<T>(f); } finally { Marshal.Release(f); } }
  static Exception failed; static volatile bool stop; static Thread thread; static List<long> times; static readonly ManualResetEventSlim ready = new(false);
  /// Starts to count. The first pictures are of the capture itself: whoever measures waits a moment.
  public static void Start(IntPtr window) {
    failed = null; stop = false; times = new(); ready.Reset(); thread = new Thread(() => { try { Count(window); } catch (Exception e) { failed = e; } finally { ready.Set(); } }) { IsBackground = true, Priority = ThreadPriority.AboveNormal };
    thread.SetApartmentState(ApartmentState.MTA); thread.Start(); ready.Wait(10000); if (failed != null) throw failed;
  }
  /// The time of each new picture, in milliseconds of the clock of the computer.
  public static double[] Stop() { stop = true; thread.Join(5000); if (failed != null) throw failed; lock (times) return times.ConvertAll(t => t / 10000.0).ToArray(); }
  static void Count(IntPtr window) {
    RoInitialize(1); var iid = typeof(IItem).GUID;
    Must(Factory<IItemMaker>("Windows.Graphics.Capture.GraphicsCaptureItem").CreateForWindow(window, ref iid, out IntPtr item), "the window"); Must(As<IItem>(item).Size(out Size2 size), "its size");
    Must(D3D11CreateDevice(IntPtr.Zero, 1, IntPtr.Zero, 0x20, IntPtr.Zero, 0, 7, out IntPtr d3d, out _, out IntPtr context), "the graphics"); var one = new Guid("54ec77fa-1377-44e6-8c32-88fd5f44c84c"); Must(Marshal.QueryInterface(d3d, in one, out IntPtr dxgi), "the device");
    Must(CreateDirect3D11DeviceFromDXGIDevice(dxgi, out IntPtr some), "the device"); var two = new Guid("A37624AB-8D5F-4650-9D3E-9EAE3D9BC670"); Must(Marshal.QueryInterface(some, in two, out IntPtr device), "the device");
    Must(Factory<IPoolMaker>("Windows.Graphics.Capture.Direct3D11CaptureFramePool").CreateFreeThreaded(device, 87, 3, size, out IntPtr pool), "the pool"); var all = As<IPool>(pool);
    Must(all.CreateCaptureSession(item, out IntPtr session), "the session"); var s = As<ISession>(session);
    if (s is ISession2 a) a.SetCursor(0);                                                          // the pointer of the person is not a picture of this window
    if (s is ISession5 b) b.SetEvery(10000);                                                       // 1 ms: no limit of the capture under the one of the screen
    Must(s.StartCapture(), "the start"); ready.Set();
    while (!stop) { Must(all.TryGetNextFrame(out IntPtr f), "a picture"); if (f == IntPtr.Zero) { Thread.Sleep(1); continue; } var got = As<IFrame>(f); got.Time(out long t); lock (times) times.Add(t); ((IClose)got).Close(); Marshal.ReleaseComObject(got); Marshal.Release(f); }
    ((IClose)s).Close(); ((IClose)all).Close(); foreach (var p in new[] { session, pool, device, some, dxgi, context, d3d, item }) Marshal.Release(p);
  }
}
'@
function Measure-Frames([double]$Seconds, [scriptblock]$Meanwhile = { }) {   # new pictures per second, and the longest wait between two of them, with how busy the computer was
  $busy = { (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime }; $before = & $busy
  [Frames]::Start($handle); $watch = [System.Diagnostics.Stopwatch]::StartNew(); Start-Sleep -Milliseconds 400; $from = [System.Diagnostics.Stopwatch]::GetTimestamp() * 1000.0 / [System.Diagnostics.Stopwatch]::Frequency
  while ($watch.Elapsed.TotalSeconds -lt $Seconds + 0.4) { & $Meanwhile; Start-Sleep -Milliseconds 5 }
  $to = [System.Diagnostics.Stopwatch]::GetTimestamp() * 1000.0 / [System.Diagnostics.Stopwatch]::Frequency; $all = @([Frames]::Stop()); $after = & $busy     # both clocks count from when the computer started
  $times = @($all | Where-Object { $_ -ge $from -and $_ -le $to }); $long = ($to - $from) / 1000; $gaps = @(for ($i = 1; $i -lt $times.Count; $i++) { $times[$i] - $times[$i - 1] }) | Sort-Object
  $at = { param($part) if ($gaps) { [math]::Round(@($gaps)[[int][math]::Floor((@($gaps).Count - 1) * $part)], 1) } }
  [ordered]@{ seconds = [math]::Round($long, 2); pictures = $times.Count; per_second = [math]::Round($times.Count / $long, 1); wait_median_ms = & $at 0.5; wait_95_ms = & $at 0.95; wait_longest_ms = & $at 1; processor_percent = "$before before, $after after" }
}
