import uvicorn
from fastapi import FastAPI, HTTPException, APIRouter
from common.db_manager import DatabaseManager
from common.video_schema import VideoAnalysisRecord
from common.logger import get_logger
from fastapi.responses import PlainTextResponse
from common.minio_client import MinioStorage

class ReportingService:
    def __init__(self):
        self.logger = get_logger("reporting-service")
        self.db_manager = DatabaseManager()
        self.minio = MinioStorage()
        self.app = FastAPI(title="Reporting Service")
        self.router = APIRouter()
        self._setup_routes()
        self.app.include_router(self.router)

    def _setup_routes(self):
        self.router.add_api_route("/sessions", self.list_all_sessions, methods=["GET"])
        self.router.add_api_route("/sessions/{session_id}", self.get_session_analysis, methods=["GET"])
        self.router.add_api_route("/sessions/{session_id}", self.delete_session, methods=["DELETE"])
        self.router.add_api_route("/sessions/{session_id}/report", self.get_text_report, methods=["GET"])

    async def list_all_sessions(self):
        db_session = self.db_manager.get_new_db_session()
        try:
            records = db_session.query(
                VideoAnalysisRecord.id, 
                VideoAnalysisRecord.filename, 
                VideoAnalysisRecord.created_at, 
                VideoAnalysisRecord.status
            ).all()

            return [
                {
                    "session_id": str(record.id),
                    "filename": record.filename,
                    "created_at": record.created_at,
                    "status": record.status
                }
                for record in records
            ]
        except Exception as e:
            self.logger.error(f"Failed to list sessions: {e}")
            raise HTTPException(status_code=500, detail="Database Error")
        finally:
            db_session.close()

    async def get_session_analysis(self, session_id: str):
        db_session = self.db_manager.get_new_db_session()
        try:
            record = db_session.query(VideoAnalysisRecord).filter(VideoAnalysisRecord.id == session_id).first()
            
            if not record:
                raise HTTPException(status_code=404, detail="Session not found")
            
            return {
                "session_id": record.id,
                "filename": record.filename,
                "status": record.status,
                "created_at": record.created_at,
                "ai_insights": record.ai_insights
            }
        except HTTPException:
            raise
        except Exception as e:
            self.logger.error(f"Failed to retrieve session {session_id}: {e}")
            raise HTTPException(status_code=500, detail="Database Error")
        finally:
            db_session.close()
    
    async def delete_session(self, session_id: str):
        db_session = self.db_manager.get_new_db_session()
        try:
            record = db_session.query(VideoAnalysisRecord).filter(VideoAnalysisRecord.id == session_id).first()
            if not record:
                raise HTTPException(status_code=404, detail="Session not found")
            
            original_filename = record.filename
            ext = original_filename.split('.')[-1] if original_filename else "mp4"
            self.minio.delete_file("raw-videos", f"{session_id}.{ext}")
            self.minio.delete_file("processed-audio", f"{session_id}.mp3")
            self.minio.delete_file("transcripts", f"{session_id}.json")
            db_session.delete(record)
            db_session.commit()
            
            self.logger.info(f"Deleted session {session_id}")
            return {"status": "deleted", "session_id": session_id}

        except Exception as e:
            db_session.rollback()
            self.logger.error(f"Failed to delete session {session_id}: {e}")
            raise HTTPException(status_code=500, detail="Delete failed")
        finally:
            db_session.close()
    
    async def get_text_report(self, session_id: str):
        db_session = self.db_manager.get_new_db_session()
        try:
            record = db_session.query(VideoAnalysisRecord).filter(VideoAnalysisRecord.id == session_id).first()
            if not record:
                raise HTTPException(status_code=404, detail="Session not found")
            
            data = record.ai_insights or {}
            session_parts = data.get("session_breakdown", [])
            recommendations = data.get("dm_recommendations", [])
            lines = []
            lines.append("=" * 60)
            lines.append("             D&D SESSION ANALYSIS REPORT")
            lines.append("=" * 60)
            lines.append(f"Filename:    {record.filename}")
            lines.append(f"Date:        {record.created_at}")
            lines.append(f"Status:      {record.status}")
            lines.append("-" * 60 + "\n")
            lines.append("SESSION BREAKDOWN & PLAYER SENTIMENT")
            lines.append("-" * 38)
            if not session_parts:
                lines.append("   No breakdown available.")
            else:
                for part in session_parts:
                    title = part.get("part_title", "Unknown Scene")
                    summary = part.get("summary", "...")
                    sentiment = part.get("player_sentiment", "...")
                    
                    lines.append(f"SCENE: {title}")
                    lines.append(f"   Summary: {summary}")
                    lines.append(f"   Players: {sentiment}")
                    lines.append("")
                    
            lines.append("DM PREPARATION ADVICE")
            lines.append("-" * 38)
            if not recommendations:
                lines.append("   No recommendations provided.")
            else:
                for idx, rec in enumerate(recommendations, 1):
                    lines.append(f"{idx}. {rec}")
            
            lines.append("\n" + "="*60)
            lines.append("End of Report")

            return PlainTextResponse("\n".join(lines))

        except Exception as e:
            self.logger.error(f"Report generation failed: {e}")
            raise HTTPException(status_code=500, detail="Server Error")
        finally:
            db_session.close()

def create_app():
    service_instance = ReportingService()
    return service_instance.app

if __name__ == "__main__":
    uvicorn.run("services.reporting_service:create_app", host="0.0.0.0", port=8001, factory=True)