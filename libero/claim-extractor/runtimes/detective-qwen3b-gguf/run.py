#!/usr/bin/env python3
"""Run the Detective GGUF using its published chat prompt and grammar."""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

REPO = 'Luimas/claim-extractor-detective-qwen3b'
REVISION = 'aca7d8336f30593e20ae3e79ecf28c1dba779478'
FILES = ('Qwen2.5-3B-Instruct.Q4_K_M.gguf', 'prompt.txt', 'claim.gbnf')
DEFAULT_INPUT = Path(__file__).resolve().parents[2] / 'inputs/automatic.en.txt'
MAX_CHARS = 4000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--prompt-file', type=Path, help='Optional task instruction; defaults to the official prompt')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--max-tokens', type=int, default=768,
                        help='Maximum generated tokens (model-card default: 768)')
    args = parser.parse_args()
    if args.max_tokens < 1:
        parser.error('--max-tokens must be positive')
    data = args.input.read_bytes()
    text = data.decode('utf-8-sig')
    if not text.strip():
        parser.error('Input is empty')
    metadata_path = args.output.with_name(args.output.name + '.metadata.json')
    if args.output.exists() or metadata_path.exists():
        parser.error('Output or metadata already exists; choose a new output path')
    input_text = text[:MAX_CHARS]
    if len(input_text) < len(text):
        print(f'Input truncated from {len(text)} to {len(input_text)} characters', file=sys.stderr)

    # CUDA libraries from the pinned Python environment must be visible at startup.
    if not os.environ.get('CLAIM_DETECTIVE_CUDA_LIBRARIES'):
        import site
        dirs = [str(Path(root) / 'nvidia' / name / 'lib')
                for root in site.getsitepackages() for name in ('cublas', 'cuda_runtime')
                if (Path(root) / 'nvidia' / name / 'lib').is_dir()]
        os.environ['LD_LIBRARY_PATH'] = os.pathsep.join(dirs + [os.environ.get('LD_LIBRARY_PATH', '')])
        os.environ['CLAIM_DETECTIVE_CUDA_LIBRARIES'] = '1'
        os.execv(sys.executable, [sys.executable, *sys.argv])

    from huggingface_hub import hf_hub_download
    from llama_cpp import Llama, LlamaGrammar, llama_supports_gpu_offload
    if not llama_supports_gpu_offload():
        raise RuntimeError('CUDA offload is unavailable in the installed llama.cpp runtime')
    paths = [Path(hf_hub_download(REPO, f, revision=REVISION, local_dir=args.model_dir,
                                  local_files_only=args.offline)) for f in FILES]
    prompt_path = args.prompt_file or paths[1]
    prompt_bytes = prompt_path.read_bytes()
    prompt_instruction = prompt_bytes.decode('utf-8')
    if not prompt_instruction.strip():
        raise ValueError('Prompt is empty')
    prompt = prompt_instruction + input_text
    grammar = LlamaGrammar.from_file(str(paths[2]), verbose=False)
    started = time.perf_counter()
    model = Llama(model_path=str(paths[0]), n_ctx=4096, n_gpu_layers=-1, verbose=True)
    loaded = time.perf_counter()
    result = model.create_chat_completion(messages=[{'role': 'user', 'content': prompt}],
                                          grammar=grammar, temperature=0.0, max_tokens=args.max_tokens)
    finished = time.perf_counter()
    choice = result['choices'][0]
    raw = choice['message']['content']
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as file:
        file.write(raw)
    metadata = {'model': REPO, 'model_revision': REVISION, 'checkpoint': FILES[0],
                'input_file': str(args.input.resolve()), 'input_sha256': hashlib.sha256(data).hexdigest(),
                'input_characters': len(text), 'input_characters_used': len(input_text),
                'input_truncated': len(input_text) < len(text), 'context_tokens': 4096,
                'prompt_file': str(prompt_path.resolve()), 'prompt_sha256': hashlib.sha256(prompt_bytes).hexdigest(),
                'max_tokens': args.max_tokens, 'temperature': 0.0, 'gpu_layers_requested': -1,
                'load_seconds': loaded - started, 'inference_seconds': finished - loaded,
                'finish_reason': choice['finish_reason'], 'usage': result.get('usage'),
                'output_sha256': hashlib.sha256(raw.encode('utf-8')).hexdigest()}
    try:
        parsed = json.loads(raw)
        metadata['json_valid'] = isinstance(parsed, dict)
    except (ValueError, TypeError):
        metadata['json_valid'] = False
    metadata['status'] = 'success' if metadata['json_valid'] and choice['finish_reason'] != 'length' else 'partial'
    with metadata_path.open('x', encoding='utf-8') as file:
        json.dump(metadata, file, ensure_ascii=False, indent=2)
        file.write('\n')
    if metadata['status'] != 'success':
        raise ValueError(f"Incomplete or invalid JSON (finish reason: {choice['finish_reason']}); raw output saved")
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f'ERROR: {type(exc).__name__}: {exc}', file=sys.stderr)
        raise SystemExit(1)
