import json
from src.utils.file_utils import ensure_directory, write_json


def test_ensure_directory(tmp_path):
    directory = ensure_directory(tmp_path / "a" / "b")
    assert directory.is_dir()


def test_write_json_creates_parent_and_preserves_vietnamese(tmp_path):
    path = write_json({"thong_bao": "Kiểm thử thành công"}, tmp_path / "out" / "result.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["thong_bao"] == "Kiểm thử thành công"
