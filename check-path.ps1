$paths = [Environment]::GetEnvironmentVariable('Path', 'User') -split ';'
Write-Host ('User PATH entries: {0}' -f $paths.Count)
for ($i = 0; $i -lt $paths.Count; $i++) {
    $p = $paths[$i]
    if ([string]::IsNullOrWhiteSpace($p)) { continue }
    $exists = if (Test-Path -LiteralPath $p) { '[OK]  ' } else { '[MISS]' }
    Write-Host ('{0,3}: {1} {2}' -f ($i+1), $exists, $p)
}

Write-Host ''
$mp = [Environment]::GetEnvironmentVariable('Path', 'Machine') -split ';'
Write-Host ('Machine PATH entries: {0}' -f $mp.Count)
for ($i = 0; $i -lt $mp.Count; $i++) {
    $p = $mp[$i]
    if ([string]::IsNullOrWhiteSpace($p)) { continue }
    $exists = if (Test-Path -LiteralPath $p) { '[OK]  ' } else { '[MISS]' }
    Write-Host ('{0,3}: {1} {2}' -f ($i+1), $exists, $p)
}
