from minio import Minio
import os

class MinioStorage:
    def __init__(self):
        self.client = Minio(
            "minio:9000",
            access_key=os.getenv("MINIO_ROOT_USER", "minioadmin"),
            secret_key=os.getenv("MINIO_ROOT_PASSWORD", "minioadmin"),
            secure=False
        )

    def upload_file(self, file_data, bucket_name, object_name, length=-1):
        if not self.client.bucket_exists(bucket_name):
            self.client.make_bucket(bucket_name)

        if isinstance(file_data, str):
            self.client.fput_object(bucket_name, object_name, file_data)
        
        else:
            self.client.put_object(
                bucket_name,
                object_name,
                file_data,
                length=length,
                part_size=10*1024*1024 
            )
        
        return object_name

    def download_file(self, bucket_name, object_name, local_path):
        self.client.fget_object(bucket_name, object_name, local_path)
    
    def delete_file(self, bucket_name, object_name):
        try:
            self.client.remove_object(bucket_name, object_name)
        except Exception:
            pass