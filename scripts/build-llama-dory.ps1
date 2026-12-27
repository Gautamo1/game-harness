<#
.SYNOPSIS
    Clones and builds the Dory2.0-enabled llama.cpp fork on Windows.
.DESCRIPTION
    Mainline llama.cpp / Ollama / LM Studio may not yet include the `dory2`
    architecture (ggml-org/llama.cpp#32766). This script builds the pinned
    `nemotron-academia` branch revision documented on the NVIDIA Dory2.0-4B card.
.PARAMETER Backend
    cuda (default, requires CUDA Toolkit + MSVC), vulkan, or cpu.
.PARAMETER TargetDir
    Where to clone llama.cpp-dory.
#>
param(
    [ValidateSet("cuda", "vulkan", "cpu")]
    [string]$Backend = "cuda",
    [string]$TargetDir = "$PSScriptRoot\..\llama.cpp-dory",
    [string]$CudaArch = ""
)

$ErrorActionPreference = "Stop"
$Commit = "c7a2009584dce855eb7dece379010e89f1ceb521"

if (-not (Test-Path $TargetDir)) {
    git clone --branch nemotron-academia https://github.com/shan18/llama.cpp.git $TargetDir
}
Push-Location $TargetDir
try {
    git fetch origin nemotron-academia
    git checkout --detach $Commit

    $BuildDir = "build-$Backend"
    $env:HF_UI_VERSION = "b12110"

    $cmakeArgs = @(
        "-S", ".",
        "-B", $BuildDir,
        "-DCMAKE_BUILD_TYPE=Release",
        "-DLLAMA_BUILD_SERVER=ON",
        "-DLLAMA_BUILD_TESTS=OFF",
        "-DLLAMA_BUILD_EXAMPLES=OFF",
        "-DLLAMA_BUILD_APP=OFF",
        "-DLLAMA_BUILD_UI=OFF",
        "-DLLAMA_USE_PREBUILT_UI=ON"
    )

    if ($Backend -eq "cuda") {
        $cmakeArgs += @("-DGGML_CUDA=ON", "-DGGML_CUDA_GRAPHS=ON", "-DGGML_NATIVE=OFF")
        if ($CudaArch -ne "") {
            $cmakeArgs += "-DCMAKE_CUDA_ARCHITECTURES=$CudaArch"
        }
    } elseif ($Backend -eq "vulkan") {
        $cmakeArgs += @("-DGGML_VULKAN=ON")
    }

    cmake @cmakeArgs
    cmake --build $BuildDir --config Release --target llama-server --parallel

    $ExeCandidates = @(
        "$BuildDir\bin\Release\llama-server.exe",
        "$BuildDir\bin\llama-server.exe"
    )
    $Found = $ExeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($Found) {
        Write-Host "Built: $Found" -ForegroundColor Green
        & $Found --list-devices
    } else {
        Write-Warning "Build finished but llama-server.exe was not found in expected paths."
    }
} finally {
    Pop-Location
}
