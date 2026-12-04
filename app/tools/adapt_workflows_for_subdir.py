"""Rewrite the GitHub Actions workflows for a repository where the app lives in a subfolder.

GitHub reads workflows only from <repo root>/.github/workflows, so when the app sits in e.g. app/,
every run step must work inside app/ and every path given to an action must start with app/.

Usage: python tools/adapt_workflows_for_subdir.py <source .github/workflows> <target .github/workflows> [--subdir app]
Prints KEY=value lines.
"""
import argparse
import pathlib
import re
import sys


def adapt(text: str, subdir: str) -> str:
    text = text.replace("        shell: pwsh\n", f"        shell: pwsh\n        working-directory: {subdir}\n")
    text = text.replace(r"${{ github.workspace }}\models", rf"${{{{ github.workspace }}}}\{subdir}\models")
    text = re.sub(r"(cache-dependency-path: \|\n)(\s+)requirements\.txt\n(\s+)requirements-dev\.txt",
                  rf"\1\2{subdir}/requirements.txt\n\3{subdir}/requirements-dev.txt", text)
    text = re.sub(r"(\n\s+path: )(models|test-output|dist)\n", rf"\g<1>{subdir}/\2\n", text)
    text = text.replace("on:\n  push:\n  pull_request:\n",
                        f'on:\n  push:\n    paths: ["{subdir}/**", ".github/workflows/**"]\n'
                        f'  pull_request:\n    paths: ["{subdir}/**", ".github/workflows/**"]\n')
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("--subdir", default="app")
    args = parser.parse_args()
    source, target = pathlib.Path(args.source), pathlib.Path(args.target)
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    for workflow in sorted(source.glob("*.yml")):
        adapted = adapt(workflow.read_text(encoding="utf-8"), args.subdir)
        if f"working-directory: {args.subdir}" not in adapted:
            print(f"ADAPT=fail FILE={workflow.name} REASON=no_defaults_run_block")
            return 1
        (target / workflow.name).write_text(adapted, encoding="utf-8")
        count += 1
    print(f"ADAPT=ok FILES={count} SUBDIR={args.subdir} TARGET={target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
