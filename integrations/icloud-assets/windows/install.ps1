# PROCURATOR iCloud assets, Windows helper: install or remove it for this Windows user only. No administrator rights, no service,
# no scheduled task, no download: Windows' own .NET Framework compiler builds the three source files beside this script.
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Uninstall
# Windows PowerShell 5.1 (no newer syntax).
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$es = (Get-UICulture).TwoLetterISOLanguageName -eq 'es'
function Say([string]$en, [string]$sp) { if ($es) { Write-Host ('  ' + $sp) } else { Write-Host ('  ' + $en) } }
function Stop-Here([string]$en, [string]$sp) { Say ('STOPPED: ' + $en) ('DETENIDO: ' + $sp); exit 1 }

$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if ($me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Stop-Here 'This window has administrator rights. Open a normal PowerShell window as the Windows user who uses iCloud.' 'Esta ventana tiene permisos de administrador. Abra una ventana normal de PowerShell con el usuario de Windows que usa iCloud.'
}
$dir = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'PROCURATOR\icloud-assets'
$exe = Join-Path $dir 'procurator-icloud-assets.exe'
$new = Join-Path $dir 'procurator-icloud-assets-new.exe'

if ($Uninstall) {
  if (Test-Path -LiteralPath $exe) { & $exe revoke }
  foreach ($f in @($exe, $new, (Join-Path $dir 'pairing.bin'), (Join-Path $dir 'pairing.bin.new'))) {
    if (Test-Path -LiteralPath $f) {
      try { Remove-Item -LiteralPath $f -Force } catch { Stop-Here 'The helper is running. In Ubuntu run: browser_worker.py icloud-assets disable. Wait three minutes and try again.' 'El asistente está en uso. En Ubuntu ejecute: browser_worker.py icloud-assets disable. Espere tres minutos e inténtelo de nuevo.' }
    }
  }
  if ((Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force)) { Remove-Item -LiteralPath $dir }
  Say 'Removed. Your iCloud files were not touched. Remove this PC''s iCloud source on your server too.' 'Eliminado. Sus archivos de iCloud no se tocaron. Quite también en su servidor el origen iCloud de esta PC.'
  exit 0
}

$csc = $null
foreach ($f in @('Framework64', 'Framework')) {
  $try = Join-Path $env:WINDIR ('Microsoft.NET\' + $f + '\v4.0.30319\csc.exe')
  if (-not $csc -and (Test-Path -LiteralPath $try)) { $csc = $try }
}
if (-not $csc) { Stop-Here 'Windows'' .NET Framework 4 compiler was not found on this PC.' 'No se encontró en esta PC el compilador de .NET Framework 4 de Windows.' }
$src = @('Engine.cs', 'WindowsStore.cs', 'Program.cs') | ForEach-Object { Join-Path $PSScriptRoot $_ }
foreach ($f in $src) { if (-not (Test-Path -LiteralPath $f)) { Stop-Here ('Missing file: ' + $f) ('Falta el archivo: ' + $f) } }
New-Item -ItemType Directory -Force -Path $dir | Out-Null
& $csc /nologo /codepage:65001 /langversion:5 /optimize+ /target:exe ('/out:' + $new) /r:System.Security.dll /r:System.Web.Extensions.dll /r:System.Windows.Forms.dll $src
if ($LASTEXITCODE -ne 0) { Stop-Here 'The helper could not be built (see above).' 'No se pudo compilar el asistente (vea arriba).' }
& $new diagnose
if ($LASTEXITCODE -ne 0) { Remove-Item -LiteralPath $new -Force; Stop-Here 'The synthetic checks failed on this PC, so nothing was installed.' 'Las comprobaciones de prueba fallaron en esta PC, así que no se instaló nada.' }
try { Move-Item -LiteralPath $new -Destination $exe -Force } catch { Stop-Here 'The helper is running. In Ubuntu run: browser_worker.py icloud-assets disable. Wait three minutes and try again.' 'El asistente está en uso. En Ubuntu ejecute: browser_worker.py icloud-assets disable. Espere tres minutos e inténtelo de nuevo.' }
Say ('Installed: ' + $exe) ('Instalado: ' + $exe)
Say 'Next: pair it (see README.md, step 2).' 'Siguiente: vincúlelo (vea README.md, paso 2).'
