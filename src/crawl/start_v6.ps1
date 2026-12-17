# Run in the desktop package so the CLI can launch its workspace sandbox.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot/../..").Path
$package = Get-AppxPackage OpenAI.Codex
$bin = Join-Path $package.InstallLocation 'app/resources'
$python = Join-Path $root '.tmp/v6_build/venv/Scripts/pythonw.exe'
if (-not (Test-Path -LiteralPath "$bin/codex.exe")) { throw 'Missing packaged Codex CLI' }
if (Test-Path -LiteralPath "$root/.tmp/v6_build/batch/STOP") { throw 'STOP is set' }
if ($root.Contains("'") -or $bin.Contains("'")) { throw 'Unsupported apostrophe in path' }
$arguments = "-X utf8 -c `"import os,runpy,sys; os.environ['PATH']=r'$bin;'+os.environ['PATH'];os.chdir(r'$root');sys.path.insert(0,os.getcwd());sys.argv=['v6_batch','--run'];runpy.run_module('src.crawl.v6_batch',run_name='__main__')`""
Invoke-CommandInDesktopPackage -PackageFamilyName $package.PackageFamilyName -AppId App -Command $python -Args $arguments
