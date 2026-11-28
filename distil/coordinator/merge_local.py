"""Merge a Distil (or HPC) LoRA adapter into its Qwen3.5 base and save safetensors for GGUF conversion.

usage: merge_local.py <adapter_dir> <out_dir>
Qwen3.5 is a vision-language checkpoint; the adapter keys are model.language_model.*, so the base is
loaded with AutoModelForImageTextToText (same layout as the HF checkpoint convert_hf_to_gguf expects).
Run with HF_HOME on the SD card. Big files: out_dir must be on the SD card (CLAUDE.md rule 2).
"""
import json, os, shutil, sys
import torch
from transformers import AutoModelForImageTextToText, AutoTokenizer
from peft import PeftModel
from huggingface_hub import snapshot_download

adapter, out = sys.argv[1], sys.argv[2]
base = json.load(open(os.path.join(adapter, "adapter_config.json")))["base_model_name_or_path"]
model = AutoModelForImageTextToText.from_pretrained(base, torch_dtype=torch.bfloat16)
model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
model.save_pretrained(out, safe_serialization=True)
AutoTokenizer.from_pretrained(adapter).save_pretrained(out)
src = snapshot_download(base, local_files_only=True)
for f in os.listdir(src):  # processor/preprocessor configs the converter reads
    if f.endswith((".json", ".jinja", ".txt")) and not f.startswith("model.safetensors") and not os.path.exists(os.path.join(out, f)):
        shutil.copy(os.path.join(src, f), os.path.join(out, f))
if os.path.exists(os.path.join(adapter, "chat_template.jinja")):  # keep the template the model was trained with
    shutil.copy(os.path.join(adapter, "chat_template.jinja"), os.path.join(out, "chat_template.jinja"))
print("merged ->", out)
