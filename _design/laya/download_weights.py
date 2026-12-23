from pathlib import Path
from huggingface_hub import snapshot_download

if __name__ == "__main__":
    snapshot_download(
        repo_id="convaiinnovations/laya-multilingual",
        revision="d271d5625fc09acfb6e28398584275fdbec9134f",
        allow_patterns=["*.json", "model.safetensors"],
        local_dir=Path(__file__).resolve().parent / "weights",
    )
