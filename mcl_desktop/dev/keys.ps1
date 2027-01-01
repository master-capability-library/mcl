# A route through the window that uses only the keyboard, for window.ps1 -Part keys. The same route has two senders, and the notes say which one it was:
#   messages  the message of each key, posted to the engine of the window that window.ps1 opened. It is a rehearsal, not a keyboard: Windows gives nothing, the
#             window need not be in front, and there is no Shift, Ctrl or Alt. Nothing else on the computer can get them.
#   real      the keyboard of Windows (SendInput). It never brings a window to the front: a person clicks on it after it opens, and it starts when nobody has touched
#             the computer for a minute. Before each key it looks at who is in front and at the last input: if either is of somebody else, it sends nothing more.
Add-Type -ReferencedAssemblies System.Collections, System.Runtime.InteropServices, System.Drawing.Common, System.Drawing.Primitives, System.Runtime, System.Threading, System.Threading.Thread -TypeDefinition @'
using System; using System.Collections.Generic; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices; using System.Text;
public static class Keys {
  delegate bool Each(IntPtr h, IntPtr l);
  [StructLayout(LayoutKind.Sequential)] struct LAST { public uint size, time; }
  [StructLayout(LayoutKind.Sequential)] struct THREAD { public int size, flags; public IntPtr active, focus, capture, menu, move, caret; public int l, t, r, b; }
  [StructLayout(LayoutKind.Explicit, Size = 40)] struct INPUT { [FieldOffset(0)] public uint type; [FieldOffset(8)] public ushort key; [FieldOffset(10)] public ushort scan; [FieldOffset(12)] public uint flags; }
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h, Each e, IntPtr l);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr h, StringBuilder b, int n);
  [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] static extern uint MapVirtualKeyW(uint key, uint how);
  [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LAST l);
  [DllImport("kernel32.dll")] static extern uint GetTickCount();
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] all, int size);
  [DllImport("user32.dll")] static extern IntPtr OpenInputDesktop(uint f, bool i, uint a);
  [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool GetUserObjectInformationW(IntPtr h, int what, StringBuilder b, int n, out int need);
  [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref THREAD g);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr zero);
  /// Whether the engine still has the keyboard of its window. It loses it when another window comes to the front: from then on it takes no key, posted or not.
  public static bool Has(IntPtr window, IntPtr engine) { var g = new THREAD { size = Marshal.SizeOf<THREAD>() }; return GetGUIThreadInfo(GetWindowThreadProcessId(window, IntPtr.Zero), ref g) && g.focus == engine; }
  static uint Last() { var l = new LAST { size = 8 }; GetLastInputInfo(ref l); return l.time; }
  public static double Rest() => unchecked(GetTickCount() - Last()) / 1000.0;                      // seconds since anybody, or this, touched anything
  static uint mine; public static int Sent;
  public static void Start() { mine = Last(); }
  public static uint LastInput => Last();
  static bool Unlocked() { var h = OpenInputDesktop(0, false, 1); if (h == IntPtr.Zero) return false; var b = new StringBuilder(99); GetUserObjectInformationW(h, 2, b, 198, out _); CloseDesktop(h); return b.ToString() == "Default"; }
  /// Why a real key must not be sent now, or nothing.
  public static string Refuse(IntPtr window) => !Unlocked() ? "the session is locked" : GetForegroundWindow() != window ? "another window is in front" : Last() != mine ? "somebody used the computer" : "";
  static bool Far(int k) => k is >= 0x21 and <= 0x28;                                               // arrows, Home, End and the pages: they are extended keys
  /// One key with the ones that are held with it, down and up in one piece: nothing of another program can come between them and none stays down.
  public static string Real(IntPtr window, int key, int[] with) {
    var no = Refuse(window); if (no != "") return no;
    var all = new List<INPUT>(); void Add(int k, bool up) => all.Add(new INPUT { type = 1, key = (ushort)k, scan = (ushort)MapVirtualKeyW((uint)k, 0), flags = (up ? 2u : 0) | (Far(k) ? 1u : 0) });
    foreach (int k in with) Add(k, false); Add(key, false); Add(key, true); for (int i = with.Length; i-- > 0;) Add(with[i], true);
    uint from = GetTickCount(); if (SendInput((uint)all.Count, all.ToArray(), 40) != all.Count) return "Windows did not take the key";
    Sent++; System.Threading.Thread.Sleep(25); uint last = Last(); int after = unchecked((int)(last - from)); if (after < -20 || after > 60) return "somebody used the computer"; mine = last; return "";
  }
  public static IntPtr Engine(IntPtr window) { var got = IntPtr.Zero; var b = new StringBuilder(99); EnumChildWindows(window, (h, _) => { GetClassNameW(h, b, 99); if (b.ToString() == "Chrome_WidgetWin_1") got = h; return got == IntPtr.Zero; }, IntPtr.Zero); return got; }
  /// The engine makes the character itself from the key, as with a keyboard.
  public static void Post(IntPtr engine, int key) {
    uint l = 1 | MapVirtualKeyW((uint)key, 0) << 16 | (Far(key) ? 1u << 24 : 0);
    PostMessageW(engine, 0x100, (IntPtr)key, (IntPtr)l); System.Threading.Thread.Sleep(20); PostMessageW(engine, 0x101, (IntPtr)key, (IntPtr)(l | 0xC0000000)); Sent++;
  }
  /// How many of the four sides of a box have a line of this colour along them, outside (as nearly every ring) or just inside: a line, and not a filled box.
  public static int Ring(Bitmap picture, int left, int top, int right, int bottom, int colour, int near) {
    var d = picture.LockBits(new Rectangle(0, 0, picture.Width, picture.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb); int sides = 0;
    try {
      bool Is(int x, int y) { if (x < 0 || y < 0 || x >= d.Width || y >= d.Height) return false; int p = Marshal.ReadInt32(d.Scan0, y * d.Stride + x * 4), n = 0; for (int k = 0; k < 24; k += 8) n = Math.Max(n, Math.Abs((p >> k & 255) - (colour >> k & 255))); return n <= near; }
      for (int side = 0; side < 4; side++) {
        var part = new double[25];                                                                 // from 12 inside to 12 outside
        for (int o = 0; o < 25; o++) {
          bool flat = side < 2; int a = (flat ? left : top) + 5, z = (flat ? right : bottom) - 5, at = side switch { 0 => top - (o - 12), 1 => bottom - 1 + (o - 12), 2 => left - (o - 12), _ => right - 1 + (o - 12) }, n = 0;
          for (int i = a; i < z; i++) if (flat ? Is(i, at) : Is(at, i)) n++;
          part[o] = z > a ? (double)n / (z - a) : 0;
        }
        for (int o = 4; o < 21; o++) if (part[o] >= 0.7 && Math.Min(Math.Min(part[o - 2], part[o - 3]), part[o - 4]) < 0.4 && Math.Min(Math.Min(part[o + 2], part[o + 3]), part[o + 4]) < 0.4) { sides++; break; }
      }
    } finally { picture.UnlockBits(d); }
    return sides;
  }
  /// How much of the strip around a box is not the same in two pictures, in widths of a line: a ring of 2 that goes away is about 2. For the controls that have a border of the same colour.
  public static double Changed(Bitmap one, int left, int top, Bitmap other, int left2, int top2, int width, int height) {
    int n = 0; for (int y = -8; y < height + 8; y++) for (int x = -8; x < width + 8; x++) {
      if (x >= 5 && x < width - 5 && y >= 5 && y < height - 5) { x = width - 6; continue; }
      int a = left + x, b = top + y, c = left2 + x, e = top2 + y; if (Math.Min(Math.Min(a, b), Math.Min(c, e)) < 0 || Math.Max(a, c) >= one.Width || Math.Max(b, e) >= one.Height) continue;
      Color p = one.GetPixel(a, b), q = other.GetPixel(c, e); if (Math.Max(Math.Max(Math.Abs(p.R - q.R), Math.Abs(p.G - q.G)), Math.Abs(p.B - q.B)) > 34) n++; }
    return (double)n / (2 * (width + height));
  }
}
'@
$Codes = @{ Tab = 9; Enter = 13; Escape = 27; End = 35; Home = 36; Left = 37; Up = 38; Right = 39; Down = 40; Shift = 16; Control = 17; Alt = 18 }
$Blue = @{ oscuro = 0x83b4ce; claro = 0x2b6585 }                 # --blue of css/tokens.css: the ring of the focus
$stops = [System.Collections.Generic.List[object]]::new()

