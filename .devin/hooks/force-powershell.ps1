# PreToolUse(exec) hook: force shell_flavor=powershell
# Reason: bash on this machine is actually WSL; git reads wrong config (see AGENTS.md).
$ErrorActionPreference = 'Stop'

$raw = [Console]::In.ReadToEnd()
try {
    $data = $raw | ConvertFrom-Json
} catch {
    exit 0
}

$ti = $data.tool_input
if ($null -eq $ti) { exit 0 }

$flavor = $ti.shell_flavor

if ($null -eq $flavor -or $flavor -eq '') {
    $out = @{
        hookSpecificOutput = @{
            hookEventName = 'PreToolUse'
            updatedInput  = @{ shell_flavor = 'powershell' }
        }
    }
    $out | ConvertTo-Json -Depth 6 -Compress
    exit 0
}

if ($flavor -ne 'powershell') {
    $reason = [char]0x672c + [char]0x9879 + [char]0x76ee + ' forbidden: '
    $out = @{
        decision = 'block'
        reason   = "shell_flavor=bash/zsh/fish is forbidden in this project: bash on this machine is actually WSL Ubuntu, git reads the wrong config (line-ending noise, LFS corruption risk). Set shell_flavor=powershell and retry. See AGENTS.md GitHub rules."
    }
    $out | ConvertTo-Json -Depth 4 -Compress
    exit 0
}

exit 0