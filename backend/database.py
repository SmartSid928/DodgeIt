import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Load environment variables from backend/.env
load_dotenv()

db_password = os.getenv("DB_PASSWORD")

if not db_password:
    raise RuntimeError(
        "DB_PASSWORD is missing. Check the backend/.env file."
    )

# Build the PostgreSQL connection safely.
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("DB_USER", "postgres"),
    password=db_password,
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "dodgeit_db"),
)

# Database engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)

# Database session factory
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)

# Base class for database models
class Base(DeclarativeBase):
    pass


# Create a database session for each API request.
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
