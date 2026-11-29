import argparse
import os
from pathlib import Path
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parent
EXCLUDED_DIRECTORIES = {
    '.git',
    '.mypy_cache',
    '.pytest_cache',
    '.ruff_cache',
    '__pycache__',
    'dist',
    'env',
    'ENV',
    'staticfiles',
    'venv',
    '.venv',
}
EXCLUDED_DATABASE_SUFFIXES = (
    '.sqlite3',
    '.sqlite3-journal',
    '.sqlite3-shm',
    '.sqlite3-wal',
)


def should_exclude(relative_path):
    if any(part in EXCLUDED_DIRECTORIES for part in relative_path.parts):
        return True

    name = relative_path.name
    if name == '.env' or name.startswith('.env.'):
        return True
    if name.endswith(('.pyc', '.pyo', '.pyd')):
        return True
    if name.endswith(EXCLUDED_DATABASE_SUFFIXES):
        return True

    return False


def create_export(output_path):
    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(
        output_path,
        mode='w',
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:
        for root, directories, filenames in os.walk(PROJECT_ROOT):
            directories[:] = [
                name for name in directories
                if name not in EXCLUDED_DIRECTORIES
            ]
            for filename in filenames:
                source_path = Path(root) / filename
                relative_path = source_path.relative_to(PROJECT_ROOT)
                if source_path.resolve() == output_path:
                    continue
                if should_exclude(relative_path):
                    continue
                archive.write(source_path, relative_path.as_posix())


def main():
    parser = argparse.ArgumentParser(
        description='Create a distributable project ZIP without local data or environments.',
    )
    parser.add_argument(
        'output',
        nargs='?',
        type=Path,
        default=PROJECT_ROOT / 'dist' / 'digital_notice_board.zip',
        help='Output ZIP path (default: dist/digital_notice_board.zip)',
    )
    args = parser.parse_args()
    create_export(args.output)
    print(f'Created project export: {args.output.resolve()}')


if __name__ == '__main__':
    main()
