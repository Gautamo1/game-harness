<#
.SYNOPSIS
    Starts NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf at max safe context with 4 loops.
.DESCRIPTION
    Auto-detects your GPU VRAM and system RAM via scripts/dory_context.py,
    optionally extracts and patches the embedded chat template for llama.cpp
    tool calling, and launches llama-server on http://127.0.0.1:8080/v1.
#>
param(
    [string]$ModelPath = "C:\Users\kumar\Desktop\NVIDIA-Nemotron-Labs-Dory2.0-4B-Q4_K_M.gguf",
    [string]$LlamaServer = "",
    [ValidateRange(1, 4)]
    [int]$Loops = 4,
    [ValidateSet("last_loop", "per_loop")]
    [string]$KvMode = "last_loop",
    [ValidateSet("f16", "q8_0", "q4_0")]
    [string]$KvType = "q8_0",
    [int]$CtxOverride = 0,
    [switch]$NoKvOffload,
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path "$PSScriptRoot\.."

if (-not (Test-Path $ModelPath)) {
    throw "Model file not found: $ModelPath"
}

if ($LlamaServer -eq "") {
    $Candidates = @(
        "$RepoRoot\llama.cpp-dory\build-cuda\bin\Release\llama-server.exe",
        "$RepoRoot\llama.cpp-dory\build-cuda\bin\llama-server.exe",
        "$RepoRoot\llama.cpp-dory\build-vulkan\bin\Release\llama-server.exe",
        "$RepoRoot\llama.cpp-dory\build-cpu\bin\Release\llama-server.exe",
        "llama-server.exe"
    )
    $LlamaServer = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $LlamaServer) {
        $Cmd = Get-Command llama-server.exe -ErrorAction SilentlyContinue
        if ($Cmd) { $LlamaServer = $Cmd.Source }
    }
}
if (-not $LlamaServer) {
    throw "llama-server.exe not found. Run scripts\build-llama-dory.ps1 first or pass -LlamaServer <path>."
}

$PlanJson = python "$PSScriptRoot\dory_context.py" `
    --model "$ModelPath" `
    --loops $Loops `
    --kv-mode $KvMode `
    --kv-type $KvType `
    --use-free-mem `
    --json
$Plan = $PlanJson | ConvertFrom-Json

$BatchSize = if ($Plan.budget_gib -le 4.5) { 256 } else { 512 }
$Ctx = if ($CtxOverride -gt 0) { $CtxOverride } else { [int]$Plan.recommended_ctx }
if ($Ctx -le 0) {
    throw "Insufficient memory detected for Dory2.0 at K=$Loops ($KvMode, $KvType). Try -KvType q4_0, -KvMode last_loop, or -NoKvOffload."
}

$TemplatePath = "$RepoRoot\runs\dory2_chat_template_fixed.jinja"
New-Item -ItemType Directory -Force -Path "$RepoRoot\runs" | Out-Null
try {
    python "$PSScriptRoot\patch_chat_template.py" "$ModelPath" -o "$TemplatePath"
} catch {
    Write-Warning "Could not auto-patch chat template: $_ (falling back to embedded template)."
    $TemplatePath = ""
}

Write-Host "=== Dory2.0-4B Local Server ===" -ForegroundColor Cyan
Write-Host "Model:       $ModelPath ($($Plan.weights_gib) GiB)"
Write-Host "Mode:        $($Plan.mode) (-ngl $($Plan.n_gpu_layers), no-kv-offload=$NoKvOffload)"
Write-Host "Loops / KV:  K=$Loops / $KvMode / $KvType ($($Plan.kv_kib_per_token) KiB/tok)"
Write-Host "Context:     $Ctx tokens (batch/ubatch=$BatchSize, est. $($Plan.estimated_kv_gib) GiB KV)"
Write-Host "Endpoint:    http://127.0.0.1:$Port/v1  (model alias: dory)"

$ArgsList = @(
    "-m", $ModelPath,
    "--alias", "dory",
    "--host", "127.0.0.1",
    "--port", "$Port",
    "-ngl", "$($Plan.n_gpu_layers)",
    "--ctx-size", "$Ctx",
    "--parallel", "1",
    "--batch-size", "$BatchSize",
    "--ubatch-size", "$BatchSize",
    "--cache-type-k", $KvType,
    "--cache-type-v", $KvType,
    "--flash-attn", "on",
    "--no-context-shift",
    "--jinja",
    "--reasoning", "on",
    "--temp", "1.0",
    "--top-p", "0.95",
    "--top-k", "0",
    "--min-p", "0",
    "--repeat-penalty", "1",
    "--override-kv", "dory2.num_loops=int:$Loops,dory2.recurrent_kv_cache_mode=str:$KvMode"
)
if ($NoKvOffload) {
    $ArgsList += "--no-kv-offload"
}
if ($TemplatePath -ne "" -and (Test-Path $TemplatePath)) {
    $ArgsList += @("--chat-template-file", $TemplatePath)
}

& $LlamaServer @ArgsList
