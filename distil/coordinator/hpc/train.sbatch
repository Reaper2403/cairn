#!/bin/bash
#SBATCH --job-name=cairn-coord
#SBATCH --partition=gpu
#SBATCH --gres=gpu:h100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=02:00:00
#SBATCH --output=%x-%j.out
# usage: sbatch train.sbatch 4B|2B
set -euo pipefail
S=$1; R=$WORK/cairn-coord; cd $R
module load anaconda/2023.07-1 cuda/12.6
export HF_HOME=$R/hf HF_HUB_OFFLINE=1
source activate $R/venv
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
python -c "import torch;assert torch.cuda.is_available();print(\"cuda ok\",torch.cuda.get_device_name(0))"
python train_coord.py --size $S --data train.jsonl --jd job_description.json --out out-$S "${@:2}"
python llama.cpp/convert_hf_to_gguf.py out-$S/merged --outfile out-$S/f16.gguf --outtype f16
./llama.cpp/build/bin/llama-quantize out-$S/f16.gguf out-$S/cairn-coordinator-$S-hpc-Q4_K_M.gguf Q4_K_M
rm -f out-$S/f16.gguf
ls -la out-$S
echo TRAIN_OK
