import pika
import json
import os
import time
from functools import partial
from .logger import get_logger

class RabbitMQClient:
    def __init__(self, heartbeat_interval=0):
        self.rabbitmq_host = os.getenv("RABBITMQ_HOST", "rabbitmq")
        self.connection = None
        self.channel = None
        self.logger = get_logger("rabbit-client")
        self.heartbeat_interval = heartbeat_interval

    def establish_connection_to_rabbitmq_server(self):
        if self.connection and not self.connection.is_closed:
            return

        while True:
            try:
                self.connection = pika.BlockingConnection(
                    pika.ConnectionParameters(host=self.rabbitmq_host, heartbeat=self.heartbeat_interval)
                )
                self.channel = self.connection.channel()
                self.logger.info("Successfully connected to RabbitMQ server")
                break
            except pika.exceptions.AMQPConnectionError:
                self.logger.warning("RabbitMQ server not ready yet. Retrying in 2 seconds...")
                time.sleep(2)

    def publish_message_to_queue(self, queue_name: str, message_payload: dict):
        self.establish_connection_to_rabbitmq_server()
        self.channel.queue_declare(queue=queue_name, durable=True)
        self.channel.basic_publish(
            exchange='',
            routing_key=queue_name,
            body=json.dumps(message_payload),
            properties=pika.BasicProperties(delivery_mode=2)
        )
        self.logger.info(f"Message published to queue '{queue_name}'")

    def _internal_message_handler(self, channel, method, properties, body, user_logic_callback):
        data = json.loads(body)
        try:
            user_logic_callback(data)
            channel.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            self.logger.error(f"Error processing message: {e}")
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

    def start_blocking_consumption_of_messages_from_queue(self, queue_name: str, processing_function_callback):
        self.establish_connection_to_rabbitmq_server()
        self.channel.queue_declare(queue=queue_name, durable=True)
        self.channel.basic_qos(prefetch_count=1)
        handler_with_callback = partial(self._internal_message_handler, user_logic_callback=processing_function_callback)
        self.channel.basic_consume(queue=queue_name, on_message_callback=handler_with_callback)
        self.logger.info(f"Starting to consume messages from '{queue_name}'...")
        self.channel.start_consuming()