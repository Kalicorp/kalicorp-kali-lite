# Kali-Lite Vision 9B — GGUF / LM Studio (release candidate)

**Status:** build recipe only, runtime unqualified, no binary published by this commit.
The existing Ollama installers and Modelfile remain unchanged.

This is the Qwen3.5 9B Vision profile defined in the repository's root Modelfile,
not the Qwen3 8B text profile. The source quantization is the pinned
lmstudio-community GGUF, not a byte-for-byte export of Ollama's weight artifact.
The builder checks the source SHA-256 values, embeds the existing system prompt
as a default in the upstream Jinja template, and checks every output tensor
against the source. It preserves the matching vision projector.

## 1. Build on a non-production Linux/macOS machine

Requires Python 3, Git, Internet for acquisition, and at least 20 GB free
(across the HF cache and output filesystem). No sudo, no Ollama change.
Review build_kali_lite.py before executing it.

```bash
git clone --depth 1 https://github.com/Kalicorp/kalicorp-kali-lite.git "$HOME/kali-lite-gguf-src"
cd "$HOME/kali-lite-gguf-src"
python3 -m venv "$HOME/kali-lite-gguf-venv"
source "$HOME/kali-lite-gguf-venv/bin/activate"
python -m pip install --upgrade gguf huggingface_hub
python gguf/build_kali_lite.py --out "$HOME/Kali-Lite-Vision-9B-GGUF"
```

The output path must not exist. A failed build may leave a .partial sibling;
inspect it before choosing a new path. No upload is performed. Record
`python -m pip freeze` separately for qualification and future reproduction.

Linux verification:

```bash
cd "$HOME/Kali-Lite-Vision-9B-GGUF"
sha256sum -c SHA256SUMS
```

macOS verification: `shasum -a 256 -c SHA256SUMS`.

## 2. Qualify before public release

Use a current LM Studio llama.cpp runtime supporting Qwen3.5 and its vision
projector. The local model-directory approach is documented at
https://lmstudio.ai/docs/app/advanced/import-model . Copy the main GGUF and
matching mmproj into the same model directory under a Kalicorp publisher
directory. Rescan models. Alternatively use lms import for the main model,
then check that the projector is colocated and discovered by LM Studio.

Do not override the model template for the first test. If the harness does
not honor it, paste SYSTEM_PROMPT.txt as the system prompt and report that
fallback; do not claim automatic profile loading.

Suggested settings (not embedded runtime defaults): context 32768, temperature
0.2, top_k 40, top_p 0.85, repetition penalty 1.15, presence penalty 1.5,
max output 2048. Only set parameters the runtime actually supports.

Record app and inference engine versions, device, memory, template selection,
and actual settings. Tests:
- Text without a system prompt: check that the rendered prompt contains the
  original Kali-Lite system prompt exactly once (inspect debug rendering).
- Nonempty custom system prompt: check it is respected, without double insertion.
- Empty system prompt: check default insertion.
- French answer, multi-turn conversation, no false claim of tool access.
- Vision: attach a known test image and check actual visual grounding.
- Tool-call round trip in a harmless local harness; no tool execution assumed.
- Offline text and vision after acquisition; record whether network isolation
  was actually tested.
- Compare with Ollama only under matched settings, noting distinct quantization.

The script has not been run on the target binaries by this commit. Stop if
any rendering, tensor, vision or runtime test fails. Preserve actual logs.
Publish the candidate as unqualified unless there is independent runtime evidence;
update the release card and provenance truthfully and regenerate the manifest
if any files change.

## 3. Publish on Hugging Face only after review

Proposed new repo: Kalicorp/Kali-Lite-Vision-9B-GGUF. Use a personal access
token with appropriate repository write permission locally; never paste it into
a chat or commit it. The build does not use or require write credentials.

```bash
source "$HOME/kali-lite-gguf-venv/bin/activate"
hf auth login
hf auth whoami
hf repos create Kalicorp/Kali-Lite-Vision-9B-GGUF
hf upload Kalicorp/Kali-Lite-Vision-9B-GGUF "$HOME/Kali-Lite-Vision-9B-GGUF" .
```

Only execute the upload after confirming the logged-in account, repository
ownership, licenses, and the complete reviewed output directory. If the
destination already exists, stop and inspect it instead of overwriting.
Verify the published filenames, downloaded hashes, and LM Studio discovery
from a clean client. No publication is claimed by this document.

Upstream weights: Apache-2.0. Kalicorp profile and build tooling: GPL-2.0-only.
See original model card, upstream attribution and bundled license files.
