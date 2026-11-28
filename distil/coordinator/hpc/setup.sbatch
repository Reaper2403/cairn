#!/bin/bash
#SBATCH --job-name=cairn-setup
#SBATCH --partition=gpu
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=01:00:00
#SBATCH --output=%x-%j.out
# Runs on a compute node: venv, packages, base models, llama.cpp build (no secrets, public models).
set -euo pipefail
R=$WORK/cairn-coord; cd $R
module load anaconda/2023.07-1 cuda/12.6 cmake/4.2.0 gcc/9.2.0
export HF_HOME=$R/hf PIP_CACHE_DIR=$R/pipcache
[ -d venv ] || conda create -y -p $R/venv python=3.11 >/dev/null
source activate $R/venv
pip install -q torch --index-url https://download.pytorch.org/whl/cu126
pip install -q transformers peft accelerate huggingface_hub
python -c "import torch,transformers,peft;print('torch',torch.__version__,'tf',transformers.__version__,'peft',peft.__version__)"
hf download Qwen/Qwen3.5-4B >/dev/null && echo "4B downloaded"
hf download Qwen/Qwen3.5-2B >/dev/null && echo "2B downloaded"
[ -d llama.cpp ] || git clone -q --depth 1 --branch b12774 https://github.com/ggml-org/llama.cpp
pip install -q ./llama.cpp/gguf-py
cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=OFF -DLLAMA_CURL=OFF >/dev/null && cmake --build llama.cpp/build --target llama-quantize -j 8 >/dev/null && echo "llama-quantize built"
echo SETUP_OK
