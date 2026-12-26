# libero_pro.py (Claude 2026-12-26): adds LIBERO-PRO's 16 sets libero_{spatial,object,goal,10}_{lan,object,swap,task} to the LIBERO client.
# lan = instruction reworded, object = other objects, swap = positions changed, task = other task. Used by run_client.py when ROBOT_SIM_PRO=1.
# LIBERO takes the instruction from the file name; the lan and task sets have their new one only inside the .bddl file, so it is read from there.
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASES, CHANGES = ("libero_spatial", "libero_object", "libero_goal", "libero_10"), ("lan", "object", "swap", "task")


def instruction(bddl_file):
    text = open(bddl_file, encoding="utf-8").read()
    return re.search(r"\(:language\s+(.*?)\)", text, re.S).group(1).strip().replace("\u2019", "'")


def install():
    sys.path.insert(0, os.path.join(ROOT, "LIBERO-PRO"))  # before LIBERO: its libero package has the extra objects and sets
    import gymnasium as gym
    import sim.libero.libero_env as le
    from libero.libero import get_libero_path
    original = le._get_suite

    def get_suite(name):
        suite = original(name)
        if name.endswith(("_lan", "_task")):
            suite.tasks = [t._replace(language=instruction(os.path.join(get_libero_path("bddl_files"), t.problem_folder, t.bddl_file))) for t in suite.tasks]
        return suite
    le._get_suite = get_suite
    for base in BASES:
        for change in CHANGES:
            for i in range(10):
                kw = dict(gym.spec(f"{base}/task_{i}").kwargs, task_suite_name=f"{base}_{change}")
                gym.register(id=f"{base}_{change}/task_{i}", entry_point="sim.libero.libero_env:LiberoEnv", kwargs=kw)
