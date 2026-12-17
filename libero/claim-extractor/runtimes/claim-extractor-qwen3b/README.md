# Claim Extractor Qwen 3B

This standalone runtime follows the [model card](https://huggingface.co/Luimas/claim-extractor-qwen3b): it loads the Q4_K_M GGUF with llama-cpp-python, prepends the published `prompt.txt` to an English text, and uses the published `claim.gbnf` grammar. The three files are downloaded from revision `6fdefa5c9ba6243c1bba6c46ae8c87d60cf9ca83` and can be reused offline. The card does not supply a complete inference script, context size, or sampling parameters; the context size below is a runtime choice and sampling uses llama-cpp-python defaults.

The locked runtime targets Linux x86-64, Python 3.10 and NVIDIA CUDA 12.4. It uses a community CUDA build of llama-cpp-python 0.3.16 for CPUs without AVX, plus CUDA runtime libraries. The model download is approximately 1.8 GiB. It uses all GPU layers by default; llama.cpp prints its actual GPU offload and memory allocation. Before each execution, check `nvtop` and wait until the GPU is free. This runtime is independent of `run-cuba.sh`.

From the repository root:

```bash
uv sync --frozen --project libero/claim-extractor/runtimes/claim-extractor-qwen3b --python 3.10
nvtop
uv run --frozen --no-sync --project libero/claim-extractor/runtimes/claim-extractor-qwen3b --python 3.10 \
  python libero/claim-extractor/runtimes/claim-extractor-qwen3b/run.py \
  --model-dir libero/claim-extractor/.model-staging/claim-extractor-qwen3b \
  --input libero/claim-extractor/inputs/automatic.en.txt \
  --output libero/claim-extractor/results/claim-extractor-qwen3b/output.json
```

The default input is `libero/claim-extractor/inputs/automatic.en.txt`; use `--input` to select another English text. After downloading, add `--offline` to use the same files without network access. Use `--context-tokens` to change the default 4096-token context or `--gpu-layers` to control offloading. The output is saved unchanged, and incomplete or invalid JSON is reported as an error; the grammar does not ensure that evidence is verbatim or other semantic claims are correct.
