#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# Copyright 2026 Kalicorp
"""Build a candidate Kali-Lite Vision GGUF release locally (no upload)."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from gguf import GGUFReader
from huggingface_hub import HfApi, hf_hub_download

UPSTREAM = "lmstudio-community/Qwen3.5-9B-GGUF"
REVISION = "1379f25c6b505a3fc737bd7818cb09389cf807c1"
BASE = "Qwen/Qwen3.5-9B"
WEIGHTS = "Qwen3.5-9B-Q4_K_M.gguf"
VISION = "mmproj-Qwen3.5-9B-BF16.gguf"
EXPECTED = {
    WEIGHTS: "cd76ec205963b3b33350093e6904d9de16c4e666fd104e1f632d25c7f15f2a13",
    VISION: "330d17547bfdbcd0e7a0cb3f4b06b4ceeac0aaa1e449122d9d66ef957aeb74b3",
}
ROOT = Path(__file__).resolve().parents[1]
NAME = "Kali-Lite-Vision-9B-Q4_K_M.gguf"

def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def text_field(reader, name):
    f = reader.fields[name]
    if len(f.data) != 1:
        raise ValueError(f"Expected scalar string: {name}")
    return f.parts[f.data[0]].tobytes().decode("utf-8")

def tensor_hashes(reader):
    result = {}
    for t in reader.tensors:
        if t.name in result:
            raise ValueError("Duplicate tensor name")
        result[t.name] = (str(t.tensor_type), tuple(map(int, t.shape)),
                          hashlib.sha256(memoryview(t.data).cast("B")).hexdigest())
    return result

def download(filename):
    p = Path(hf_hub_download(UPSTREAM, filename, revision=REVISION))
    if filename in EXPECTED and sha(p) != EXPECTED[filename]:
        raise RuntimeError(f"SHA256 mismatch: {filename}")
    return p

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True,
                        help="New, nonexistent output directory, at least 15 GB free")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        raise SystemExit("STOP: output directory already exists")
    if not shutil.which("gguf-new-metadata"):
        raise SystemExit("Install a recent gguf package providing gguf-new-metadata")
    if not out.parent.is_dir():
        raise SystemExit("Output parent must exist")
    if shutil.disk_usage(out.parent).free < 15_000_000_000:
        raise SystemExit("STOP: insufficient output disk space")
    modelfile = (ROOT / "Modelfile").read_text(encoding="utf-8")
    match = re.search(r'^SYSTEM """\n(.*?)\n"""\s*$', modelfile, re.M | re.S)
    if not match or "FROM qwen3.5:9b" not in modelfile:
        raise SystemExit("STOP: unexpected source Modelfile")
    system = match.group(1)
    source = download(WEIGHTS)
    vision = download(VISION)
    reader = GGUFReader(source)
    template = text_field(reader, "tokenizer.chat_template")
    if not template.strip():
        raise SystemExit("STOP: empty upstream template")
    # Default only; explicit nonempty system messages remain user-controlled.
    # Preserve the upstream template for thinking, tools and multimodal inputs.
    literal = json.dumps(system, ensure_ascii=False)
    prefix = (
        "{%- if messages | length == 0 or messages[0]['role'] != 'system' -%}"
        "{%- set messages = [{'role': 'system', 'content': " + literal + "}] + messages -%}"
        "{%- elif messages[0]['content'] == '' -%}"
        "{%- set messages = [{'role': 'system', 'content': " + literal + "}] + messages[1:] -%}"
        "{%- endif -%}\n"
    )
    patched = prefix + template
    # Stage in a sibling directory. Never overwrite an existing release.
    staging = out.with_name(out.name + ".partial")
    staging.mkdir()
    (staging / "chat_template.jinja").write_text(patched, encoding="utf-8")
    (staging / "SYSTEM_PROMPT.txt").write_text(system + "\n", encoding="utf-8")
    subprocess.run(["gguf-new-metadata", str(source), str(staging / NAME),
                    "--general-name", "Kali-Lite Vision 9B",
                    "--general-description", "Qwen3.5 9B Q4_K_M; Kalicorp default conversation profile; weights unchanged",
                    "--chat-template-file", str(staging / "chat_template.jinja"),
                    "--force"], check=True)
    result = GGUFReader(staging / NAME)
    if text_field(result, "tokenizer.chat_template") != patched:
        raise RuntimeError("STOP: template round-trip failed")
    if tensor_hashes(reader) != tensor_hashes(result):
        raise RuntimeError("STOP: model tensor data changed")
    del result, reader
    shutil.copyfile(vision, staging / VISION)
    if sha(staging / VISION) != EXPECTED[VISION]:
        raise RuntimeError("STOP: projector copy mismatch")
    # Keep upstream attribution and license separate from the GPL profile.
    base_rev = HfApi().model_info(BASE).sha
    if not base_rev:
        raise RuntimeError("STOP: cannot resolve base model revision for license")
    shutil.copyfile(hf_hub_download(BASE, "LICENSE", revision=base_rev), staging / "LICENSE-APACHE-2.0")
    shutil.copyfile(download("README.md"), staging / "UPSTREAM_README.md")
    shutil.copyfile(ROOT / "LICENSE", staging / "LICENSE-GPL-2.0-only")
    shutil.copyfile(ROOT / "Modelfile", staging / "Modelfile")
    shutil.copyfile(Path(__file__), staging / "build_kali_lite.py")
    provenance = {
        "base_model": BASE, "base_license_revision": base_rev,
        "upstream_gguf": UPSTREAM, "upstream_revision": REVISION,
        "source_sha256": EXPECTED,
        "modelfile_sha256": sha(ROOT / "Modelfile"),
        "tensor_bytes_identical": True,
        "runtime_validation": "NOT_RUN",
        "vision_validation": "NOT_RUN",
        "upstream_template_sha256": hashlib.sha256(template.encode()).hexdigest(),
    }
    (staging / "PROVENANCE.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    (staging / "README.md").write_text("""---
