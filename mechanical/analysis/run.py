"""Run CalculiX jobs in independent temp directories, including from Linux/WSL."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil, os, subprocess
from concurrent.futures import ThreadPoolExecutor


def one(task):
    task = task.resolve()
    if task.suffix != ".inp" or not task.is_file():
        raise ValueError(task)
    env = os.environ.copy()
    # A threaded SPOOLES solve returned success despite failing reaction balance.
    # Parallelize separate models only. Each system is solved serially.
    for v in (
        "OMP_NUM_THREADS",
        "CCX_NPROC_EQUATION_SOLVER",
        "CCX_NPROC_RESULTS",
        "CCX_NPROC_STIFFNESS",
    ):
        env[v] = "1"
    with TemporaryDirectory() as td:
        p = Path(td)
        shutil.copyfile(task, p / "body.inp")
        result = subprocess.run(
            [os.environ.get("CCX", "ccx"), "-i", "body"],
            cwd=p,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        task.with_suffix(".log").write_bytes(result.stdout)
        if (
            result.returncode
            or b"Job finished" not in result.stdout
            or b"*ERROR" in result.stdout
            or b"*WARNING" in result.stdout
        ):
            raise RuntimeError(task.with_suffix(".log"))
        shutil.copyfile(p / "body.dat", task.with_suffix(".dat"))
    print("SOLVED", task.stem, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", type=Path, nargs="+")
    ap.add_argument("-j", type=int, default=1, choices=[1, 2, 3, 4])
    args = ap.parse_args()
    with ThreadPoolExecutor(args.j) as pool:
        list(pool.map(one, args.inputs))
