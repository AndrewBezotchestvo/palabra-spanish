FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=10001:10001 . .
RUN mkdir -p /var/lib/palabra && chown 10001:10001 /var/lib/palabra
ENV PALABRA_DATA_DIR=/var/lib/palabra
USER 10001
ENV PORT=8080
EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 2 --access-logfile - --error-logfile - app:app"]
