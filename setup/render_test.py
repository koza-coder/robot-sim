# render_test.py (Claude 2026-11-12): build LIBERO-Object task 0, reset, 5 zero-action steps, save the agent camera picture.
# Proves physics + off-screen rendering work on this PC. Prints RENDER-OK <file> <w>x<h> mean=<pixel mean> at the end.
import os, sys, numpy as np
from PIL import Image
from libero.libero import benchmark, get_libero_path
from libero.libero.envs import OffScreenRenderEnv
suite = benchmark.get_benchmark_dict()["libero_object"]()
task = suite.get_task(0)
bddl = os.path.join(get_libero_path("bddl_files"), task.problem_folder, task.bddl_file)
print("task:", task.language)
env = OffScreenRenderEnv(bddl_file_name=bddl, camera_heights=256, camera_widths=256)
env.seed(0)
obs = env.reset()
for _ in range(5):
    obs, reward, done, info = env.step([0.0] * 7)
img = obs["agentview_image"][::-1]
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "render-test.png")  # install root
Image.fromarray(img).save(out)
env.close()
m = float(np.asarray(img).mean())
print(f"RENDER-OK {out} {img.shape[1]}x{img.shape[0]} mean={m:.1f}" if m > 5 else f"RENDER-BLACK {out} mean={m:.1f}")
