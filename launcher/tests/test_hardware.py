"""Hardware-Erkennung und Modell-Empfehlung (ohne echte Hardware)."""

from __future__ import annotations

from launcher.hardware import HardwareProfile, detect, recommend


def test_weak_hardware_gets_smallest_model() -> None:
    recommendation = recommend(HardwareProfile(platform="Linux", cpu_cores=2, ram_gb=4))
    assert recommendation.whisper_model == "tiny"
    assert recommendation.values["whisper_device"] == "cpu"
    assert recommendation.values["whisper_compute_type"] == "int8"


def test_8gb_gets_base_and_16gb_gets_small() -> None:
    assert recommend(HardwareProfile(platform="Windows", cpu_cores=4, ram_gb=8)).whisper_model == "base"
    assert recommend(HardwareProfile(platform="Windows", cpu_cores=8, ram_gb=16)).whisper_model == "small"


def test_32gb_without_gpu_gets_medium() -> None:
    recommendation = recommend(HardwareProfile(platform="Linux", cpu_cores=8, ram_gb=32))
    assert recommendation.whisper_model == "medium"
    assert recommendation.values["whisper_device"] == "cpu"


def test_strong_nvidia_gpu_uses_cuda_and_large_model() -> None:
    profile = HardwareProfile(
        platform="Windows",
        cpu_cores=16,
        ram_gb=32,
        gpu_name="NVIDIA GeForce RTX 4080",
        vram_gb=16,
    )
    recommendation = recommend(profile)
    assert recommendation.whisper_model == "large-v3"
    assert recommendation.values["whisper_device"] == "cuda"
    assert recommendation.values["whisper_compute_type"] == "float16"


def test_small_gpu_stays_conservative() -> None:
    profile = HardwareProfile(
        platform="Windows", cpu_cores=8, ram_gb=16, gpu_name="NVIDIA GTX 1650", vram_gb=4
    )
    recommendation = recommend(profile)
    assert recommendation.whisper_model == "small"
    assert recommendation.values["whisper_device"] == "cuda"
    assert recommendation.values["whisper_compute_type"] == "int8_float16"


def test_ollama_model_follows_ram() -> None:
    assert recommend(HardwareProfile("X", 4, 6)).values["ollama_model"] == "llama3.2:1b"
    assert recommend(HardwareProfile("X", 4, 8)).values["ollama_model"] == "llama3.2:3b"
    assert recommend(HardwareProfile("X", 8, 16)).values["ollama_model"] == "llama3.1:8b"


def test_alternatives_offer_smaller_and_larger() -> None:
    recommendation = recommend(HardwareProfile("Windows", 8, 16))
    labels = [label for label, _ in recommendation.alternatives]
    models = [values["whisper_model"] for _, values in recommendation.alternatives]
    assert any("Schneller" in label for label in labels)
    assert any("Genauer" in label for label in labels)
    assert models == ["base", "medium"]


def test_summary_contains_hardware_facts() -> None:
    text = HardwareProfile(
        platform="Windows", cpu_cores=8, ram_gb=16, gpu_name="NVIDIA RTX", vram_gb=8
    ).summary()
    assert "8 Kerne" in text
    assert "16 GB RAM" in text
    assert "NVIDIA RTX" in text
    assert "8 GB VRAM" in text


def test_detect_accepts_injected_gpu() -> None:
    profile = detect(gpu="NVIDIA Test", vram=8)
    assert profile.gpu_name == "NVIDIA Test"
    assert profile.vram_gb == 8.0
    assert profile.cpu_cores >= 1
    assert profile.ram_gb >= 0.0
    assert profile.cuda_ready is True


def test_cuda_ready_requires_nvidia_and_memory() -> None:
    assert HardwareProfile("X", 8, 32, "AMD Radeon", 16).cuda_ready is False
    assert HardwareProfile("X", 8, 32, "NVIDIA RTX", 2).cuda_ready is False
    assert HardwareProfile("X", 8, 32, "NVIDIA RTX", 6).cuda_ready is True
