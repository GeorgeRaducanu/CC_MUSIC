FROM python:3.10

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

ENV FLASK_APP=search_history.py

EXPOSE 5003

CMD ["python", "search_history.py"]
