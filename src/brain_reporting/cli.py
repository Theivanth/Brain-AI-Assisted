"""Local orchestrator; remote commands are explicitly selected development tasks."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .provenance import create_manifest, capture_run_context, read_manifest, verify_manifest, write_manifest
from .settings import load_credentials


def project_root() -> Path:
    root = Path.cwd()
    if not (root / "configs" / "development.json").exists():
        raise ValueError("Run from the Brain repository root")
    return root


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="brain", description="Brain reporting research orchestration")
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("accounts", help="Check configured provider accounts without printing credentials")
    demo = subs.add_parser("demo", help="Render a synthetic draft and capture provenance; no model/network")
    demo.add_argument("--input", default="examples/synthetic_study.json")
    demo.add_argument("--out")
    demo.add_argument("--seed", type=int, default=20261208)
    verify = subs.add_parser("verify", help="Verify the exact files in a manifest")
    verify.add_argument("--root", required=True)
    verify.add_argument("--manifest", required=True)
    prepare = subs.add_parser("kaggle-prepare", help="Prepare an offline, private synthetic GPU job")
    prepare.add_argument("--owner", required=True)
    prepare.add_argument("--out", required=True)
    prepare.add_argument("--seed", type=int, default=20261208)
    prepare.add_argument("--steps", type=int, default=5)
    submit = subs.add_parser("kaggle-submit", help="Upload and run a verified synthetic development job")
    submit.add_argument("--folder", required=True)
    status = subs.add_parser("kaggle-status")
    status.add_argument("kernel_id")
    collect = subs.add_parser("kaggle-collect", help="Download and verify outputs from an exact kernel version")
    collect.add_argument("--kernel-version", required=True, help="owner/slug/version-number")
    collect.add_argument("--out", required=True)
    collect.add_argument("--submission-folder", required=True)
    hf_init = subs.add_parser("hf-init", help="Create/verify two private development repositories")
    hf_init.add_argument("--namespace", required=True)
    hf_init.add_argument("--receipt", required=True)
    publish = subs.add_parser("hf-publish", help="Publish only a verified export manifest to a private repository")
    publish.add_argument("--root", required=True)
    publish.add_argument("--manifest", required=True)
    publish.add_argument("--repo-id", required=True)
    publish.add_argument("--repo-type", choices=["model", "dataset"], required=True)
    publish.add_argument("--receipt", required=True)
    export = subs.add_parser("export-manifest", help="Declare selected development files for external storage")
    export.add_argument("--root", required=True)
    export.add_argument("--file", action="append", required=True, dest="files")
    export.add_argument("--classification", choices=["synthetic", "public_non_patient"], required=True)
    export.add_argument("--source-uri", required=True)
    export.add_argument("--source-revision", required=True)
    export.add_argument("--origin", required=True)
    export.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        repo = project_root()
        if args.command == "demo":
            from .workflow import run_demo
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            out = Path(args.out or f"runs/demo-{stamp}")
            if out.exists():
                raise ValueError("Choose a new output directory to preserve earlier run records")
            source = Path(args.input)
            # Snapshot exact inputs and templates so replay does not depend on later edits.
            contents = source.read_bytes()
            config = {"mode": "synthetic_demo", "seed": args.seed}
            context = capture_run_context(repo, config=config, seed=args.seed)
            if not context["git"]["commit"] or context["git"]["dirty"] is not False:
                raise ValueError("Commit source changes before running a reproducible demo")
            out.mkdir(parents=True)
            (out / "input.json").write_bytes(contents)
            template_dir = out / "templates"
            template_dir.mkdir()
            template_names = []
            for name in ("brain_ct.json", "brain_mr.json"):
                (template_dir / name).write_bytes((repo / "configs" / "templates" / name).read_bytes())
                template_names.append(f"templates/{name}")
            run_demo(out / "input.json", out, templates_dir=template_dir)
            from .remotes import write_json
            write_json(out / "run-context.json", context)
            write_json(out / "config.json", config)
            manifest = create_manifest(out, ["input.json", "draft.json", "report.txt", "run-context.json", "config.json", *template_names], metadata={"kind": "synthetic_demo"})
            write_manifest(out / "manifest.json", manifest)
            result = {"status": "unverified_synthetic_draft", "directory": str(out), "manifest_sha256": manifest["manifest_sha256"]}
        elif args.command == "verify":
            files = verify_manifest(args.root, read_manifest(args.manifest))
            result = {"verified_files": len(files)}
        elif args.command == "export-manifest":
            from .export_policy import create_export_manifest
            manifest = create_export_manifest(args.root, args.files, classification=args.classification,
                source_uri=args.source_uri, source_revision=args.source_revision, origin=args.origin)
            write_manifest(args.out, manifest)
            result = {"manifest": args.out, "manifest_sha256": manifest["manifest_sha256"]}
        else:
            from . import remotes
            load_credentials(repo / ".env")
            if args.command == "accounts":
                import os
                result = {"kaggle_token_configured": bool(os.environ.get("KAGGLE_API_TOKEN")),
                          "hf_token_configured": bool(os.environ.get("HF_TOKEN"))}
                for provider in ("kaggle", "huggingface"):
                    try:
                        if provider == "kaggle":
                            from kaggle import api
                            name = api.config_values.get("username")
                        else:
                            from huggingface_hub import HfApi
                            name = HfApi().whoami()["name"]
                        result[provider] = {"account": name, "authenticated": bool(name)}
                    except (Exception, SystemExit) as error:
                        result[provider] = {"authenticated": False, "error_type": type(error).__name__}
            elif args.command == "kaggle-prepare":
                result = remotes.prepare_kaggle(repo, Path(args.out), args.owner, args.seed, args.steps)
            elif args.command == "kaggle-submit":
                result = remotes.submit_kaggle(Path(args.folder))
            elif args.command == "kaggle-status":
                remotes._require_repo_id(args.kernel_id)
                proc = subprocess.run(["kaggle", "kernels", "status", args.kernel_id], check=True, text=True, capture_output=True, timeout=90)
                result = {"kernel_id": args.kernel_id, "status": proc.stdout.strip()}
            elif args.command == "kaggle-collect":
                from .kaggle_collect import collect_kaggle
                result = collect_kaggle(args.kernel_version, Path(args.out), Path(args.submission_folder))
            elif args.command == "hf-init":
                if Path(args.receipt).exists():
                    raise ValueError("Choose a new receipt filename")
                result = remotes.init_huggingface(args.namespace)
                remotes.write_json(Path(args.receipt), result)
            elif args.command == "hf-publish":
                result = remotes.publish_huggingface(Path(args.root), Path(args.manifest), args.repo_id, args.repo_type, Path(args.receipt))
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except subprocess.CalledProcessError:
        # Provider exception strings can contain URLs or credential-derived headers.
        print("Provider command failed. Check local authentication, permissions and provider status.", file=sys.stderr)
        return 1
    except (ValueError, OSError, ImportError, subprocess.TimeoutExpired) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
