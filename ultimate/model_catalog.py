"""Persist pymss catalog metadata and identify locally usable model files."""
import json
from pathlib import Path


def load_cache(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get('models'), list):
            return None
        if not isinstance(data.get('model_root'), str):
            return None
        return data
    except (OSError, ValueError, TypeError):
        return None


def save_cache(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    temporary.replace(path)


def is_downloaded(entry, model_root):
    """Check every file pymss requires; partially downloaded models are not usable."""
    if entry.get('source') == 'user':
        paths = [entry.get('model_path'), entry.get('config_path')]
        expected_size = 0
    else:
        weight = entry.get('relpath')
        if not weight:
            return False
        relative = [weight, entry.get('config_relpath'), *(entry.get('auxiliary_relpaths') or [])]
        paths = [Path(model_root) / path for path in relative if path]
        expected_size = entry.get('size_bytes') or 0
    paths = [Path(path) for path in paths if path]
    if not paths:
        return False
    try:
        if any(not path.is_file() or path.stat().st_size == 0 for path in paths):
            return False
        return not expected_size or paths[0].stat().st_size == int(expected_size)
    except (OSError, ValueError, TypeError):
        return False
