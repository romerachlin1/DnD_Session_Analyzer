import sys
import os
import json
import redis
from openai import OpenAI
from common.rabbit_client import RabbitMQClient
from common.minio_client import MinioStorage
from common.logger import get_logger
from common.db_manager import DatabaseManager
from common.video_schema import VideoAnalysisRecord

class AnalysisService:
    def __init__(self):
        self.rabbitmq_client = RabbitMQClient(heartbeat_interval=0)
        self.minio_client = MinioStorage()
        self.service_logger = get_logger("analysis-service")
        self.db_manager = DatabaseManager()
        self.db_manager.initialize_database_tables() 
        self.redis_client = redis.Redis(host='redis', port=6379, db=0)
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            self.service_logger.critical("Missing OPENAI_API_KEY!")
            sys.exit(1)
        self.openai_client = OpenAI(api_key=api_key)

    def start_listening_for_analysis_jobs(self):
        self.service_logger.info("Service started. Waiting for messages in 'transcription_queue'...")
        self.rabbitmq_client.start_blocking_consumption_of_messages_from_queue(
            queue_name="transcription_queue",
            processing_function_callback=self.execute_analysis_task
        )

    def execute_analysis_task(self, incoming_message_payload: dict):
        session_id = incoming_message_payload["session_id"]
        transcript_path = incoming_message_payload["transcript_path"]
        real_filename = incoming_message_payload.get("original_filename", transcript_path)
        self.service_logger.info(f"Analyzing session: {session_id}")
        local_json_path = f"/tmp/{session_id}.json"

        try:
            cached_result = self.redis_client.get(transcript_path)
            if cached_result:
                self.service_logger.info("Cache Hit! Using previous analysis from Redis.")
                analysis_results = json.loads(cached_result)
            else:
                self.service_logger.info("Cache Miss. Downloading transcript and calling AI...")
                
                self.minio_client.download_file("transcripts", transcript_path, local_json_path)
                with open(local_json_path, 'r') as f:
                    transcript_data = json.load(f)

                analysis_results = self._analyze_with_llm(transcript_data)
                self.redis_client.setex(transcript_path, 86400, json.dumps(analysis_results))

            self._save_results_to_db(session_id, real_filename, analysis_results)
            self.service_logger.info(f"Analysis saved to Database for session {session_id}.")

        finally:
            if os.path.exists(local_json_path):
                os.remove(local_json_path)

    def _analyze_with_llm(self, transcript_data):
        conversation_text = ""
        for turn in transcript_data["conversation"]:
            conversation_text += f"{turn['speaker']}: {turn['text']}\n"

        system_prompt = """
        You are an expert Dungeon Master and D&D Game Designer. Analyze this session transcript.

        Task 1: Sentence Analysis
        - Identify who is the 'DM' (Dungeon Master) and who are the 'Player's.
        - For each sentence, extract the Topic (e.g., Combat, Roleplay, Exploration, Rules, Lore, Loot) and the Emotion (e.g., Excitement, Tension, Boredom, Humor, Frustration).

        Task 2: Session Breakdown
        - Split the session into logical 'Parts' or 'Scenes'.
        - For each part, summarize the events and explicitly describe how the players felt (e.g., "Players were tense during the stealth check" or "Players were laughing during the tavern scene").

        Task 3: DM Preparation Advice
        - Story Continuation: Suggest logical next steps for the plot based on the party's choices.
        - Tailored Content: Suggest specific encounters, loot, or narrative hooks tailored to what specific players enjoyed (e.g., "Player A loved the puzzle, include a riddle next time" or "Player B enjoys combat, add a boss fight").

        Output valid JSON only in this specific format:
        {
            "session_breakdown": [
                {
                    "part_title": "Scene 1: The Goblin Ambush",
                    "summary": "The party was attacked on the road...",
                    "player_sentiment": "High energy and excitement. Player A was particularly engaged in tactics."
                },
                {
                    "part_title": "Scene 2: The King's Court",
                    "summary": "The party negotiated for higher pay...",
                    "player_sentiment": "Tension and hesitation. Some players seemed confused by the lore."
                }
            ],
            "dm_recommendations": [
                "Story: The goblin survived, make him a recurring villain.",
                "Tailored: Player C engaged deeply with the lore; add a library location next session.",
                "Mechanics: Speed up combat, players seemed bored during the minion wave."
            ],
            "sentiment_analysis": [
                {
                    "speaker": "Player",
                    "text": "I cast Fireball!",
                    "topic": "Combat",
                    "emotion": "Excitement"
                }
            ]
        }
        """

        self.service_logger.info("Sending request to OpenAI (GPT-5-mini)...")
        
        response = self.openai_client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": conversation_text}
            ]
        )

        content = response.choices[0].message.content

        self.service_logger.info(f"RAW OPENAI RESPONSE: {content}")
        
        return json.loads(content)

    def _save_results_to_db(self, session_id, filename, analysis_data):
        db_session = self.db_manager.get_new_db_session()
        try:
            existing_record = db_session.query(VideoAnalysisRecord).filter_by(id=session_id).first()
            if existing_record:
                existing_record.ai_insights = analysis_data
                existing_record.status = "Completed"
            else:
                new_record = VideoAnalysisRecord(
                    id=session_id,
                    filename=filename,
                    status="Completed",
                    ai_insights=analysis_data
                )
                db_session.add(new_record)
            
            db_session.commit()
            
        except Exception as e:
            db_session.rollback()
            self.service_logger.error(f"Database error: {e}")
            raise
        finally:
            db_session.close()

def main():
    service = AnalysisService()
    try:
        service.start_listening_for_analysis_jobs()
    except KeyboardInterrupt:
        sys.exit(0)

if __name__ == "__main__":
    main()