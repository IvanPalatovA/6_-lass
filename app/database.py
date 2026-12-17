from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

URL = "postgresql+psycopg://postgres:2704@localhost:5432/orders"

engine = create_engine(URL)

SessionFabric = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass
