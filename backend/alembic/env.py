from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings, normalize_database_url
from app.db.base import Base
import app.models  # noqa: F401  모든 모델을 불러와야 autogenerate가 테이블을 찾습니다

config = context.config
if config.config_file_name is not None:
    # 테스트처럼 앱과 같은 프로세스에서 돌 때 앱 로거(app.errors 등)를 끄지 않도록 합니다.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# 테스트처럼 코드에서 주소를 넘긴 경우가 아니면 .env의 DATABASE_URL을 씁니다.
url = config.get_main_option("sqlalchemy.url") or get_settings().DATABASE_URL
# alembic 설정 값은 %를 특수문자로 읽어서, 비밀번호가 p%40ss처럼 인코딩된 주소면 실패합니다. %%로 바꿔 둡니다.
config.set_main_option("sqlalchemy.url", normalize_database_url(url).replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
