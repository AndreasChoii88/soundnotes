"""Executed by the separately configured model environment, not the CLI interpreter."""
import json
import os
from pathlib import Path
import sys


def main():
    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    cache = Path(config["cache_dir"])
    for variable, name in {"HF_HOME": "huggingface", "TORCH_HOME": "torch",
                           "NUMBA_CACHE_DIR": "numba", "MPLCONFIGDIR": "matplotlib",
                           "XDG_CACHE_HOME": "general", "TEMP": "temp", "TMP": "temp"}.items():
        directory = cache / name
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[variable] = str(directory)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    chunks = sorted(Path(config["audio_dir"]).glob("chunk-*.wav"))
    pending = [(chunk, Path(config["text_dir"]) / (chunk.stem + ".txt")) for chunk in chunks]
    pending = [(chunk, target) for chunk, target in pending if not target.exists()]
    if not pending:
        return
    if config["engine"] == "mlx":
        from mlx_qwen3_asr import Session
        session = Session(model=config["model_path"])
        recognize = lambda path: session.transcribe(str(path), language="Chinese").text
    else:
        import torch
        from qwen_asr import Qwen3ASRModel
        model = Qwen3ASRModel.from_pretrained(
            config["model_path"], device_map="cuda:0" if torch.cuda.is_available() else "cpu",
            dtype=torch.bfloat16 if torch.cuda.is_available() else torch.float32,
            max_inference_batch_size=1, max_new_tokens=4096,
        )
        recognize = lambda path: "\n".join(item.text for item in model.transcribe(audio=str(path), language="Chinese"))
    for index, (chunk, target) in enumerate(pending, 1):
        text = recognize(chunk).strip()
        temporary = target.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(target)
        print(f"Completed {index}/{len(pending)} pending chunks", flush=True)


if __name__ == "__main__":
    main()
