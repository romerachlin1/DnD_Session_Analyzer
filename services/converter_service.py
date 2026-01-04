import sys
import os
from moviepy.editor import VideoFileClip
from common.rabbit_client import RabbitMQClient
from common.minio_client import MinioStorage
from common.logger import get_logger

class VideoToAudioConverterService:
    def __init__(self):
        self.rabbitmq_client = RabbitMQClient()
        self.minio_storage_client = MinioStorage()
        self.service_logger = get_logger("converter-service")

    def start_listening_for_conversion_jobs(self):
        self.service_logger.info("Service started. Waiting for messages in 'video_queue'...")
        self.rabbitmq_client.start_blocking_consumption_of_messages_from_queue(
            queue_name="video_queue",
            processing_function_callback=self.execute_video_conversion_task
        )

    def execute_video_conversion_task(self, incoming_message_payload: dict):
        session_identifier = incoming_message_payload["session_id"]
        source_video_filename_in_bucket = incoming_message_payload["file_path"]
        original_filename = incoming_message_payload.get("original_filename", "unknown.mp4")
        self.service_logger.info(f"Processing session: {session_identifier}")
        temporary_local_video_file_path = f"/tmp/{session_identifier}.mp4"
        temporary_local_audio_file_path = f"/tmp/{session_identifier}.mp3"
        
        try:
            self.service_logger.info("Downloading video from storage...")
            self.minio_storage_client.download_file(
                bucket_name="raw-videos",
                object_name=source_video_filename_in_bucket,
                local_path=temporary_local_video_file_path
            )

            self.service_logger.info("Extracting audio track from video file...")
            self._extract_audio_track_from_video_and_save_as_mp3(
                input_video_path=temporary_local_video_file_path, 
                output_audio_path=temporary_local_audio_file_path
            )

            destination_audio_filename_in_bucket = f"{session_identifier}.mp3"
            self.service_logger.info(f"Uploading extracted audio to 'processed-audio' bucket as {destination_audio_filename_in_bucket}...")
            self.minio_storage_client.upload_file(
                file_data=temporary_local_audio_file_path,
                bucket_name="processed-audio",
                object_name=destination_audio_filename_in_bucket,
                length=-1 
            )

            next_stage_message_payload = {
                "session_id": session_identifier,
                "audio_path": destination_audio_filename_in_bucket,
                "original_filename": original_filename
            }
            
            self.rabbitmq_client.publish_message_to_queue(
                queue_name="audio_queue", 
                message_payload=next_stage_message_payload
            )
            
            self.service_logger.info(f"Success! Job complete. Notification sent to 'audio_queue'.")

        finally:
            self._delete_temporary_files_from_local_storage(
                temporary_local_video_file_path, 
                temporary_local_audio_file_path
            )

    def _extract_audio_track_from_video_and_save_as_mp3(self, input_video_path: str, output_audio_path: str):
        video_clip_object = VideoFileClip(input_video_path)
        audio_clip_component = video_clip_object.audio
        audio_clip_component.write_audiofile(output_audio_path, logger=None)
        audio_clip_component.close()
        video_clip_object.close()

    def _delete_temporary_files_from_local_storage(self, *file_paths_to_delete):
        for file_path in file_paths_to_delete:
            if os.path.exists(file_path):
                os.remove(file_path)
                self.service_logger.info(f"Deleted temporary file: {file_path}")

def main():
    converter_service_instance = VideoToAudioConverterService()
    try:
        converter_service_instance.start_listening_for_conversion_jobs()
    except KeyboardInterrupt:
        print("Stopping Video Converter Service...")
        sys.exit(0)

if __name__ == "__main__":
    main()