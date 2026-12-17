"""Backend inferensi Qwen2.5-VL: HF Transformers (opsi 4-bit), vLLM, dan Mock.

Semua backend memakai antarmuka yang sama:
    backend.generate(images: list[PIL.Image], prompt: str) -> str
Gambar disisipkan sebelum teks prompt, berurutan (I_{t-2}, I_{t-1}, I_t).
Model dipakai frozen (tanpa training); decoding greedy supaya deterministik.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Sequence

from PIL import Image

DEFAULT_MODEL = "Qwen/Qwen2.5-VL-7B-Instruct"
# Batas piksel per gambar (Qwen2.5-VL: 1 token visual ≈ 28x28 px).
# 3 frame x 640*28*28 ≈ 1.5M px -> ~1.9k token visual; cukup untuk CCTV 720p.
DEFAULT_MIN_PIXELS = 128 * 28 * 28
DEFAULT_MAX_PIXELS = 640 * 28 * 28
SYSTEM_PROMPT = "You are a helpful assistant."


class VLMBackend(ABC):
    @abstractmethod
    def generate(self, images: Sequence[Image.Image], prompt: str) -> str: ...

    def generate_batch(self, requests: Sequence[tuple[Sequence[Image.Image], str]]) -> list[str]:
        return [self.generate(imgs, p) for imgs, p in requests]


class HFBackend(VLMBackend):
    """Hugging Face Transformers. load_in_4bit=True butuh bitsandbytes (GPU ~6-8 GB).

    Tanpa 4-bit (bf16) butuh GPU ~16-18 GB. adapter = folder adapter LoRA (butuh peft).
    """

    def __init__(self, model_id: str = DEFAULT_MODEL, load_in_4bit: bool = False,
                 max_new_tokens: int = 384, min_pixels: int = DEFAULT_MIN_PIXELS,
                 max_pixels: int = DEFAULT_MAX_PIXELS, attn_implementation: str | None = None,
                 adapter: str | None = None):
        import torch
        import transformers
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

        # transformers >= 4.56 memakai `dtype`; versi lama memakai `torch_dtype`.
        major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
        dtype_key = "dtype" if (major, minor) >= (4, 56) else "torch_dtype"
        kwargs: dict = {dtype_key: torch.bfloat16, "device_map": "auto"}
        if load_in_4bit:
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True,
            )
        if attn_implementation:  # mis. "flash_attention_2" atau "sdpa"
            kwargs["attn_implementation"] = attn_implementation
        self.torch = torch
        self.model = Qwen2_5_VLForConditionalGeneration.from_pretrained(model_id, **kwargs)
        if adapter:  # adapter LoRA dari scripts/train_lora_scene.py
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter)
            if not load_in_4bit:
                self.model = self.model.merge_and_unload()   # tanpa overhead saat inferensi
        self.model = self.model.eval()
        self.processor = AutoProcessor.from_pretrained(
            model_id, min_pixels=min_pixels, max_pixels=max_pixels)
        self.max_new_tokens = max_new_tokens

    def _messages(self, images, prompt):
        content = [{"type": "image"} for _ in images] + [{"type": "text", "text": prompt}]
        return [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content}]

    def generate(self, images, prompt):
        return self.generate_batch([(images, prompt)])[0]

    def generate_batch(self, requests):
        texts, all_images = [], []
        for imgs, prompt in requests:
            texts.append(self.processor.apply_chat_template(
                self._messages(imgs, prompt), tokenize=False, add_generation_prompt=True))
            all_images.extend(im.convert("RGB") for im in imgs)
        self.processor.tokenizer.padding_side = "left"
        inputs = self.processor(text=texts, images=all_images or None,
                                padding=True, return_tensors="pt").to(self.model.device)
        with self.torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False)
        trimmed = out[:, inputs["input_ids"].shape[1]:]
        return self.processor.batch_decode(trimmed, skip_special_tokens=True)


class VLLMBackend(VLMBackend):
    """vLLM (lebih cepat untuk evaluasi batch). Butuh GPU >= 24 GB untuk bf16,
    atau pakai checkpoint AWQ: model_id="Qwen/Qwen2.5-VL-7B-Instruct-AWQ".
    """

    def __init__(self, model_id: str = DEFAULT_MODEL, max_new_tokens: int = 384,
                 max_images: int = 4, max_model_len: int = 8192,
                 gpu_memory_utilization: float = 0.9,
                 min_pixels: int = DEFAULT_MIN_PIXELS, max_pixels: int = DEFAULT_MAX_PIXELS):
        from vllm import LLM, SamplingParams

        self.llm = LLM(
            model=model_id, max_model_len=max_model_len,
            gpu_memory_utilization=gpu_memory_utilization,
            limit_mm_per_prompt={"image": max_images},
            mm_processor_kwargs={"min_pixels": min_pixels, "max_pixels": max_pixels},
        )
        self.params = SamplingParams(temperature=0.0, max_tokens=max_new_tokens)

    @staticmethod
    def build_prompt(n_images: int, prompt: str) -> str:
        vis = "<|vision_start|><|image_pad|><|vision_end|>" * n_images
        return (f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
                f"<|im_start|>user\n{vis}{prompt}<|im_end|>\n<|im_start|>assistant\n")

    def generate(self, images, prompt):
        return self.generate_batch([(images, prompt)])[0]

    def generate_batch(self, requests):
        inputs = []
        for imgs, prompt in requests:
            item: dict = {"prompt": self.build_prompt(len(imgs), prompt)}
            if imgs:
                item["multi_modal_data"] = {"image": [im.convert("RGB") for im in imgs]}
            inputs.append(item)
        outs = self.llm.generate(inputs, self.params)
        return [o.outputs[0].text for o in outs]


class MockBackend(VLMBackend):
    """Backend palsu untuk tes logika tanpa GPU.

    responder(images, prompt) -> str, atau list jawaban yang dikembalikan berurutan.
    Setiap panggilan dicatat di self.calls.
    """

    def __init__(self, responder: Callable[[Sequence[Image.Image], str], str] | list[str]):
        self.responder = responder
        self.calls: list[tuple[int, str]] = []

    def generate(self, images, prompt):
        self.calls.append((len(images), prompt))
        if callable(self.responder):
            return self.responder(images, prompt)
        return self.responder.pop(0)


def make_backend(name: str, **kwargs) -> VLMBackend:
    name = name.lower()
    if name in {"hf", "transformers"}:
        return HFBackend(**kwargs)
    if name in {"hf4", "hf-4bit"}:
        return HFBackend(load_in_4bit=True, **kwargs)
    if name == "vllm":
        return VLLMBackend(**kwargs)
    if name == "mock":  # dry-run skrip tanpa GPU: selalu [S1] / none / tidak di ketinggian
        def _dry(images, prompt):
            if "Identify ALL work-area types" in prompt:
                return '{"scenes": ["S1"], "evidence": "dry-run"}'
            if "close-up crop" in prompt and "at_height" in prompt:
                return '{"at_height": "no", "harness": "yes", "hot_work": "no"}'
            return '{"decision": "none", "rule_id": null, "worker_visibility": "full"}'
        return MockBackend(_dry)
    raise ValueError(f"backend tidak dikenal: {name} (pilih hf, hf4, vllm, mock)")
