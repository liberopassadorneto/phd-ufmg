#!/usr/bin/env python3
"""Run the model card's GGUF, prompt.txt and claim.gbnf inference procedure."""

import argparse
import json
import os
import sys
from pathlib import Path

REPO = "Luimas/claim-extractor-qwen3b"
REVISION = "6fdefa5c9ba6243c1bba6c46ae8c87d60cf9ca83"
FILES = ("Qwen2.5-3B-Instruct.Q4_K_M.gguf", "prompt.txt", "claim.gbnf")
DEFAULT_INPUT = Path(__file__).resolve().parents[2] / "inputs" / "automatic.en.txt"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT,
                        help="English text file (default: inputs/automatic.en.txt)")
    parser.add_argument("--output", type=Path, help="Save the unmodified model response")
    parser.add_argument("--model-dir", type=Path, required=True,
                        help="Directory for the three published model files")
    parser.add_argument("--offline", action="store_true", help="Only use downloaded files")
    parser.add_argument("--context-tokens", type=int, default=4096,
                        help="llama.cpp context size (default: 4096)")
    parser.add_argument("--gpu-layers", type=int, default=-1,
                        help="Layers to offload to the GPU (default: -1, all)")
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    if args.context_tokens < 1 or args.threads < 1 or args.gpu_layers < -1:
        parser.error("context-tokens and threads must be positive; gpu-layers must be at least -1")
    text = args.input.read_text(encoding="utf-8-sig")
    if not text.strip():
        parser.error("input is empty")

    # The dynamic loader reads the wheel's CUDA library paths at startup.
    if not os.environ.get("CLAIM_QWEN_CUDA_LIBRARIES"):
        import site
        libraries = [str(Path(root) / "nvidia" / package / "lib")
                     for root in site.getsitepackages() for package in ("cublas", "cuda_runtime")
                     if (Path(root) / "nvidia" / package / "lib").is_dir()]
        os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(libraries + [os.environ.get("LD_LIBRARY_PATH", "")])
        os.environ["CLAIM_QWEN_CUDA_LIBRARIES"] = "1"
        os.execv(sys.executable, [sys.executable, *sys.argv])

    from huggingface_hub import hf_hub_download
    from llama_cpp import Llama, LlamaGrammar, llama_supports_gpu_offload

    if args.gpu_layers and not llama_supports_gpu_offload():
        raise RuntimeError("The llama.cpp runtime has no GPU offload support")

    paths = [Path(hf_hub_download(REPO, filename, revision=REVISION,
                                  local_dir=args.model_dir, local_files_only=args.offline))
             for filename in FILES]
    prompt = paths[1].read_text(encoding="utf-8") + text
    grammar = LlamaGrammar.from_file(str(paths[2]), verbose=False)
    model = Llama(model_path=str(paths[0]), n_ctx=args.context_tokens,
                  n_gpu_layers=args.gpu_layers, n_threads=args.threads, verbose=True)
    if len(model.tokenize(prompt.encode("utf-8"))) >= args.context_tokens:
        raise ValueError("The prompt and input fill the context; increase --context-tokens")
    response = model(prompt, grammar=grammar, max_tokens=-1)
    choice = response["choices"][0]
    raw = choice["text"]
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(raw, encoding="utf-8")
    else:
        print(raw)
    try:
        json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Incomplete or invalid JSON (finish reason: {choice['finish_reason']}): {exc}") from exc
    if choice["finish_reason"] == "length":
        raise ValueError("Generation reached the context limit; increase --context-tokens")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
