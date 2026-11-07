"""첨부 파일 저장소.

지금은 서버 컴퓨터의 폴더(UPLOAD_DIR)에 저장합니다. 배포할 때 Supabase Storage·Cloudflare R2 같은
외부 저장소로 바꾸려면, 같은 함수(save/open_path/exists/delete)를 가진 클래스를 하나 더 만들어 get_storage에서 고르면 됩니다.
"""

import secrets
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root

    def new_key(self, ext: str) -> str:
        """원래 파일 이름은 쓰지 않고 무작위 이름으로 저장 (경로 조작·이름 충돌 방지)."""
        return f"{datetime.now(UTC):%Y/%m}/{secrets.token_hex(16)}{ext}"

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("잘못된 저장 위치")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def open_path(self, key: str) -> Path:
        return self._path(key)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        """없어도 오류 없이 넘어감 (이미 지워졌거나 저장 전에 실패한 경우)."""
        self._path(key).unlink(missing_ok=True)


def get_storage() -> LocalStorage:
    return LocalStorage(get_settings().upload_dir)
