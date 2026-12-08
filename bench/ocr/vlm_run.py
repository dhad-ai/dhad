"""Run a vision-language OCR model on the synthetic pages, on a GPU machine (Phase 5b).

Not part of dhad and not run in CI. It is meant for a notebook with a GPU
(Kaggle, Colab, RunPod). Only the synthetic pages made by make_pages.py are
sent there: never pages from corpus/private.

Default model: bakrianoo/arabic-legal-documents-ocr-1.0 (Abu Bakr Soliman;
a Gemma-3-4B-IT fine-tune for Arabic legal scans). Its license is the Gemma
Terms of Use: read and accept them before downloading it.

Setup in the notebook (versions from the model card):
    pip install "transformers==4.57.6" "accelerate==1.8.0" pillow
    upload bench/out/ocr/pages/ (zip) and this file
Run:
    python vlm_run.py PAGES_DIR OUT.json [--dtype auto|bfloat16|float16|float32]
Then, back on the development machine:
    python bench/ocr/evaluate.py --results OUT.json --label bakrianoo-legal-ocr

Image preparation follows the model card: grayscale, at most 1024 pixels
wide, contrast x1.5. The card's own prompt asks for JSON details, not the full
page; dhad needs the full text in reading order, so PROMPT asks for that, and
the JSON prompt is run on one page only to show what it returns.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import torch
from PIL import Image, ImageEnhance
from transformers import AutoProcessor, Gemma3ForConditionalGeneration

MODEL = "bakrianoo/arabic-legal-documents-ocr-1.0"
PROMPT = (
    "Transcribe all the text in this image exactly as written, in reading order, "
    "line by line. Keep the digits as they appear. Output plain text only, no JSON, "
    "no translation, no comments."
)
CARD_PROMPT = "Extract details to JSON."


def prepare(path: Path, max_width: int = 1024) -> Image.Image:
    image = Image.open(path).convert("L")
    if image.width > max_width:
        image = image.resize(
            (max_width, round(image.height * max_width / image.width)), Image.Resampling.LANCZOS
        )
    return ImageEnhance.Contrast(image).enhance(1.5).convert("RGB")


def pick_dtype(name: str) -> torch.dtype:
    if name != "auto":
        return getattr(torch, name)  # type: ignore[no-any-return]
    if torch.cuda.is_available() and torch.cuda.is_bf16_supported():
        return torch.bfloat16
    return torch.float32  # T4 has no bfloat16; float32 needs two T4s (Kaggle T4 x2)


def generate(model: Any, processor: Any, image: Image.Image, prompt: str) -> str:
    messages = [
        {
            "role": "user",
            "content": [{"type": "image", "image": image}, {"type": "text", "text": prompt}],
        }
    ]
    inputs = processor.apply_chat_template(
        messages, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt"
    ).to(model.device)
    with torch.inference_mode():
        output = model.generate(**inputs, max_new_tokens=2048, do_sample=False)
    new_tokens = output[0][inputs["input_ids"].shape[-1] :]
    return str(processor.decode(new_tokens, skip_special_tokens=True))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("pages", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument(
        "--dtype", default="auto", choices=["auto", "bfloat16", "float16", "float32"]
    )
    args = parser.parse_args()

    dtype = pick_dtype(args.dtype)
    model = Gemma3ForConditionalGeneration.from_pretrained(
        args.model, device_map="auto", torch_dtype=dtype
    ).eval()
    processor = AutoProcessor.from_pretrained(args.model)

    pages: dict[str, dict[str, Any]] = {}
    images = sorted(p for p in args.pages.iterdir() if p.suffix in (".png", ".jpg"))
    for path in images:
        start = time.perf_counter()
        text = generate(model, processor, prepare(path), PROMPT)
        pages[path.name] = {"text": text, "seconds": time.perf_counter() - start}
        print(path.name, f"{pages[path.name]['seconds']:.1f}s", text[:80].replace("\n", " / "))

    card_sample = generate(model, processor, prepare(images[0]), CARD_PROMPT) if images else ""
    gpus = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    peak = sum(torch.cuda.max_memory_allocated(i) for i in range(torch.cuda.device_count()))
    import transformers

    versions = {
        "model": args.model,
        "transformers": transformers.__version__,
        "torch": torch.__version__,
        "dtype": str(dtype),
        "gpus": gpus,
        "peak_gpu_gb": round(peak / 2**30, 1),
    }
    result = {
        "versions": versions,
        "prompt": PROMPT,
        "card_prompt_sample": {"image": images[0].name if images else None, "output": card_sample},
        "pages": pages,
    }
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
