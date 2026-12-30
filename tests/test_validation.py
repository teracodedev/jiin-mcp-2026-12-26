""".mdb ファイル検証のテスト。"""

from pathlib import Path

import pytest
from conftest import write_ace_named_mdb, write_jet_mdb

from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.validation import validate_mdb_path


def test_accepts_mdb(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "sample.mdb")
    assert validate_mdb_path(str(path)) == path.resolve()


def test_accepts_uppercase_mdb(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "sample.MDB")
    assert validate_mdb_path(str(path)).suffix.lower() == ".mdb"


def test_accepts_mixed_case_extension(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "sample.MdB")
    assert validate_mdb_path(str(path)).name == "sample.MdB"


def test_rejects_accdb(tmp_path: Path) -> None:
    path = tmp_path / "sample.accdb"
    path.write_bytes(b"dummy")
    with pytest.raises(DatabaseError) as exc:
        validate_mdb_path(str(path))
    assert exc.value.error_code == "INVALID_FILE_FORMAT"


def test_rejects_other_extension(tmp_path: Path) -> None:
    path = tmp_path / "sample.txt"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(DatabaseError) as exc:
        validate_mdb_path(str(path))
    assert exc.value.error_code == "INVALID_FILE_FORMAT"


def test_rejects_mdb_extension_with_invalid_content(tmp_path: Path) -> None:
    path = tmp_path / "fake.mdb"
    path.write_text("not a database", encoding="utf-8")
    with pytest.raises(DatabaseError) as exc:
        validate_mdb_path(str(path))
    assert exc.value.error_code == "INVALID_DATABASE"


def test_rejects_ace_header_even_if_named_mdb(tmp_path: Path) -> None:
    path = write_ace_named_mdb(tmp_path / "renamed.mdb")
    with pytest.raises(DatabaseError) as exc:
        validate_mdb_path(str(path))
    assert exc.value.error_code == "INVALID_FILE_FORMAT"


def test_japanese_path(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "検証用" / "寺院.mdb")
    assert validate_mdb_path(str(path)).name == "寺院.mdb"


def test_path_with_spaces(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "path with space" / "sample db.mdb")
    assert validate_mdb_path(str(path)).name == "sample db.mdb"


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DatabaseError) as exc:
        validate_mdb_path(str(tmp_path / "missing.mdb"))
    assert exc.value.error_code == "DATABASE_NOT_FOUND"


@pytest.mark.parametrize(
    "raw",
    [
        r"\\server\share\temple.mdb",
        r"//server/share/temple.mdb",
    ],
)
def test_rejects_unc_path(raw: str) -> None:
    with pytest.raises(DatabaseError) as exc:
        validate_mdb_path(raw)
    assert exc.value.error_code == "NETWORK_PATH_NOT_ALLOWED"
