"""Modal wrapper for v2 training — T4 in the free credit pool.

  modal run scripts/modal_v2.py::sft      # stage 1
  modal run scripts/modal_v2.py::grpo     # stage 2

Uploads sft_traces.jsonl + kernels into the job image; artifacts land in the
malha-data volume under /out/v2/.
"""
import modal

app = modal.App("malha-v2")
vol = modal.Volume.from_name("malha-data", create_if_missing=True)

image = (modal.Image.debian_slim()
         .pip_install("unsloth", "trl", "datasets", "torch")
         .pip_install_from_requirements("requirements-modal.txt")
         .add_local_file("scripts/sft_v2_kernel.py", "/root/sft_v2_kernel.py")
         .add_local_file("scripts/grpo_v2_kernel.py", "/root/grpo_v2_kernel.py")
         .add_local_file("results/v2/sft_traces_expert.jsonl", "/data/sft_traces.jsonl")
         .add_local_dir("src/malha", "/root/malha_src/malha"))


def _install_malha():
    import subprocess
    import sys
    # malha is src-layout; expose it without a wheel build inside the job
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e",
                    "/root/malha_src"], check=False, capture_output=True)


@app.function(image=image, gpu="T4", volumes={"/out": vol}, timeout=7200)
def sft(epochs: int = 2):
    import subprocess
    import sys
    r = subprocess.run(
        [sys.executable, "/root/sft_v2_kernel.py",
         "--dataset", "/data/sft_traces.jsonl",
         "--out", "/out/v2/lora-sft", "--epochs", str(epochs)],
        check=False, capture_output=True, text=True)
    print(r.stdout[-3000:])
    print(r.stderr[-1500:], file=sys.stderr)
    vol.commit()


@app.function(image=image, gpu="T4", volumes={"/out": vol}, timeout=86400)
def grpo():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "/root/grpo_v2_kernel.py"],
                       check=False, capture_output=True, text=True)
    print(r.stdout[-4000:])
    print(r.stderr[-2000:], file=sys.stderr)
    vol.commit()
