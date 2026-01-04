import hashlib
import uvicorn
from fastapi import FastAPI, UploadFile, File, HTTPException, APIRouter
from common.rabbit_client import RabbitMQClient
from common.minio_client import MinioStorage
from common.logger import get_logger
from minio.error import MinioException
from pika.exceptions import AMQPError

class UploadService:
    def __init__(self):
        self.rabbit_client = RabbitMQClient()
        self.minio_client = MinioStorage()
        self.logger = get_logger("upload-service")
        self.app = FastAPI(title="Upload Service")
        self.router = APIRouter()        
        self._setup_routes()
        self.app.include_router(self.router)

    def _setup_routes(self):
        self.router.add_api_route("/upload", self.upload_video_or_audio, methods=["POST"])

    def calculate_file_hash(self, file: UploadFile):
        sha256_hash = hashlib.sha256()
        for byte_block in iter(lambda: file.file.read(4096), b""):
            sha256_hash.update(byte_block)
        
        file.file.seek(0)
        
        return sha256_hash.hexdigest()

    async def upload_video_or_audio(self, file: UploadFile = File(...)):
        self.logger.info("Receiving file... calculating hash...")
        session_id = self.calculate_file_hash(file)
        self.logger.info(f"Generated Session ID: {session_id}")
        original_ext = file.filename.split(".")[-1].lower()
        object_name = f"{session_id}.{original_ext}"
        audio_extensions = ["mp3", "wav", "m4a"]

        try:
            if original_ext in audio_extensions:
                self.logger.info(f"Detected Audio File ({original_ext}). Routing directly to Transcription.")
                self.minio_client.upload_file(
                    file_data=file.file,
                    bucket_name="processed-audio",  # <--- Target bucket for transcription
                    object_name=object_name,
                    length=-1
                )

                message = {
                    "session_id": session_id,
                    "audio_path": object_name,
                    "original_filename": file.filename
                }
                self.rabbit_client.publish_message_to_queue("audio_queue", message)

            else:
                self.logger.info(f"Detected Video File ({original_ext}). Routing to Converter.")
                
                self.minio_client.upload_file(
                    file_data=file.file,
                    bucket_name="raw-videos",
                    object_name=object_name,
                    length=-1
                )

                message = {
                    "session_id": session_id,
                    "file_path": object_name,
                    "original_filename": file.filename
                }
                self.rabbit_client.publish_message_to_queue("video_queue", message)

            return {"status": "success", "session_id": session_id}

        except MinioException as e:
            self.logger.critical(f"MinIO storage failed for {session_id}: {e}")
            raise HTTPException(status_code=503, detail="Storage Service Unavailable")

        except AMQPError as e:
            self.logger.critical(f"RabbitMQ publishing failed for {session_id}: {e}")
            bucket = "processed-audio" if original_ext in audio_extensions else "raw-videos"
            self.minio_client.client.remove_object(bucket, object_name)
            raise HTTPException(status_code=503, detail="Processing Queue Unavailable")
        
def create_app():
    service_instance = UploadService()
    return service_instance.app

if __name__ == "__main__":
    uvicorn.run("services.upload_service:create_app", host="0.0.0.0", port=8000, factory=True)