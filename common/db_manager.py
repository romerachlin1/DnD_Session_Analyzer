import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .video_schema import Base

class DatabaseManager:
    def __init__(self):
        self.user = os.getenv("POSTGRES_USER", "user")
        self.password = os.getenv("POSTGRES_PASSWORD", "password")
        self.db_name = os.getenv("POSTGRES_DB", "therapy_db")
        self.host = "postgres"
        self.port = "5432"
        self.database_url = f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.db_name}"
        self.engine = create_engine(self.database_url)
        self.SessionLocal = sessionmaker(bind=self.engine)

    def initialize_database_tables(self):
        Base.metadata.create_all(self.engine)

    def get_new_db_session(self):
        return self.SessionLocal()