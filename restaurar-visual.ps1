$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot
$pagePath = Join-Path $projectDir 'static\telao.html'
$backupPath = Join-Path $projectDir 'backups\antes-teste-visual-20261010\static\telao.html'
if (-not (Test-Path -LiteralPath $backupPath)) { throw 'Backup nao encontrado; nenhuma alteracao realizada.' }
$beforeHash = 'AA8DC0BC8CA237025FA8AE8661AC0E52479ABE3265C9C23A7CE29BF973A2FB83'
$experimentHash = '03BF60AF11601803274E8420B0AF4F6B19AD44C2EF91BCCBA3ADE0449532FCD9'
if ((Get-FileHash -LiteralPath $backupPath).Hash -ne $beforeHash) { throw 'O backup foi alterado; restauracao interrompida.' }
$currentHash = (Get-FileHash -LiteralPath $pagePath).Hash
if ($currentHash -eq $beforeHash) { Write-Host 'A tela ja esta na versao anterior.'; exit 0 }
if ($currentHash -ne $experimentHash) { throw 'A tela recebeu outras alteracoes depois do teste. Compare com o backup antes de restaurar para nao perder trabalho.' }
Copy-Item -LiteralPath $backupPath -Destination $pagePath -Force
Write-Host 'Tela restaurada byte a byte. Atualize o navegador com Ctrl+F5. Os arquivos experimentais permanecem inativos e o backup foi preservado.'
