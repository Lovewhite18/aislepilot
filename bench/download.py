"""Fetch the exact public checkpoint used for the recorded language run."""

from huggingface_hub import snapshot_download

if __name__ == "__main__":
    snapshot_download(
        "Qwen/Qwen3-0.6B",
        revision="c1899de289a04d12100db370d81485cdf75e47ca",
        allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
        local_dir=".models/qwen3-0.6b",
    )
