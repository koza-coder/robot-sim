# robot-sim: LIBERO robot simulation on Windows with a Direct3D 12 VLA server

Runs a vision-language-action (VLA) robot policy in closed loop in the [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) simulator, natively on Windows:

- **Simulator:** LIBERO + robosuite 1.4.0 + MuJoCo 2.3.2, rendered with WGL, in a private Python 3.10 environment that the setup script builds inside this folder.
- **Policy server:** `vla-server.exe` from [vla.cpp](https://github.com/VinRobotics/vla.cpp), built with the Direct3D 12 backend of [llama.cpp-directx12](https://github.com/koza-coder/llama.cpp-directx12). It runs on any D3D12 GPU: no CUDA, no Vulkan, no WSL.
- **Link:** vla.cpp's own LIBERO client. It sends camera images and robot state to the server over ZeroMQ on 127.0.0.1:5555 and gets back actions.

Status: v0.17.0: robot server on the graphics files of llama.cpp-directx12 v0.18.0: a rare stop of the graphics driver fixed; `vla-server.exe`, models and noise steps unchanged. v0.16.1: pi0.5 uses its own 10 noise steps again on long tasks (sets 10 and 90), where 2 steps solved fewer of them; the robot server is also stopped when Windows refuses `taskkill`. v0.16.0: faster pi0.5, SmolVLA and Evo-1 through fewer noise steps per answer, see "Noise steps per answer" and the results table; the server is unchanged. v0.15.0 adds optional ContrastFlow for pi0.5 and a public tokenizer. When upgrading, select LIBERO in setup to install SentencePiece. v0.14.0 (faster SmolVLA, Evo-1, Octo-Small and TurboVLA: SmolVLA 584 instead of 774 ms per answer on a Moore Threads MTT S80. Now on llama.cpp-directx12 v0.14.0. The robot server ran LIBERO episodes on that GPU; the setup program itself has **not yet been run on a real Windows PC**. v0.13.0: faster SmolVLA, 774 instead of 891 ms per answer on the MTT S80. v0.12.0: Windows setup program: one .exe with a normal installer window instead of batch and PowerShell files, see "Quick start". v0.11.0: Raspberry Pi 5 package: VLABench table tasks, see "Raspberry Pi 5"; nothing changed for Windows, use the v0.9.0 zip there. v0.10.0: Raspberry Pi 5 package: RoboCasa kitchens. v0.9.1: Raspberry Pi 5 package: LIBERO and LIBERO-PRO, see "Raspberry Pi 5"; nothing changed for Windows, use the v0.9.0 zip there. v0.9.0: LIBERO-PRO: the LIBERO tasks with one thing changed, see "LIBERO-PRO". v0.8.1: package for the Raspberry Pi 5, see "Raspberry Pi 5"; nothing changed for Windows, use the v0.8.0 zip there. v0.8.0: two more simulators, gym-aloha and Meta-World, see "Other simulators"; played on a Raspberry Pi 5 only, **their Windows setup has not been run on Windows yet**. v0.7.0: new robot server: vla.cpp ed9d038e9, that is v1.0.0 and later fixes, on llama.cpp-directx12 v0.12.0, upstream llama.cpp db5c03862; checked with robot episodes on a Raspberry Pi 5 CPU only, **not tested on Windows or on a GPU**, the last GPU-tested version is v0.6.1; the simulator setup and the scripts are unchanged. Updating from v0.6.x: unpack over it, no new setup. v0.6.2: GR00T N1.6: a converter makes a 252 px copy of the downloaded 224 px model, as its checkpoint was trained; checked on a Raspberry Pi 5 only, **not yet run with a robot episode or on a GPU**; everything else as v0.6.1. Updating from v0.6.1: unpack over it, no new setup. v0.6.1: launcher: Models tab downloads the models from pinned Hugging Face versions, resumes stopped downloads and checks sha256; new model GR00T N1.7, NVIDIA's own LIBERO-10 model, 5/5 on LIBERO-10 task 0 on the MTT S80, about 0.94 s per answer; Replay and Step limit fields; "run the model on the CPU" (reference for the GPU result) and "server on physical CPU cores only" checkboxes; scene sets also show their LIBERO names; GR00T stops with a clear message when its tokenizer files are missing. Updating from v0.6.0: unpack over it, no new setup. v0.6.0: scripts moved: runners in the main folder, the classic renderer in `classic-renderer\`, setup files in `setup\`; setup outputs now go to `setup\`, episode summaries to `logs\`; fix: Watch episodes failed to start the client for every model in v0.5.1 ("A positional parameter cannot be found that accepts argument '+'"); a server left over from a failed run is stopped before the next one starts; GR00T N1.6 5/5 on LIBERO-Object task 0 on the MTT S80. Updating an existing install: unpack over it, then delete the old `.py`/`.ps1`/`.pyw` files from the main folder; no new setup needed. v0.5.1: launcher window `run-gui.bat` instead of the `.bat` arguments; model choice SmolVLA, TurboVLA, pi0.5, GR00T N1.6, Evo-1, Octo in both modes; interactive: R = back to the layout shown, A = auto reset, extra steps after success, video per command; fix: a new command reached the model one answer late. v0.5.0: interactive console: type commands to the robot, pause, move and rotate objects, resume; v0.4.3: after argument: extra video steps after a success; v0.4.2: suite and start arguments for other LIBERO tasks; live 3D view with both robot cameras as pictures in the picture; the server of v0.4.0 to v0.6.2 was on llama.cpp-directx12 v0.9.0, upstream llama.cpp e3473aa5c). Tested on Moore Threads MTT S80 and AMD Radeon AI PRO R9700 (v0.1.0 server). See "Results".

## Quick start (Windows 10/11, 64-bit)

1. Download `robot-sim-v0.17.0-setup.exe` from the Releases page and start it. It is not signed, so Windows may show "Windows protected your PC": More info, Run anyway. It needs no administrator rights.
2. Tick what you want. LIBERO and the SmolVLA model are ticked; that is enough for a start (about 30-45 min, mostly downloads).

   | Package | Disk space, about |
   |---|--:|
   | LIBERO simulator | 7 GB |
   | LIBERO-PRO (needs LIBERO) | 0.7 GB |
   | gym-aloha and Meta-World simulators | 1.4 GB |
   | robot models, one by one | 0.1-12.6 GB each |
   | shortcuts: Start menu, desktop | |

3. Choose the disk and the folder (default `C:\robot-sim`; a short path, 60 characters at most). The page shows the space needed and free.
4. The packages are downloaded and set up in their own window with a progress bar. Cancel keeps the finished parts.
5. Start robot-sim from the last page, the Start menu or the desktop.

**Add packages ...** in the robot-sim window (or in the Start menu) opens the same list later: add a simulator or a model, or continue after a cancelled or failed download. Logs: `logs\setup-*.log`.
Uninstall: Windows Settings, Apps, robot-sim. It asks whether to delete the models and videos too. Everything is inside the chosen folder; outside it there are only the shortcuts and the entry in the list of installed apps.
Without windows: `robot-sim-v0.17.0-setup.exe /S /D=D:\robot-sim` installs the ticked standard packages.

An older version from a zip: install into the same folder; the simulator, models and videos stay, the old `.bat` and `.ps1` files are removed.

## The robot-sim window

Pick the mode (Interactive or Watch episodes), scene set, task by name, model, layout and the other options; Start/Stop; the output appears in the window; "Videos folder" / "Logs folder" open them.
The **Models** tab downloads the models below: select rows, Download selected. A stopped download continues where it stopped; the big files are checked by sha256.

| Model in the launcher | File in `<drive>:\llamacppdx12\models` or `models\` | Notes |
|---|---|---|
| SmolVLA | `smolvla-libero.gguf` | default |
| TurboVLA | `turbovla-libero-f32.gguf` | 14 of 15 short tasks and 9 of 10 long tasks on the S80, 149 ms per answer |
| pi0.5 | `pi05-libero.gguf` (12.6 GB) | First launch downloads the public PaliGemma tokenizer and LIBERO statistics without a login. ContrastFlow is off by default. Use the launcher checkbox, eye button or F to switch it for the next prediction. It roughly doubled prediction time on the S80 in preliminary tests. |
| GR00T N1.6 | `gr00tn1d6-libero\gr00tn1d6-libero.gguf` + the tokenizer and `dataset_statistics.json` of `vrfai/gr00tn1d6-libero-gguf` in the same folder | community fine-tune (`0xAnkitSingh/GR00T-N1.6-LIBERO`; NVIDIA released no N1.6 LIBERO model); 5/5 on LIBERO-Object task 0, 0/5 on LIBERO-10 task 0 (GPU and CPU) |
| GR00T N1.6 252 px (test) | `gr00tn1d6-libero\gr00tn1d6-libero-252.gguf`, made from the file above (9 GB more disk space): `.venv\Scripts\python.exe classic-renderer\gr00t_n16.py <folder>\gr00tn1d6-libero.gguf <folder>\gr00tn1d6-libero-252.gguf` | the published file is a 224 px conversion, the checkpoint uses 252 px; may explain the 0/5 on LIBERO-10; not yet tested with a robot episode |
| GR00T N1.7 (NVIDIA; Long only) | `gr00tn1d7-libero-10\gr00tn1d7-libero-10.gguf` + `dataset_statistics.json` (`vrfai/gr00tn1d7-libero-gguf`, `libero_10`) + the Cosmos-Reason2-2B tokenizer files, all in one folder (the Models tab fetches them) | NVIDIA's `nvidia/GR00T-N1.7-LIBERO` LIBERO-10 model, only for the Long scene set; 5/5 on LIBERO-10 task 0 |
| Evo-1 (slow) | `evo1-libero.gguf` | best on long tasks: 10 of 10 on LIBERO-10, see "Results so far" |
| Octo-small (weak) | `octo-small-libero-f32.gguf` | |


An episode starts `server\vla-server.exe`, waits for `ready.`, runs the simulator with a progress bar (`[####......] step N/500`), stops the server and prints `RESULT Success rate: ...`. The video and a summary land in `outputs\<time>\`, the logs in `logs\`.

- **Episodes** runs that many of the task's 50 stored layouts one after another; **Layout** is the first one (0-49). The same values start from the same layouts.
- **Replay** is the number of actions used from each predicted 50-action chunk before the server is asked again; 10 is vla.cpp's setting for SmolVLA.
- **Noise steps per answer** is how often the action part of the model runs for one answer; 0 = our default for LIBERO: SmolVLA 2, pi0.5 2 (sets 10 and 90: 10), Evo-1 16. The models' own numbers are 10, 10 and 32; type them to get the behaviour of v0.15.0. Other models keep their own number (the ACT model of gym-aloha has none). Fewer is faster and can cost success on some tasks. pi0.5 started with ContrastFlow keeps 10; switched on during a run it stays at 2, because the server reads the number only at its start.
- **Extra steps after success** (for example 20) are recorded into the video after a success: the arm holds still, the gripper keeps its last command and the scene settles; there are no extra model calls. With 0 the video ends on the step the task counts as done.

vla.cpp has published SmolVLA results only for LIBERO-Object.

The same from a command line in the robot-sim folder (`-h` lists all options; suites `spatial`, `object`, `goal`, `10`, `90`):

```
app\.venv\Scripts\python.exe classic-renderer\run_robot.py episode --suite goal --task 3 --episodes 5 --start 20
```

## Live 3D view

Watch episodes with "show the 3D window" ticked (command line: `--view`) opens a window that follows the simulation:

- left drag: rotate; right drag: move; wheel: zoom (Shift: the other drag plane);
- the front camera and the wrist camera are drawn as small pictures at the bottom right; C switches the big view (free view, front camera, wrist camera);
- V (and R in the Watch view): reset the camera; Esc: close. The window stays open after the run until you close it.

It draws the newest state, so it can skip simulator steps, and with a slow model the motion pauses while the server computes. The view uses the GPU too and may slow the model a little. If no window appears, the newest `logs\client-*.log` has a line starting with `live view` that names the viewer's own log.

## Interactive console

Mode Interactive (command line: `run_robot.py interactive --suite goal --task 0`) opens the live 3D window with a command line.
The robot waits; you type an instruction and it runs it. The scene is not reset between commands, so you can chain them
(for example "open the middle drawer of the cabinet", then "put the bowl on the plate").

| In the window | Does |
|---|---|
| T (or Enter), type, Enter | run that command (Esc cancels typing) |
| 1-9, 0 | run one of the scene's known commands (listed at the bottom left while the robot is idle) |
| Space / toolbar play-pause | pause or resume |
| S / toolbar stop | stop the command; the robot stays where it is |
| N / L | next scene (next task of the suite) / next initial layout of this scene |
| R | back to the layout shown: robot home, objects back (console `/reset`) |
| A | auto reset on/off: the layout is reset before each new command (console `/auto`). On at the start with TurboVLA, SmolVLA, pi0.5 and Evo-1: each solved only the first command without a reset. With resets SmolVLA solved 4 of 5 and the others solved all 5. It also undoes your own changes: press R first, then move objects, then give the command |
| Q / W / E, toolbar | Select, Select and Move, Select and Rotate (like 3ds Max) |
| click an object | select it (the movable ones: bowls, plates, bottles, food items) |
| Move tool | drag the red/green/blue arrow to move along X/Y/Z, the yellow square or the object itself to move it on the table |
| Rotate tool | drag a ring to turn the object around that axis (dragging the object turns it around the vertical) |
| mouse elsewhere, C, V, Esc | camera and views as in the live view (V resets the camera); Esc closes |

Objects move only while the robot is paused or idle: Space, move, Space. On resume the robot drops the rest of its planned
motion and asks the model again with the new picture. Cabinets, stoves and drawers are part of the furniture and do not move.

SmolVLA-LIBERO learned the 40 instructions of the four standard LIBERO suites. The known commands of a scene (the tasks of the
suite with the same objects) work best, and LIBERO checks them: the status shows DONE when the task's goal is reached. Free text
runs until the step limit or until you stop it; how well it works depends on how close it is to the trained instructions.
LIBERO-Goal (default) has 10 different commands in one kitchen. Commands can also be typed into the console window
(`/pause`, `/resume`, `/stop`, `/reset`, `/scene`, `/layout`, `/auto`, `/quit`). Logs: `logs\interactive-*.log`, `logs\viewer-*.log`.

Extra steps after success (`after`): after a DONE the arm holds still for that many steps and the scene settles. Record (checkbox, `--record`): one mp4 per command in `outputs\interactive-<time>\<NN>-<scene>\`, only the robot's steps and the extra steps, front + wrist camera (what the model sees), written when the robot stops. The launcher's Stop button kills everything, so stop the robot (S) first.

## LIBERO-PRO: does the robot understand its task?

[LIBERO-PRO](https://github.com/Zxy-MLlab/LIBERO-PRO) (MIT, task files CC BY 4.0) is LIBERO with one thing changed: the instruction is reworded, the objects look different, their positions are swapped, or the task is another one. It shows whether a model understood the task or only learned the scene by heart. Same simulator and same models as LIBERO.

1. Install the package LIBERO-PRO with "Add packages ..." (0.35 GB download, 0.7 GB on disk).
2. Watch episodes: choose the change in the field **Change (LIBERO-PRO)**. Command line: add `_lan`, `_object`, `_swap` or `_task` to the suite, for example `--suite object_swap`.

The interactive console and the 90 set have no LIBERO-PRO version.

First look with SmolVLA on a Raspberry Pi 5, "alphabet soup into the basket" (LIBERO-Object task 0), one try each: original solved; reworded, other objects, swapped positions and other task not solved. With soup and butter swapped it puts the butter into the basket. Another reworded task, "place the bowl on the stove" (LIBERO-Goal task 1), was solved in about 80 steps.

## Other simulators: gym-aloha and Meta-World

They have their own small setup and do not need LIBERO.

1. Install the package "gym-aloha and Meta-World" with "Add packages ..." (1.4 GB on disk; Python 3.12 in `simulators\.venv`).
2. Tab **Models** (or the same list): download the model of the simulator you want.
3. Tab **Other simulators**: simulator, task, number of episodes, layout, 3D window; Start.

| Simulator | Robot | Model | Tasks |
|---|---|---|---|
| [gym-aloha](https://github.com/huggingface/gym-aloha) | two arms, 14 joints | ACT, `act-aloha-sim-transfer-cube-f32.gguf` (0.14 GB) | transfer_cube: one hand gives the red cube to the other |
| [Meta-World](https://github.com/Farama-Foundation/Metaworld) | one arm | SmolVLA, `smolvla-metaworld.gguf` (0.8 GB; `lerobot/smolvla_metaworld` converted with vla.cpp) | 50 tasks: buttons, drawers, doors, balls, ... |

The 3D window has the same mouse control as for LIBERO. Moving objects and typing instructions work only in LIBERO. Videos: `outputs\simulators\`.
Without the launcher: `simulators\.venv\Scripts\python.exe simulators\sim_client.py metaworld --task drawer-open-v3 --server server\vla-server.exe --model models\smolvla-metaworld.gguf --view` (`--task list` shows all tasks).

Results on a Raspberry Pi 5 (CPU, v0.7.0 server source): transfer_cube 4 of 5 layouts, button-press-v3 2 of 2.

## Raspberry Pi 5: gym-aloha, Meta-World, LIBERO, RoboCasa, VLABench

For a Raspberry Pi 5 with Raspberry Pi OS / Debian 13 "trixie" (64 bit). The robot model runs on the processor, no graphics card needed.

1. Download `robot-sim-v0.17.0-pi5-arm64.tar.gz` from the Releases page and unpack it on a Linux file system (not exFAT or NTFS): `tar -xzf robot-sim-v0.17.0-pi5-arm64.tar.gz`
2. `cd robot-sim-v0.17.0-pi5-arm64`, then `bash pi/install.sh` (about 1.4 GB, all inside this folder; it names missing system packages).
3. `bash pi/run.sh aloha` or `bash pi/run.sh metaworld --task drawer-open-v3`. The first start downloads the model. `bash pi/run.sh metaworld --task list` shows the 50 tasks, `--view` opens the 3D window on a desktop.

LIBERO (does not need `pi/install.sh`):

1. `bash pi/install-libero.sh`, or `bash pi/install-libero.sh pro` to add LIBERO-PRO. About 3.4 GB with `pro` and without the model, some GB more while installing; 19 minutes on a slow USB stick.
2. `bash pi/run-libero.sh object 0` (set, task). The first start downloads the TurboVLA model (0.9 GB), which answers in about 2.5 seconds on the Pi; `MODEL=smolvla bash pi/run-libero.sh object 0` uses SmolVLA (1.1 GB, 13 to 17 seconds per answer), now with 2 noise steps as on Windows. With LIBERO-PRO also for example `bash pi/run-libero.sh goal_lan 1`. Without arguments it lists the sets.

[RoboCasa](https://robocasa.ai) (home kitchens; needs the Pi 5 with 8 GB, does not need the other install scripts):

1. `bash pi/install-robocasa.sh` (about 3.1 GB of graphics plus the programs to download; the pictures are reduced to 512 pixels so that a kitchen fits into the memory).
2. `bash pi/run-robocasa.sh TurnOnElectricKettle`; `bash pi/run-robocasa.sh list` shows the tasks. The first start downloads the SmolVLA model (0.8 GB).

**The robot often fails here.** One try per task on a Raspberry Pi 5: with a new model answer every 50 steps, the model's own setting, 0 of 7 tasks were solved; the robot went to the right object in most of them but missed the final grip or push. With an answer every 25 steps, now the default, the kettle was switched on (1 of 1, 390 steps); the other tasks were not tried that way.

[VLABench](https://vlabench.github.io) (tasks at a table, the robot has to pick the right object; needs the Pi 5 with 8 GB, does not need the other install scripts):

1. `bash pi/install-vlabench.sh` (2.9 GB of objects plus the programs to download; about 45 minutes, because the server allows only a few files per second; 1.4 GB installed, 3 GB more while installing). The furniture and the pictures are simplified: with the original ones a scene does not fit into the memory.
2. `bash pi/run-vlabench.sh insert_flower`; `bash pi/run-vlabench.sh list` shows the tasks. The first start downloads the SmolVLA model (0.8 GB). 4 to 7 minutes per episode.

Results on a Raspberry Pi 5: flower into the vase 1 of 2 (175 steps; the second time the flower was held over the vase but did not go in), apple onto the plate 1 of 1 (133 steps), poker card 0 of 4: the robot takes a card cleanly, but the wrong one. The instruction gets the word `primitive: ` in front and the model gets the front, right and wrist cameras, both as in its training data.

Every episode is saved as a video in `outputs/`. The Meta-World model starts every answer from new random noise, so the same layout can succeed once and fail the next time; use `--episodes` for a success rate. Another ARM computer: build the server for it with `bash pi/build.sh`. `pi/llama.cpp-arm-f16.patch` makes models with 16-bit weights about 2x faster on ARM processors with fp16; without it llama.cpp multiplies them row by row since its change #31854.

## Results so far

| Date | GPU | Model | Task | Replay | Steps | ms per step (server + client) | Success |
|---|---|---|---|--:|--:|--:|---|
| 2026-11-12 | AMD Radeon AI PRO R9700 (D3D12), v0.1.0 | SmolVLA (smolvla-libero.gguf) | LIBERO-Object task 0 | 1 | 500 (limit) | 245.31 | 0/1 |
| 2026-11-15 | AMD Radeon AI PRO R9700 (D3D12), v0.1.0 | SmolVLA | LIBERO-Object task 0 | 10 | - | 27.24 | 1/1 |
| 2026-12-03 | Moore Threads MTT S80 (D3D12), v0.2.0 server | SmolVLA | LIBERO-Object task 0, 10 episodes | 10 | 138-160 (one failure at 500) | 100.9 | **9/10** |
| 2026-12-03 | Moore Threads MTT S80 (D3D12), v0.2.0 server | TurboVLA (F32) | LIBERO-Object task 0, 10 episodes | 12 | 128-144 | 15.0-15.8 | **10/10** |
| 2026-12-03 | Moore Threads MTT S80 (D3D12), v0.2.0 server | Octo-Small (F32) | LIBERO-Object task 0, 10 episodes | 4 | 210-335 (six failures at 500) | 15.9-16.3 | 4/10 |
| 2026-12-20 | Moore Threads MTT S80 (D3D12), v0.4.0 server | GR00T N1.6 (community) | LIBERO-10 task 0, layouts 0-4 | 8 | 720 (limit) | 331 | 0/5 |
| 2026-12-20 | AMD Ryzen 7 5700G CPU (8 threads), v0.4.0 server | GR00T N1.6 (community) | LIBERO-10 task 0, layouts 0-4 | 8 | 720 (limit) | 275 | 0/5 |
| 2026-12-20 | Moore Threads MTT S80 (D3D12), v0.4.0 server | GR00T N1.7 (NVIDIA LIBERO-10) | LIBERO-10 task 0, layouts 0-4 | 16 | 256-521 | 61-66 | **5/5** |

Fewer noise steps per answer, 2026-12-30, Moore Threads MTT S80 (D3D12, test builds of the server), tasks 0 to 4 of LIBERO-Object, Goal and Spatial, one episode each (SmolVLA: Spatial twice). **Bold** = the default since v0.16.0. One episode per task shows that a setting works, not an exact rate:

| Model | Noise steps | Solved | ms per answer |
|---|--:|---|--:|
| pi0.5 | 10 | 13/15 | 1,687 |
| **pi0.5** | **2** | **14/15** | **1,243** |
| SmolVLA | 10 | 11/20 | 750 |
| **SmolVLA** | **2** | **15/20** | **489** |
| Evo-1 | 32 | 15/15 | 2,289 |
| **Evo-1** | **16** | **15/15** | **1,825** |
| Evo-1 | 8 | 13/15 | 1,596 |

We tested all ten LIBERO-10 tasks once per setting on the MTT S80 (D3D12) on 30–31 December 2026. SmolVLA, Evo-1 and TurboVLA used robot-sim v0.16.0 or v0.16.1 setup files. pi0.5 used a test build. **Bold** marks the defaults in v0.16.1. The two times are median server times for tasks 0–4 and 5–9.

| Model | Noise steps | Solved | ms per answer |
|---|--:|---|--:|
| **Evo-1** | **16** | **10/10** | **1,374 / 1,444** |
| Evo-1 | 32 | 10/10 | 1,801 / 1,870 |
| **TurboVLA** | none | **9/10** | **149 / 149** |
| **SmolVLA** | **2** | **4/10** | **357 / 357** |
| SmolVLA | 10 | 4/10 | 586 / 626 |
| **pi0.5** | **10** | **3/10** | **1,674 / 1,680** |
| pi0.5 | 5 | 1/5 (tasks 0 to 4 only) | 1,404 |
| pi0.5 | 2 | 2/15 (tasks 0 to 4 twice) | 1,236 / 1,281 |

On the S80, TurboVLA solved 14/15 short tasks. Across all 25 tasks its median server time was 149 ms per answer. On a Raspberry Pi 5 using the CPU and 16-bit weights, it solved 8/10 long tasks and 15/15 short tasks at about 2,600 ms per answer.

**Choose Evo-1 for long tasks or TurboVLA for faster answers.** Both were tested once per task, so results can vary.

**With TurboVLA use the known commands word for word.** With LIBERO-PRO's other wording it solved 7 of 10 commands of LIBERO-Goal (all 10 with the original words) and 5 of 5 of LIBERO-Object; in the failures it carried out a similar command it knows, for example it put the bottle on the rack instead of the cabinet. The Interactive mode names the closest known command.

vla.cpp's reference for SmolVLA on LIBERO-Object is 179/200 = 89.5 % at replay 10 (RTX 3090, CUDA, MuJoCo 3.9.0; see vla.cpp `docs/benchmark/libero.md`). That figure covers all 10 tasks of the suite; the 9/10 here is task 0 alone, so the two are not directly comparable.

"ms per step" is the client's average time to get an action per simulator step. At replay 10 only every tenth step asks the server.

The S80 rows used the release's server, DLLs and client, started by a remote test runner, not by the launcher. vla.cpp's own rates (200 episodes) are 100 % for TurboVLA and 8 % for Octo-Small.

## Build the server yourself (Linux cross-build)

```
sudo apt install g++-mingw-w64-x86-64-posix g++ cmake ninja-build git curl python3
bash build/build-windows.sh work
```

What the script does:

1. Downloads protobuf 3.21.12, libzmq 4.3.5 and cppzmq 4.10.0, pinned by SHA-256.
2. Fetches [llama.cpp-directx12](https://github.com/koza-coder/llama.cpp-directx12) at tag v0.14.0 and vla.cpp at commit ed9d038e9, then applies the vla.cpp patch in `build/`.
3. Builds `work/out/vla-server.exe`.

The exe uses the ggml DLLs of the llama.cpp-directx12 v0.18.0 release (it is built with the v0.14.0 headers). Put it in `server\` of the installed robot-sim folder, which holds those DLLs.

## Build the setup program

`python3 installer/build.py VERSION COMMIT SERVER_DIR uv.exe OUT.exe` (Linux, `sudo apt install nsis`). SERVER_DIR is the `server` folder with the exe and DLLs; `uv.exe` 0.13.7 comes from the uv releases.

## Files

The classic MuJoCo renderer and its scripts sit in `classic-renderer\`; a future renderer with advanced shaders gets its own folder next to it and shares `server\`, `setup\`, the Python environment, LIBERO and `models\`.

| File | What |
|---|---|
| `installer/` | the Windows setup program: NSIS script and build script |
| `setup\install.py` | downloads and sets up the packages; the window behind "Add packages ..." |
| `setup\setup_libero_pro.py`, `classic-renderer\libero_pro.py` | LIBERO-PRO: setup and the changed task sets |
| `classic-renderer\run_robot.py` | starts server and client, shows progress and result (episodes and interactive) |
| `classic-renderer\models.py` | list and download of the robot models |
| `classic-renderer\run_client.py` | starts vla.cpp's LIBERO client with the shipped `vla_pb2.py` (no protoc needed on Windows); prints a progress line every 10 steps |
| `classic-renderer\live_view.py`, `classic-renderer\viewer.py` | the live 3D view |
| `classic-renderer\launcher.pyw` | the launcher window (tkinter); remembers the last choices in `classic-renderer\launcher-settings.json` |
| `classic-renderer\interactive.py` | the interactive console (uses `viewer.py`) |
| `setup\vla_pb2.py` | message format, generated by protoc 3.21.12 from vla.cpp `src/serving/vla.proto` |
| `setup\render_test.py` | last LIBERO setup step: renders one LIBERO scene to `render-test.png` |
| `pi/` | Raspberry Pi 5: `install.sh`, `run.sh`, `build.sh`, llama.cpp patch |
| `build/` | cross-build script and vla.cpp patch |
| `server/` | `vla-server.exe`, the ggml DLLs, `dxcompiler.dll`, `dxil.dll`, shader cache (installed by the setup program) |
| `licenses/`, `THIRD-PARTY-NOTICES.md` | licences of the bundled components |

## Licence

MIT for the scripts in this repository (`LICENSE`). Bundled and downloaded components keep their own licences: see `THIRD-PARTY-NOTICES.md`.