license: apache-2.0
base_model: Qwen/Qwen3.5-9B
library_name: gguf
tags:
- gguf
- kalicorp
- qwen3.5
- conversational
- vision
---

# Kali-Lite Vision 9B — GGUF (release candidate)

A local Kalicorp conversational profile of Qwen3.5-9B, not a new fine-tune.
The upstream Q4_K_M tensors are unchanged. The chat template adds the
original Kali-Lite system prompt only when no nonempty system prompt is
provided. Explicit system prompts override the default.

Upstream quantization: [lmstudio-community/Qwen3.5-9B-GGUF](https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF).
Base model: [Qwen/Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B).
Sources: [Kalicorp/kalicorp-kali-lite](https://github.com/Kalicorp/kalicorp-kali-lite).

Weights and vision projector: Apache-2.0. Kalicorp profile and build script:
GPL-2.0-only. See the accompanying license files and upstream README.
See PROVENANCE.json and SHA256SUMS for build evidence.

## Intended use

Download the GGUF and its matching mmproj into the same model directory in
LM Studio, or use llama.cpp with the matching --mmproj file. Use a current
runtime supporting Qwen3.5. Start with context 32768, temperature 0.2,
top_k 40, top_p 0.85, repeat penalty 1.15, presence penalty 1.5, max output
2048. These are suggested settings, not enforced by the GGUF.

If the application overrides the embedded template, load SYSTEM_PROMPT.txt
as the system prompt. Local tools and MCP depend on the host application.

## Validation

Candidate only: build verifies tensor identity and projector hash. Runtime,
vision, tool calling, template rendering and performance must be independently
tested before claiming compatibility. No benchmark or fine-tuning is claimed.
""", encoding="utf-8")
    (staging / "SHA256SUMS").write_text("".join(
        f"{sha(p)}  {p.name}\n" for p in sorted(staging.iterdir()) if p.is_file()
    ), encoding="utf-8")
    staging.rename(out)
    print(f"Candidate built: {out}. Runtime validation NOT RUN. No upload performed.")

if __name__ == "__main__":
    main()
