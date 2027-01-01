# Watches one process every few milliseconds until it ends: its TCP connections and the libraries of accounts and of encryption that it loads.
# The connection of WebView2 at the end lasts 0.2 s, and a look with each photograph does not see it. It captures no traffic. Used by window.ps1.
Add-Type -ReferencedAssemblies System.Collections, System.Runtime.InteropServices, System.Threading, System.Threading.Thread, System.Net.Primitives, System.Text.RegularExpressions, System.Linq -TypeDefinition @'
using System; using System.Collections.Generic; using System.Linq; using System.Net; using System.Runtime.InteropServices; using System.Text; using System.Text.RegularExpressions; using System.Threading;
public class Eye {
  [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, int id);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint ms);
  [DllImport("kernel32.dll")] static extern bool K32EnumProcessModulesEx(IntPtr h, IntPtr[] list, int size, out int need, uint which);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern uint K32GetModuleBaseNameW(IntPtr h, IntPtr module, StringBuilder name, int size);
  [DllImport("iphlpapi.dll")] static extern int GetExtendedTcpTable(byte[] table, ref int size, bool order, int family, int kind, int zero);
  static readonly string[] States = { "", "Closed", "Listen", "SynSent", "SynReceived", "Established", "FinWait1", "FinWait2", "CloseWait", "Closing", "LastAck", "TimeWait", "DeleteTcb" };
  static readonly Regex Wanted = new Regex("(?i)oneauth|msal|ncryptsslp|schannel");
  readonly HashSet<string> seen = new(); readonly int id; readonly Thread thread;
  public volatile string Phase = "open"; public int Open, Closing;
  public string[] Seen { get { lock (seen) return seen.OrderBy(s => s, StringComparer.Ordinal).ToArray(); } }
  public Eye(int id) { this.id = id; thread = new Thread(Watch) { IsBackground = true, Priority = ThreadPriority.AboveNormal }; thread.Start(); }
  public bool Wait(int ms) => thread.Join(ms);
  void Note(string what) { lock (seen) seen.Add(Phase + " " + what); }
  void Watch() {
    IntPtr h = OpenProcess(0x100000 | 0x400 | 0x10, false, id);
    if (h == IntPtr.Zero) { Note("cannot be watched:"); return; }
    var modules = new IntPtr[1024]; var known = new HashSet<IntPtr>(); var table = new byte[1 << 20]; var name = new StringBuilder(260);
    while (WaitForSingleObject(h, 0) != 0) {
      if (K32EnumProcessModulesEx(h, modules, modules.Length * IntPtr.Size, out int need, 3))
        foreach (var m in modules.Take(need / IntPtr.Size)) if (!known.Contains(m)) {
          name.Clear();
          if (K32GetModuleBaseNameW(h, m, name, 260) == 0) continue;
          known.Add(m); if (Wanted.IsMatch(name.ToString())) Note(name.ToString().ToLowerInvariant());
        }
      foreach (bool four in new[] { true, false }) {
        int size = table.Length, row = four ? 24 : 56;
        if (GetExtendedTcpTable(table, ref size, false, four ? 2 : 23, 5, 0) != 0) continue;
        for (int i = 0, o = 4; i < BitConverter.ToInt32(table, 0); i++, o += row) if (BitConverter.ToInt32(table, o + row - 4) == id) {
          var ip = new IPAddress(new ReadOnlySpan<byte>(table, o + (four ? 12 : 24), four ? 4 : 16)); int port = o + (four ? 16 : 44);
          Note(States[Math.Min(BitConverter.ToInt32(table, o + (four ? 0 : 48)), 12)] + " " + ip + ":" + (table[port] << 8 | table[port + 1]));
        }
      }
      if (Phase == "open") Open++; else Closing++;
      Thread.Sleep(3);
    }
    CloseHandle(h);
  }
}
'@
