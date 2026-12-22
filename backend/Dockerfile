FROM python:3.12-slim

# Hugging Face Spaces requires running containers as a non-root user (UID 1000).
RUN useradd -m -u 1000 user

ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/home/user/.cache/huggingface \
    SENTENCE_TRANSFORMERS_HOME=/home/user/.cache/sentence_transformers \
    UPLOAD_DIR=/home/user/app/data/uploads \
    CHROMA_DIR=/home/user/app/data/chroma \
    PORT=7860

WORKDIR /home/user/app

COPY --chown=user:user requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user app ./app

RUN mkdir -p /home/user/app/data/uploads \
             /home/user/app/data/chroma \
             /home/user/.cache/huggingface \
             /home/user/.cache/sentence_transformers && \
    chown -R user:user /home/user

USER user

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
