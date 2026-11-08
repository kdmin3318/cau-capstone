"""Windows(한국어)에서 pip·alembic이 cp949로 읽는 설정 파일은 영어(ASCII)로만 써야 함.

한글이 들어가면 pip install / alembic이 UnicodeDecodeError로 멈춥니다 (11/06 준호 노트북, alembic.ini 때 동민).
"""

from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["requirements.txt", "requirements-dev.txt", "alembic.ini"])
def test_config_files_are_ascii(name):
    data = (BACKEND / name).read_bytes()
    bad = [i + 1 for i, line in enumerate(data.splitlines()) if any(b > 127 for b in line)]
    assert not bad, f"{name} {bad}번째 줄에 한글 등 ASCII가 아닌 글자가 있어요. 영어로 바꿔 주세요."
