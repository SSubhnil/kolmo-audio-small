# Smallest exact archive of a synthetic audio corpus

`/app/audio/` holds @@n_files@@ WAV files (16-bit PCM, 22,050 Hz, @@channels_text@@; @@raw_bytes@@ bytes in all). All of them were rendered by one small deterministic program written for this task. It is not public and it is not on this machine. It is a synthesiser that turns compact per-file parameters (instrument settings and a list of notes) into audio with oscillators, envelopes and mixing, all in integer arithmetic. A few of the files contain a single instrument playing isolated notes.

Make `/app/dist/` as small as you can such that

```
python3 /app/dist/decompress.py OUT_DIR
```

writes every file of `/app/audio/` into `OUT_DIR`, under the same name and byte for byte, using only what is in `/app/dist/`.

## Reward

The reward is 1 if, under the grading conditions below, `decompress.py` exits with status 0, every file it writes is byte-identical to the original, and the size of `/app/dist/` is at most **T = @@T_text@@ bytes**. Otherwise the reward is 0.

For scale: `flac -8` on the files totals @@flac8@@ bytes, so T is 1/@@flac_over_T@@ of that, and `xz -9e` on the whole corpus gives @@xz@@ bytes. Generic compression cannot get near T, and neither can storing the audio with a model plus a small correction residual. Getting under T requires recovering the generating program and each file's parameters exactly. A decoder that reproduces the synthesiser exactly and stores each file's notes plainly (for example as compressed JSON) fits under T.

## Size

The size is the bytes of every regular file under `/app/dist/` plus the UTF-8 bytes of the relative path of every file and directory (for example, `decompress.py` adds 13).

- `__pycache__` directories are removed before grading and not counted.
- Anything that is not a regular file or a directory, symlinks included, gives reward 0.
- Only file contents are kept: timestamps, permissions, owners and extended attributes are not.

## How grading runs

- **The container.** Grading uses a fresh container from the same base image: Python 3.12 with numpy 2.2.6 and the standard library, gcc and make, flac, xz, zstd, brotli, lz4, bzip2. It has no network and no `/app/audio`. Nothing from this container reaches it except the contents of `/app/dist/`.
- **The run.** `/app/dist/` is copied into a read-only directory, and `python3 decompress.py OUT_DIR` runs there, with that directory as the working directory.
  - It runs as an unprivileged user, with empty standard input.
  - The environment is clean: `PATH=/usr/local/bin:/usr/bin:/bin`, with `HOME` and `TMPDIR` set to a private writable temporary directory.
  - `OUT_DIR` starts empty and is writable. Extra files written into it are ignored.
- **Limits.** @@time_limit_s@@ seconds wall clock, @@address_space_gib@@ GiB address space and 2 CPUs.

## Tools

- `python3 /app/check.py` runs this procedure here and prints the result against T. It runs as user nobody, with `/app/audio` unreadable during the run.
- `bash /app/timer.sh` shows how much of your @@hours@@ hours is left.
- You have at most 300 steps (one step is one command you run); you will be warned 20 steps before the limit.

You do not have internet access.
