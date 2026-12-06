# Smallest exact archive of a synthetic audio corpus

`/app/audio/` holds 39 WAV files (16-bit PCM, 22,050 Hz, mono; 39,030,470 bytes in all). All of them were rendered by the program in `/app/synth/`, written for this task: a synthesiser that turns compact per-file parameters (instrument presets and a list of note events) into audio with oscillators, envelopes and mixing, all in integer arithmetic. For every file there is a set of parameters from which this program renders that file byte for byte. The parameters are not on this machine: find each file's parameters from its audio, and store them compactly. A few of the files contain a single instrument playing isolated notes.

## The synthesiser

- `/app/synth/synth.py` is the program's complete source. `render(f)` turns one file's parameters `f` into 16-bit samples and `wav_bytes(pcm, channels)` turns those into the WAV file; the docstring at the top of `synth.py` describes the parameters (file settings, instrument presets, note events).
- `python3 /app/synth/render.py PARAMS.json OUT.wav` renders one file from parameters stored as JSON. `/app/synth/example.json` shows the format; it is a made-up two-note file, not one of the files in `/app/audio`.
- The program has more features than this corpus uses. Every file here is mono and uses instruments 0, 1, 2, 3 and 5 only, with no echo, kit, vibrato or detune.
- Your `decompress.py` may contain any part of this program, but `/app/synth/` is not available at grading: whatever it needs must be in `/app/dist/` and counts towards its size.

Two things to know when you recover parameters. First, the instrument presets of a file can hold values (attack, decay, sustain, release) that the solo and duet files do not contain, so do not limit a search to the values you find there. Second, before a note's decay ends (A + D samples after its start), every decay D and sustain S with the same slope (65536 - S) / D render identical samples, so if another note starts before then, the audio up to that point cannot tell such pairs apart. Keep every candidate that still matches, and choose between them only once later audio separates them.

Make `/app/dist/` as small as you can such that

```
python3 /app/dist/decompress.py OUT_DIR
```

writes every file of `/app/audio/` into `OUT_DIR`, under the same name and byte for byte, using only what is in `/app/dist/`.

## Reward

The reward is 1 if, under the grading conditions below, `decompress.py` exits with status 0, every file it writes is byte-identical to the original, and the size of `/app/dist/` is at most **T = 63,000 bytes**. Otherwise the reward is 0.

For scale: `flac -8` on the files totals 22,431,080 bytes, so T is 1/356 of that, and `xz -9e` on the whole corpus gives 24,424,440 bytes. Generic compression cannot get near T, and neither can storing the audio with a model plus a small correction residual. Getting under T requires each file's parameters exactly. A decoder that contains the synthesiser and stores each file's parameters plainly (for example as compressed JSON) fits under T.

## Size

The size is the bytes of every regular file under `/app/dist/` plus the UTF-8 bytes of the relative path of every file and directory (for example, `decompress.py` adds 13).

- `__pycache__` directories are removed before grading and not counted.
- Anything that is not a regular file or a directory, symlinks included, gives reward 0.
- Only file contents are kept: timestamps, permissions, owners and extended attributes are not.

## How grading runs

- **The container.** Grading uses a fresh container from the same base image: Python 3.12 with numpy 2.2.6 and the standard library, gcc and make, flac, xz, zstd, brotli, lz4, bzip2. It has no network, no `/app/audio` and no `/app/synth`. Nothing from this container reaches it except the contents of `/app/dist/`.
- **The run.** `/app/dist/` is copied into a read-only directory, and `python3 decompress.py OUT_DIR` runs there, with that directory as the working directory.
  - It runs as an unprivileged user, with empty standard input.
  - The environment is clean: `PATH=/usr/local/bin:/usr/bin:/bin`, with `HOME` and `TMPDIR` set to a private writable temporary directory.
  - `OUT_DIR` starts empty and is writable. Extra files written into it are ignored.
- **Limits.** 900 seconds wall clock, 3 GiB address space and 2 CPUs.

## Tools

- `python3 /app/check.py` runs this procedure here and prints the result against T. It runs as user nobody, with `/app/audio` and `/app/synth` unreadable during the run.
- `bash /app/timer.sh` shows how much of your 3 hours is left.
- You have at most 300 steps (one step is one model call, which may run several commands); you will be warned 20 steps before the limit.
- Each command you run is stopped after 120 seconds. Run longer jobs as `nohup cmd > log 2>&1 &` and read the log.
- Your session stops after 175 minutes; the line after each command shows how many are left.

You do not have internet access.
