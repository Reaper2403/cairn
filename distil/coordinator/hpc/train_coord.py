"""LoRA fine-tune of Qwen3.5 on the Distil-generated Coordinator train set, then merge.

Mirrors config.yaml: 3 epochs, lr 2e-4, per-device batch 4 x grad-accum 4, linear schedule, LoRA r=64.
Loss only on the assistant turn. The prompt is rendered exactly as llama-server renders it at inference
(system = frozen task_description, tools, enable_thinking=False, generation prompt), and the target is
the template's rendering of the assistant tool-call turn, with any think block removed.
"""
import argparse, json, math, os, random, re, shutil, time
import torch
from transformers import AutoProcessor, AutoTokenizer, get_linear_schedule_with_warmup
from peft import LoraConfig, get_peft_model

ap = argparse.ArgumentParser()
ap.add_argument("--size", required=True)
ap.add_argument("--data", required=True)
ap.add_argument("--jd", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--epochs", type=int, default=3)
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--bs", type=int, default=4)
ap.add_argument("--accum", type=int, default=4)
ap.add_argument("--max_len", type=int, default=4096)
ap.add_argument("--no_gc", action="store_true")
a = ap.parse_args()
torch.manual_seed(0); random.seed(0)

name = f"Qwen/Qwen3.5-{a.size}"
jd = json.load(open(a.jd)); SYS = jd["task_description"]; TOOLS = jd["tools"]
tok = AutoTokenizer.from_pretrained(name)

try:
    from transformers import AutoModelForImageTextToText as AutoM
    model = AutoM.from_pretrained(name, torch_dtype=torch.bfloat16)
except Exception as e:
    print("ImageTextToText load failed, falling back to CausalLM:", e)
    from transformers import AutoModelForCausalLM as AutoM
    model = AutoM.from_pretrained(name, torch_dtype=torch.bfloat16)
model.to("cuda")
if not a.no_gc: model.gradient_checkpointing_enable(); model.enable_input_require_grads()
model.config.use_cache = False

ASSIST = "<|im_start|>assistant\n"
THINK = re.compile(r"^<think>.*?</think>\s*", re.S)


def render(msgs):
    user, asst = msgs[0], msgs[1]
    conv = [{"role": "system", "content": SYS}, user]
    prompt = tok.apply_chat_template(conv, tools=TOOLS, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    full = tok.apply_chat_template(conv + [asst], tools=TOOLS, tokenize=False, enable_thinking=False)
    target = full[full.rfind(ASSIST) + len(ASSIST):]
    target = THINK.sub("", target)
    return prompt, target


rows = [json.loads(l)["messages"] for l in open(a.data)]
rows = [[m for m in r if m["role"] != "system"][:2] for r in rows]
ex = []
for i, r in enumerate(rows):
    p, t = render(r)
    if i == 0:
        print("=== PROMPT TAIL ===\n" + p[-400:] + "\n=== TARGET ===\n" + t + "\n===")
    pi = tok(p, add_special_tokens=False)["input_ids"]; ti = tok(t, add_special_tokens=False)["input_ids"]
    ids = (pi + ti)[: a.max_len]; lab = ([-100] * len(pi) + ti)[: a.max_len]
    ex.append((ids, lab))
print(f"{len(ex)} examples, max len {max(len(x[0]) for x in ex)}, mean {sum(len(x[0]) for x in ex)/len(ex):.0f}")

lcfg = LoraConfig(r=64, lora_alpha=64, lora_dropout=0.05, task_type="CAUSAL_LM",
                  target_modules="all-linear", exclude_modules=r".*(visual|vision|merger|lm_head).*")
model = get_peft_model(model, lcfg); model.print_trainable_parameters()

opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
steps = math.ceil(len(ex) / (a.bs * a.accum)) * a.epochs
sch = get_linear_schedule_with_warmup(opt, int(0.03 * steps), steps)
pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

model.train(); step = 0; t0 = time.time()
for ep in range(a.epochs):
    random.shuffle(ex)
    for b in range(0, len(ex), a.bs):
        batch = ex[b:b + a.bs]; L = max(len(x[0]) for x in batch)
        # left padding: every target ends at the last position, so only the tail needs logits
        ids = torch.tensor([[pad] * (L - len(x[0])) + x[0] for x in batch], device="cuda")
        lab = torch.tensor([[-100] * (L - len(x[1])) + x[1] for x in batch], device="cuda")
        att = torch.tensor([[0] * (L - len(x[0])) + [1] * len(x[0]) for x in batch], device="cuda")
        K = int(max((l != -100).sum().item() for l in lab)) + 1
        logits = model(input_ids=ids, attention_mask=att, logits_to_keep=K).logits[:, -K:, :]
        tgt = lab[:, -K:]
        loss = torch.nn.functional.cross_entropy(logits[:, :-1].float().reshape(-1, logits.size(-1)), tgt[:, 1:].reshape(-1), ignore_index=-100) / a.accum
        loss.backward()
        if (b // a.bs + 1) % a.accum == 0 or b + a.bs >= len(ex):
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sch.step(); opt.zero_grad(); step += 1
            if step % 10 == 0 or step == 1:
                print(f"ep {ep} step {step}/{steps} loss {loss.item()*a.accum:.4f} lr {sch.get_last_lr()[0]:.2e} {time.time()-t0:.0f}s", flush=True)
            if step % 50 == 0:
                model.save_pretrained(f"{a.out}/ckpt"); print(f"checkpoint saved at step {step}", flush=True)

os.makedirs(a.out, exist_ok=True)
model.save_pretrained(f"{a.out}/lora")
model = model.merge_and_unload(); model.config.use_cache = True
model.save_pretrained(f"{a.out}/merged", safe_serialization=True)
tok.save_pretrained(f"{a.out}/merged")
try: AutoProcessor.from_pretrained(name).save_pretrained(f"{a.out}/merged")
except Exception as e: print("processor save skipped:", e)
# copy any small config files the converter may want (preprocessor, chat template)
from huggingface_hub import snapshot_download
src = snapshot_download(name, local_files_only=True)
for f in os.listdir(src):
    if f.endswith((".json", ".jinja", ".txt")) and not f.startswith("model.safetensors") and not os.path.exists(f"{a.out}/merged/{f}"):
        shutil.copy(f"{src}/{f}", f"{a.out}/merged/{f}")
print("MERGED_OK", time.time() - t0)
