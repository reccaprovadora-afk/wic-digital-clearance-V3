"""Safe upload validation and storage helpers."""
import os
import uuid
from pathlib import Path
from werkzeug.utils import secure_filename
from flask import current_app, abort

ALLOWED_EXTENSIONS={"pdf","jpg","jpeg","png"}
MAX_UPLOAD_BYTES=5*1024*1024
MIME_BY_EXTENSION={"pdf":"application/pdf","jpg":"image/jpeg","jpeg":"image/jpeg","png":"image/png"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".",1)[1].lower() in ALLOWED_EXTENSIONS

def store_upload(file_storage,subfolder="clearance"):
    if not file_storage or not file_storage.filename:
        raise ValueError("Choose a file to upload.")
    original=secure_filename(file_storage.filename)
    if not original or not allowed_file(original):
        raise ValueError("Only PDF, JPG, JPEG, and PNG files are accepted.")
    stream=file_storage.stream
    stream.seek(0,os.SEEK_END)
    size=stream.tell()
    stream.seek(0)
    if size<1 or size>MAX_UPLOAD_BYTES:
        raise ValueError("The uploaded file must be between 1 byte and 5 MB.")
    extension=original.rsplit(".",1)[1].lower()
    stored=f"{uuid.uuid4().hex}.{extension}"
    upload_root=Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target_dir=(upload_root/subfolder).resolve()
    if upload_root not in target_dir.parents and target_dir!=upload_root:
        abort(400,description="Invalid upload destination.")
    target_dir.mkdir(parents=True,exist_ok=True)
    file_storage.save(target_dir/stored)
    return {"original_filename":original,"stored_filename":stored,
            "relative_path":str(Path(subfolder)/stored).replace("\\\\","/"),
            "mime_type":MIME_BY_EXTENSION[extension],"file_size":size}

def resolve_upload(relative_path):
    root=Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target=(root/relative_path).resolve()
    if root not in target.parents or not target.is_file():
        abort(404)
    return target
