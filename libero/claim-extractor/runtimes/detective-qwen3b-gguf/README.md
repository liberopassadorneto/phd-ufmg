# Detective Qwen 3B — GGUF

Execução independente seguindo o [exemplo GGUF do model card](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b): prompt oficial mais texto em inglês como mensagem de usuário, template de chat, gramática GBNF, 4096 tokens de contexto, temperatura 0, até 768 tokens gerados e todas as camadas na GPU. A entrada acima de 4000 caracteres é truncada e registrada nos metadados. A transcrição `inputs/automatic.en.txt` é a entrada padrão.

Usa o ambiente do runtime `claim-extractor-qwen3b`, com a compilação CUDA comunitária compatível com a CPU sem AVX deste servidor. A execução Transformers em `runtimes/detective-qwen3b` permanece separada. Da raiz do repositório:

```bash
uv sync --frozen --project libero/claim-extractor/runtimes/claim-extractor-qwen3b --python 3.10
nvtop
uv run --frozen --no-sync --project libero/claim-extractor/runtimes/claim-extractor-qwen3b --python 3.10 \
  python libero/claim-extractor/runtimes/detective-qwen3b-gguf/run.py \
  --model-dir libero/claim-extractor/.model-staging/detective-qwen3b-gguf \
  --output libero/claim-extractor/results/detective-qwen3b-gguf/output.json
```

Execute somente quando a GPU estiver livre. Acrescente `--offline` depois de baixar os arquivos. Use `--input` para outro arquivo TXT em inglês. O resultado bruto e `output.json.metadata.json` são salvos sem sobrescrever arquivos existentes; uma resposta incompleta é preservada e sinalizada como parcial. Caso necessário, `--max-tokens 2048` aumenta o limite de saída e registra a alteração nos metadados. A gramática não comprova que as evidências são literais nem que os claims são verdadeiros.

Para o experimento contextualizado sobre medicamentos para emagrecimento, acrescente `--prompt-file libero/claim-extractor/prompts/detective-glp1-en.txt`. Sem essa opção, o prompt oficial é usado. O hash do prompt efetivo é registrado nos metadados.
