from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserOut(BaseModel):
    """화면에 내려주는 회원 정보. 비밀번호 해시 같은 값은 넣지 않습니다."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    created_at: datetime
