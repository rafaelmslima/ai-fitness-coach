"""Execute uma suíte da RA-06 e grave evidências locais em JSON."""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
CLIP_VARIABLE = "RA08_W12_REFERENCE_CLIP"
HTTP_TESTS = "tests/test_api_http.py"
SUITES = {
    "regression": ["tests"],
    "real": [
        f"{HTTP_TESTS}::test_local_reference_clip_runs_real_pipeline",
        f"{HTTP_TESTS}::test_local_real_pipeline_reports_no_pose",
        f"{HTTP_TESTS}::test_real_startup_rejects_unavailable_assets",
    ],
    "demo": [f"{HTTP_TESTS}::test_opt_in_demo_is_labelled_and_real_engine_stays_unavailable"],
}
HTTP_PACKAGES = (
    "pytest", "fastapi", "starlette", "pydantic", "httpx2",
    "openapi-spec-validator", "jsonschema", "opencv-contrib-python", "numpy",
)
SCIENCE_PACKAGES = ("mediapipe", "matplotlib", "scikit-learn", "joblib")


def fingerprints() -> dict:
    baseline = json.loads((ROOT / "docs/reports/stage5_2_ra03_verification_v1.json").read_bytes())
    expected = {f"models/stage5_1/rf_v1/{name}": baseline["trained_bundle_hashes"][name]
                for name in ("random_forest.joblib", "feature_schema.json", "artifact_receipt.json")}
    expected["models/pretrained/pose_landmarker_full_float16_official.task"] = baseline["pose_model_sha256"]
    expected["docs/experiments/stage5_1_v1.json"] = baseline["frozen_manifest_sha256"]
    expected["data/processed/experiments/stage5_1/v1/test_metrics.json"] = baseline["frozen_test_metrics_sha256"]
    return {
        relative: {"expected_sha256": sha, "observed_sha256": digest_if_present(ROOT / relative)}
        for relative, sha in expected.items()
    }


def digest_if_present(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def run(command: list[str], env: dict) -> dict:
    started = perf_counter()
    completed = subprocess.run(
        command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", check=False,
    )
    return {"exit_code": completed.returncode, "seconds": round(perf_counter() - started, 3),
            "output": completed.stdout.strip()}


def git_state() -> dict:
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf-8").strip()

    return {"head": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))}


def test_summary(junit: Path) -> dict | None:
    if not junit.is_file():
        return None
    suites = ElementTree.parse(junit)
    result = {key: sum(int(suite.get(key, "0")) for suite in suites.iter("testsuite"))
              for key in ("tests", "failures", "errors", "skipped")}
    result["passed"] = result["tests"] - sum(result[key] for key in ("failures", "errors", "skipped"))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=SUITES, default="regression")
    parser.add_argument("--reference-clip", type=Path, help="MP4 local de w12. Obrigatório em modo real.")
    parser.add_argument("--report", type=Path, help="Destino novo do JSON. Padrão dentro de .local/ra06/.")
    args = parser.parse_args()
    if (args.mode == "real") != (args.reference_clip is not None):
        parser.error("--reference-clip é obrigatório e exclusivo do modo real.")
    reference = args.reference_clip.resolve() if args.reference_clip is not None else None
    captured = datetime.now(timezone.utc)
    report = args.report or ROOT / ".local/ra06" / f"{captured:%Y%m%dT%H%M%S%fZ}-{args.mode}.json"
    if report.exists():
        parser.error("O relatório já existe. Escolha um destino novo.")

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["ANALYSIS_MODE"] = "demo" if args.mode == "demo" else "real"
    for name in ("API_HOST", "API_PORT", "API_CORS_ORIGINS", "MAX_UPLOAD_BYTES", "MAX_VIDEO_SECONDS"):
        env.pop(name, None)
    env.pop(CLIP_VARIABLE, None)
    if reference is not None:
        env[CLIP_VARIABLE] = str(reference)
    needed = list(HTTP_PACKAGES)
    if args.mode != "demo":
        needed.extend(SCIENCE_PACKAGES)
    if args.mode == "regression":
        needed.append("streamlit")
    packages = {name: package_version(name) for name in needed}
    errors = [f"Pacote ausente: {name}" for name, installed in packages.items() if installed is None]
    try:
        node = run(["node", "--version"], env)["output"]
    except FileNotFoundError:
        node = None
    if args.mode != "demo" and (node is None or not node.startswith("v24.")):
        errors.append("Use Node 24 para validar as respostas com o cliente TypeScript.")

    commit = git_state()
    protected = fingerprints() if args.mode != "demo" else {}
    clip_sha = digest_if_present(reference) if reference is not None else None
    if reference is not None and clip_sha is None:
        errors.append("Recorte local de referência ausente.")
    for name, item in protected.items():
        observed = item["observed_sha256"]
        if observed is not None and observed != item["expected_sha256"]:
            errors.append(f"Hash divergente: {name}")
        elif reference is not None and observed is None and not name.startswith("data/"):
            errors.append(f"Artefato obrigatório ausente: {name}")
    pip_check = run([sys.executable, "-m", "pip", "check"], env)

    pytest_result = None
    if not errors and pip_check["exit_code"] == 0:
        with TemporaryDirectory(prefix="fitness-ra06-") as folder:
            junit = Path(folder) / "pytest.xml"
            arguments = ["-q", "-p", "no:cacheprovider", "-rs", "--tb=short", *SUITES[args.mode]]
            pytest_result = run([sys.executable, "-m", "pytest", *arguments, "--junitxml", str(junit)], env)
            pytest_result["args"] = arguments
            pytest_result["summary"] = test_summary(junit)
    if ((args.mode != "demo" and fingerprints() != protected)
            or (reference is not None and digest_if_present(reference) != clip_sha)):
        errors.append("Um arquivo científico mudou durante a execução.")
    if git_state() != commit:
        errors.append("O estado do Git mudou durante a execução.")
    summary = pytest_result["summary"] if pytest_result is not None else None
    passed = (not errors and pytest_result is not None and pytest_result["exit_code"] == 0
              and summary is not None and (args.mode == "regression" or summary["skipped"] == 0))
    evidence = {
        "recorded_at_utc": captured.isoformat(), "mode": args.mode, "git": commit,
        "python": sys.version.split()[0], "node": node, "packages": packages,
        "artifacts": protected, "reference_clip_sha256": clip_sha,
        "pip_check": pip_check, "pytest": pytest_result, "errors": errors, "passed": passed,
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    if pytest_result is not None:
        print(pytest_result["output"])
    print(pip_check["output"])
    for error in errors:
        print(error)
    print(f"Relatório local: {report}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
