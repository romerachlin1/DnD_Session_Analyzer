from sqlalchemy import Column, String, DateTime, JSON
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()

class VideoAnalysisRecord(Base):
    __tablename__ = "video_analysis_records"
    id = Column(String, primary_key=True)
    filename = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String)
    ai_insights = Column(JSON)