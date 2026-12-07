FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /service
RUN groupadd --system equity && useradd --system --gid equity equity
COPY backend/requirements.txt /service/backend/requirements.txt
RUN pip install --no-cache-dir -r /service/backend/requirements.txt
COPY backend /service/backend
COPY db /service/db
COPY public/universe.json /service/public/universe.json
RUN chown -R equity:equity /service
USER equity
EXPOSE 8002
CMD ["sh", "-c", "exec python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8002}"]
