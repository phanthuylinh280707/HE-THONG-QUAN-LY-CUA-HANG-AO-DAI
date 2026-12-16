import os
import csv
from datetime import datetime
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}

def is_valid_image_extension(filename):
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS
MAX_IMAGE_SIZE_MB = 5

def is_valid_image_size(file_size_bytes):
    return file_size_bytes <= MAX_IMAGE_SIZE_MB * 1024 * 1024
