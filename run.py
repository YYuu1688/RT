from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
ALLURE_RESULTS_DIR = ROOT_DIR / "allure-results"
ALLURE_REPORT_DIR = ROOT_DIR / "allure-report"
PROJECT_PYTHON = ROOT_DIR / ".venv" / "bin" / "python"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="接口自动化测试统一入口。默认执行全部用例，并生成 Allure 报告。"
    )
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="执行 pytest，并生成 Allure 报告")
    add_test_arguments(run_parser)

    test_parser = subparsers.add_parser("test", help="执行 pytest，并生成 Allure 报告")
    add_test_arguments(test_parser)

    report_parser = subparsers.add_parser("report", help="基于现有 allure-results 生成 Allure 报告")
    report_parser.add_argument(
        "--results-dir",
        default=str(ALLURE_RESULTS_DIR),
        help="Allure 结果目录，默认：allure-results",
    )
    report_parser.add_argument(
        "--report-dir",
        default=str(ALLURE_REPORT_DIR),
        help="Allure HTML 报告目录，默认：allure-report",
    )

    clean_parser = subparsers.add_parser("clean", help="清理运行产物目录")
    clean_parser.add_argument(
        "--all",
        action="store_true",
        help="同时清理 pytest 缓存与 logs/failures",
    )

    subparsers.add_parser("doctor", help="检查 Python、Java、Allure 运行环境")
    return parser


def add_test_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "targets",
        nargs="*",
        default=["cases/"],
        help="pytest 目标路径，默认执行 cases/ 下的用例",
    )
    parser.add_argument(
        "-k",
        dest="keyword",
        default=None,
        help="pytest -k 表达式",
    )
    parser.add_argument(
        "-m",
        dest="marker",
        default=None,
        help="pytest -m 标记表达式",
    )
    parser.add_argument(
        "--maxfail",
        type=int,
        default=None,
        help="pytest 最大失败数，达到后停止",
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="只执行 pytest，不生成 Allure 报告",
    )
    parser.add_argument(
        "--results-dir",
        default=str(ALLURE_RESULTS_DIR),
        help="Allure 结果目录，默认：allure-results",
    )
    parser.add_argument(
        "--report-dir",
        default=str(ALLURE_REPORT_DIR),
        help="Allure HTML 报告目录，默认：allure-report",
    )


def main() -> int:
    parser = build_parser()
    argv = sys.argv[1:]

    if not argv:
        args = parser.parse_args(["run"])
    else:
        args = parser.parse_args(argv)

    command = args.command or "run"
    if command in {"run", "test"}:
        return run_tests(args)
    if command == "report":
        return generate_report(Path(args.results_dir), Path(args.report_dir))
    if command == "clean":
        return clean_outputs(remove_all=args.all)
    if command == "doctor":
        return doctor()
    parser.print_help()
    return 1


def run_tests(args: argparse.Namespace) -> int:
    results_dir = Path(args.results_dir)
    report_dir = Path(args.report_dir)
    runtime_env = build_runtime_env()

    pytest_command = [
        str(resolve_python_executable()),
        "-m",
        "pytest",
        *args.targets,
        f"--alluredir={results_dir}",
        "--clean-alluredir",
    ]
    if args.keyword:
        pytest_command.extend(["-k", args.keyword])
    if args.marker:
        pytest_command.extend(["-m", args.marker])
    if args.maxfail is not None:
        pytest_command.append(f"--maxfail={args.maxfail}")

    print(f"[run] 执行命令：{' '.join(pytest_command)}", flush=True)
    pytest_result = subprocess.run(pytest_command, cwd=ROOT_DIR, env=runtime_env)

    if args.no_report:
        print("[run] 已跳过 Allure 报告生成", flush=True)
        return pytest_result.returncode

    report_code = generate_report(results_dir, report_dir)
    return pytest_result.returncode if pytest_result.returncode != 0 else report_code


def generate_report(results_dir: Path, report_dir: Path) -> int:
    if not results_dir.exists():
        print(f"[report] 未找到 Allure 结果目录：{results_dir}", flush=True)
        return 1

    runtime_env = build_runtime_env()
    allure_bin = shutil.which("allure")
    if not allure_bin:
        print("[report] 未找到 allure 命令，请先安装 Allure CLI。", flush=True)
        return 1

    report_command = [
        allure_bin,
        "generate",
        str(results_dir),
        "-o",
        str(report_dir),
        "--clean",
    ]
    print(f"[report] 执行命令：{' '.join(report_command)}", flush=True)
    result = subprocess.run(report_command, cwd=ROOT_DIR, env=runtime_env)
    if result.returncode == 0:
        print(f"[report] Allure 报告已生成：{report_dir / 'index.html'}", flush=True)
    return result.returncode


def clean_outputs(*, remove_all: bool) -> int:
    targets = [ALLURE_RESULTS_DIR, ALLURE_REPORT_DIR]
    if remove_all:
        targets.extend([ROOT_DIR / ".pytest_cache", ROOT_DIR / "logs" / "failures"])

    for target in targets:
        if target.exists():
            shutil.rmtree(target)
            print(f"[clean] 已删除：{target}", flush=True)
        else:
            print(f"[clean] 目录不存在，跳过：{target}", flush=True)
    return 0


def doctor() -> int:
    python_executable = resolve_python_executable()
    print(f"[doctor] Python 可执行文件：{python_executable}", flush=True)
    runtime_env = build_runtime_env()
    check_command(["java", "-version"], "Java", env=runtime_env)
    check_command(["allure", "--version"], "Allure CLI", env=runtime_env)
    check_command([str(python_executable), "-m", "pytest", "--version"], "pytest", env=runtime_env)
    return 0


def check_command(command: list[str], name: str, *, env: dict[str, str]) -> None:
    executable = shutil.which(command[0], path=env.get("PATH"))
    if not executable:
        print(f"[doctor] {name} 未安装或未加入 PATH", flush=True)
        return

    result = subprocess.run(command, cwd=ROOT_DIR, capture_output=True, text=True, env=env)
    output = (result.stdout or result.stderr).strip()
    if result.returncode == 0:
        print(f"[doctor] {name} 正常：{output}", flush=True)
    else:
        print(f"[doctor] {name} 检查失败：{output}", flush=True)


def build_runtime_env() -> dict[str, str]:
    env = os.environ.copy()
    brew_bin = shutil.which("brew", path=env.get("PATH"))
    if not brew_bin:
        return env

    result = subprocess.run(
        [brew_bin, "--prefix", "openjdk"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return env

    java_home = result.stdout.strip()
    if not java_home:
        return env

    java_bin = str(Path(java_home) / "bin")
    current_path = env.get("PATH", "")
    env["JAVA_HOME"] = java_home
    path_parts = [part for part in current_path.split(":") if part]
    if java_bin in path_parts:
        path_parts.remove(java_bin)
    env["PATH"] = ":".join([java_bin, *path_parts]) if path_parts else java_bin
    return env


def resolve_python_executable() -> Path:
    if PROJECT_PYTHON.exists():
        return PROJECT_PYTHON
    return Path(sys.executable)


if __name__ == "__main__":
    raise SystemExit(main())