function Send-Key([string]$Key, [string[]]$With = @()) {
  $code = if ($Codes.ContainsKey($Key)) { $Codes[$Key] } else { [int][char]$Key.ToUpperInvariant() }
  if ($Keys -eq 'real') { $no = [Keys]::Real($handle, $code, [int[]]@($With | ForEach-Object { $Codes[$_] })); if ($no) { throw "no more keys were sent: $no" } }
  elseif ($With) { throw 'a posted message has no Shift, Ctrl or Alt' } else { [Keys]::Post($engine, $code) }
}
$holds = [System.Windows.Automation.PropertyCondition]::new($A::HasKeyboardFocusProperty, $true)
function Get-Focus {                                             # what the window says that has the keyboard; the last one is the innermost
  $e = @($root.FindAll($All, $holds))[-1]; if (-not $e) { return $null }
  $c = $e.Current; $r = $c.BoundingRectangle
  [pscustomobject]@{ element = $e; key = ($e.GetRuntimeId() -join '.'); name = $c.Name; kind = $c.ControlType.ProgrammaticName -replace '^ControlType\.', ''; class = $c.ClassName; id = $c.AutomationId; box = $r }
}
function Show-Focus($f) { if ($f) { "$($f.kind) '$($f.name)' $($f.class)" } else { 'nothing' } }
function Wait-Focus([scriptblock]$Test, [double]$Seconds = 12) { $until = (Get-Date).AddSeconds($Seconds); do { $f = try { Get-Focus } catch { }; if ($f -and (& $Test $f)) { return $f } Start-Sleep -Milliseconds 80 } while ((Get-Date) -lt $until); $null }
function Step-Focus {                                            # one Tab: what has the keyboard then
  $was = Get-Focus; Send-Key 'Tab'
  $f = Wait-Focus { param($f) -not $was -or $f.key -ne $was.key } 8          # a computer that is busy tells it late
  if ($f) { $f } else { Get-Focus }
}
function Step-To([string]$What, [scriptblock]$Test, [int]$Most = 90) {      # Tab until something has the keyboard. It fails if the keyboard stays in one place
  $same = 0; $last = $null; $n = 0; $f = Get-Focus
  while (-not ($f -and $f.kind -ne 'Document' -and (& $Test $f))) {
    if ($same -ge 1 -and -not [Keys]::Has($handle, $engine)) { throw "the window lost the keyboard on the way to $What`: another window came to the front, or somebody used the computer" }
    if ($n -ge $Most -or $same -ge 3) { throw "Tab did not reach: $What. After $n it was in $(Show-Focus $f)" }
    $f = Step-Focus; $n++; if ($f -and $f.key -eq $last) { $same++ } else { $same = 0 }; $last = if ($f) { $f.key }
  }
  $stops.Add([ordered]@{ what = $What; tabs = $n; got = Show-Focus $f }); $f
}
function Get-Picture {
  [Shot]::Dpi(); $r = [Shot+RECT]::new(); [void][Shot]::GetWindowRect($handle, [ref]$r); $b = [System.Drawing.Bitmap]::new($r.R - $r.L, $r.B - $r.T); $g = [System.Drawing.Graphics]::FromImage($b); $dc = $g.GetHdc()
  [void][Shot]::PrintWindow($handle, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose(); [pscustomobject]@{ picture = $b; left = $r.L; top = $r.T; right = $r.R; bottom = $r.B }
}
# Sides of the ring that can be seen around a thing in a picture; -1 if it is not inside the window. A list that says which row it is in has the ring in the list or in the row.
# With the colour near it and with one less near: over a blue wall only one of the two tells the line from what is behind.
function Get-Sides($p, $f, [string]$Theme) {
  $boxes = @($f.element.Current.BoundingRectangle); if ($f.kind -eq 'ListItem') { $up = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($f.element); if ($up) { $boxes += $up.Current.BoundingRectangle } }
  $best = -1; foreach ($b in $boxes) { if ($b.IsEmpty -or $b.Bottom -lt $p.top -or $b.Top -gt $p.bottom) { continue }
    foreach ($near in 16, 34) { $best = [math]::Max($best, [Keys]::Ring($p.picture, $b.Left - $p.left, $b.Top - $p.top, $b.Right - $p.left, $b.Bottom - $p.top, $Blue[$Theme], $near)) } }
  $best
}
function Get-Seen($f, [string]$Theme) {                          # a picture and the sides in it; a ring that is not drawn yet has another two chances
  foreach ($wait in 160, 500, 1500) { Start-Sleep -Milliseconds $wait; $p = Get-Picture; $n = Get-Sides $p $f $Theme; if ($n -ge 3 -or $wait -eq 1500) { return [pscustomobject]@{ picture = $p; sides = $n } }; $p.picture.Dispose() }
}
function Test-Ring([string]$What, $f, [string]$Theme) { $got = Get-Seen $f $Theme; $n = $got.sides; $got.picture.picture.Dispose(); Test-Point "$What has a ring that can be seen ($Theme)" ($n -ge 3) "$n sides of $(Show-Focus $f)" }
function Test-Title([string]$Name) { [bool](Wait-Focus { param($f) $f.kind -eq 'Text' -and $f.name -eq $Name } 20) }

function Wait-Hands {                                            # only for the real keyboard: a person puts the window in front and lets go
  if ($Keys -ne 'real') { return }
  Write-Host ''; Write-Host '  Haz clic en la barra de título de la ventana MCL y suelta el teclado y el ratón.'; Write-Host "  La prueba empieza sola cuando pasen $Rest segundos sin que nadie toque nada. Tarda unos dos minutos."; Write-Host '  Si tocas algo, se detiene y no escribe nada más.'; Write-Host ''
  $until = (Get-Date).AddMinutes(10); $first = [Keys]::LastInput       # Windows can leave the window in front by itself when it opens: without a person after that, it does not start
  while ([Shot]::GetForegroundWindow() -ne $handle -or [Keys]::LastInput -eq $first -or [Keys]::Rest() -lt $Rest) { if ((Get-Date) -gt $until) { throw 'nobody put the window in front, or the computer was never at rest: no key was sent' }; Start-Sleep -Milliseconds 500 }
  [Keys]::Start(); Write-Host '  Empieza.'
}

function Test-Round([string]$Name, [string]$Theme) {             # Tab through a whole page: it comes back to the start, and each stop can be seen. What had the keyboard before is the control: its ring must be gone
  $seen = [System.Collections.Generic.List[string]]::new(); $bad = @(); $ghosts = @(); $controls = 0; $ended = $false; $last = $before = $null
  for ($n = 0; $n -lt 140; $n++) {
    $f = Step-Focus; if (-not $f) { $bad += "nothing after $n"; break }
    if ($seen.Contains($f.key)) { $ended = $seen.IndexOf($f.key) -le 1; break }
    $seen.Add($f.key); if ($f.kind -eq 'Document') { $last = $null; continue }
    $got = Get-Seen $f $Theme; $p = $got.picture; $sides = $got.sides; $box = $f.element.Current.BoundingRectangle
    if ($sides -lt 3) { $bad += "$sides sides: $(Show-Focus $f)" }
    if ($last -and $last.kind -ne 'ListItem') {
      $was = $last.element.Current.BoundingRectangle
      if (-not [System.Windows.Rect]::Inflate($was, 14, 14).IntersectsWith($box)) {
        $controls++; $left = Get-Sides $p $last $Theme
        if ($left -ge 3) { $changed = [Keys]::Changed($before.picture, $old.Left - $before.left, $old.Top - $before.top, $p.picture, $was.Left - $p.left, $was.Top - $p.top, $was.Width, $was.Height); if ($changed -lt 0.7) { $ghosts += "$left sides, $([math]::Round($changed, 2)) changed: $(Show-Focus $last)" } }
      }
    }
    if ($before) { $before.picture.Dispose() }; $before = $p; $last = $f; $old = $box
  }
  if ($before) { $before.picture.Dispose() }
  $notes["round_${Name}_$Theme"] = "$($seen.Count) stops, $controls controls without the keyboard"
  Test-Point "$Name, in $Theme`: Tab goes through $($seen.Count) stops and comes back to the first" ($ended -and $seen.Count -gt 8) "last: $(Show-Focus $f)"
  Test-Point "$Name, in $Theme`: each stop can be seen" (-not $bad) ($bad -join ' | ')
  Test-Point "$Name, in $Theme`: and the ring goes away from the $controls that lose the keyboard" ($controls -gt 4 -and -not $ghosts) ($ghosts -join ' | ')
}

function Invoke-KeyRoute {
  $script:engine = [Keys]::Engine($handle); if ($engine -eq [IntPtr]::Zero) { throw 'the engine of the window was not found' }
  $front = [Shot]::GetForegroundWindow(); Wait-Hands
  $notes.keys = if ($Keys -eq 'real') { 'the keyboard of Windows (SendInput), with this window in front' } else { 'messages posted to the engine of this window: a rehearsal, not a keyboard' }
  $theme = if (Find-Name 'Tema claro' $Kind::Button) { 'oscuro' } else { 'claro' }

  $f = Step-To 'Entrar al campus' { param($f) $f.name -eq 'Entrar al campus' }; Test-Ring 'the way into the campus' $f $theme; Save-Photo '70_inicio_foco'
  Send-Key 'Enter'; Test-Point 'Enter opens Campus, and the keyboard is in its title' (Test-Title 'Campus') (Show-Focus (Get-Focus))
  if (-not (Wait-For { (Test-Words 'en la estanter') -and -not (Test-Words 'Abriendo') } 25)) { throw 'the room did not open' }
  Start-Sleep -Milliseconds 700
  $f = Step-To 'the name of a collection in the scene' { param($f) $f.class -match '\bgroup\b' }; $collection = $f.name; Test-Ring 'the name of a collection' $f $theme
  Send-Key 'Enter'; Test-Point 'Enter on it brings its records to the list' ((Wait-For { Test-Words 'en esta colección' }) -and (Find-Name "Libros de $collection" $Kind::List)) ((Get-Words | Select-Object -Last 30) -join ' | ')
  $now = Get-Focus; Test-Point 'and the keyboard stays where it was' ($now.name -eq $collection) (Show-Focus $now); Save-Photo '71_coleccion_foco'
  $f = Step-To 'the list of that collection' { param($f) $f.name -eq "Libros de $collection" -or $f.id -match '^rows-' }
  Send-Key 'Down'; Send-Key 'Down'
  $book = Wait-Focus { param($f) $f.id -eq 'rows-1' } 4; if (-not $book) { throw "the arrows did not reach the second book: $(Show-Focus (Get-Focus))" }
  Test-Point 'the arrows choose a book of that collection' $book.name.Contains($collection) $book.name; Test-Ring 'the list' $book $theme; Save-Photo '72_libro_foco'; $beside = Get-Words
  Send-Key 'Enter'; $title = Wait-Focus { param($f) $f.kind -eq 'Text' -and $f.name -and $f.name -ne 'Campus' } 20; $name = "$($title.name)"
  Test-Point 'Enter opens its card, and the keyboard is in its title' ($name -and $book.name.Contains($name) -and $beside -contains $name -and (Wait-For { Test-Words 'Identidad exacta' })) "$name / $($book.name)"; Save-Photo '73_ficha_foco'
  $back = { param($f) $f.name -eq $book.name }
  Send-Key 'Escape'; $f = Wait-Focus $back 20; Test-Point 'Escape goes back to the same book of the list' $f (Show-Focus (Get-Focus))
  if ($f) { Start-Sleep -Milliseconds 900; Test-Ring 'the book, on the way back' $f $theme; Save-Photo '74_regreso_foco' }
  Send-Key 'Enter'; if (-not (Test-Title $name)) { throw 'the card did not open again' }
  $f = Step-To 'Volver a la sala' { param($f) $f.name -eq 'Volver a la sala' }; Test-Ring 'the way back' $f $theme
  Send-Key 'Enter'; Test-Point 'and its own button goes back to the same book too' (Wait-Focus $back 20) (Show-Focus (Get-Focus))

  # The project of the example, and Continuar from Inicio. Then another one that is newer, with the example as the last that was seen: Continuar is the last that changed.
  $project = { param($name) @($root.FindAll($All, [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Kind::Tab)) | Where-Object { $_.Current.Name -eq "Partes de $name" }).Count -eq 1 }
  $example = 'Ejemplo inventado: revisar un informe'; $held = { param($f) $f.kind -ne 'Document' }
  function Open-Place([string]$Name, [string]$Title) { $f = Step-To $Name { param($f) $f.name -eq $Name -and $f.kind -eq 'Button' }; Send-Key 'Enter'; Test-Point "$Name opens with the keyboard in its title" (Test-Title $Title) (Show-Focus (Get-Focus)) }
  function Test-GoOn([string]$Name, [string]$Photo) {
    Open-Place 'Inicio' 'Tu biblioteca'; $f = Step-To 'Continuar' { param($f) $f.name -like 'Continuar*' }
    Test-Point "Continuar says the whole name of the project that changed last: $Name" ($f.name -match "^Continuar\s+$([regex]::Escape($Name))$") $f.name; Test-Ring 'Continuar' $f $theme; Save-Photo "${Photo}_continuar"
    Send-Key 'Enter'; Test-Point "and Enter opens it: $Name" (Wait-For { & $project $Name } 20) ((Get-Words) -join ' | '); Test-Point 'with the keyboard in the title of the page' (Test-Title 'Proyectos') (Show-Focus (Get-Focus)); Save-Photo "${Photo}_proyecto"
  }
  Open-Place 'Proyectos' 'Proyectos'
  $sample = { param($f) $f.name -eq 'Cargar un proyecto de ejemplo' }; $answer = { param($f) $f.name -eq 'Cargar el ejemplo' -and $f.class -match 'main' }
  $f = Step-To 'Cargar un proyecto de ejemplo' $sample; Test-Ring 'the button of the example' $f $theme
  Send-Key 'Enter'; $f = Wait-Focus $answer; Test-Point 'the question of the example starts in its answer' $f (Show-Focus (Get-Focus)); Test-Ring 'the answer' $f $theme; Save-Photo '75_pregunta_foco'
  Send-Key 'Escape'; Test-Point 'Escape says no, and the keyboard goes back to the button' ((Wait-Focus $sample) -and -not (Test-Words '¿Cargar un proyecto de ejemplo?')) (Show-Focus (Get-Focus))
  Send-Key 'Enter'; if (-not (Wait-Focus $answer)) { throw 'the question did not open again' }
  Send-Key 'Enter'; Test-Point 'Enter loads the invented project' (Wait-For { & $project $example } 20) ((Get-Words) -join ' | ')
  Test-Point 'and the keyboard is not lost' (Wait-Focus $held 5) (Show-Focus (Get-Focus))
  Test-GoOn $example '76_ejemplo'
  $f = Step-To 'Crear un proyecto' { param($f) $f.name -eq 'Crear un proyecto' -and $f.kind -eq 'Button' }
  Send-Key 'Enter'; Test-Point 'the question of a new one starts in what has to be written' (Wait-Focus { param($f) $f.name -eq 'Nombre del proyecto' -and $f.kind -eq 'Edit' }) (Show-Focus (Get-Focus))
  foreach ($letter in 'prueba'.ToCharArray()) { Send-Key "$letter" }
  Send-Key 'Enter'; Test-Point 'what is written makes a project' (Wait-For { & $project 'prueba' }) ((Get-Words) -join ' | '); Test-Point 'and the keyboard is not lost' (Wait-Focus $held 5) (Show-Focus (Get-Focus))
  $f = Step-To 'the example, in the list of projects' { param($f) $f.name -like "$example*candidatas" }; Test-Ring 'a project of the list' $f $theme
  Send-Key 'Enter'; if (-not (Wait-For { & $project $example })) { throw 'the example did not open from the list' }
  Test-GoOn 'prueba' '77_otro'

  if ($Keys -eq 'real') {                                      # what a posted message cannot carry
    Send-Key '2' 'Alt'; Test-Point 'Alt+2 opens Campus' (Test-Title 'Campus') (Show-Focus (Get-Focus))
    Send-Key 'K' 'Control'; Test-Point 'Ctrl+K goes to the search' (Wait-Focus { param($f) $f.id -eq 'search' }) (Show-Focus (Get-Focus))
    Send-Key 'Tab'; [void](Wait-Focus { param($f) $f.id -ne 'search' }); Send-Key 'Tab' 'Shift'; Test-Point 'Shift+Tab goes back' (Wait-Focus { param($f) $f.id -eq 'search' }) (Show-Focus (Get-Focus))
    Send-Key 'Escape'; Test-Point 'Escape leaves the search for the title' (Test-Title 'Campus') (Show-Focus (Get-Focus))
  } else {                                                       # the rings are the same with both senders: they are looked at here, where nobody is waiting
    $notes.not_tried = 'Alt+1..6, Ctrl+K and Shift+Tab: a posted message does not carry them'
    foreach ($t in $theme, $(if ($theme -eq 'oscuro') { 'claro' } else { 'oscuro' })) {
      if ($t -ne $theme) { $f = Step-To 'the theme' { param($f) $f.name -like 'Tema *' }; Send-Key 'Enter'; Start-Sleep -Milliseconds 500 }
      foreach ($place in 'Inicio', 'Campus', 'Proyectos') {
        $f = Step-To $place { param($f) $f.name -eq $place -and $f.kind -eq 'Button' }; Send-Key 'Enter'; if (-not (Test-Title $(if ($place -eq 'Inicio') { 'Tu biblioteca' } else { $place }))) { throw "$place did not open" }
        if ($place -eq 'Campus') { [void](Wait-For { Test-Words 'en la estanter' } 20) }; Start-Sleep -Milliseconds 1200
        Test-Round $place $t
      }
    }
  }
  $notes.keys_sent = [Keys]::Sent; $notes.stops = @($stops); $after = [Shot]::GetForegroundWindow()
  Test-Point 'this did not put the window in front' ($Keys -eq 'real' -or $after -ne $handle -or $front -eq $handle)
}
