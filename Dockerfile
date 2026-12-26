# Python 3.12 slim base image
FROM python:3.12-slim

# Keep the container quiet and avoid writing .pyc files into the bind mount
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app/backend

# Install dependencies first so this layer is cached between rebuilds
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy the Django project into the image; Compose bind-mounts the host
# project over /app at runtime so code edits reload automatically.
COPY backend/ /app/backend/

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
