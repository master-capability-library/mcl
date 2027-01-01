# Opens the compiled window and uses it as an assistive technology does (UI Automation): it moves neither the pointer nor the keyboard, opens
# no port and photographs only this window.   pwsh -NoProfile -File mcl_desktop/dev/window.ps1 -Program <mcl-desktop.exe> -Out <new folder> [-Part walk|views|scenes|failures|absent|keys|agents|frames]
# Three parts are apart: `frames` counts the pictures that Windows gets from the window (frames.ps1) and judges nothing, `keys` uses only the keyboard (keys.ps1: -Keys messages is a rehearsal, -Keys real needs a person who clicks on the window), and `agents` photographs
# what a real client of MCP asks while it looks: it starts the one of -Client <file.py>, or waits for one that somebody starts with the TEMP and the library that it says.
# WebView2 connects at the end only if the window was in front: the note engine_watch says whether it was, and without it that check proves little.
# It ends only the window that it opened and processes that this window started. It leaves photographs and window-<part>.json.
param([Parameter(Mandatory)][string]$Program, [Parameter(Mandatory)][string]$Out, [ValidateSet('walk', 'views', 'scenes', 'failures', 'absent', 'keys', 'agents', 'frames')][string]$Part = 'walk',
  [int]$Records = 38,                                            # how many the invented library has (bridge/fixtures/library.py): the only place where it is written
  [ValidateSet('messages', 'real')][string]$Keys = 'messages', [int]$Rest = 60, [string]$Client = '', [string]$ClientMore = '')      # ClientMore: more words for the client, with spaces between them
Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Drawing.Common
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class Shot {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
  [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int ht, uint flags);
  [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  public static void Dpi() { SetThreadDpiAwarenessContext(new IntPtr(-4)); }
  public static void Size(IntPtr h, int w, int ht) { Dpi(); SetWindowPos(h, IntPtr.Zero, 0, 0, w, ht, 0x16); }   // no move, no order, no activation
}
'@
. (Join-Path $PSScriptRoot 'eye.ps1')
$A = [System.Windows.Automation.AutomationElement]; $All = [System.Windows.Automation.TreeScope]::Descendants; $Kind = [System.Windows.Automation.ControlType]
New-Item -ItemType Directory -Force $Out | Out-Null
$env:TEMP = $env:TMP = (New-Item -ItemType Directory (Join-Path $Out "temp-$Part")).FullName               # what the bridge leaves there is only of this run
$results = [System.Collections.Generic.List[object]]::new(); $notes = [ordered]@{}; $started = Get-Date
function Test-Point([string]$What, $Ok, $Seen = '') { $results.Add([ordered]@{ name = $What; ok = [bool]$Ok; seen = "$Seen" }); Write-Output "$(if ($Ok) { 'ok  ' } else { 'FAIL' }) $What $(if (-not $Ok) { $Seen })" }
function Wait-For([scriptblock]$What, [double]$Seconds = 12) { $until = (Get-Date).AddSeconds($Seconds); do { try { $v = & $What; if ($v) { return $v } } catch { } Start-Sleep -Milliseconds 120 } while ((Get-Date) -lt $until); $null }
function Get-Tree([int]$Root) {                                  # the processes that this window started, and the ones that those started
  $every = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, Name, CommandLine, CreationDate; $found = @(); $next = @($every | Where-Object { $_.ProcessId -eq $Root })
  while ($next) {                                                # Windows gives the number of a process that ended to another one: a child is not older than its parent
    $level = @(foreach ($p in $next) { $every | Where-Object { $_.ParentProcessId -eq $p.ProcessId -and $_.ProcessId -ne $p.ProcessId -and $_.CreationDate -ge $p.CreationDate } }); $found += $level; $next = $level
  }
  $found
}
function Open-Window([string]$Arguments = '') {
  $before = $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS
  if ($Arguments) { $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = $Arguments }                     # of the engine, given from outside: the program is the same
  try { $script:app = Start-Process $Program -PassThru } finally { $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = $before }
  $script:handle = Wait-For { $app.Refresh(); if ($app.MainWindowTitle -eq 'MCL') { $app.MainWindowHandle } } 20
  if (-not $handle) { throw 'the window did not appear' }
  [Shot]::Size($handle, 1600, 940)
  $script:root = $A::FromHandle($handle)
  $notes.engine_words = @(Get-Tree $app.Id | Where-Object { $_.Name -eq 'msedgewebview2.exe' -and $_.CommandLine -notlike '*--type=*' } | ForEach-Object { $_.CommandLine })
  if (-not (Wait-For { Test-Words "$Records registros" } 25)) { throw 'the page did not appear' }                  # the service has answered: nothing is on its way
  $script:eye = [Eye]::new((Get-Tree $app.Id | Where-Object { $_.Name -eq 'msedgewebview2.exe' -and $_.CommandLine -notlike '*--type=*' } | Select-Object -First 1).ProcessId)
}
function Find-Name([string]$Name, $Type) {
  $c = [System.Windows.Automation.AndCondition]::new([System.Windows.Automation.PropertyCondition]::new($A::NameProperty, $Name), [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Type))
  $root.FindFirst($All, $c)
}
function Invoke-Button([string]$Name, [string]$Expect = '') {
  $b = Wait-For { Find-Name $Name $Kind::Button }
  if (-not $b) { throw "there is no button: $Name" }
  $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
  Start-Sleep -Milliseconds 350
  if ($Expect -and -not (Wait-For { Test-Words $Expect })) { throw "after '$Name' this did not appear: $Expect" }
}
function Select-Item([string]$Name, $Type, [string]$Expect = '') {   # a tab, a radio button or a row
  $e = Wait-For { Find-Name $Name $Type }
  if (-not $e) { throw "there is nothing to choose: $Name" }
  $pattern = $null
  if ($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) { $pattern.Select() } else { $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
  Start-Sleep -Milliseconds 350
  if ($Expect -and -not (Wait-For { Test-Words $Expect } 20)) { throw "after '$Name' this did not appear: $Expect" }
}
function Get-Words { @($root.FindAll($All, [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Kind::Text)) | ForEach-Object { $_.Current.Name }) }
function Test-Words([string]$Part) { (Get-Words) -join "`n" | ForEach-Object { $_.Contains($Part) } }
function Get-Options { $root.FindAll($All, [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Kind::ListItem)) | Where-Object { $_.Current.AutomationId -match '^(rows|spines)-\d+$' } }
function Save-Photo([string]$Name) {
  Start-Sleep -Milliseconds 400
  [Shot]::Dpi(); $r = [Shot+RECT]::new(); [void][Shot]::GetWindowRect($handle, [ref]$r)
  $picture = [System.Drawing.Bitmap]::new($r.R - $r.L, $r.B - $r.T); $brush = [System.Drawing.Graphics]::FromImage($picture); $dc = $brush.GetHdc()
  $drawn = [Shot]::PrintWindow($handle, $dc, 2)
  Watch-Net
  $brush.ReleaseHdc($dc); $brush.Dispose(); $picture.Save((Join-Path (Resolve-Path $Out) "$Name.png")); $notes["photo_$Name"] = "$($picture.Width)x$($picture.Height) $drawn"; $picture.Dispose()
}
# PrintWindow can miss the pane with a blur of Inicio (on the screen it was there each time that it was looked at). A picture where the big number is
# not there is kept with its own name and taken again, and the notes say how many were lost.
function Save-Home([string]$Name) {
  foreach ($k in 0..5) {
    Save-Photo $Name; $file = Join-Path (Resolve-Path $Out) "$Name.png"; $b = [System.Drawing.Bitmap]::new($file); $seen = @{}
    for ($x = 60; $x -lt 140; $x++) { for ($y = 460; $y -lt 530; $y += 3) { $seen[$b.GetPixel($x, $y).ToArgb()] = 1 } }
    $b.Dispose(); if ($seen.Count -gt 8) { break }
    Move-Item -LiteralPath $file (Join-Path (Resolve-Path $Out) "${Name}_incompleta_$($k + 1).png"); $notes["lost_$Name"] = $k + 1
  }
  Test-Point "the picture of $Name has its big number" ($seen.Count -gt 8) "$($seen.Count) colours"
}
function Get-Bridge { @(Get-Tree $app.Id | Where-Object { $_.Name -like 'python*' }) }
$net = [ordered]@{}
function Watch-Net {                                            # connections and ports of the window and of everything that it started
  $tree = @(Get-CimInstance Win32_Process -Filter "ProcessId=$($app.Id)") + @(Get-Tree $app.Id); $who = @{}; $tree | ForEach-Object { $who[[int]$_.ProcessId] = "$($_.Name) $([regex]::Match([string]$_.CommandLine, '--utility-sub-type=\S+|--type=\S+').Value)" }
  Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object { $who.ContainsKey([int]$_.OwningProcess) } | ForEach-Object { $net["$($who[[int]$_.OwningProcess]) tcp $($_.State) -> $($_.RemoteAddress):$($_.RemotePort)"] = 1 }
  Get-NetUDPEndpoint -ErrorAction SilentlyContinue | Where-Object { $who.ContainsKey([int]$_.OwningProcess) } | ForEach-Object { $net["$($who[[int]$_.OwningProcess]) udp $($_.LocalAddress):$($_.LocalPort)"] = 1 }
}
function Get-Left { @(Get-ChildItem $env:TEMP -Directory -Filter 'mcl-desktop-*' -ErrorAction SilentlyContinue).Count }
function Close-Window {
  Watch-Net; $notes.network = @($net.Keys)
  Test-Point 'no connection and no port in any of its processes, looked at with each photograph' ($net.Count -eq 0) ($net.Keys -join ' | ')
  $ids = @(Get-Tree $app.Id | ForEach-Object { $_.ProcessId }); $front = [Shot]::GetForegroundWindow() -eq $handle
  $eye.Phase = 'closing'; $root.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()
  $ended = $app.WaitForExit(8000)
  if (-not $ended) { $app.Kill() }
  $alive = Wait-For { $script:still = @(Get-Process -Id $ids -ErrorAction SilentlyContinue); if (-not $still) { 'none' } } 15
  Test-Point 'closing the window ends everything that it started' ($ended -and $alive -eq 'none') "ended $ended, exit $($app.ExitCode), still there: $(($still | ForEach-Object { "$($_.ProcessName) $($_.Id)" }) -join ', ')"
  $whole = $eye.Wait(10000); $late = @($eye.Seen | Where-Object { $_ -match 'oneauth|:' }); $notes.engine_watch = "in front $front, looked $($eye.Open) times open and $($eye.Closing) while closing, until its end $whole"
  Test-Point 'the main process of the engine connects to nothing, also while it closes' ($whole -and $eye.Closing -gt 0 -and -not $late) "$($late -join ' | ') $($notes.engine_watch)"
}

function Show-Place([string]$Name, [string]$Expect, [string]$Photo) {   # one place of the bar: it opens, says what it should and is photographed
  Invoke-Button $Name
  Test-Point "$Name opens and says '$Expect'" (Wait-For { Test-Words $Expect } 20) ((Get-Words | Select-Object -First 14) -join ' | ')
  Start-Sleep -Milliseconds 500; Save-Photo $Photo
}

function Test-Scene([string]$Scale, [string]$View, [string]$Photo, [string]$When) {      # the scale and the camera that were asked for are the ones that are on, and there is a picture
  $on = { param($n) (Find-Name $n $Kind::RadioButton).GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected }
  $stage = @($root.FindAll($All, [System.Windows.Automation.Condition]::TrueCondition) | Where-Object { $_.Current.Name -like 'Escena de *' })[0]; $said = $stage.Current.Name; $box = $stage.Current.BoundingRectangle
  [Shot]::Dpi(); $r = [Shot+RECT]::new(); [void][Shot]::GetWindowRect($handle, [ref]$r); $b = [System.Drawing.Bitmap]::new((Join-Path (Resolve-Path $Out) "$Photo.png")); $seen = @{}
  for ($x = $box.Left - $r.L + 20; $x -lt $box.Right - $r.L - 20; $x += 9) { for ($y = $box.Top - $r.T + 20; $y -lt $box.Bottom - $r.T - 20; $y += 9) { $c = $b.GetPixel($x, $y); $seen[($c.R -shr 3 -shl 10) + ($c.G -shr 3 -shl 5) + ($c.B -shr 3)] = 1 } }
  $b.Dispose(); $notes["colours_$Photo"] = $seen.Count
  Test-Point "$Scale, $View $When" ((& $on $Scale) -and (& $on $View) -and $said -like "Escena de $Scale.*" -and ($said -match 'caminar') -eq ($View -eq 'Inmersiva') -and $seen.Count -gt 60 -and -not (Test-Words 'Código:')) "$said, $($seen.Count) colours"
}
function Get-Agents { $g = Find-Name 'Actividad de agentes' $Kind::Group; if ($g) { @($g.FindAll($All, [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Kind::Text)) | ForEach-Object { $_.Current.Name }) } else { @() } }

function Set-Choice([string]$Name, [string]$Option) {             # one of a closed list: the season or the weather
  $box = Wait-For { Find-Name $Name $Kind::ComboBox }; $box.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand(); Start-Sleep -Milliseconds 250
  $one = Wait-For { Find-Name $Option $Kind::ListItem }; $one.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select(); Start-Sleep -Milliseconds 150
  try { $box.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Collapse() } catch { }
}
function Set-Hour([int]$Hour) { (Wait-For { Find-Name 'Hora' $Kind::Slider }).GetCurrentPattern([System.Windows.Automation.RangeValuePattern]::Pattern).SetValue($Hour); [void](Wait-For { Test-Words "${Hour}:00" }) }

if ($Part -in 'keys', 'frames') { . (Join-Path $PSScriptRoot 'keys.ps1') }
if ($Part -eq 'frames') { . (Join-Path $PSScriptRoot 'frames.ps1') }
$folders = 0; $guest = $null
try {
  if ($Part -eq 'walk') {
    $t = Get-Date; Open-Window; $notes.seconds_to_first_page = [math]::Round(((Get-Date) - $t).TotalSeconds, 2); $notes.dpi = [Shot]::GetDpiForWindow($handle)
    $tree = Get-Tree $app.Id; $notes.processes = @($tree | Group-Object Name | ForEach-Object { "$($_.Name) x$($_.Count)" })
    $bridge = @(Get-Bridge); $notes.bridge = @($bridge | ForEach-Object { $_.CommandLine })
    Test-Point 'one bridge, with fixed words' ($bridge.Count -ge 1 -and $bridge[0].CommandLine -match '-I -B .*run\.py"? --synthetic$') ($notes.bridge -join ' | ')
    Test-Point 'the engine is the one of Windows (WebView2)' (@($tree | Where-Object Name -eq 'msedgewebview2.exe').Count -gt 1) ($notes.processes -join ', ')
    Test-Point 'the home page says what the service counts' (Wait-For { Test-Words "$Records registros" }) ((Get-Words | Select-Object -First 12) -join ' | ')
    Save-Home '01_inicio_oscuro'
    foreach ($v in @(@('Explorar', 'explorar'), @('Proyectos', 'proyectos'), @('Evidencia', 'evidencia'), @('Comunidad', 'comunidad'), @('Ajustes', 'ajustes'), @('Ayuda', 'ayuda'))) {
      Invoke-Button $v[0]
      Test-Point "$($v[0]) opens in the real window" (Wait-For { Find-Name $v[0] $Kind::Text })
      Save-Photo "02_$($v[1])"
    }
    Invoke-Button 'Campus'
    Test-Point 'the Three.js room draws and says how many books it has' (Wait-For { Test-Words 'en la estanter' } 20) ((Get-Words) -join ' | ')
    Save-Photo '03_sala_oscuro'
    $options = @(Get-Options); $one = $options[12]; $said = $one.Current.Name
    $one.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select(); Start-Sleep -Milliseconds 900
    Test-Point 'the list has every record' ($options.Count -eq $Records) $options.Count
    Save-Photo '04_sala_libro_elegido'
    Invoke-Button 'Abrir ficha' 'Identidad exacta'
    $words = @(Get-Words); $id = $words | Where-Object { $_ -match '^mcl:obs:' } | Select-Object -First 1; $digests = @($words | Where-Object { $_ -match '^[0-9a-f]{64}$' })
    $name = (Wait-For { $root.FindFirst($All, [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Kind::Document)) }).Current.Name -replace ', MCL$', ''       # the title of the page
    Test-Point 'the card has the name of the chosen book' ($name -ne 'Campus' -and $words -contains $name -and $said.Contains($name)) "$name / $said"
    $notes.card = [ordered]@{ chosen = $said; id = $id; digests = $digests }
    Save-Photo '05_ficha_oscuro'
    Invoke-Button 'Volver a la sala' 'en la estanter'
    Invoke-Button 'Tema claro'; Save-Photo '06_sala_claro'
    Invoke-Button 'Inicio'; Save-Home '07_inicio_claro'
    Close-Window
  }
  if ($Part -eq 'views') {                                       # every place in both themes, with what a person would have on it
    Open-Window
    $Tab = $Kind::TabItem; $Radio = $Kind::RadioButton
    Invoke-Button 'Proyectos'; Invoke-Button 'Cargar un proyecto de ejemplo' '¿Cargar un proyecto de ejemplo?'; Invoke-Button 'Cargar el ejemplo' '¿Está seleccionada?'
    foreach ($theme in 'oscuro', 'claro') {
      if ($theme -eq 'claro') { Invoke-Button 'Tema claro' }
      Invoke-Button 'Inicio' 'Por dónde seguir'; Save-Home "30_inicio_$theme"
      Invoke-Button 'registros con algo pendiente' 'Qué declaran sus fuentes'; Start-Sleep -Milliseconds 300; Save-Photo "30_inicio_abajo_$theme"
      Show-Place 'Explorar' "$Records registros" "31_explorar_$theme"
      $row = Wait-For { @($root.FindAll($All, [System.Windows.Automation.PropertyCondition]::new($A::ControlTypeProperty, $Kind::ListItem)) | Where-Object { $_.Current.Name -like 'revisor-de-citas, *1.1.0*' })[0] }
      $row.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select(); Start-Sleep -Milliseconds 300; Save-Photo "32_explorar_elegido_$theme"
      Invoke-Button 'Abrir ficha' 'Identidad exacta'
      Test-Point "the text of the card is the recorded one ($theme)" (Wait-For { Test-Words 'Qué necesita' }) ((Get-Words) -join ' | '); Save-Photo "33_ficha_$theme"
      Show-Place 'Proyectos' '¿Está seleccionada?' "34_proyectos_$theme"
      Show-Place 'Evidencia' 'Con una revisión declarada' "35_evidencia_confianza_$theme"
      Select-Item 'Recomendación' $Tab; Start-Sleep -Milliseconds 600; Save-Photo "36_evidencia_recomendacion_$theme"
      Select-Item 'Evaluaciones' $Tab 'Cómo terminaron'; Save-Photo "37_evidencia_evaluaciones_$theme"
      Show-Place 'Comunidad' 'En la mesa' "38_comunidad_$theme"
      Select-Item 'Preparar un aporte' $Tab; Start-Sleep -Milliseconds 600; Save-Photo "39_comunidad_preparar_$theme"
      Invoke-Button 'Explorar'; Invoke-Button 'Gestionar la colección' 'importaciones'; Save-Photo "40_coleccion_$theme"
      Show-Place 'Ajustes' 'Movimiento' "41_ajustes_$theme"
      Show-Place 'Ayuda' 'Por dónde empezar' "42_ayuda_$theme"
      Invoke-Button 'Campus' 'en la estanter'; Save-Photo "50_casa_$theme"
      foreach ($scale in @(@('Biblioteca', 'biblioteca'), @('Gran biblioteca', 'gran_biblioteca'), @('Campus', 'campus'))) {
        Select-Item $scale[0] $Radio 'por colección'; Start-Sleep -Milliseconds 900
        Test-Point "the scale '$($scale[0])' draws ($theme)" (-not (Test-Words 'Código:')) ((Get-Words) -join ' | '); Save-Photo "51_$($scale[1])_$theme"
      }
      foreach ($view in @(@('Cenital', 'cenital'), @('Inmersiva', 'inmersiva'), @('Isométrica', 'isometrica'))) { Select-Item $view[0] $Radio; Start-Sleep -Milliseconds 1100; if ($view[1] -ne 'isometrica') { Save-Photo "52_campus_$($view[1])_$theme" } }
      Select-Item 'Casa' $Radio 'en la estanter'
    }
    Close-Window
  }
  if ($Part -eq 'scenes') {                                      # to compare two versions: the same places, cameras, seasons and hour in both themes, with nothing moving
    Open-Window
    $Radio = $Kind::RadioButton; $where = @{ Casa = 'en la estanter'; Biblioteca = 'por colección'; 'Gran biblioteca' = 'por colección'; Campus = 'por colección' }
    foreach ($theme in 'oscuro', 'claro') {
      if ($theme -eq 'claro') { Invoke-Button 'Inicio'; Invoke-Button 'Tema claro' }
      Invoke-Button 'Campus' 'en la estanter'
      if ($theme -eq 'oscuro') { (Wait-For { Find-Name 'Pausar movimiento' $Kind::Button }).GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle() }
      Set-Hour 12
      foreach ($scale in 'Casa', 'Biblioteca', 'Gran biblioteca', 'Campus') { foreach ($view in 'Isométrica', 'Cenital', 'Inmersiva') {
        Select-Item $view $Radio; Select-Item $scale $Radio $where[$scale]; Start-Sleep -Milliseconds 1100
        $file = "60_$($scale.ToLower().Replace(' ', '_'))_$($view.ToLower().Replace('é', 'e'))_12h_$theme"; Save-Photo $file; Test-Scene $scale $view $file "at 12:00 ($theme)"
      } }
      Select-Item 'Isométrica' $Radio
      Set-Hour 19; Start-Sleep -Milliseconds 900; Save-Photo "61_campus_19h_$theme"
      if ($theme -eq 'claro') {
        Set-Hour 12
        foreach ($air in @(@('Primavera', 'Lluvia'), @('Invierno', 'Nieve'), @('Verano', 'Nublado'))) { Set-Choice 'Estación' $air[0]; Set-Choice 'Clima' $air[1]; Start-Sleep -Milliseconds 1200; Save-Photo "62_campus_$($air[0].ToLower())_$($air[1].ToLower())" }
      }
      Select-Item 'Casa' $Radio 'en la estanter'
    }
    Close-Window
  }
  if ($Part -eq 'failures') {
    Open-Window
    $old = @(Get-Bridge); $old | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep -Milliseconds 400       # the bridge dies; the next one removes its folder
    Invoke-Button 'Explorar'
    Test-Point 'a dead bridge is said' (Wait-For { Test-Words 'BRIDGE_DOWN' }) ((Get-Words) -join ' | '); Save-Photo '10_servicio_detenido'
    Invoke-Button 'Reintentar'
    Test-Point 'and it comes back when it is asked, with another process' ((Wait-For { Test-Words "$Records registros" }) -and @(Get-Bridge)[0].ProcessId -ne $old[0].ProcessId)
    Invoke-Button 'Campus' 'en la estanter'
    $gpu = @(Get-Tree $app.Id | Where-Object { $_.CommandLine -like '*--type=gpu-process*' }); $gpu | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }                  # its graphics die
    Test-Point 'losing the graphics is said' ($gpu.Count -eq 1 -and (Wait-For { Test-Words 'CONTEXT_LOST' })) ((Get-Words) -join ' | '); Save-Photo '11_graficos_perdidos'
    @(Get-Options)[3].GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
    Invoke-Button 'Abrir ficha' 'Identidad exacta'; Test-Point '2D goes on: the card opens without the room' $true
    Invoke-Button 'Volver a la sala'; Test-Point 'the room can be opened again' (Wait-For { Test-Words 'en la estanter' }); Save-Photo '12_sala_recuperada'
    Close-Window
  }
  if ($Part -eq 'absent') {
    Open-Window '--disable-gpu --disable-software-rasterizer'
    Invoke-Button 'Campus'
    Test-Point 'without WebGL the room says so' (Wait-For { Test-Words 'NO_WEBGL' }) ((Get-Words) -join ' | '); Save-Photo '20_sin_webgl'
    @(Get-Options)[3].GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
    Invoke-Button 'Abrir ficha' 'Identidad exacta'; Test-Point 'and the card opens the same' $true
    Close-Window
  }
  if ($Part -eq 'keys') { Open-Window; Invoke-KeyRoute; Close-Window }
  if ($Part -eq 'frames') {                                      # each scale paused, with its own life, and carried by the arrows; with what else was running, because it is the same computer
    Open-Window; $script:engine = [Keys]::Engine($handle); Invoke-Button 'Campus' 'en la estanter'; $Radio = $Kind::RadioButton; $pause = (Wait-For { Find-Name 'Pausar movimiento' $Kind::Button }).GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    $screen = Get-CimInstance Win32_VideoController | Where-Object CurrentRefreshRate | Select-Object -First 1; $notes.screen = "$($screen.Name), $($screen.CurrentHorizontalResolution)x$($screen.CurrentVerticalResolution) at $($screen.CurrentRefreshRate) Hz"; $notes.window = '1600x940'
    $first = @{}; Get-Process | Where-Object CPU | ForEach-Object { $first[$_.Id] = $_.CPU }; $since = Get-Date; $rows = [ordered]@{}
    foreach ($scale in 'Casa', 'Biblioteca', 'Gran biblioteca', 'Campus') {
      Select-Item $scale $Radio; Start-Sleep -Milliseconds 1500; $script:turns = 0
      $pause.Toggle(); Start-Sleep -Milliseconds 900; $rows["$scale, paused"] = Measure-Frames 4; $pause.Toggle(); Start-Sleep -Milliseconds 900; $rows["$scale, living"] = Measure-Frames 8
      [void](Step-To 'the scene' { param($f) $f.name -like 'Escena de *' })       # after the button of the pause, that takes the focus: from here the arrows are of the scene
      $mark = { (Find-Name $(if ($scale -eq 'Campus') { 'Gran biblioteca' } else { 'taller-norte' }) $Kind::Button).Current.BoundingRectangle.X }; $x = & $mark; 1..6 | ForEach-Object { [Keys]::Post($engine, 39) }; Start-Sleep -Milliseconds 900; $moved = (& $mark) - $x; 1..6 | ForEach-Object { [Keys]::Post($engine, 37) }; Start-Sleep -Milliseconds 900
      $rows["$scale, carried"] = Measure-Frames 8 { [Keys]::Post($engine, $(if ([math]::Floor($script:turns++ / 25) % 2) { 37 } else { 39 })) }
      Test-Point "${scale}: the counter sees the movement, and nothing when it is paused" ($rows["$scale, paused"].pictures -le 2 -and $rows["$scale, carried"].pictures -gt 20 -and [math]::Abs($moved) -gt 20) ("moved $moved; " + ($rows.Keys | Where-Object { $_ -like "$scale,*" } | ForEach-Object { "$_ $($rows[$_].pictures)" }) -join '; ')
    }
    $long = ((Get-Date) - $since).TotalSeconds; $notes.frames = $rows; $rows.Keys | ForEach-Object { Write-Output "     $_`: $($rows[$_].pictures) pictures in $($rows[$_].seconds) s, $($rows[$_].per_second) a second; wait $($rows[$_].wait_median_ms) ms, 95 % under $($rows[$_].wait_95_ms), longest $($rows[$_].wait_longest_ms)" }
    $notes.others = @(Get-Process | Where-Object { $_.CPU -and $first.ContainsKey($_.Id) } | ForEach-Object { [pscustomobject]@{ name = $_.ProcessName; cores = ($_.CPU - $first[$_.Id]) / $long } } | Group-Object name | ForEach-Object { [pscustomobject]@{ name = $_.Name; cores = [math]::Round(($_.Group | Measure-Object cores -Sum).Sum, 2) } } | Sort-Object cores -Descending | Select-Object -First 8 | ForEach-Object { "$($_.name) $($_.cores) cores" })
    Close-Window
  }
  if ($Part -eq 'agents') {                                      # what the window shows and says while a real client of MCP asks, from its rest to its rest
    Open-Window; Invoke-Button 'Campus' 'en la estanter'; Start-Sleep -Milliseconds 1500
    Test-Point 'before anybody asks, nothing is said of agents' (-not (Get-Agents)) ((Get-Agents) -join ' | '); Save-Photo '80_reposo'
    $repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path; $library = "$(& python -B (Join-Path $repo 'mcl_desktop/example.py') (Join-Path $Out 'library'))".Trim()
    $words = @('-I', '-B', $Client, '--repo', $repo, '--temp', $env:TEMP, '--library', $library, '--name', 'mcl-ensayo') + @($ClientMore -split ' ' | Where-Object { $_ }) | ForEach-Object { "`"$_`"" }
    if ($Client) { $guest = Start-Process python -ArgumentList $words -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $Out 'client.txt') -RedirectStandardError (Join-Path $Out 'client_errors.txt'); [void]$guest.Handle }
    else { Write-Host "  Listo. Lanza ahora el cliente MCP con:`n    --repo `"$repo`" --temp `"$env:TEMP`" --library `"$library`"" }
    if (-not (Wait-For { Get-Agents } 300)) { throw 'nobody asked in five minutes' }
    $t = Get-Date; $lines = [System.Collections.Generic.List[object]]::new(); $were = @(); $n = 0; $told = [System.Collections.Generic.List[string]]::new(); $step = 'entra'; $kinds = [ordered]@{ pregunta = 'está buscando|pide |pregunta por'; resultados = 'buscó y'; registro = 'abrió «'; error = 'no pudo responder'; termina = 'terminó' }
    while (((Get-Date) - $t).TotalSeconds -lt 180) {              # a picture each second or so, with the name of the last thing that was said, until nothing is said
      $now = @(Get-Agents); if (-not $now) { break }
      $passed = [math]::Round(((Get-Date) - $t).TotalSeconds, 1); $n++; $new = @($now | Where-Object { $_ -notin $were }); $were = $now
      foreach ($line in $new) { $told.Add($line); foreach ($k in $kinds.Keys) { if ($line -match $kinds[$k]) { $step = $k } } }
      if ($new) { $lines.Add([ordered]@{ seconds = $passed; at = (Get-Date).ToString('o'); said = $now }) }
      Save-Photo ('81_{0:00}_{1:000.0}s_{2}' -f $n, $passed, $step); Start-Sleep -Milliseconds 400
    }
    $notes.said = @($lines); $notes.seconds_until_silence = [math]::Round(((Get-Date) - $t).TotalSeconds, 1); Start-Sleep -Milliseconds 1500; Save-Photo '89_reposo'
    foreach ($k in 'resultados', 'registro', 'termina') { Test-Point "the window said it: $k" (@($told) -match $kinds[$k]) ($told -join ' | ') }
    Test-Point 'and when nobody asks it says nothing again' (-not (Get-Agents)) ((Get-Agents) -join ' | ')
    if ($guest) { [void]$guest.WaitForExit(15000); $notes.client = @(Get-Content (Join-Path $Out 'client.txt')); $got = @($notes.client | ForEach-Object { $_ | ConvertFrom-Json }); $answer = { param($step) $got | Where-Object { $_.step -eq $step -and $_.state -eq 'answered' } | Select-Object -First 1 }
      $found = @(@($told) -match $kinds.resultados); $list = & $answer 'search'; $one = & $answer 'record'; $second = & $answer 'search_kind'; $wrong = & $answer 'error'; $name = @($got | Where-Object step -eq 'start')[0].client
      Test-Point 'the records of the search are as many as the client got' ($list -and $found -and $found[0] -match "recibió $($list.n) registro") "$($list.n) / $($found -join ' | ')"
      Test-Point 'the record that was opened is the one that the client got, by its name' ($one -and (@($told) -match $kinds.registro | Select-Object -First 1) -like "*«$($one.names[0])»*") "$($one.names) / $($told -join ' | ')"
      if ($second) { Test-Point 'and so are the ones of its second search' ($found.Count -eq 2 -and $found[1] -match "recibió $($second.n) registro") "$($second.n) / $($found -join ' | ')" }
      if ($wrong) { Test-Point 'a question that MCL could not answer is said as that' (@($told) -match $kinds.error) ($told -join ' | ') }
      Test-Point 'the client is only somebody who says a name, and the name is the one that it said' ($name -and @($told | Where-Object { $_ -notlike "*que dice ser «$name»*" }).Count -eq 0) "$name / $($told -join ' | ')"
      Test-Point 'the client ended by itself' ($guest.HasExited -and $guest.ExitCode -eq 0) "exit $($guest.ExitCode) $(Get-Content (Join-Path $Out 'client_errors.txt') -Raw)" }
    Close-Window
  }
  $left = Get-Left; Test-Point 'the bridge left no folder that was not expected' ($left -le $folders) "$left of $folders"
} catch { Test-Point 'the walk ended' $false $_.Exception.Message; try { Save-Photo "error_$Part" } catch { }; if ($guest -and -not $guest.HasExited) { $guest.Kill() }; if ($app -and -not $app.HasExited) { [void]$app.CloseMainWindow(); if (-not $app.WaitForExit(6000)) { $app.Kill() } } }
$notes.seconds = [math]::Round(((Get-Date) - $started).TotalSeconds)
$notes.program_sha256 = (Get-FileHash $Program -Algorithm SHA256).Hash.ToLower()
[ordered]@{ what = 'The compiled Tauri window, used through UI Automation.'; notes = $notes; passed = @($results | Where-Object { $_.ok }).Count; total = $results.Count; results = $results } | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $Out "window-$Part.json")
Write-Output "$(@($results | Where-Object { $_.ok }).Count) of $($results.Count), $($notes.seconds) s"
if ($Part -eq 'keys' -and $Keys -eq 'real') { $bad = @($results | Where-Object { -not $_.ok }); Write-Host "`n  Terminó. Ya puedes usar el equipo. $(if ($bad) { "Hay $($bad.Count) que revisar; la primera: $($bad[0].name). $($bad[0].seen)" } else { "Pasaron las $($results.Count) comprobaciones." })`n" }
exit [int](@($results | Where-Object { -not $_.ok }).Count -gt 0)
