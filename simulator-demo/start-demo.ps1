$ErrorActionPreference = 'Stop'
$demoRoot = $PSScriptRoot
$javaExecutable = (Get-Command java.exe -ErrorAction Stop).Source
$compilerExecutable = Join-Path (Split-Path $javaExecutable) 'javac.exe'
$javaWindowExecutable = Join-Path (Split-Path $javaExecutable) 'javaw.exe'
$classesDirectory = Join-Path $demoRoot 'classes'
$library = Join-Path $demoRoot 'lib\jcardsim-3.0.5.9.jar'
New-Item -ItemType Directory -Path $classesDirectory -Force | Out-Null
& $compilerExecutable -encoding UTF-8 --release 8 -cp $library -d $classesDirectory (Join-Path $demoRoot 'DemoApplet.java')
if ($LASTEXITCODE -ne 0) { throw 'Biên dịch applet thất bại.' }
& $compilerExecutable -encoding UTF-8 -cp "$classesDirectory;$library" -d $classesDirectory (Join-Path $demoRoot 'CardPreview.java')
if ($LASTEXITCODE -ne 0) { throw 'Biên dịch cửa sổ demo thất bại.' }
Start-Process -FilePath $javaWindowExecutable -ArgumentList @('-cp', "`"$classesDirectory;$library`"", 'CardPreview') -WorkingDirectory $demoRoot -RedirectStandardOutput (Join-Path $demoRoot 'demo.stdout.log') -RedirectStandardError (Join-Path $demoRoot 'demo.stderr.log')
