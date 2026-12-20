FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home roadsense && mkdir data && chown roadsense data
COPY roadsense ./roadsense
COPY frontend ./frontend
USER roadsense
EXPOSE 8000
CMD ["uvicorn","roadsense.main:app","--host","0.0.0.0","--port","8000"]
