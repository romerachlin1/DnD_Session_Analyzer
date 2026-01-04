import sys
import os
import json
import assemblyai as aai
from common.rabbit_client import RabbitMQClient
from common.minio_client import MinioStorage
from common.logger import get_logger

class AudioTranscriptionService:
    def __init__(self):
        self.rabbitmq_client = RabbitMQClient(heartbeat_interval=0)
        self.minio_storage_client = MinioStorage()
        self.service_logger = get_logger("transcription-service")
        api_key = os.getenv("ASSEMBLYAI_KEY")
        if not api_key:
            self.service_logger.critical("Missing ASSEMBLYAI_KEY in environment variables!")
            sys.exit(1)
        aai.settings.api_key = api_key

    def start_listening_for_transcription_jobs(self):
        self.service_logger.info("Service started. Waiting for messages in 'audio_queue'...")
        self.rabbitmq_client.start_blocking_consumption_of_messages_from_queue(
            queue_name="audio_queue",
            processing_function_callback=self.execute_transcription_task
        )

    def execute_transcription_task(self, incoming_message_payload: dict):
        session_identifier = incoming_message_payload["session_id"]
        audio_filename_in_bucket = incoming_message_payload["audio_path"]
        original_filename = incoming_message_payload.get("original_filename", "unknown.mp4")
        self.service_logger.info(f"Processing session: {session_identifier}")
        temporary_local_audio_path = f"/tmp/{session_identifier}.mp3"
        temporary_local_json_path = f"/tmp/{session_identifier}.json"
        
        try:
            self.minio_storage_client.download_file(
                bucket_name="processed-audio",
                object_name=audio_filename_in_bucket,
                local_path=temporary_local_audio_path
            )

            self.service_logger.info("Sending audio to AssemblyAI...")
            transcript_result = self._perform_transcription_with_diarization(temporary_local_audio_path)
            if transcript_result.status == aai.TranscriptStatus.error:
                raise Exception(f"AssemblyAI failed: {transcript_result.error}")

            conversation_log = []
            for utterance in transcript_result.utterances:
                conversation_log.append({
                    "speaker": utterance.speaker,
                    "text": utterance.text,
                    "start": utterance.start,
                    "end": utterance.end
                })

            full_transcript_data = {
                "session_id": session_identifier,
                "text": transcript_result.text,
                "conversation": conversation_log
            }

            with open(temporary_local_json_path, "w") as f:
                json.dump(full_transcript_data, f)

            json_object_name = f"{session_identifier}.json"
            self.minio_storage_client.upload_file(
                file_data=temporary_local_json_path,
                bucket_name="transcripts",
                object_name=json_object_name,
                length=-1
            )
            self.service_logger.info(f"Uploaded transcript to MinIO: {json_object_name}")

            next_stage_message = {
                "session_id": session_identifier,
                "transcript_path": json_object_name,
                "original_filename": original_filename
            }
            
            self.rabbitmq_client.publish_message_to_queue(
                queue_name="transcription_queue",
                message_payload=next_stage_message
            )

        finally:
            self._cleanup_temp_files(temporary_local_audio_path, temporary_local_json_path)

    def _perform_transcription_with_diarization(self, audio_file_path: str):
        transcriber = aai.Transcriber()
        config = aai.TranscriptionConfig(speaker_labels=True)
        return transcriber.transcribe(audio_file_path, config)

    def _cleanup_temp_files(self, *files):
        for f in files:
            if os.path.exists(f):
                os.remove(f)

def main():
    service = AudioTranscriptionService()
    try:
        service.start_listening_for_transcription_jobs()
    except KeyboardInterrupt:
        sys.exit(0)

if __name__ == "__main__":
    main()